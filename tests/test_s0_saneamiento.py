"""
S0 — Saneamiento previo al plan maestro.

Una prueba (o más) por hallazgo de `docs/auditorias/2026-12-14-auditoria-pre-plan-maestro.md`:
el id del hallazgo está en el nombre de la clase o en la descripción. Los datos son ficticios.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from starlette.testclient import WebSocketDenialResponse
from starlette.websockets import WebSocketDisconnect

from api.core import rls, sessions
from api.core.database import SessionLocal
from api.core.errors import DomainError
from api.core.rate_limit import RateLimiter
from api.core.security import hash_password
from api.routers import scada_control
from api.services import panel_general, simulaciones, telecontrol
from core import tracked_task
from core.celery_app import celery_app
from tests.auth_util import token_para, tokens_para
from tests.test_f13_organizaciones import org_b  # noqa: F401 (fixture)

RAIZ = Path(__file__).resolve().parent.parent
WS = "/api/v1/scada/control/ws"


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def crear_usuario():
    """Crea usuarios ficticios de la organización inicial y los borra al final."""
    ids = []

    def _crear(rol: str = "admin") -> SimpleNamespace:
        nombre = f"s0_{uuid.uuid4().hex[:8]}"
        with SessionLocal() as s:
            uid = s.execute(
                text("""
                INSERT INTO users (username, email, hashed_password, full_name, role_id, is_active, organization_id)
                SELECT :u, :e, :h, 'Persona Ficticia S0', r.id, TRUE, 1 FROM roles r WHERE r.name = :rol
                RETURNING id
            """),
                {"u": nombre, "e": f"{nombre}@prueba.invalid", "h": hash_password(uuid.uuid4().hex), "rol": rol},
            ).scalar_one()
            s.commit()
        ids.append(uid)
        return SimpleNamespace(id=uid, username=nombre, email=f"{nombre}@prueba.invalid")

    yield _crear
    with SessionLocal() as s:
        for sql in (
            "DELETE FROM scada_commands WHERE user_id = ANY(:i)",
            "DELETE FROM access_logs WHERE user_id = ANY(:i)",
            "DELETE FROM users WHERE id = ANY(:i)",
        ):
            s.execute(text(sql), {"i": ids})
        s.commit()


@pytest.fixture
def red_vacia():
    """Red ficticia sin balance, sin simulación y sin alertas."""
    with SessionLocal() as s:
        red = s.execute(
            text("INSERT INTO networks (code, name, is_active, organization_id) VALUES (:c, :c, TRUE, 1) RETURNING id"),
            {"c": f"s0_{uuid.uuid4().hex[:8]}"},
        ).scalar_one()
        s.commit()
    yield red
    with SessionLocal() as s:
        for tabla in ("alerts", "water_balance", "scada_commands", "async_tasks"):
            s.execute(text(f"DELETE FROM {tabla} WHERE network_id = :r"), {"r": red})  # noqa: S608
        s.execute(text("DELETE FROM networks WHERE id = :r"), {"r": red})
        s.commit()


def _ejecutar(sql: str, **params) -> None:
    with SessionLocal() as s:
        s.execute(text(sql), params)
        s.commit()


def _borrar_tarea(task_id: str) -> None:
    _ejecutar("DELETE FROM async_tasks WHERE id = :t", t=task_id)


# ─── P0-02: bloqueos de login por organización ───────────────────────────────


class TestP002BloqueosPorOrganizacion:
    IP = "198.51.100.77"

    @pytest.fixture
    def escenario(self, client, org_b, crear_usuario):  # noqa: F811
        """Una cuenta de A y una de B con intentos fallidos desde la misma IP."""
        admin_a, victima_a = crear_usuario(), crear_usuario("operador")
        s = SimpleNamespace(
            a=_auth(token_para(admin_a.username)),
            b=_auth(token_para("f13_admin_b")),
            victima_a=victima_a,
        )
        textos = [
            victima_a.username,
            victima_a.email,
            "f13_limitado_b",
            "f13_limitado_b@prueba.invalid",
            "s0_no_existe",
        ]
        for t in textos:
            sessions.record_login_failure(self.IP, t)
        yield s
        sessions.unlock_login("ip", self.IP)
        for t in textos:
            sessions.unlock_login("usuario", t)

    def _lista(self, client, h) -> dict:
        r = client.get("/api/v1/auth/bloqueos", headers=h)
        assert r.status_code == 200
        return r.json()

    def test_cada_admin_ve_solo_las_cuentas_de_su_organizacion(self, client, escenario):
        a, b = self._lista(client, escenario.a), self._lista(client, escenario.b)
        de_a = {c["valor"] for c in a["contadores"]}
        de_b = {c["valor"] for c in b["contadores"]}
        # Por nombre de usuario y por correo: el contador guarda lo que se escribió
        assert {escenario.victima_a.username, escenario.victima_a.email} <= de_a
        assert de_b == {"f13_limitado_b", "f13_limitado_b@prueba.invalid"}
        assert not de_a & de_b
        for r in (a, b):
            assert r["ip_visibles"] is False
            assert all(c["tipo"] == "usuario" for c in r["contadores"]), "una IP no es de ninguna organización"
            assert "s0_no_existe" not in {c["valor"] for c in r["contadores"]}

    def test_no_se_levanta_el_bloqueo_de_otra_organizacion(self, client, escenario):
        def pedir(h, tipo, valor):
            return client.post("/api/v1/auth/bloqueos/desbloquear", headers=h, json={"tipo": tipo, "valor": valor})

        ajena = pedir(escenario.a, "usuario", "F13_limitado_B")
        inexistente = pedir(escenario.a, "usuario", "s0_jamas_visto")
        assert ajena.status_code == inexistente.status_code == 404
        # La respuesta no distingue una cuenta ajena de una que no existe
        assert ajena.json()["detail"].replace("f13_limitado_b", "X") == inexistente.json()["detail"].replace(
            "s0_jamas_visto", "X"
        )
        assert pedir(escenario.a, "ip", self.IP).status_code == 403
        assert "f13_limitado_b" in {c["valor"] for c in sessions.login_counters()}
        assert self.IP in {c["valor"] for c in sessions.login_counters()}
        # La propia sí, y sin importar mayúsculas
        assert pedir(escenario.a, "usuario", escenario.victima_a.username.upper()).status_code == 200


# ─── P2-02: organización desactivada ─────────────────────────────────────────


def test_p202_organizacion_inactiva_no_renueva_la_sesion(client, org_b):  # noqa: F811
    def renovar(tokens):
        client.cookies.clear()
        client.cookies.set("refresh_token", tokens["refresh_token"], path="/api/v1/auth")
        return client.post("/api/v1/auth/refresh")

    r = renovar(tokens_para("f13_admin_b"))
    assert r.status_code == 200, r.text
    tokens = tokens_para("f13_admin_b")
    _ejecutar("UPDATE organizations SET is_active = FALSE WHERE id = :o", o=org_b.org)
    try:
        assert renovar(tokens).status_code == 401
    finally:
        _ejecutar("UPDATE organizations SET is_active = TRUE WHERE id = :o", o=org_b.org)
        client.cookies.clear()
    # La sesión quedó revocada: reactivar la organización no la revive
    assert client.get("/api/v1/auth/me", headers=_auth(tokens["access_token"])).status_code == 401


# ─── P1-03: WebSocket de telecontrol ─────────────────────────────────────────


class TestP103WebSocket:
    @pytest.fixture(autouse=True)
    def rapido(self, monkeypatch, client):
        monkeypatch.setattr(scada_control, "INTERVALO_WS_S", 0.05)
        client.cookies.clear()
        yield
        client.cookies.clear()

    def _rechazo(self, client, red) -> int:
        with pytest.raises(WebSocketDenialResponse) as exc, client.websocket_connect(f"{WS}/{red}"):
            pass
        return exc.value.status_code

    def test_contrasena_inicial_sin_cambiar_responde_403(self, client, crear_usuario):
        u = crear_usuario()
        client.cookies.set("access_token", f"Bearer {token_para(u.username)}")
        _ejecutar("UPDATE users SET must_change_password = TRUE WHERE id = :i", i=u.id)
        assert self._rechazo(client, 1) == 403

    def test_red_ajena_o_inexistente_responde_404(self, client, crear_usuario, org_b):  # noqa: F811
        client.cookies.set("access_token", f"Bearer {token_para(crear_usuario().username)}")
        assert self._rechazo(client, org_b.red) == 404
        assert self._rechazo(client, 2147483000) == 404

    @pytest.mark.parametrize("motivo", ["sesion", "cuenta", "rol", "clave"])
    def test_perder_el_acceso_cierra_la_conexion(self, client, crear_usuario, motivo):
        u = crear_usuario()
        tokens = tokens_para(u.username)
        client.cookies.set("access_token", f"Bearer {tokens['access_token']}")
        with client.websocket_connect(f"{WS}/1") as ws:
            assert ws.receive_json()["tipo"] == "scada_update"
            if motivo == "sesion":
                assert client.post("/api/v1/auth/logout").status_code in (200, 204)
            else:
                _ejecutar(
                    {
                        "cuenta": "UPDATE users SET is_active = FALSE WHERE id = :i",
                        "rol": """UPDATE users SET role_id = (SELECT id FROM roles WHERE name = 'operador')
                                   WHERE id = :i""",
                        "clave": "UPDATE users SET must_change_password = TRUE WHERE id = :i",
                    }[motivo],
                    i=u.id,
                )
            with pytest.raises(WebSocketDisconnect) as exc:
                for _ in range(200):
                    ws.receive_json()
        assert exc.value.code == 1008

    def test_no_retiene_conexiones_de_base_ni_registros(self, client, crear_usuario):
        """Entre envíos no queda una conexión del pool tomada; al cerrar, la red sale del registro (P3-03)."""
        from api.core.database import engine

        client.cookies.set("access_token", f"Bearer {token_para(crear_usuario().username)}")
        scada_control.INTERVALO_WS_S = 30  # rapido (monkeypatch) lo restaura
        antes = engine.pool.checkedout()
        with client.websocket_connect(f"{WS}/1") as ws:
            ws.receive_json()
            assert engine.pool.checkedout() <= antes
            assert 1 in scada_control._ws_connections
        assert 1 not in scada_control._ws_connections


# ─── P1-01, P2-01 y P3-02: telecontrol ───────────────────────────────────────


def _orden(red: int, usuario_id: int, estado: str = "simulacion_exitosa") -> int:
    with SessionLocal() as s:
        cid = s.execute(
            text("""
            INSERT INTO scada_commands (valve_id, requested_status, status, user_id, network_id)
            VALUES ('S0-V1', 'closed', :e, :u, :r) RETURNING id
        """),
            {"e": estado, "u": usuario_id, "r": red},
        ).scalar_one()
        s.commit()
    return cid


def _estado_orden(cid: int) -> str:
    with SessionLocal() as s:
        return s.execute(text("SELECT status AS estado FROM scada_commands WHERE id = :i"), {"i": cid}).scalar_one()


class TestTelecontrol:
    def test_p101_cuenta_las_alertas_activas_sin_atender(self, db, red_vacia):
        assert telecontrol.datos_tiempo_real(db, red_vacia)["alertas_activas"] == 0
        for activa, atendida in ((True, "NULL"), (True, "NOW()"), (False, "NULL")):
            _ejecutar(
                f"""INSERT INTO alerts (network_id, type, severity, description, is_active, acknowledged_at, organization_id)
                    VALUES (:r, 'presion_baja', 'alta', 'Alerta ficticia S0', :a, {atendida}, 1)""",  # noqa: S608
                r=red_vacia,
                a=activa,
            )
        db.rollback()
        datos = telecontrol.datos_tiempo_real(db, red_vacia)
        assert datos["tipo"] == "scada_update" and datos["alertas_activas"] == 1

    def test_p105_el_error_no_expone_detalles_internos(self):
        class Rota:
            def execute(self, *_a, **_k):
                raise RuntimeError("psycopg: host=interno password=x")

            def rollback(self):
                pass

        datos = telecontrol.datos_tiempo_real(Rota(), 1)
        assert datos["tipo"] == "scada_error" and "interno" not in json.dumps(datos)

    def test_p201_dos_decisiones_a_la_vez_solo_vale_una(self, red_vacia, crear_usuario):
        """La primera aprobación aún no confirma; el rechazo simultáneo espera y encuentra 'ejecutado'."""
        solicita, decide = crear_usuario(), crear_usuario()
        cid = _orden(red_vacia, solicita.id)
        usuario = {"id": decide.id, "username": decide.username}
        resultado: list[object] = []

        def rechazar():
            with rls.context(rls.SYSTEM), SessionLocal() as s:
                try:
                    resultado.append(telecontrol.rechazar(s, cid, "motivo ficticio", usuario))
                except DomainError as exc:
                    resultado.append(exc)

        with SessionLocal() as s:
            confirmar, s.commit = s.commit, lambda: None
            telecontrol.aprobar(s, cid, usuario)
            hilo = threading.Thread(target=rechazar)
            hilo.start()
            hilo.join(0.7)
            assert hilo.is_alive(), "el segundo debe esperar el bloqueo de la fila"
            confirmar()
        hilo.join(10)
        assert isinstance(resultado[0], DomainError) and resultado[0].status in (400, 409)
        assert _estado_orden(cid) == "ejecutado"

    def test_p201_la_simulacion_no_revive_una_orden_ya_decidida(self, red_vacia, crear_usuario):
        from api.tasks.scada_tasks import simular_antes_de_operar

        u = crear_usuario()
        cid = _orden(red_vacia, u.id, "rechazado")
        with SessionLocal() as s:
            codigo = s.execute(text("SELECT code AS codigo FROM networks WHERE id = 1")).scalar_one()
        simular_antes_de_operar(cid, "S0-V1", "closed", 1, codigo, u.id)
        assert _estado_orden(cid) == "rechazado"

    def test_p302_aprobar_no_dice_que_ejecuto(self, client, red_vacia, crear_usuario):
        solicita, decide = crear_usuario(), crear_usuario()
        cid = _orden(red_vacia, solicita.id)
        r = client.post(f"/api/v1/scada/control/comandos/{cid}/aprobar", headers=_auth(token_para(decide.username)))
        assert r.status_code == 200, r.text
        assert r.json()["mensaje"] == "Orden aprobada y registrada" and r.json()["estado"] == "ejecutado"


# ─── P1-02, P2-03 y P2-07: tareas de Celery ──────────────────────────────────


class TestTareas:
    @pytest.mark.parametrize(
        ("ruta", "campo", "nombre"),
        [
            ("/api/v1/redes/1/simulate", "task_id", "tasks.simulation_tasks.simular_red_interactiva"),
            (
                "/api/v1/red/confianza/recalcular?red_id=1",
                "banda_task_id",
                "api.tasks.confianza_tasks.recalcular_confianza_task",
            ),
        ],
    )
    def test_p102_la_tarea_queda_registrada_y_se_puede_consultar(
        self, client, admin_token, monkeypatch, ruta, campo, nombre
    ):
        enviadas = []
        monkeypatch.setattr(celery_app, "send_task", lambda n, **k: enviadas.append((n, k)))
        r = client.post(ruta, headers=_auth(admin_token))
        assert r.status_code in (200, 202), r.text
        tid = r.json()[campo]
        try:
            assert enviadas[0][0] == nombre and enviadas[0][1]["task_id"] == tid
            assert "queue" not in enviadas[0][1], "la cola la decide task_routes"
            with SessionLocal() as s:
                fila = s.execute(
                    text("SELECT network_id AS red_id, task_name AS nombre_tarea FROM async_tasks WHERE id = :t"),
                    {"t": tid},
                ).one()
            assert tuple(fila) == (1, nombre)
            tracked_task.mark_completed(tid, {"ok": True})
            avance = client.get(f"/api/v1/tareas/{tid}", headers=_auth(admin_token)).json()
            assert avance["state"] == "SUCCESS" and avance["result"] == {"ok": True}, avance
        finally:
            _borrar_tarea(tid)

    def test_p102_ninguna_ruta_encola_sin_registrar(self):
        """Fuera de `core.tracked_task.encolar`, la API y sus servicios no envían tareas directamente."""
        patron = re.compile(r"\.(send_task|apply_async|delay)\(")
        hallazgos = [
            f"{f.relative_to(RAIZ)}:{n}"
            for carpeta in ("routers", "services")
            for f in (RAIZ / "src/api" / carpeta).rglob("*.py")
            for n, linea in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
            if patron.search(linea)
        ]
        assert not hallazgos, hallazgos

    def test_p203_un_solo_cliente_de_redis_por_proceso(self):
        assert tracked_task._redis() is tracked_task._redis()

    def test_p207_el_error_se_guarda_una_vez_y_antes_de_salir(self, monkeypatch):
        errores = []
        monkeypatch.setattr(tracked_task, "mark_error", lambda tid, m: errores.append((tid, m)))
        monkeypatch.setattr(tracked_task, "_count_execution", lambda *_a: 2 + tracked_task.max_redeliveries())

        @celery_app.task(bind=True, name="tests.s0.abandonada", base=tracked_task.TrackedTask)
        def _abandonada(self):
            raise AssertionError("no debe correr")

        # Sin el tracer de Celery (no hay on_failure): ya quedó registrado
        _abandonada.push_request(id="s0-directa", retries=0)
        try:
            with pytest.raises(tracked_task.AbandonedTask):
                _abandonada()
        finally:
            _abandonada.pop_request()
        assert [t for t, _ in errores] == ["s0-directa"]
        # Con el tracer, on_failure no lo repite
        errores.clear()
        assert _abandonada.apply(task_id="s0-tracer").failed()
        assert [t for t, _ in errores] == ["s0-tracer"]

    def test_simulacion_de_telecontrol_fallida_no_figura_como_completada(self):
        assert tracked_task._failed_result({"estado": "simulacion_fallida", "error": "sin modelo"}) == "sin modelo"
        assert tracked_task._failed_result({"estado": "rechazado"}) is None


# ─── P1-04: sin ceros inventados ─────────────────────────────────────────────


class TestP104SinDatos:
    def test_red_sin_balance_ni_simulacion_devuelve_nulos(self, db, red_vacia):
        t = panel_general.tablero(db, red_vacia)
        assert t["sin_datos"] is True
        for campo in ("ianc_pct", "ianc_delta", "demanda_actual_lps", "demanda_tendencia"):
            assert t[campo] is None, campo
        assert t["modelo_epanet"]["presion_media_mca"] is None
        assert t["modelo_epanet"]["rango_presion"] == {"min": None, "max": None}
        numeros = {k: v for k, v in t["balance"].items() if k not in ("historial_7d", "recomendaciones")}
        assert set(numeros.values()) == {None}
        assert t["balance"]["recomendaciones"][0].startswith("Sin datos suficientes")

    def test_un_cero_medido_sigue_siendo_cero_y_lo_vacio_es_nulo(self, db, red_vacia):
        _ejecutar(
            """INSERT INTO water_balance (network_id, timestamp, nrw_pct, real_losses_pct) VALUES
               (:r, NOW() - INTERVAL '1 day', 12.5, NULL), (:r, NOW(), 0, NULL)""",
            r=red_vacia,
        )
        t = panel_general.tablero(db, red_vacia)
        assert t["ianc_pct"] == 0.0 and t["ianc_delta"] == -12.5
        assert t["balance"]["perdidas_reales_pct"] is None

    def test_balance_sin_ianc_no_dice_que_todo_esta_bien(self, db, red_vacia):
        _ejecutar("INSERT INTO water_balance (network_id, timestamp, nrw_pct) VALUES (:r, NOW(), NULL)", r=red_vacia)
        t = panel_general.tablero(db, red_vacia)
        assert t["ianc_pct"] is None and "estándares" not in " ".join(t["balance"]["recomendaciones"])
        linea = panel_general.linea_de_tiempo(db, red_vacia, 5)
        assert linea["eventos"][0]["metadata"] == "IANC: Sin datos"

    def test_importador_conserva_la_calidad_del_archivo(self):
        import wntr

        from epanet import importer

        wn = wntr.network.WaterNetworkModel()
        wn.add_junction("SIN", coordinates=(0, 0))
        wn.add_junction("CON", coordinates=(0, 0))
        wn.get_node("CON").initial_quality = 0.8
        leer = {n: importer._nodo(wn, n, None, False) for n in ("SIN", "CON")}
        assert leer["SIN"].calidad_entrada == 0.0 and leer["CON"].calidad_entrada == 0.8


# ─── P1-05: errores internos ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("funcion", "ruta"),
    [("listar_ultimas", "/api/v1/redes/1/simulations"), ("obtener_resultados", "/api/v1/simulations/1/resultados")],
)
def test_p105_un_fallo_inesperado_no_expone_la_excepcion(admin_token, monkeypatch, funcion, ruta):
    from fastapi.testclient import TestClient

    from api.main import app

    def falla(*_a, **_k):
        raise RuntimeError("relation secreta_interna does not exist")

    monkeypatch.setattr(simulaciones, funcion, falla)
    r = TestClient(app, raise_server_exceptions=False).get(ruta, headers=_auth(admin_token))
    assert r.status_code == 500 and r.headers["content-type"].startswith("application/problem+json")
    assert "secreta_interna" not in r.text


# ─── P1-06, P2-04 y P3-01: observabilidad y despliegue ───────────────────────


def test_p106_las_consultas_de_grafana_son_sql_valido(db):
    """
    Cada consulta de los tableros generales se analiza contra el esquema real (EXPLAIN).

    Los de `bi/` leen vistas materializadas que ninguna migración crea todavía: las crea la
    fase E0c del plan maestro, que debe quitar este filtro.
    """
    revisadas = 0
    for archivo in sorted((RAIZ / "grafana/provisioning/dashboards/general").glob("*.json")):
        for sql in _sqls(json.loads(archivo.read_text(encoding="utf-8"))):
            consulta = _sin_macros(sql)
            try:
                with db.begin_nested():
                    db.execute(text("EXPLAIN " + consulta.replace(":", "\\:")))
            except DBAPIError as exc:
                pytest.fail(f"{archivo.name}: {consulta}\n{exc}")
            revisadas += 1
    assert revisadas >= 5


def _sqls(nodo):
    if isinstance(nodo, dict):
        if isinstance(nodo.get("rawSql"), str) and nodo["rawSql"].strip():
            yield nodo["rawSql"]
        nodo = list(nodo.values())
    if isinstance(nodo, list):
        for hijo in nodo:
            yield from _sqls(hijo)


def _sin_macros(sql: str) -> str:
    sql = re.sub(r"\$__timeFilter\(([^)]*)\)", r"\1 > NOW() - INTERVAL '1 day'", sql)
    sql = re.sub(r"\$__timeGroup(?:Alias)?\(([^,]*),[^)]*\)", r"date_trunc('hour', \1)", sql)
    sql = re.sub(r"\$__time(?:From|To)\(\)", "NOW()", sql)
    sql = re.sub(r"\$__time\(([^)]*)\)", r'\1 AS "time"', sql)
    return re.sub(r"'?\$\{?\w+(?::\w+)?\}?'?", "1", sql).rstrip().rstrip(";")


def test_p204_solo_precalientan_wntr_los_workers_que_simulan():
    servicios = yaml.safe_load((RAIZ / "docker-compose.prod.yml").read_text(encoding="utf-8"))["services"]
    for nombre in ("worker-general", "worker-ml"):
        assert servicios[nombre]["environment"].get("CELERY_PRECALENTAR") == "0", nombre


def test_p301_el_limitador_olvida_las_ip_inactivas(monkeypatch):
    from api.core import rate_limit

    ahora = [1000.0]
    monkeypatch.setattr(rate_limit.time, "time", lambda: ahora[0])
    limitador = RateLimiter()
    for i in range(500):
        limitador.requests[f"10.0.{i // 250}.{i % 250}"].append(ahora[0])
    ahora[0] += limitador.window + 1
    limitador._purge(ahora[0])
    assert not limitador.requests
