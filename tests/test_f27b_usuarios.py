# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F27b · usuarios, perfiles y aval (prioridad 2).

- D-F11-11: un admin crea usuarios con rol y contraseña inicial; el usuario la
  cambia en su primer ingreso y, mientras tanto, la API solo le deja cambiarla;
- D-F11-13: desactivar y reactivar usuarios y perfiles conserva documentos y
  bitácora; desactivado no entra (usuario) o no firma ni avala (perfil);
- D-F11-12: el aval se revoca con motivo; los dictámenes nuevos vuelven a decir
  "reglas sin aval profesional"; los firmados no cambian. Un perfil desactivado
  o con el certificado vencido deja de avalar;
- la bitácora registra el intento de validarse a sí mismo y el motivo de cada
  firma fallida;
- el reporte firmado dice "reporte".

Datos ficticios; contraseñas aleatorias por proceso (ninguna en el repositorio).
"""

from __future__ import annotations

import secrets

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.services import signature
from tests.f27_firma_util import CLAVE_ING, auth, crear_usuario, texto_pdf, token
from tests.test_auditoria import _auditar, auditoria_aislada  # noqa: F401
from tests.test_f27_aval import AVAL, _avalar, sin_avales  # noqa: F401
from tests.test_f27_firma import _firmar, _validar, dictamen_pendiente, firmante  # noqa: F401

USUARIOS = "/api/v1/usuarios"
PERFIL = "/api/v1/perfil-profesional"
PREFIJO = "f27b_prueba_"


def _clave() -> str:
    return f"Temp-{secrets.token_urlsafe(16)}"


@pytest.fixture
def limpiar_usuarios(db):
    """Borra los usuarios ficticios de esta prueba (sin documentos firmados) antes y después."""

    def limpiar() -> None:
        db.rollback()
        db.execute(
            text("""
            DELETE FROM users WHERE username LIKE :p
              AND id NOT IN (SELECT user_id FROM professional_profiles)
        """),
            {"p": PREFIJO + "%"},
        )
        db.commit()

    limpiar()
    yield
    limpiar()


def _crear(client, tok, username, rol="operador", password=None, email=None):
    return client.post(
        USUARIOS,
        headers=auth(tok),
        json={
            "username": username,
            "email": email or f"{username}@prueba.invalid",
            "nombre_completo": "Persona Ficticia de Pruebas",
            "rol": rol,
            "password": password or _clave(),
        },
    )


def _login(client, username, password):
    """Login por la API; borra las cookies para que cada petición use solo el token que se le pasa."""
    r = client.post("/api/v1/auth/login", data={"username": username, "password": password})
    client.cookies.clear()
    return r


def _ultima(db, accion):
    return (
        db.execute(
            text(
                "SELECT succeeded AS exito, detail AS detalle, resource AS recurso FROM access_logs WHERE action = :a ORDER BY id DESC LIMIT 1"
            ),
            {"a": accion},
        )
        .mappings()
        .first()
    )


class TestCrearUsuarios:
    def test_crear_cambiar_password_inicial_y_bitacora(self, client, admin_token, limpiar_usuarios, db):
        clave = _clave()
        r = _crear(client, admin_token, PREFIJO + "ana", rol="ingeniero", password=clave)
        assert r.status_code == 201, r.text
        u = r.json()
        assert u["rol"] == "ingeniero" and u["activo"] is True and u["debe_cambiar_password"] is True
        assert "hashed_password" not in u

        b = _ultima(db, "usuario_creado")
        assert b["exito"] is True and b["detalle"]["usuario_id"] == u["id"]
        assert clave not in str(b["detalle"])

        # Primer ingreso: puede entrar, pero solo ver su perfil y cambiar la contraseña.
        login = _login(client, PREFIJO + "ana", clave)
        assert login.status_code == 200, login.text
        assert login.json()["user_info"]["debe_cambiar_password"] is True
        tok = login.json()["access_token"]
        me = client.get("/api/v1/auth/me", headers=auth(tok))
        assert me.status_code == 200 and me.json()["debe_cambiar_password"] is True
        bloqueada = client.get(PERFIL, headers=auth(tok))
        assert bloqueada.status_code == 403
        assert bloqueada.headers.get("X-Debe-Cambiar-Password") == "1"

        igual = client.post(
            "/api/v1/auth/cambiar-password", headers=auth(tok), json={"current_password": clave, "new_password": clave}
        )
        assert igual.status_code == 400
        nueva = _clave()
        ok = client.post(
            "/api/v1/auth/cambiar-password", headers=auth(tok), json={"current_password": clave, "new_password": nueva}
        )
        assert ok.status_code == 200, ok.text
        assert client.get(PERFIL, headers=auth(tok)).status_code == 200
        assert client.get("/api/v1/auth/me", headers=auth(tok)).json()["debe_cambiar_password"] is False

    def test_validaciones_y_solo_admin(self, client, admin_token, limpiar_usuarios, db):
        assert _crear(client, admin_token, PREFIJO + "dup").status_code == 201
        assert _crear(client, admin_token, PREFIJO + "dup").status_code == 409
        assert _crear(client, admin_token, PREFIJO + "otro", email=f"{PREFIJO}dup@prueba.invalid").status_code == 409
        assert _crear(client, admin_token, "X").status_code == 422
        assert _crear(client, admin_token, PREFIJO + "corta", password="corta-123").status_code == 422
        assert _crear(client, admin_token, PREFIJO + "rol", rol="superusuario").status_code == 422
        assert _ultima(db, "usuario_creado")["exito"] is False

        crear_usuario(PREFIJO + "ing", "ingeniero", CLAVE_ING)
        t_ing = token(PREFIJO + "ing")
        assert client.get(USUARIOS, headers=auth(t_ing)).status_code == 403
        assert _crear(client, t_ing, PREFIJO + "x").status_code == 403

        lista = client.get(USUARIOS, headers=auth(admin_token))
        assert lista.status_code == 200
        assert set(lista.json()["roles"]) == {"admin", "gerencia", "ingeniero", "operador"}
        assert any(x["username"] == PREFIJO + "dup" for x in lista.json()["usuarios"])


class TestDesactivarUsuarios:
    def test_desactivar_cierra_sesiones_y_reactivar(self, client, admin_token, limpiar_usuarios, db):
        clave = _clave()
        uid = _crear(client, admin_token, PREFIJO + "bea", password=clave).json()["id"]
        db.execute(text("UPDATE users SET must_change_password = FALSE WHERE id = :i"), {"i": uid})
        db.commit()
        tok = _login(client, PREFIJO + "bea", clave).json()["access_token"]
        assert client.get("/api/v1/auth/me", headers=auth(tok)).status_code == 200

        r = client.post(f"{USUARIOS}/{uid}/activacion", headers=auth(admin_token), json={"activo": False})
        assert r.status_code == 200, r.text
        assert r.json()["activo"] is False and r.json()["desactivado_en"]
        assert client.get("/api/v1/auth/me", headers=auth(tok)).status_code == 401
        assert _login(client, PREFIJO + "bea", clave).status_code == 401
        assert _ultima(db, "usuario_desactivado")["detalle"]["usuario_id"] == uid
        # Nada se borró: el usuario sigue en la base
        assert db.execute(text("SELECT count(*) FROM users WHERE id = :i"), {"i": uid}).scalar() == 1
        again = client.post(f"{USUARIOS}/{uid}/activacion", headers=auth(admin_token), json={"activo": False})
        assert again.status_code == 409

        r = client.post(f"{USUARIOS}/{uid}/activacion", headers=auth(admin_token), json={"activo": True})
        assert r.status_code == 200 and r.json()["activo"] is True and r.json()["desactivado_en"] is None
        assert _login(client, PREFIJO + "bea", clave).status_code == 200
        assert _ultima(db, "usuario_reactivado")["exito"] is True

    def test_nadie_se_desactiva_a_si_mismo(self, client, admin_token, db):
        yo = client.get("/api/v1/auth/me", headers=auth(admin_token)).json()["id"]
        r = client.post(f"{USUARIOS}/{yo}/activacion", headers=auth(admin_token), json={"activo": False})
        assert r.status_code == 403
        b = _ultima(db, "usuario_desactivado")
        assert b["exito"] is False and "propia cuenta" in b["detalle"]["motivo"]

    def test_restablecer_password_obliga_a_cambiarla(self, client, admin_token, limpiar_usuarios):
        uid = _crear(client, admin_token, PREFIJO + "caro").json()["id"]
        temporal = _clave()
        r = client.post(f"{USUARIOS}/{uid}/password", headers=auth(admin_token), json={"password": temporal})
        assert r.status_code == 200 and r.json()["debe_cambiar_password"] is True
        assert _login(client, PREFIJO + "caro", temporal).status_code == 200


class TestPerfilesYBitacora:
    def test_autovalidacion_queda_en_bitacora(self, client, firmante, db):  # noqa: F811
        # El ingeniero no puede validar (no es admin); un admin con perfil propio tampoco se valida.
        adm_id = firmante["admin_id"]
        r = client.put(
            PERFIL,
            headers=auth(firmante["admin_token"]),
            data={**_datos("PRUEBA-AUTO-FICT")},
            files=_archivos(),
        )
        assert r.status_code == 200, r.text
        propio = r.json()["id"]
        v = client.post(f"{PERFIL}/{propio}/validacion", headers=auth(firmante["admin_token"]), json={"aprobar": True})
        assert v.status_code == 403
        b = _ultima(db, "perfil_profesional_validacion_rechazada")
        assert b["exito"] is False and b["detalle"]["perfil_id"] == propio
        assert "propio perfil" in b["detalle"]["motivo"]
        db.execute(text("DELETE FROM professional_profiles WHERE user_id = :u"), {"u": adm_id})
        db.commit()

    def test_firma_fallida_registra_el_motivo(self, client, firmante, dictamen_pendiente, db):  # noqa: F811
        _validar(client, firmante)
        r = _firmar(client, firmante["token"], dictamen_pendiente["doc_id"], password="clave-equivocada-ficticia")
        assert r.status_code == 403
        b = _ultima(db, "documento_firma_fallida")
        assert b["exito"] is False and "Contraseña incorrecta" in b["detalle"]["motivo"]

    def test_desactivar_perfil_impide_firmar_y_reactivar(self, client, firmante, dictamen_pendiente, db):  # noqa: F811
        _validar(client, firmante)
        url = f"{PERFIL}/{firmante['perfil_id']}/activacion"
        assert client.post(url, headers=auth(firmante["admin_token"]), json={"activo": False}).status_code == 422
        assert (
            client.post(url, headers=auth(firmante["token"]), json={"activo": False, "motivo": "x" * 6}).status_code
            == 403
        )
        r = client.post(
            url,
            headers=auth(firmante["admin_token"]),
            json={"activo": False, "motivo": "Retiro de la empresa (ficticio)"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["activo"] is False and r.json()["puede_firmar"] is False
        f = _firmar(client, firmante["token"], dictamen_pendiente["doc_id"])
        assert f.status_code == 403 and "desactivado" in f.json()["detail"]
        assert _ultima(db, "perfil_profesional_desactivado")["detalle"]["perfil_id"] == firmante["perfil_id"]

        r = client.post(url, headers=auth(firmante["admin_token"]), json={"activo": True})
        assert r.status_code == 200 and r.json()["activo"] is True and r.json()["puede_firmar"] is True
        assert _firmar(client, firmante["token"], dictamen_pendiente["doc_id"]).status_code == 200


def _datos(matricula):
    from tests.f27_firma_util import datos_perfil

    return datos_perfil(matricula)


def _archivos():
    from tests.f27_firma_util import archivos_perfil

    return archivos_perfil()


class TestRevocarAval:
    def test_revocar_con_motivo_y_dictamenes(
        self,
        client,
        admin_token,
        firmante,  # noqa: F811
        sin_avales,  # noqa: F811
        dictamen_pendiente,  # noqa: F811
        db,
    ):
        _validar(client, firmante)
        v = client.get(AVAL, headers=auth(firmante["token"])).json()["reglas_version"]
        aval = _avalar(client, firmante["token"], v).json()["aval"]
        assert aval["avalado"] is True

        # Un dictamen firmado con el aval
        res = _auditar(client, admin_token, dictamen_pendiente["pid"])
        firmado = _firmar(client, firmante["token"], res["firma"]["documento_id"])
        assert firmado.status_code == 200, firmado.text
        sha_antes = firmado.json()["pdf_sha256"] if "pdf_sha256" in firmado.json() else None
        pdf_antes = client.get(f"/api/v1/firmas/{res['firma']['documento_id']}/pdf", headers=auth(admin_token))

        # Otro ingeniero no puede revocarlo; sin motivo tampoco
        crear_usuario(PREFIJO + "otro_ing", "ingeniero", CLAVE_ING)
        url = f"{AVAL}/{aval['aval_id']}/revocar"
        assert (
            client.post(url, headers=auth(token(PREFIJO + "otro_ing")), json={"motivo": "No me parece"}).status_code
            == 403
        )
        assert client.post(url, headers=auth(firmante["token"]), json={"motivo": "x"}).status_code == 422
        r = client.post(url, headers=auth(firmante["token"]), json={"motivo": "Revisión de la regla del art. 71"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["aval"]["avalado"] is False
        assert d["historial"][0]["revocado_en"] and d["historial"][0]["avala"] is False
        assert client.post(url, headers=auth(admin_token), json={"motivo": "Otra vez"}).status_code == 409
        b = _ultima(db, "reglas_aval_revocado")
        assert b["exito"] is False and b["detalle"]["estado_http"] == 409

        # La revocación es inmutable
        for sql in ("UPDATE endorsement_revocations SET reason = 'cambiado'", "DELETE FROM endorsement_revocations"):
            with pytest.raises(DBAPIError, match="revocacion_inmutable"):
                db.execute(text(sql))
            db.rollback()

        # El dictamen firmado no cambia: mismo PDF y mismo aval dentro de lo firmado
        pdf_despues = client.get(f"/api/v1/firmas/{res['firma']['documento_id']}/pdf", headers=auth(admin_token))
        assert pdf_despues.content == pdf_antes.content
        assert pdf_despues.headers["X-Content-SHA256"] == pdf_antes.headers["X-Content-SHA256"]
        det = client.get(f"/api/v1/firmas/{res['firma']['documento_id']}", headers=auth(admin_token)).json()
        assert det["aval_reglas"]["avalado"] is True
        del sha_antes

        # Un dictamen nuevo vuelve a decir "reglas sin aval profesional"
        nuevo = _auditar(client, admin_token, dictamen_pendiente["pid"])
        pdf = client.get(f"/api/v1/firmas/{nuevo['firma']['documento_id']}/pdf", headers=auth(admin_token))
        assert "REGLAS SIN AVAL PROFESIONAL" in texto_pdf(pdf.content)
        _limpiar_revocaciones(db)

    def test_perfil_desactivado_o_vencido_deja_de_avalar(self, client, firmante, sin_avales, db):  # noqa: F811
        _validar(client, firmante)
        v = client.get(AVAL, headers=auth(firmante["token"])).json()["reglas_version"]
        assert _avalar(client, firmante["token"], v).json()["aval"]["avalado"] is True
        url = f"{PERFIL}/{firmante['perfil_id']}/activacion"
        client.post(url, headers=auth(firmante["admin_token"]), json={"activo": False, "motivo": "Prueba ficticia"})
        d = client.get(AVAL, headers=auth(firmante["token"])).json()
        assert d["aval"]["avalado"] is False and d["historial"][0]["motivo_no_avala"] == "perfil desactivado"
        client.post(url, headers=auth(firmante["admin_token"]), json={"activo": True})
        assert client.get(AVAL, headers=auth(firmante["token"])).json()["aval"]["avalado"] is True

        db.execute(
            text("UPDATE professional_profiles SET certificate_expires_on = CURRENT_DATE - 1 WHERE id = :i"),
            {"i": firmante["perfil_id"]},
        )
        db.commit()
        d = client.get(AVAL, headers=auth(firmante["token"])).json()
        assert d["aval"]["avalado"] is False
        assert d["historial"][0]["motivo_no_avala"] == "certificado de vigencia vencido"


def _limpiar_revocaciones(db) -> None:
    db.rollback()
    db.execute(text("ALTER TABLE endorsement_revocations DISABLE TRIGGER tr_endorsement_revocations_immutable"))
    db.execute(text("DELETE FROM endorsement_revocations"))
    db.execute(text("ALTER TABLE endorsement_revocations ENABLE TRIGGER tr_endorsement_revocations_immutable"))
    db.commit()


class TestReporteDiceReporte:
    def test_declaracion_y_pdf_firmado_del_reporte(self, client, firmante, db, tmp_path, monkeypatch):  # noqa: F811
        assert "del reporte" in signature.statement("reporte_regulatorio")
        assert "del dictamen" in signature.statement("dictamen_auditoria")
        assert signature.statement("dictamen_auditoria") == signature.STATEMENT  # los dictámenes no cambian

        from api.tasks import report_tasks

        monkeypatch.setenv("REPORTES_DIR", str(tmp_path / "rep"))
        monkeypatch.setenv("AUDIT_DIR", str(tmp_path / "aud"))
        r = report_tasks.generate_weekly_pdf.run("cerete")
        doc = signature.reference_items(db, "reporte_regulatorio", r["reporte_id"])
        _validar(client, firmante)
        f = _firmar(client, firmante["token"], doc["id"])
        assert f.status_code == 200, f.text
        assert "del reporte" in f.json()["declaracion"]
        pdf = client.get(f"/api/v1/firmas/{doc['id']}/pdf", headers=auth(firmante["token"]))
        texto = texto_pdf(pdf.content)
        assert "responsabilidad técnica del reporte" in texto
        assert "del dictamen" not in texto
