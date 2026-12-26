# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F27 · firma electrónica de dictámenes y reportes (Ley 527 de 1999, Decreto 2364 de 2012).

- el dictamen nace "pendiente de firma" con el texto de responsabilidad;
- firmar exige perfil validado y vigente, declaración aceptada y reautenticación;
- la huella SHA-256 de la firma incluye al firmante; el QR verifica nombre y matrícula;
- un documento firmado es inmutable (también con un UPDATE directo): solo anular y reemplazar;
- todo queda en la bitácora.

Datos claramente ficticios.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.core.column_lists import columns
from api.services import signature
from tests.f27_firma_util import (
    CLAVE_ADMIN,
    CLAVE_ING,
    archivos_perfil,
    auth,
    crear_usuario,
    datos_perfil,
    texto_pdf,
    token,
)
from tests.test_auditoria import EJEMPLOS, _auditar, _crear, auditoria_aislada  # noqa: F401

PERFIL = "/api/v1/perfil-profesional"


def _texto_pdf(contenido: bytes) -> str:
    return texto_pdf(contenido)


@pytest.fixture
def firmante(client, auditoria_aislada):  # noqa: F811
    """Ingeniero ficticio con perfil validado por un admin ficticio.

    F11: depende del almacén temporal (`auditoria_aislada`) para que la firma
    escaneada del perfil quede en el mismo almacén que el dictamen.
    """
    uid = crear_usuario("ing_firma_f27", "ingeniero", CLAVE_ING)
    # Un perfil que ya firmó no se borra (lo referencian documentos inmutables): el PUT lo
    # devuelve a "pendiente de validación" con los datos de prueba.
    adm = crear_usuario("admin_firma_f27", "admin", CLAVE_ADMIN)
    t_ing, t_adm = token("ing_firma_f27"), token("admin_firma_f27")
    r = client.put(PERFIL, headers=auth(t_ing), data=datos_perfil("PRUEBA-77777-FICT"), files=archivos_perfil())
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    return {"id": uid, "token": t_ing, "perfil_id": pid, "admin_token": t_adm, "admin_id": adm}


def _validar(client, f):
    r = client.post(f"{PERFIL}/{f['perfil_id']}/validacion", headers=auth(f["admin_token"]), json={"aprobar": True})
    assert r.status_code == 200, r.text


@pytest.fixture
def dictamen_pendiente(client, admin_token, auditoria_aislada):  # noqa: F811
    from fixtures.ejemplos_demo import DATOS_DEMO, POBLACION_DEMO

    r = _crear(
        client,
        admin_token,
        (EJEMPLOS / "proyecto_nuevo_epsg9377.inp").read_bytes(),
        poblacion_diseno=str(POBLACION_DEMO),
        **DATOS_DEMO,
    )
    assert r.status_code == 201, r.text
    res = _auditar(client, admin_token, r.json()["id"])
    assert res["firma"]["estado"] == "pendiente_firma"
    return {"pid": r.json()["id"], "run": res, "doc_id": res["firma"]["documento_id"]}


def _firmar(client, tok, doc_id, password=CLAVE_ING, acepta=True):
    return client.post(
        f"/api/v1/firmas/{doc_id}/firmar", headers=auth(tok), json={"password": password, "acepta_declaracion": acepta}
    )


class TestVersionDeReglas:
    def test_cambia_con_cualquier_regla(self):
        reglas = [{"codigo": "A", "version": 1, "valor_min": 10}, {"codigo": "B", "version": 2, "valor_max": 5}]
        v = signature.rules_version(reglas)
        assert v.startswith("R-") and v == signature.rules_version(list(reversed(reglas)))
        assert v != signature.rules_version([{**reglas[0], "version": 2}, reglas[1]])


class TestFlujoDeFirma:
    def test_pendiente_dice_pendiente_y_el_texto_de_responsabilidad(self, client, admin_token, dictamen_pendiente):
        r = client.get(f"/api/v1/firmas/{dictamen_pendiente['doc_id']}/pdf", headers=auth(admin_token))
        assert r.status_code == 200
        texto = " ".join(_texto_pdf(r.content).split())
        assert "PENDIENTE DE FIRMA" in texto
        assert "La responsabilidad técnica del dictamen corresponde al ingeniero que lo firma" in texto
        assert "REGLAS SIN AVAL PROFESIONAL" in texto

    def test_perfil_no_validado_no_firma(self, client, firmante, dictamen_pendiente):
        r = _firmar(client, firmante["token"], dictamen_pendiente["doc_id"])
        assert r.status_code == 403 and "validado" in r.json()["detail"]

    def test_sin_declaracion_o_con_contrasena_mala_no_firma(self, client, firmante, dictamen_pendiente, db):
        _validar(client, firmante)
        doc = dictamen_pendiente["doc_id"]
        assert _firmar(client, firmante["token"], doc, acepta=False).status_code == 422
        r = _firmar(client, firmante["token"], doc, password="incorrecta")
        # 403 y no 401: la sesión sigue válida (un 401 haría que el cliente la diera por vencida)
        assert r.status_code == 403 and "Contraseña incorrecta" in r.json()["detail"]
        fallida = db.execute(
            text(
                "SELECT succeeded AS exito FROM access_logs WHERE action = 'documento_firma_fallida' ORDER BY id DESC LIMIT 1"
            )
        ).scalar_one()
        assert fallida is False

    def test_firma_qr_inmutabilidad_y_reemplazo(self, client, firmante, dictamen_pendiente, admin_token, db):
        _validar(client, firmante)
        doc_id, pid = dictamen_pendiente["doc_id"], dictamen_pendiente["pid"]
        r = _firmar(client, firmante["token"], doc_id)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["estado"] == "firmado" and d["firma_tipo"] == "electronica"
        assert d["firmante"] == {
            "nombre": "Ingeniera Ficticia de Pruebas",
            "profesion": "Ingeniera civil (dato de prueba)",
            "matricula": "PRUEBA-77777-FICT",
        }
        # La huella incluye al firmante: con otro firmante sería otra
        consulta = text(f"SELECT {columns('signed_documents')} FROM signed_documents WHERE id = :i")  # noqa: S608
        fila = dict(db.execute(consulta, {"i": doc_id}).mappings().one())
        from datetime import datetime

        en = fila["firmado_en"]
        assert signature.signature_hash(fila, fila["firmante"], fila["aval_reglas"], en) == d["huella_firma"]
        otro = {**fila["firmante"], "matricula": "OTRA"}
        assert signature.signature_hash(fila, otro, fila["aval_reglas"], en) != d["huella_firma"]
        assert isinstance(en, datetime)

        # PDF firmado: nombre, matrícula y QR; la descarga del dictamen entrega el firmado
        pdf = client.get(f"/api/v1/auditoria/proyectos/{pid}/dictamen.pdf", headers=auth(admin_token))
        assert pdf.status_code == 200 and pdf.headers["X-Huella-SHA256"] == d["huella_firma"]
        texto = " ".join(_texto_pdf(pdf.content).split())
        assert "Ingeniera Ficticia de Pruebas" in texto and "PRUEBA-77777-FICT" in texto
        assert "Firmado electrónicamente" in texto and "PENDIENTE DE FIRMA" not in texto
        assert d["huella_firma"] in texto

        # Verificación pública (destino del QR), sin sesión
        v = client.get(f"/api/v1/auditoria/verificar/{d['huella_firma']}")
        assert v.status_code == 200 and v.json()["valido"] and v.json()["firmante"]["matricula"] == "PRUEBA-77777-FICT"
        v = client.get(f"/api/v1/auditoria/verificar/{dictamen_pendiente['run']['huella_sha256']}").json()
        assert v["estado_firma"] == "firmado" and v["huella_firma"] == d["huella_firma"]

        # Inmutable: ni volver a firmar, ni la API, ni un UPDATE directo
        assert _firmar(client, firmante["token"], doc_id).status_code == 409
        r = client.patch(f"/api/v1/firmas/{doc_id}", headers=auth(firmante["token"]), json={"titulo": "Otro título"})
        assert r.status_code == 409 and "inmutable" in r.json()["detail"]
        with pytest.raises(DBAPIError, match="documento_firmado_inmutable"):
            db.execute(text("UPDATE signed_documents SET title = 'x' WHERE id = :i"), {"i": doc_id})
        db.rollback()
        with pytest.raises(DBAPIError, match="documento_firmado_inmutable"):
            db.execute(text("DELETE FROM signed_documents WHERE id = :i"), {"i": doc_id})
        db.rollback()

        # Anular y reemplazar, con motivo
        url = f"/api/v1/firmas/{doc_id}/anular"
        assert client.post(url, headers=auth(firmante["token"]), json={"motivo": "x"}).status_code == 422
        r = client.post(url, headers=auth(firmante["token"]), json={"motivo": "Error en la población de diseño"})
        assert r.status_code == 200, r.text
        anulado, reemplazo = r.json()["anulado"], r.json()["reemplazo"]
        assert anulado["estado"] == "anulado" and anulado["reemplazado_por"] == reemplazo["id"]
        assert reemplazo["estado"] == "pendiente_firma" and reemplazo["reemplaza_a"] == doc_id
        v = client.get(f"/api/v1/auditoria/verificar/{d['huella_firma']}").json()
        assert v["valido"] is False and v["estado"] == "anulado" and "población" in v["motivo_anulacion"]
        # Un anulado tampoco se modifica ni se vuelve a anular
        assert client.post(url, headers=auth(firmante["token"]), json={"motivo": "Otra vez"}).status_code == 409
        assert _firmar(client, firmante["token"], reemplazo["id"]).status_code == 200

        acciones = {
            a
            for (a,) in db.execute(
                text("SELECT action AS accion FROM access_logs WHERE user_id = :u"), {"u": firmante["id"]}
            ).fetchall()
        }
        assert {"documento_firmado", "documento_modificacion_rechazada", "documento_anulado"} <= acciones
        detalles = db.execute(
            text("SELECT detail::text AS detalle FROM access_logs WHERE action LIKE 'documento_%' AND user_id = :u"),
            {"u": firmante["id"]},
        ).fetchall()
        assert all("PRUEBA-77777" not in (t or "") and CLAVE_ING not in (t or "") for (t,) in detalles)

    def test_pdf_alterado_se_detecta(self, client, admin_token, dictamen_pendiente, db):
        ruta = db.execute(
            text("SELECT base_pdf_path AS pdf_base_ruta FROM signed_documents WHERE id = :i"),
            {"i": dictamen_pendiente["doc_id"]},
        ).scalar_one()
        # F11: el PDF vive en el almacén de objetos; se altera ahí (pendiente de firma: sin bloqueo)
        from api.services import documents
        from api.services.storage import storage

        storage().save(documents.key_for(ruta), documents.read(ruta) + b"%alterado")
        r = client.get(f"/api/v1/firmas/{dictamen_pendiente['doc_id']}/pdf", headers=auth(admin_token))
        assert r.status_code == 409

    def test_vencido_no_firma(self, client, firmante, dictamen_pendiente, db):
        _validar(client, firmante)
        db.execute(
            text("""
            UPDATE professional_profiles SET certificate_issued_on = DATE '2019-01-01',
                   certificate_expires_on = DATE '2020-01-01' WHERE id = :p
        """),
            {"p": firmante["perfil_id"]},
        )
        db.commit()
        r = _firmar(client, firmante["token"], dictamen_pendiente["doc_id"])
        assert r.status_code == 403 and "vencido" in r.json()["detail"]

    def test_reautenticacion_se_bloquea_tras_cinco_fallos(self, client, firmante, dictamen_pendiente):
        from api.core.sessions import redis_client

        redis_client().delete(f"aq:firma:fallos:{firmante['id']}")
        _validar(client, firmante)
        for _ in range(signature.MAX_REAUTHENTICATION_FAILURES):
            assert _firmar(client, firmante["token"], dictamen_pendiente["doc_id"], password="mala").status_code == 403
        assert _firmar(client, firmante["token"], dictamen_pendiente["doc_id"]).status_code == 429
        redis_client().delete(f"aq:firma:fallos:{firmante['id']}")


class TestReporteFirmable:
    def test_reporte_nace_pendiente_con_bloque_de_firma(self, client, admin_token, db, tmp_path, monkeypatch):
        from api.tasks import report_tasks

        monkeypatch.setenv("REPORTES_DIR", str(tmp_path / "rep"))
        monkeypatch.setenv("AUDIT_DIR", str(tmp_path / "aud"))
        r = report_tasks.generate_weekly_pdf.run("cerete")
        doc = signature.reference_items(db, "reporte_regulatorio", r["reporte_id"])
        assert doc and doc["estado"] == "pendiente_firma" and doc["reglas_version"] is None
        from api.services import documents

        texto = " ".join(_texto_pdf(documents.read(doc["pdf_base_ruta"])).split())
        assert "PENDIENTE DE FIRMA" in texto and "Elaboró" not in texto
        h = client.get("/api/v1/reportes/historial?red_codigo=cerete", headers=auth(admin_token)).json()["datos"]
        assert any(x["firma"] and x["firma"]["estado"] == "pendiente_firma" for x in h)
