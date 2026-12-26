"""
F6: pantalla de calibración y pendientes que el plan le asignó.

- Flujo completo por la API que usa /calibracion, sobre una COPIA aislada del
  modelo (fixture `calibracion_aislada`): subir el CSV por red, historial,
  detalle con la comparación candidato/activo (MAE, factores aplicados y
  limitados, nodos con ubicación), frase obligatoria para aprobar sin
  validación de campo, aprobación atómica y versiones del modelo.
- /docs, /redoc y /openapi.json solo para `admin` (y en el recorrido del test
  transversal de F2).
- Bloqueos de login: un login correcto descuenta un fallo de su IP; un admin
  ve y levanta bloqueos desde la interfaz, registrado en bitacora_accesos.
- Umbrales de validación de campo (2 y 5 mca del frontend) en auditoria_reglas.

Los `red_activa.inp` reales no se escriben: la fixture de sesión de conftest
comprueba su hash.
"""

from pathlib import Path

import pytest
from sqlalchemy import text

import api.tasks.calibration as cal
from api.core import sessions
from api.core.database import SessionLocal
from api.core.security import hash_password
from tests.auth_util import token_para

RAIZ = Path(__file__).resolve().parents[1]
FRONT = RAIZ / "frontend" / "aquality-web" / "src"

# El mismo CSV de prueba de la Semana 2 (conexiones cerca de nodos de Cereté).
CSV = (
    "conexion_id,periodo_mes,periodo_ano,consumo_m3,latitud,longitud\n"
    "F6-001,3,2026,120.0,8.886,-75.813\n"
    "F6-002,3,2026,95.5,8.889,-75.806\n"
    "F6-003,3,2026,80.2,8.887,-75.803\n"
)


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _usuario(username, rol, clave="ClaveF6Pruebas!2026"):
    with SessionLocal() as s:
        rol_id = s.execute(text("SELECT id FROM roles WHERE name = :r"), {"r": rol}).scalar()
        s.execute(
            text("""
            INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active)
            VALUES (:r, :u, :u || '@test.local', :u, :h, TRUE)
            ON CONFLICT (username) DO UPDATE
              SET hashed_password = EXCLUDED.hashed_password, role_id = EXCLUDED.role_id, is_active = TRUE
        """),
            {"r": rol_id, "u": username, "h": hash_password(clave)},
        )
        s.commit()
    return token_para(username)


@pytest.fixture
def red_cerete(db):
    rid = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar()
    if rid is None:
        pytest.skip("la base de pruebas no tiene la red cerete")
    return rid


@pytest.fixture
def subir(client, admin_token, calibracion_aislada, db, monkeypatch, red_cerete):
    """Sube el CSV por red_id (como la pantalla); el pipeline corre aquí, sobre la copia."""
    monkeypatch.setattr(cal, "_obtener_mediciones_presion", lambda db, red_id, dias=30: {})
    creadas = []

    def _subir():
        res = client.post(
            f"/api/v1/calibracion/upload?red_id={red_cerete}",
            files={"file": ("f6.csv", CSV.encode(), "text/csv")},
            headers=_auth(admin_token),
        )
        assert res.status_code == 202, res.text
        assert res.json()["red"] == "cerete" and res.json()["task_id"]
        r = calibracion_aislada.runs[-1]
        creadas.append(r["calibracion_id"])
        return r

    yield _subir
    for cid in creadas:
        db.execute(text("DELETE FROM calibrations WHERE id = :i"), {"i": cid})
    db.commit()


def _bytes(p):
    with open(p, "rb") as f:
        return f.read()


class TestFlujoPantalla:
    def test_historial_y_detalle_comparan_candidato_y_activo(self, client, admin_token, subir, red_cerete):
        r = subir()
        assert r["estado"] == "calibrado_solo_facturacion"

        h = client.get(f"/api/v1/calibracion/historial?red_id={red_cerete}", headers=_auth(admin_token)).json()
        assert h["red_id"] == red_cerete and h["total"] >= 1
        fila = next(c for c in h["calibraciones"] if c["id"] == r["calibracion_id"])
        assert fila["estado"] == "calibrado_solo_facturacion"
        assert fila["ejecutado_por_usuario"] == "test_admin_75"
        assert "SIN validación" in fila["mensaje"] and fila["advertencia"]

        d = client.get(f"/api/v1/calibracion/historial/{r['calibracion_id']}", headers=_auth(admin_token)).json()
        assert d["red"]["codigo"] == "cerete"
        assert d["aprobable"] is True and d["requiere_frase"] is True
        assert d["frase_confirmacion"] == cal.FRASE_SIN_VALIDACION
        # Sin mediciones: MAE "Sin datos" (None), nunca 0
        assert d["metricas"]["mae_antes_mca"] is None and d["metricas"]["mae_despues_mca"] is None
        assert d["metricas"]["criterio_mae_mca"] == cal.MAE_UMBRAL_MCA
        # Factores aplicados y limitados (columnas nuevas de la 026)
        assert d["factores"]["rango"] == [cal.FACTOR_MIN, cal.FACTOR_MAX]
        assert d["factores"]["aplicados"] == len(d["nodos"]) > 0
        assert d["factores"]["limitados"] == sum(1 for n in d["nodos"] if n["fue_limitado"])
        assert d["factores"]["sin_dato_de_limite"] == 0
        for n in d["nodos"]:
            assert cal.FACTOR_MIN <= n["factor_aplicado"] <= cal.FACTOR_MAX
            assert n["factor_calculado"] is not None
            assert n["fue_limitado"] == (abs(n["factor_calculado"] - n["factor_aplicado"]) > 1e-3)
            # Ubicación para el mapa, de la red correcta (los ids se repiten entre redes)
            assert n["lon"] is not None and n["lat"] is not None
        assert d["nodos_sin_ubicacion"] == 0
        assert d["modelo"]["candidato_existe"] and d["modelo"]["obsoleto"] is False
        assert d["modelo"]["base_sha256"] == d["modelo"]["activo_sha256"]
        assert d["modelo"]["candidato_sha256"] == cal.sha256_archivo(r["archivo_candidato"])

    def test_frase_obligatoria_y_aprobacion_registrada(
        self, client, admin_token, subir, calibracion_aislada, red_cerete, db
    ):
        r = subir()
        cid = r["calibracion_id"]
        activo = calibracion_aislada.active_model
        original = _bytes(activo)

        mal = client.post(
            f"/api/v1/calibracion/{cid}/aprobar",
            headers=_auth(admin_token),
            json={"confirmar_sin_validacion": True, "confirmacion_texto": "si"},
        )
        assert mal.status_code == 422 and cal.FRASE_SIN_VALIDACION in mal.json()["detail"]
        assert _bytes(activo) == original

        ok = client.post(
            f"/api/v1/calibracion/{cid}/aprobar",
            headers=_auth(admin_token),
            json={"confirmar_sin_validacion": True, "confirmacion_texto": cal.FRASE_SIN_VALIDACION},
        )
        assert ok.status_code == 200, ok.text
        body = ok.json()
        assert _bytes(activo) == _bytes(r["archivo_candidato"])
        assert body["modelo_sha256"] == cal.sha256_archivo(str(activo))
        # F11: la promoción es un cambio de puntero en la base; no hay temporales de escritura

        fila = db.execute(
            text("""SELECT status AS estado, approved_model_sha256 AS modelo_aprobado_sha256, confirmation_text AS confirmacion_texto
                                  FROM calibrations WHERE id = :i"""),
            {"i": cid},
        ).fetchone()
        assert fila == ("aprobado", body["modelo_sha256"], cal.FRASE_SIN_VALIDACION)
        b = db.execute(
            text("""SELECT detail AS detalle FROM access_logs WHERE action = 'calibracion_aprobada'
                               ORDER BY id DESC LIMIT 1""")
        ).scalar()
        assert b["calibracion_id"] == cid and b["confirmacion_texto"] == cal.FRASE_SIN_VALIDACION

        v = client.get(f"/api/v1/calibracion/versiones?red_id={red_cerete}", headers=_auth(admin_token)).json()
        assert v["activo"]["sha256"] == body["modelo_sha256"]
        assert v["activo_desde_calibracion"] == cid
        primera = v["versiones"][0]
        assert primera["calibracion_id"] == cid and primera["es_activo"] is True
        assert primera["sha256_anterior"] == cal.sha256_archivo(body["respaldo"])
        assert primera["validado_en_campo"] is False
        assert primera["sin_validacion_confirmado"] == cal.FRASE_SIN_VALIDACION

        d = client.get(f"/api/v1/calibracion/historial/{cid}", headers=_auth(admin_token)).json()
        assert d["aprobable"] is False and d["aprobado_por_usuario"] == "test_admin_75"

    def test_candidato_obsoleto_se_marca_en_el_detalle(self, client, admin_token, subir):
        r1 = subir()
        r2 = subir()
        ok = client.post(
            f"/api/v1/calibracion/{r1['calibracion_id']}/aprobar",
            headers=_auth(admin_token),
            json={"confirmar_sin_validacion": True, "confirmacion_texto": cal.FRASE_SIN_VALIDACION},
        )
        assert ok.status_code == 200
        d = client.get(f"/api/v1/calibracion/historial/{r2['calibracion_id']}", headers=_auth(admin_token)).json()
        assert d["modelo"]["obsoleto"] is True and d["aprobable"] is False

    def test_gerencia_ve_pero_no_aprueba_ni_sube(self, client, subir, red_cerete):
        r = subir()
        tok = _usuario("f6_gerencia", "gerencia")
        assert client.get(f"/api/v1/calibracion/historial/{r['calibracion_id']}", headers=_auth(tok)).status_code == 200
        assert client.get(f"/api/v1/calibracion/versiones?red_id={red_cerete}", headers=_auth(tok)).status_code == 200
        assert (
            client.post(
                f"/api/v1/calibracion/{r['calibracion_id']}/aprobar",
                headers=_auth(tok),
                json={"confirmar_sin_validacion": True},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/calibracion/upload?red_id={red_cerete}",
                headers=_auth(tok),
                files={"file": ("x.csv", CSV.encode(), "text/csv")},
            ).status_code
            == 403
        )

    def test_red_inexistente(self, client, admin_token, calibracion_aislada):
        assert (
            client.post(
                "/api/v1/calibracion/upload?red_id=999999",
                headers=_auth(admin_token),
                files={"file": ("x.csv", CSV.encode(), "text/csv")},
            ).status_code
            == 404
        )
        assert client.get("/api/v1/calibracion/versiones?red_id=999999", headers=_auth(admin_token)).status_code == 404

    def test_ruta_del_modelo_es_la_version_activa(self, calibracion_aislada, db):
        """F11: la ruta es la copia local de la versión activa del repositorio de modelos."""
        import hashlib

        from api.services.model_versions import ModelStore

        ruta = cal._obtener_ruta_inp("cerete")
        assert ruta is not None
        activa = ModelStore(db).active_version("cerete")
        assert activa is not None
        with open(ruta, "rb") as f:
            assert hashlib.sha256(f.read()).hexdigest() == activa.sha256


class TestDocumentacionSoloAdmin:
    RUTAS = ("/docs", "/redoc", "/openapi.json")

    def test_sin_sesion_401_ingeniero_403_admin_200(self, client, admin_token):
        ing = _usuario("f6_ingeniero_docs", "ingeniero")
        for ruta in self.RUTAS:
            client.cookies.clear()
            assert client.get(ruta).status_code == 401, ruta
            assert client.get(ruta, headers=_auth(ing)).status_code == 403, ruta
            assert client.get(ruta, headers=_auth(admin_token)).status_code == 200, ruta
        esquema = client.get("/openapi.json", headers=_auth(admin_token)).json()
        assert "/api/v1/calibracion/versiones" in esquema["paths"]

    def test_estan_en_el_recorrido_del_test_transversal(self):
        from tests.test_f02_seguridad_acceso import _roles_de, _rutas_api

        vistas = {r.path: r for _, r in _rutas_api()}
        for ruta in self.RUTAS:
            assert ruta in vistas, f"{ruta} no está en el recorrido de F2"
            assert _roles_de(vistas[ruta].dependant) == {"admin"}

    def test_caddy_las_envia_a_la_api(self):
        caddy = (RAIZ / "Caddyfile").read_text(encoding="utf-8")
        linea = next(ln for ln in caddy.splitlines() if ln.strip().startswith("@api path"))
        for ruta in self.RUTAS:
            assert ruta in linea.split()


class TestBloqueosLogin:
    USUARIO = "f6_bloqueo"
    CLAVE = "ClaveBloqueoF6!2026"

    @pytest.fixture(autouse=True)
    def _limpio(self):
        cli = sessions.redis_client()
        for clave in cli.scan_iter("aq:login:fallos:*"):
            cli.delete(clave)
        yield
        for clave in cli.scan_iter("aq:login:fallos:*"):
            cli.delete(clave)

    def _login(self, client, clave):
        return client.post("/api/v1/auth/login", data={"username": self.USUARIO, "password": clave})

    def test_login_correcto_descuenta_un_fallo_de_la_ip(self, client):
        _usuario(self.USUARIO, "ingeniero", self.CLAVE)
        cli = sessions.redis_client()
        for _ in range(3):
            assert self._login(client, "incorrecta").status_code == 401
        ip_clave = next(k for k in cli.scan_iter("aq:login:fallos:ip:*"))
        assert int(cli.get(ip_clave)) == 3
        assert self._login(client, self.CLAVE).status_code == 200
        assert int(cli.get(ip_clave)) == 2
        assert self._login(client, self.CLAVE).status_code == 200
        assert self._login(client, self.CLAVE).status_code == 200
        assert cli.get(ip_clave) is None  # llega a 0 y se borra

    def test_un_contador_bloqueado_no_se_descuenta(self):
        ip = "198.51.100.200"
        for i in range(sessions.LOGIN_MAX_FAILURES):
            sessions.record_login_failure(ip, f"f6_u{i}")
        assert sessions.discount_ip_failure(ip) == sessions.LOGIN_MAX_FAILURES
        assert sessions.login_lockout(ip, "x") > 0

    def test_admin_ve_y_levanta_el_bloqueo_con_registro(self, client, admin_token, db):
        ip = "198.51.100.201"
        for i in range(sessions.LOGIN_MAX_FAILURES):
            sessions.record_login_failure(ip, f"f6_v{i}")
        lista = client.get("/api/v1/auth/bloqueos", headers=_auth(admin_token)).json()
        fila = next(c for c in lista["contadores"] if c["tipo"] == "ip" and c["valor"] == ip)
        assert fila["bloqueado"] is True and fila["segundos_restantes"] > 0
        assert lista["maximo_fallos"] == sessions.LOGIN_MAX_FAILURES

        r = client.post(
            "/api/v1/auth/bloqueos/desbloquear", headers=_auth(admin_token), json={"tipo": "ip", "valor": ip}
        )
        assert r.status_code == 200 and r.json()["fallos_previos"] == sessions.LOGIN_MAX_FAILURES
        assert sessions.login_lockout(ip, "x") == 0
        b = db.execute(
            text("""SELECT resource AS recurso, detail AS detalle, username FROM access_logs
                               WHERE action = 'login_desbloqueado' ORDER BY id DESC LIMIT 1""")
        ).fetchone()
        assert b[0] == f"ip:{ip}" and b[1]["estaba_bloqueado"] is True and b[2] == "test_admin_75"
        # Sin contador: 404 (no se registra nada nuevo)
        assert (
            client.post(
                "/api/v1/auth/bloqueos/desbloquear", headers=_auth(admin_token), json={"tipo": "ip", "valor": ip}
            ).status_code
            == 404
        )

    def test_desbloquear_usuario_y_permisos(self, client, admin_token):
        for i in range(sessions.LOGIN_MAX_FAILURES):
            sessions.record_login_failure(f"203.0.113.{100 + i}", self.USUARIO)
        assert sessions.login_lockout("192.0.2.1", self.USUARIO) > 0
        ing = _usuario("f6_ingeniero_bloq", "ingeniero")
        assert client.get("/api/v1/auth/bloqueos", headers=_auth(ing)).status_code == 403
        assert (
            client.post(
                "/api/v1/auth/bloqueos/desbloquear", headers=_auth(ing), json={"tipo": "usuario", "valor": self.USUARIO}
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/auth/bloqueos/desbloquear", headers=_auth(admin_token), json={"tipo": "otro", "valor": "x"}
            ).status_code
            == 422
        )
        r = client.post(
            "/api/v1/auth/bloqueos/desbloquear",
            headers=_auth(admin_token),
            json={"tipo": "usuario", "valor": self.USUARIO.upper()},
        )
        assert r.status_code == 200
        assert sessions.login_lockout("192.0.2.1", self.USUARIO) == 0


class TestUmbralesValidacionEnAuditRules:
    def test_endpoint_entrega_los_umbrales_de_validacion(self, client, admin_token, red_cerete, db):
        reglas = dict(
            db.execute(
                text("""SELECT code AS codigo, max_value AS valor_max FROM audit_rules
                                         WHERE code LIKE 'VALIDACION_DELTA_%'""")
            ).fetchall()
        )
        assert set(reglas) == {"VALIDACION_DELTA_ADVERTENCIA", "VALIDACION_DELTA_ALARMA"}
        r = client.get(f"/api/v1/red/umbrales-presion?red_id={red_cerete}", headers=_auth(admin_token)).json()
        assert r["validacion"]["advertencia"]["valor"] == float(reglas["VALIDACION_DELTA_ADVERTENCIA"])
        assert r["validacion"]["alarma"]["valor"] == float(reglas["VALIDACION_DELTA_ALARMA"])
        assert r["validacion"]["alarma"]["regla"] == "VALIDACION_DELTA_ALARMA"

    def test_cambiar_la_regla_cambia_el_resumen_de_campo(self, db, red_cerete):
        """Dentro de una transacción que se deshace: no deja filas ni reglas cambiadas."""
        from api.services.field_measurements import metrics

        db.execute(text("DELETE FROM field_measurements WHERE network_id = :m"), {"m": red_cerete})
        db.execute(
            text("""INSERT INTO field_measurements (network_id, node_id, measured_at, pressure_mwc,
                                                        capture_type, instrument_code, delta_mwc)
                           SELECT :m, n.id, NOW() - make_interval(mins => (v.d * 10)::int), 20,
                                  'manometro_puntual', 'PRUEBA-F6', v.d
                           FROM (SELECT id FROM nodes WHERE network_id = :m ORDER BY id LIMIT 1) n,
                                (VALUES (1.0), (3.0), (6.0)) AS v(d)"""),
            {"m": red_cerete},
        )
        try:
            m = metrics(db, red_cerete)
            assert m["comparadas"] == 3
            assert m["umbrales_validacion"]["advertencia"]["valor"] == 2.0
            assert m["pct_dentro_advertencia"] == pytest.approx(33.3)  # |1|
            assert m["pct_dentro_alarma"] == pytest.approx(66.7)  # |1|, |3|
            db.execute(text("UPDATE audit_rules SET max_value = 4 WHERE code = 'VALIDACION_DELTA_ADVERTENCIA'"))
            assert metrics(db, red_cerete)["pct_dentro_advertencia"] == pytest.approx(66.7)
            db.execute(text("UPDATE audit_rules SET max_value = NULL WHERE code = 'VALIDACION_DELTA_ALARMA'"))
            assert metrics(db, red_cerete)["pct_dentro_alarma"] is None  # sin valor: "Sin datos"
        finally:
            db.rollback()

    def test_el_frontend_ya_no_tiene_los_umbrales_fijos(self):
        encontrados = [
            str(p.relative_to(FRONT))
            for p in FRONT.rglob("*.ts*")
            if "CONFIANZA_DELTA_" in p.read_text(encoding="utf-8", errors="ignore")
        ]
        assert not encontrados, f"Umbrales de validación fijos en el frontend: {encontrados}"


class TestPantalla:
    def test_vista_y_enlace_en_la_barra(self):
        assert (FRONT / "app" / "(platform)" / "calibracion" / "page.tsx").exists()
        # F24b: los módulos viven en el catálogo del lanzador, que la barra superior usa
        capa = FRONT / "components" / "layout"
        tb = (capa / "TopBar.tsx").read_text(encoding="utf-8")
        assert "groupsForRole" in tb and "<ModuleLauncher" in tb
        catalogo = (capa / "modules.ts").read_text(encoding="utf-8")
        assert '{ path: "/calibracion", name: "Calibración"' in catalogo

    def test_guion_paso_4_sin_docs(self):
        g = (RAIZ / "docs" / "piloto" / "GUION_DEMO_MINVIVIENDA.md").read_text(encoding="utf-8")
        tabla = next(ln for ln in g.splitlines() if ln.startswith("| 4 |"))
        assert "/calibracion" in tabla and "/docs" not in tabla
        paso4 = g[g.index("## Paso 4") : g.index("## Paso 5")]
        assert "/docs" not in paso4 and "/calibracion" in paso4
