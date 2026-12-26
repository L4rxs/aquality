"""
F2 — Seguridad de acceso.

- Test transversal: toda ruta no pública de app.routes responde 401 sin token
  y declara require_role; todo rol usado en require_role existe en `roles`.
- Límite de intentos de login en Redis (por IP y por usuario): 10 fallos → 429
  con Retry-After.
- Sesiones: acceso de 30 min ligado a una sesión en Redis, refresh rotativo,
  revocación al cerrar sesión y al cambiar la contraseña.
- WebSocket de SCADA: sesión de la cookie httpOnly y rol permitido.
- /auth/sesion (forward_auth de Caddy para /tiles) y configuración de Martin.
- Bitácora de accesos.
"""

import re
from datetime import UTC
from pathlib import Path

import jwt
import pytest
import yaml
from fastapi.routing import APIRoute, APIWebSocketRoute
from sqlalchemy import text
from starlette.testclient import WebSocketDenialResponse

from api.core import sesiones
from api.core.database import SessionLocal
from api.core.security import ALGORITHM, ROLES_USADOS, SECRET_KEY, create_access_token, hash_password
from tests.auth_util import tokens_para

RAIZ = Path(__file__).resolve().parent.parent

# Únicas rutas públicas (PLAN_MAESTRO §1.1)
RUTAS_PUBLICAS = {
    ("GET", "/health"),
    ("POST", "/api/v1/auth/login"),
    ("GET", "/api/v1/auditoria/verificar/{huella}"),
    # F12: plan de visita por enlace de solo lectura. Exige un token vigente en
    # el cuerpo (sin él responde 422/404) y ese token no abre ninguna otra
    # ruta: lo cubre test_token_de_visita_no_abre_ninguna_otra_ruta.
    ("POST", "/api/v1/visitas/enlace"),
}
# Se autentican con la cookie de refresh (el acceso puede estar vencido), no
# con require_role. Sin cookies responden 401 igual que las demás.
RUTAS_CON_REFRESH = {
    ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/logout"),
}


def _hojas(routes):
    """
    Rutas efectivas de la app. FastAPI reciente agrupa cada include_router en
    un nodo propio (con `effective_candidates`); las versiones anteriores
    aplanan las rutas en app.routes. Se cubren las dos formas.
    """
    for r in routes:
        if hasattr(r, "effective_candidates"):
            yield from _hojas(r.effective_candidates())
        else:
            yield r


def _rutas_api():
    from api.main import app

    for r in _hojas(app.routes):
        if isinstance(getattr(r, "original_route", r), APIRoute):
            for m in sorted(r.methods):
                yield m, r


def _rutas_ws():
    from api.main import app

    rutas = []
    for r in _hojas(app.routes):
        original = getattr(r, "original_route", r)
        if isinstance(original, APIWebSocketRoute):
            rutas.append(original.path)
    return rutas


def _ruta_concreta(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "1", path)


def _usa_require_role(dependant) -> bool:
    if getattr(dependant.call, "roles_permitidos", None) is not None:
        return True
    return any(_usa_require_role(d) for d in dependant.dependencies)


def _roles_de(dependant) -> set:
    roles = set(getattr(dependant.call, "roles_permitidos", None) or [])
    for d in dependant.dependencies:
        roles |= _roles_de(d)
    return roles


def _crear_usuario(username: str, password: str, rol: str) -> int:
    with SessionLocal() as db:
        rol_id = db.execute(text("SELECT id FROM roles WHERE name = :r"), {"r": rol}).scalar()
        uid = db.execute(
            text("""
            INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active)
            VALUES (:r, :u, :e, :n, :h, TRUE)
            ON CONFLICT (username) DO UPDATE
              SET hashed_password = EXCLUDED.hashed_password, role_id = EXCLUDED.role_id, is_active = TRUE
            RETURNING id
        """),
            {"r": rol_id, "u": username, "e": f"{username}@test.local", "n": username, "h": hash_password(password)},
        ).scalar()
        db.commit()
    return uid


def _login(client, username, password):
    return client.post("/api/v1/auth/login", data={"username": username, "password": password})


# =============================================================================
# Test transversal
# =============================================================================


class TestTransversal:
    def test_rutas_no_publicas_responden_401_sin_token(self, client):
        sin_proteccion = []
        revisadas = 0
        for metodo, ruta in _rutas_api():
            if (metodo, ruta.path) in RUTAS_PUBLICAS:
                continue
            client.cookies.clear()
            resp = client.request(metodo, _ruta_concreta(ruta.path))
            revisadas += 1
            if resp.status_code != 401:
                sin_proteccion.append(f"{metodo} {ruta.path} → {resp.status_code}")
        assert revisadas > 50, "El recorrido no encontró las rutas de la app"
        assert not sin_proteccion, "Rutas no públicas que no exigen sesión:\n" + "\n".join(sin_proteccion)

    def test_rutas_no_publicas_declaran_require_role(self):
        assert len(list(_rutas_api())) > 50, "El recorrido no encontró las rutas de la app"
        faltan = [
            f"{m} {r.path}"
            for m, r in _rutas_api()
            if (m, r.path) not in RUTAS_PUBLICAS | RUTAS_CON_REFRESH and not _usa_require_role(r.dependant)
        ]
        assert not faltan, "Rutas sin require_role:\n" + "\n".join(faltan)

    def test_roles_de_require_role_existen_en_tabla_roles(self, db):
        from api.main import app  # noqa: F401  (importa todos los routers)

        existentes = {r[0] for r in db.execute(text("SELECT name AS nombre FROM roles"))}
        usados = set(ROLES_USADOS)
        for _, r in _rutas_api():
            usados |= _roles_de(r.dependant)
        assert usados, "No se registró ningún rol de require_role"
        inexistentes = usados - existentes
        assert not inexistentes, f"require_role usa roles que no existen en `roles`: {sorted(inexistentes)}"

    def test_ruta_publica_de_visita_exige_token_vigente(self, client):
        """F12: la única ruta pública nueva no responde nada útil sin un token vigente."""
        assert client.post("/api/v1/visitas/enlace").status_code == 422
        r = client.post("/api/v1/visitas/enlace", json={"token": "x" * 43})
        assert r.status_code == 404
        assert "venció o fue revocado" in r.json()["detail"]

    def test_token_de_visita_no_abre_ninguna_otra_ruta(self, client, db):
        """
        F12: el token del enlace de solo lectura de un plan de visita, usado
        como Bearer o como cookie de acceso, no da acceso a ninguna ruta de la
        app (todas responden 401); solo la ruta pública devuelve su plan.
        """
        from api.services import visitas as svc

        red_id = db.execute(text("SELECT id FROM networks ORDER BY id LIMIT 1")).scalar()
        nodo = db.execute(
            text("SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' AND is_active ORDER BY id LIMIT 1"),
            {"r": red_id},
        ).scalar()
        from datetime import datetime

        plan = svc.crear_plan(
            db,
            red_id=red_id,
            nombre="F2 token de visita",
            notas=None,
            fecha_visita=datetime.now(UTC),
            nodos=[nodo],
            limite=1,
            usuario_id=None,
        )
        token = svc.crear_enlace(db, plan["id"], 1, None)["token"]
        db.commit()
        try:
            abiertas = []
            revisadas = 0
            for metodo, ruta in _rutas_api():
                if (metodo, ruta.path) in RUTAS_PUBLICAS:
                    continue
                url = _ruta_concreta(ruta.path).replace("/planes/1", f"/planes/{plan['id']}")
                for intento in ("bearer", "cookie"):
                    client.cookies.clear()
                    if intento == "bearer":
                        resp = client.request(metodo, url, headers={"Authorization": f"Bearer {token}"})
                    else:
                        client.cookies.set("access_token", token)
                        resp = client.request(metodo, url)
                    revisadas += 1
                    if resp.status_code != 401:
                        abiertas.append(f"{metodo} {ruta.path} ({intento}) → {resp.status_code}")
            client.cookies.clear()
            assert revisadas > 100
            assert not abiertas, "El token de visita abrió rutas:\n" + "\n".join(abiertas)
            r = client.post("/api/v1/visitas/enlace", json={"token": token})
            assert r.status_code == 200 and r.json()["nombre"] == "F2 token de visita"
        finally:
            db.execute(text("DELETE FROM visit_plans WHERE id = :p"), {"p": plan["id"]})
            db.commit()

    def test_websocket_scada_es_la_unica_ruta_ws_y_esta_protegida(self, client):
        ws = _rutas_ws()
        assert len(ws) == 1 and ws[0].endswith("/scada/control/ws/{red_id}"), ws
        with pytest.raises(WebSocketDenialResponse) as exc:
            with client.websocket_connect("/api/v1/scada/control/ws/1"):
                pass
        assert exc.value.status_code == 401

    def test_endpoints_de_nodos_eliminados(self, client, admin_token):
        h = {"Authorization": f"Bearer {admin_token}"}
        for ruta in ("/api/v1/redes/1/nodos", "/api/v1/redes/1/nodos/geojson", "/api/v1/redes/1/stats"):
            assert client.get(ruta, headers=h).status_code == 404, ruta
        assert not (RAIZ / "src" / "api" / "routers" / "nodos.py").exists()


# =============================================================================
# Límite de intentos de login
# =============================================================================


class TestLimiteLogin:
    USUARIO = "f2_bloqueo"
    CLAVE = "ClaveBloqueoF2!2026"

    def test_diez_fallos_devuelven_429_con_retry_after(self, client):
        _crear_usuario(self.USUARIO, self.CLAVE, "ingeniero")
        try:
            for i in range(1, sesiones.LOGIN_MAX_FALLOS):
                r = _login(client, self.USUARIO, "incorrecta")
                assert r.status_code == 401, f"intento {i}: {r.status_code}"
            r = _login(client, self.USUARIO, "incorrecta")
            assert r.status_code == 429
            retry = int(r.headers["Retry-After"])
            assert 0 < retry <= sesiones.LOGIN_BLOQUEO_SEGUNDOS
            assert "Demasiados intentos" in r.json()["detail"]
            # Bloqueado aunque ahora la contraseña sea correcta
            r = _login(client, self.USUARIO, self.CLAVE)
            assert r.status_code == 429
            assert "Retry-After" in r.headers
        finally:
            sesiones.limpiar_fallos_usuario(self.USUARIO)

    def test_contadores_en_redis_por_ip_y_por_usuario_por_separado(self):
        cli = sesiones.cliente_redis()
        usuario = "f2_contador_usuario"
        ips = [f"203.0.113.{i}" for i in range(1, 12)]
        try:
            # Un usuario atacado desde IPs distintas: se bloquea el usuario
            for ip in ips[: sesiones.LOGIN_MAX_FALLOS - 1]:
                assert sesiones.registrar_fallo_login(ip, usuario) == 0
            assert sesiones.registrar_fallo_login(ips[9], usuario) > 0
            assert sesiones.bloqueo_login("198.51.100.1", usuario) > 0
            # ...pero esas IPs no quedan bloqueadas para otros usuarios
            assert sesiones.bloqueo_login(ips[0], "otro_usuario") == 0
            # Una IP que prueba muchos usuarios: se bloquea la IP
            ip = "198.51.100.77"
            for i in range(sesiones.LOGIN_MAX_FALLOS):
                sesiones.registrar_fallo_login(ip, f"f2_u{i}")
            assert sesiones.bloqueo_login(ip, "cualquiera") > 0
            assert sesiones.bloqueo_login("198.51.100.78", "cualquiera") == 0
            # Las claves viven en Redis con caducidad (no en memoria del proceso)
            assert 0 < cli.ttl(f"aq:login:fallos:ip:{ip}") <= sesiones.LOGIN_BLOQUEO_SEGUNDOS
        finally:
            for clave in cli.scan_iter("aq:login:fallos:*"):
                cli.delete(clave)

    def test_login_correcto_limpia_el_contador_del_usuario(self, client):
        _crear_usuario(self.USUARIO, self.CLAVE, "ingeniero")
        for _ in range(3):
            assert _login(client, self.USUARIO, "incorrecta").status_code == 401
        assert _login(client, self.USUARIO, self.CLAVE).status_code == 200
        assert sesiones.cliente_redis().get(f"aq:login:fallos:usuario:{self.USUARIO}") is None


# =============================================================================
# Sesiones, refresh y revocación
# =============================================================================


class TestSesiones:
    USUARIO = "f2_sesion"
    CLAVE = "ClaveSesionF2!2026"

    @pytest.fixture(autouse=True)
    def _usuario(self):
        self.uid = _crear_usuario(self.USUARIO, self.CLAVE, "ingeniero")

    def test_acceso_dura_30_min_y_lleva_sesion(self, client):
        r = _login(client, self.USUARIO, self.CLAVE)
        assert r.status_code == 200
        assert r.json()["expires_in"] == 30 * 60
        p = jwt.decode(r.json()["access_token"], SECRET_KEY, algorithms=[ALGORITHM])
        assert p["typ"] == "access" and p["sid"]
        assert p["exp"] - p["iat"] == 30 * 60
        # Cookies httpOnly: acceso en "/", refresh solo en /api/v1/auth
        cookies = r.headers.get_list("set-cookie")
        acceso = next(c for c in cookies if c.startswith("access_token="))
        refresh = next(c for c in cookies if c.startswith("refresh_token="))
        assert "HttpOnly" in acceso and "Max-Age=1800" in acceso and "Path=/" in acceso
        assert "HttpOnly" in refresh and "Path=/api/v1/auth" in refresh

    def test_token_sin_sesion_responde_401(self, client):
        tok = create_access_token({"sub": self.USUARIO, "user_id": self.uid})
        r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"})
        assert r.status_code == 401

    def test_logout_revoca_el_token(self, client):
        tok = _login(client, self.USUARIO, self.CLAVE).json()["access_token"]
        client.cookies.clear()
        h = {"Authorization": f"Bearer {tok}"}
        assert client.get("/api/v1/auth/me", headers=h).status_code == 200
        assert client.post("/api/v1/auth/logout", headers=h).status_code == 204
        # La firma y el exp siguen siendo válidos, pero la sesión ya no existe
        assert client.get("/api/v1/auth/me", headers=h).status_code == 401
        assert client.get("/api/v1/red/nodos", params={"red_id": 1}, headers=h).status_code == 401

    def test_logout_por_cookie_borra_cookies(self, client):
        assert _login(client, self.USUARIO, self.CLAVE).status_code == 200
        assert client.get("/api/v1/auth/me").status_code == 200
        r = client.post("/api/v1/auth/logout")
        assert r.status_code == 204
        borradas = " ".join(r.headers.get_list("set-cookie"))
        assert 'access_token=""' in borradas and 'refresh_token=""' in borradas
        assert client.get("/api/v1/auth/me").status_code == 401

    def test_refresh_rota_y_el_refresh_reutilizado_revoca_la_sesion(self, client):
        assert _login(client, self.USUARIO, self.CLAVE).status_code == 200
        refresh_1 = client.cookies.get("refresh_token")
        r = client.post("/api/v1/auth/refresh")
        assert r.status_code == 200
        refresh_2 = client.cookies.get("refresh_token")
        assert refresh_2 and refresh_2 != refresh_1
        nuevo_acceso = r.json()["access_token"]
        h = {"Authorization": f"Bearer {nuevo_acceso}"}
        client.cookies.clear()
        assert client.get("/api/v1/auth/me", headers=h).status_code == 200

        # Alguien reutiliza el refresh viejo: 401 y la sesión entera se revoca
        client.cookies.set("refresh_token", refresh_1, path="/api/v1/auth")
        assert client.post("/api/v1/auth/refresh").status_code == 401
        assert client.get("/api/v1/auth/me", headers=h).status_code == 401
        client.cookies.clear()
        client.cookies.set("refresh_token", refresh_2, path="/api/v1/auth")
        assert client.post("/api/v1/auth/refresh").status_code == 401

    def test_refresh_sin_cookie_o_con_token_de_acceso_responde_401(self, client):
        assert client.post("/api/v1/auth/refresh").status_code == 401
        tok = tokens_para(self.USUARIO)["access_token"]
        client.cookies.set("refresh_token", tok, path="/api/v1/auth")
        assert client.post("/api/v1/auth/refresh").status_code == 401

    def test_cambiar_password_revoca_las_otras_sesiones(self, client):
        otra = tokens_para(self.USUARIO)["access_token"]
        actual = tokens_para(self.USUARIO)["access_token"]
        r = client.post(
            "/api/v1/auth/cambiar-password",
            json={"current_password": self.CLAVE, "new_password": "OtraClaveF2!2026"},
            headers={"Authorization": f"Bearer {actual}"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["sesiones_revocadas"] >= 1
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {otra}"}).status_code == 401
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {actual}"}).status_code == 200

    def test_usuario_desactivado_pierde_acceso(self, client):
        tok = tokens_para(self.USUARIO)["access_token"]
        with SessionLocal() as db:
            db.execute(text("UPDATE users SET is_active = FALSE WHERE id = :u"), {"u": self.uid})
            db.commit()
        try:
            assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401
        finally:
            with SessionLocal() as db:
                db.execute(text("UPDATE users SET is_active = TRUE WHERE id = :u"), {"u": self.uid})
                db.commit()


# =============================================================================
# WebSocket de SCADA y verificación de sesión para /tiles
# =============================================================================


class TestWebSocketYTeselas:
    def test_ws_sin_cookie_responde_401(self, client):
        with pytest.raises(WebSocketDenialResponse) as exc:
            with client.websocket_connect("/api/v1/scada/control/ws/1"):
                pass
        assert exc.value.status_code == 401

    def test_ws_ignora_token_en_query_string(self, client, admin_token):
        with pytest.raises(WebSocketDenialResponse) as exc:
            with client.websocket_connect(f"/api/v1/scada/control/ws/1?token={admin_token}"):
                pass
        assert exc.value.status_code == 401

    def test_ws_ignora_header_authorization(self, client, admin_token):
        with pytest.raises(WebSocketDenialResponse) as exc:
            with client.websocket_connect(
                "/api/v1/scada/control/ws/1", headers={"Authorization": f"Bearer {admin_token}"}
            ):
                pass
        assert exc.value.status_code == 401

    def test_ws_rol_no_permitido_responde_403(self, client, operador_token):
        client.cookies.set("access_token", f"Bearer {operador_token}")
        with pytest.raises(WebSocketDenialResponse) as exc:
            with client.websocket_connect("/api/v1/scada/control/ws/1"):
                pass
        assert exc.value.status_code == 403

    def test_ws_con_cookie_de_sesion_y_rol_permitido_recibe_datos(self, client, admin_token):
        client.cookies.set("access_token", f"Bearer {admin_token}")
        with client.websocket_connect("/api/v1/scada/control/ws/1") as ws:
            datos = ws.receive_json()
        assert datos["tipo"] == "scada_update"
        assert datos["red_id"] == 1

    def test_sesion_para_teselas(self, client, admin_token):
        assert client.get("/api/v1/auth/sesion").status_code == 401
        client.cookies.set("access_token", f"Bearer {admin_token}")
        assert client.get("/api/v1/auth/sesion").status_code == 204

    def test_caddy_protege_tiles_con_forward_auth(self):
        caddy = (RAIZ / "Caddyfile").read_text(encoding="utf-8")
        bloque = caddy[caddy.index("handle_path /tiles/*") :]
        bloque = bloque[: bloque.index("\n\t}\n")]
        assert "forward_auth" in bloque
        # F13: la API decide además si la red (o la organización) pedida es del usuario
        assert "uri /api/v1/auth/teselas" in bloque
        assert bloque.index("forward_auth") < bloque.index("reverse_proxy {$MARTIN_UPSTREAM")

    def test_martin_solo_publica_las_vistas_de_teselas(self):
        conf = yaml.safe_load((RAIZ / "martin" / "config.yaml").read_text(encoding="utf-8"))
        pg = conf["postgres"]
        assert pg["auto_publish"] is False
        # F13: las vistas de todas las redes ya no se publican (no hay forma de filtrar
        # la organización); solo las funciones por red u organización
        assert not pg.get("tables")
        # Paso 0A de F27: solo las dos funciones de teselas por red (mismos atributos que las vistas)
        assert set(pg.get("functions") or {}) == {"mvt_red_nodos", "mvt_red_tuberias"}
        for compose in ("docker-compose.prod.yml", "docker-compose.yml"):
            martin = yaml.safe_load((RAIZ / compose).read_text(encoding="utf-8"))["services"]["martin"]
            assert "--config" in martin["command"], compose
            assert any("martin/config.yaml" in v for v in martin["volumes"]), compose


# =============================================================================
# Bitácora de accesos
# =============================================================================


class TestBitacora:
    USUARIO = "f2_bitacora"
    CLAVE = "ClaveBitacoraF2!2026"

    def test_login_y_fallo_quedan_registrados_con_ip(self, client, db):
        _crear_usuario(self.USUARIO, self.CLAVE, "gerencia")
        marca = db.execute(text("SELECT COALESCE(MAX(id), 0) FROM access_logs")).scalar()
        assert _login(client, self.USUARIO, "incorrecta").status_code == 401
        assert _login(client, self.USUARIO, self.CLAVE).status_code == 200
        filas = db.execute(
            text("""
            SELECT action AS accion, succeeded AS exito, username, ip FROM access_logs
            WHERE id > :m AND username = :u ORDER BY id
        """),
            {"m": marca, "u": self.USUARIO},
        ).fetchall()
        assert [(f.accion, f.exito) for f in filas] == [("login_fallido", False), ("login", True)]
        assert all(f.ip for f in filas)

    def test_solo_admin_consulta_la_bitacora(self, client, admin_token, operador_token):
        r = client.get("/api/v1/auth/accesos", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 200
        assert r.json()["total"] >= 1
        r = client.get("/api/v1/auth/accesos", headers={"Authorization": f"Bearer {operador_token}"})
        assert r.status_code == 403

    def test_edicion_de_regla_queda_registrada(self, client, admin_token, db):
        h = {"Authorization": f"Bearer {admin_token}"}
        actual = client.get("/api/v1/auditoria/reglas", headers=h).json()["reglas"][0]
        codigo = actual["codigo"]
        marca = db.execute(text("SELECT COALESCE(MAX(id), 0) FROM access_logs")).scalar()
        body = {k: actual.get(k) for k in ("valor_min", "valor_max", "estado_confirmacion", "articulo", "nota")}
        body["activo"] = actual.get("activo", True)
        r = client.put(f"/api/v1/auditoria/reglas/{codigo}", json=body, headers=h)
        assert r.status_code == 200, r.text
        fila = db.execute(
            text("""
            SELECT action AS accion, detail AS detalle FROM access_logs WHERE id > :m AND action = 'regla_editada'
        """),
            {"m": marca},
        ).fetchone()
        assert fila is not None and fila.detalle["codigo"] == codigo
