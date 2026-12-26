"""
F10a (cierre): la lógica de negocio de los routers vive en `api/services/`.

Cada servicio se prueba directamente, sin pasar por HTTP: sus reglas lanzan
`ErrorDeDominio` con el código, el mensaje y el `error_code` que la API
devolvía antes, y el manejador RFC 9457 los responde igual que el
`HTTPException` de antes. Además, ningún router supera unas 300 líneas ni
ejecuta SQL propio.
"""

from __future__ import annotations

import ast
import hashlib
import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from starlette.requests import Request

from api.core import sessions
from api.core.database import SessionLocal
from api.core.errors import DomainError
from api.core.security import hash_password
from api.schemas.alerts import AlertCreate, AlertUpdate
from api.schemas.audit import RuleIn
from api.schemas.scenarios import ScenarioChangeCreate, ScenarioCreate
from api.services import (
    alerts,
    authentication,
    calibration,
    hydraulic_network,
    overview,
    remote_control,
    scenarios,
    visit_workflow,
    visits,
)
from api.services.audit import projects

RAIZ = Path(__file__).resolve().parents[1]
ROUTERS = RAIZ / "src" / "api" / "routers"


def _peticion(ip: str = "10.9.8.7") -> Request:
    """Petición mínima para la bitácora (IP y ruta)."""
    return Request(
        {
            "type": "http",
            "method": "POST",
            "scheme": "http",
            "server": ("prueba", 80),
            "path": "/api/v1/prueba",
            "query_string": b"",
            "headers": [],
            "client": (ip, 1234),
        }
    )


def _error(exc: pytest.ExceptionInfo[DomainError]) -> tuple[int, str, dict[str, Any]]:
    return exc.value.status, exc.value.detail, exc.value.extra


@pytest.fixture
def usuario(db) -> dict[str, Any]:
    """Usuario `ingeniero` propio de cada prueba (se borra al final)."""
    nombre = f"f10a_{uuid.uuid4().hex[:8]}"
    rol = db.execute(text("SELECT id FROM roles WHERE name = 'ingeniero'")).scalar()
    uid = db.execute(
        text("""
        INSERT INTO users (username, email, hashed_password, full_name, role_id, is_active)
        VALUES (:u, :e, :h, 'Prueba F10a', :r, TRUE) RETURNING id
    """),
        {"u": nombre, "e": f"{nombre}@prueba.local", "h": hash_password("ClaveF10a-123"), "r": rol},
    ).scalar()
    db.commit()
    yield {"id": uid, "username": nombre, "email": f"{nombre}@prueba.local", "rol_id": rol}
    with SessionLocal() as s:
        for tabla, col in (
            ("scada_commands", "user_id"),
            ("scenarios", "created_by"),
            ("alerts", "created_by"),
            ("access_logs", "user_id"),
        ):
            s.execute(text(f"DELETE FROM {tabla} WHERE {col} = :u"), {"u": uid})
        s.execute(text("DELETE FROM users WHERE id = :u"), {"u": uid})
        s.commit()
    for clave in sessions.redis_client().scan_iter("aq:login:fallos:*"):
        sessions.redis_client().delete(clave)


# ─── Estructura: routers delgados ────────────────────────────────────────────


class TestRoutersDelgados:
    @pytest.mark.parametrize("archivo", sorted(p.name for p in ROUTERS.glob("*.py") if p.name != "__init__.py"))
    def test_ningun_router_pasa_de_unas_300_lineas(self, archivo: str) -> None:
        lineas = len((ROUTERS / archivo).read_text(encoding="utf-8").splitlines())
        assert lineas <= 330, f"{archivo} tiene {lineas} líneas: su lógica va en api/services/"

    @pytest.mark.parametrize("archivo", sorted(p.name for p in ROUTERS.glob("*.py")))
    def test_ningun_router_tiene_sql(self, archivo: str) -> None:
        """E0i3: el SQL va en ``api/services/``; ningún router llama a ``text()`` ni ejecuta consultas."""
        arbol = ast.parse((ROUTERS / archivo).read_text(encoding="utf-8"))
        importados = {
            alias.name
            for n in ast.walk(arbol)
            if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "sqlalchemy"
            for alias in n.names
        }
        assert "text" not in importados, f"{archivo} importa sqlalchemy.text: su SQL va en un servicio"
        llamadas = [
            f"{archivo}:{n.lineno}"
            for n in ast.walk(arbol)
            if isinstance(n, ast.Call)
            and (n.func.id if isinstance(n.func, ast.Name) else getattr(n.func, "attr", ""))
            in {"text", "execute", "exec_driver_sql"}
        ]
        assert llamadas == [], f"SQL en routers: {llamadas}"

    def test_servicios_no_dependen_de_fastapi(self) -> None:
        nuevos = [
            "scenarios",
            "calibration",
            "remote_control",
            "hydraulic_network",
            "authentication",
            "alerts",
            "overview",
            "visit_workflow",
            "audit/projects",
            "reports",
            "async_tasks",
            "simulations",
            "networks",
        ]
        for nombre in nuevos:
            fuente = (RAIZ / "src" / "api" / "services" / f"{nombre}.py").read_text(encoding="utf-8")
            assert "from fastapi" not in fuente and "HTTPException" not in fuente, nombre

    def test_servicios_nuevos_en_mypy_estricto(self) -> None:
        pyproject = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
        for modulo in ("api.core.errors", "api.services.scenarios", "api.services.authentication"):
            assert f'"{modulo}"' in pyproject


# ─── Error de dominio → RFC 9457 ─────────────────────────────────────────────


class TestErrorDeDominio:
    def test_respuesta_igual_que_un_httpexception_con_detalle_diccionario(self, client, admin_token) -> None:
        r = client.get("/api/v1/escenarios/999999999", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 404
        assert r.headers["content-type"].startswith("application/problem+json")
        cuerpo = r.json()
        assert cuerpo["detail"] == "Escenario con id=999999999 no encontrado"
        assert cuerpo["error_code"] == "SCENARIO_NOT_FOUND"
        assert cuerpo["title"] == "No encontrado"
        assert cuerpo["instance"] == "/api/v1/escenarios/999999999"

    def test_conserva_cabeceras(self) -> None:
        exc = DomainError(429, "Espere", headers={"Retry-After": "30"}, error_code="X")
        assert exc.headers == {"Retry-After": "30"} and exc.extra == {"error_code": "X"} and str(exc) == "Espere"

    def test_plan_error_es_un_error_de_dominio(self) -> None:
        e = visits.PlanError("El plan está cerrado", 409)
        assert isinstance(e, DomainError) and e.status == 409 and e.http_status == 409
        assert visits.PlanError("x").status == 422


# ─── Escenarios ──────────────────────────────────────────────────────────────


class TestServicioEscenarios:
    def test_tipo_fuera_de_la_lista_blanca(self) -> None:
        with pytest.raises(DomainError) as exc:
            scenarios.validate_changes([ScenarioChangeCreate(tipo="volar", elemento_id="P1")])
        status, detalle, extra = _error(exc)
        assert status == 400 and "volar" in detalle
        assert extra["error_code"] == "SCENARIO_INVALID_MOD_TYPE" and extra["tipos_validos"] == scenarios.VALID_TYPES

    @pytest.mark.parametrize(
        ("tipo", "parametro"),
        [
            ("cambiar_diametro", "diametro_mm"),
            ("cambiar_rugosidad", "rugosidad"),
            ("agregar_demanda", "demanda_ls"),
            ("cambiar_elevacion", "elevacion_m"),
        ],
    )
    def test_parametro_obligatorio_por_tipo(self, tipo: str, parametro: str) -> None:
        with pytest.raises(DomainError) as exc:
            scenarios.validate_changes([ScenarioChangeCreate(tipo=tipo, elemento_id="P1")])
        status, detalle, extra = _error(exc)
        assert status == 400 and parametro in detalle
        assert extra["error_code"] == "SCENARIO_MISSING_PARAM" and parametro in extra["ejemplo"]
        scenarios.validate_changes([ScenarioChangeCreate(tipo=tipo, elemento_id="P1", parametros=extra["ejemplo"])])

    def test_red_inexistente(self, db, usuario) -> None:
        data = ScenarioCreate(
            nombre="Prueba",
            red_codigo="no_existe",
            modificaciones=[ScenarioChangeCreate(tipo="x", elemento_id="1")],
        )
        with pytest.raises(DomainError) as exc:
            scenarios.create(db, data, usuario)
        assert exc.value.status == 404 and exc.value.extra["error_code"] == "SCENARIO_RED_NOT_FOUND"

    def test_ciclo_crear_listar_detalle_y_eliminar(self, db, usuario) -> None:
        data = ScenarioCreate(
            nombre="Cierre de prueba F10a",
            red_codigo="cerete",
            modificaciones=[
                ScenarioChangeCreate(tipo="cerrar_valvula", elemento_id="P1"),
                ScenarioChangeCreate(tipo="agregar_demanda", elemento_id="N1", parametros={"demanda_ls": 2.5}),
            ],
        )
        creado = scenarios.create(db, data, usuario)
        assert creado["estado"] == "borrador" and creado["num_modificaciones"] == 2
        eid = creado["id"]

        listado = scenarios.list_items(db, "cerete", "borrador", 100)
        assert any(e["id"] == eid and e["num_modificaciones"] == 2 for e in listado)

        detalle = scenarios.detail(db, eid)
        assert detalle["resultados"] is None and detalle["resumen_resultados"] is None
        assert detalle["modificaciones"][1]["parametros"] == {"demanda_ls": 2.5}

        db.execute(text("UPDATE scenarios SET status = 'simulando' WHERE id = :i"), {"i": eid})
        db.commit()
        with pytest.raises(DomainError) as exc:
            scenarios.enqueue_simulation(db, eid, usuario)
        assert exc.value.status == 400 and exc.value.extra["estado_actual"] == "simulando"
        with pytest.raises(DomainError) as exc:
            scenarios.remove(db, eid, usuario)
        assert exc.value.extra["error_code"] == "SCENARIO_SIMULATING"

        db.execute(text("UPDATE scenarios SET status = 'borrador' WHERE id = :i"), {"i": eid})
        db.commit()
        scenarios.remove(db, eid, usuario)
        with pytest.raises(DomainError) as exc:
            scenarios.detail(db, eid)
        assert exc.value.status == 404

    def test_tuberias_para_cierre_sin_limite_y_solo_tuberias(self, db) -> None:
        fc = scenarios.pipes_for_shutdown(db, 1)
        esperadas = db.execute(
            text("SELECT COUNT(*) FROM pipes WHERE network_id = 1 AND is_active AND COALESCE(type,'pipe') = 'pipe'")
        ).scalar()
        assert fc["count"] == esperadas == len(fc["features"])
        with pytest.raises(DomainError) as exc:
            scenarios.pipes_for_shutdown(db, 99999999)
        assert exc.value.status == 404

    def test_cierre_valida_la_tuberia(self, db, usuario) -> None:
        with pytest.raises(DomainError) as exc:
            scenarios.enqueue_shutdown(db, 1, "NO_EXISTE", usuario)
        assert exc.value.status == 404 and "NO_EXISTE" in exc.value.detail
        bomba = db.execute(text("SELECT id FROM pipes WHERE network_id = 1 AND type = 'pump' LIMIT 1")).scalar()
        with pytest.raises(DomainError) as exc:
            scenarios.enqueue_shutdown(db, 1, bomba, usuario)
        assert exc.value.status == 400 and "no es una tubería" in exc.value.detail


# ─── Calibración ─────────────────────────────────────────────────────────────

CSV_OK = b"conexion_id,periodo_mes,periodo_ano,consumo_m3\nA,1,2025,10\nB,1,2025,-1\nC,1,2025,\n"


class TestServicioCalibracion:
    @pytest.mark.parametrize(
        ("nombre", "contenido", "codigo"),
        [
            ("datos.xlsx", CSV_OK, "CALIBRATION_CSV_INVALID_EXT"),
            ("datos.csv", b"", "CALIBRATION_CSV_EMPTY"),
            ("datos.csv", "conexion_id,periodo_mes\nÑandú,1\n".encode("latin-1"), "CALIBRATION_CSV_ENCODING"),
            ("datos.csv", b"a,b\n1,2\n", "CALIBRATION_CSV_MISSING_COLS"),
            (
                "datos.csv",
                b"conexion_id,periodo_mes,periodo_ano,consumo_m3\nA,1,2025,-3\n",
                "CALIBRATION_CSV_NO_VALID_ROWS",
            ),
        ],
    )
    def test_csv_rechazado(self, nombre: str, contenido: bytes, codigo: str) -> None:
        with pytest.raises(DomainError) as exc:
            calibration.validate_csv(nombre, contenido)
        assert exc.value.status == 400 and exc.value.extra["error_code"] == codigo and exc.value.extra["sugerencia"]

    def test_csv_valido_cuenta_filas_descartadas(self) -> None:
        csv = calibration.validate_csv("Facturacion.CSV", CSV_OK)
        assert (csv.original_rows, csv.valid_rows) == (3, 1) and csv.content == CSV_OK

    def test_red_por_id_o_por_codigo(self, db) -> None:
        por_id = calibration.network(db, 1, "ignorado")
        assert por_id is not None and por_id["codigo"] == "cerete"
        assert calibration.network(db, None, "cerete") == por_id
        assert calibration.network(db, 99999999, "cerete") is None

    def test_historial_de_red_inexistente_vacio(self, db) -> None:
        assert calibration.history(db, None, "no_existe", 10) == {
            "red": "no_existe",
            "red_id": None,
            "total": 0,
            "calibraciones": [],
        }

    def test_detalle_y_versiones_inexistentes(self, db) -> None:
        with pytest.raises(DomainError) as exc:
            calibration.detail(db, 999999999)
        assert exc.value.extra["error_code"] == "CALIBRATION_NOT_FOUND"
        with pytest.raises(DomainError) as exc:
            calibration.versions(db, 99999999)
        assert exc.value.status == 404

    def test_versiones_con_el_sha_del_modelo_activo(self, db) -> None:
        v = calibration.versions(db, 1)
        ruta = RAIZ / "epanet" / "modelos" / "cerete" / "red_activa.inp"
        assert v["activo"]["sha256"] == hashlib.sha256(ruta.read_bytes()).hexdigest()
        assert calibration.active_sha("cerete") == v["activo"]["sha256"]

    def test_red_inexistente_al_encolar(self, db, usuario) -> None:
        csv = calibration.validate_csv("a.csv", CSV_OK)
        with pytest.raises(DomainError) as exc:
            calibration.enqueue_pipeline(db, csv, 99999999, "cerete", usuario)
        assert exc.value.detail == "La red 99999999 no existe"
        assert exc.value.extra["error_code"] == "CALIBRATION_RED_NOT_FOUND"

    def test_aprobar_inexistente_responde_el_codigo_de_la_aprobacion(self, db, usuario) -> None:
        with pytest.raises(DomainError) as exc:
            calibration.approve(db, 999999999, usuario, False, None)
        assert exc.value.status == 404


# ─── Telecontrol ─────────────────────────────────────────────────────────────


class TestServicioTelecontrol:
    def test_sin_confirmacion_o_red_inexistente(self, db, usuario) -> None:
        with pytest.raises(DomainError) as exc:
            remote_control.submit(db, "V1", "closed", False, "cerete", usuario)
        assert exc.value.extra["error_code"] == "SCADA_NOT_CONFIRMED"
        with pytest.raises(DomainError) as exc:
            remote_control.submit(db, "V1", "closed", True, "no_existe", usuario)
        assert exc.value.status == 404 and exc.value.extra["error_code"] == "SCADA_RED_NOT_FOUND"

    def test_solicitar_registra_la_orden(self, db, usuario) -> None:
        orden = remote_control.submit(db, "VALVULA_F10A", "closed", True, "cerete", usuario)
        fila = db.execute(
            text(
                "SELECT valve_id AS valvula_id, requested_status AS estado_solicitado, user_id AS usuario_id FROM scada_commands WHERE id = :i"
            ),
            {"i": orden["comando_id"]},
        ).fetchone()
        assert tuple(fila) == ("VALVULA_F10A", "closed", usuario["id"]) and orden["creado_en"]

    def test_ciclo_de_una_orden(self, db, usuario) -> None:
        # Se registra sin encolar: el worker real la simularía en paralelo
        cid = db.execute(
            text("""
            INSERT INTO scada_commands (valve_id, requested_status, status, user_id, network_id, created_at)
            VALUES ('VALVULA_F10A', 'closed', 'pendiente_simulacion', :u, 1, NOW()) RETURNING id
        """),
            {"u": usuario["id"]},
        ).scalar()
        db.commit()
        detalle = remote_control.get(db, cid)
        assert detalle["valvula_id"] == "VALVULA_F10A" and detalle["estado_solicitado"] == "closed"
        assert any(c["id"] == cid for c in remote_control.list_items(db, "cerete", None, 100))

        with pytest.raises(DomainError) as exc:
            remote_control.approve(db, cid, usuario)
        assert exc.value.status == 400 and exc.value.extra["error_code"] == "SCADA_INVALID_STATE"

        db.execute(text("UPDATE scada_commands SET status = 'simulacion_exitosa' WHERE id = :i"), {"i": cid})
        db.commit()
        assert remote_control.approve(db, cid, usuario) == {
            "comando_id": cid,
            "valvula_id": "VALVULA_F10A",
            "estado_solicitado": "closed",
        }
        assert remote_control.get(db, cid)["estado"] == "ejecutado"
        with pytest.raises(DomainError) as exc:
            remote_control.reject(db, cid, "Ya no aplica", usuario)
        assert exc.value.status == 400 and "estado final" in exc.value.detail

    def test_inexistente(self, db, usuario) -> None:
        with pytest.raises(DomainError) as exc:
            remote_control.get(db, 999999999)
        assert exc.value.extra["error_code"] == "SCADA_CMD_NOT_FOUND"
        with pytest.raises(DomainError):
            remote_control.reject(db, 999999999, "motivo", usuario)

    def test_resumen_del_websocket(self, db) -> None:
        datos = remote_control.real_time_data(db, 1)
        assert datos["tipo"] == "scada_update" and datos["red_id"] == 1
        assert isinstance(datos["comandos_pendientes"], int) and isinstance(datos["alertas_activas"], int)


# ─── Red hidráulica ──────────────────────────────────────────────────────────


class TestServicioRedHidraulica:
    def test_niveles_de_confianza(self) -> None:
        assert hydraulic_network.confidence_levels("3, 1,1,") == [1, 3]
        for malo in ("a", "4", "-1"):
            with pytest.raises(DomainError) as exc:
                hydraulic_network.confidence_levels(malo)
            assert exc.value.status == 400

    def test_nodos_con_confianza(self, db) -> None:
        fc = hydraulic_network.nodes(db, 1, None, 5000, 0)
        activos = db.execute(text("SELECT COUNT(*) FROM nodes WHERE network_id = 1 AND is_active")).scalar()
        assert fc["count"] == activos
        props = fc["features"][0]["properties"]
        assert 0 <= props["nivel"] <= 3 and isinstance(props["confianza_calculada"], bool)

    def test_tipo_de_enlace_invalido(self, db) -> None:
        with pytest.raises(DomainError) as exc:
            hydraulic_network.pipes(db, 1, None, "pipe,tubo", 10)
        assert exc.value.status == 400 and "tubo" in exc.value.detail

    def test_estado_inicial_real_de_las_bombas(self, db) -> None:
        fc = hydraulic_network.pipes(db, 1, None, "pump", 100)
        assert fc["count"] >= 1
        assert all(f["properties"]["estado_inicial"] in ("open", "closed") for f in fc["features"])
        assert hydraulic_network.initial_link_statuses(db, {"no_existe"}) == {}

    def test_serie_y_nodo_inexistentes(self, db) -> None:
        with pytest.raises(DomainError) as exc:
            hydraulic_network.node_series(db, 1, "NO_EXISTE", 24)
        assert exc.value.detail == "Nodo 'NO_EXISTE' no existe en la red 1"
        with pytest.raises(DomainError):
            hydraulic_network.node(db, "NO_EXISTE")

    def test_modelo_para_descarga_con_su_sha(self, db) -> None:
        ruta, sha = hydraulic_network.model_for_download(db, 1)
        assert ruta == hydraulic_network.model_path(db, "cerete")
        assert sha == hashlib.sha256(ruta.read_bytes()).hexdigest()
        with pytest.raises(DomainError) as exc:
            hydraulic_network.model_for_download(db, 99999999)
        assert exc.value.status == 404

    def test_exigir_red(self, db) -> None:
        hydraulic_network.require_network(db, 1)
        with pytest.raises(DomainError) as exc:
            hydraulic_network.require_network(db, 99999999, "Red hidráulica no encontrada")
        assert exc.value.detail == "Red hidráulica no encontrada"


# ─── Autenticación ───────────────────────────────────────────────────────────


class TestServicioAutenticacion:
    def test_login_correcto_y_fallido(self, db, usuario) -> None:
        req = _peticion("10.9.8.1")
        u, tokens = authentication.log_in(db, req, f"  {usuario['username']} ", "ClaveF10a-123")
        assert u["id"] == usuario["id"] and tokens["access_token"] and tokens["refresh_token"]
        with pytest.raises(DomainError) as exc:
            authentication.log_in(db, req, usuario["username"], "otra-clave")
        assert exc.value.status == 401 and exc.value.headers == {"WWW-Authenticate": "Bearer"}

    def test_bloqueo_al_maximo_de_fallos(self, db, usuario) -> None:
        req = _peticion("10.9.8.2")
        for _ in range(sessions.LOGIN_MAX_FAILURES - 1):
            with pytest.raises(DomainError) as exc:
                authentication.log_in(db, req, usuario["username"], "mala")
            assert exc.value.status == 401
        with pytest.raises(DomainError) as exc:
            authentication.log_in(db, req, usuario["username"], "mala")
        assert exc.value.status == 429 and int(exc.value.headers["Retry-After"]) > 0
        # Bloqueado aunque la contraseña sea correcta
        with pytest.raises(DomainError) as exc:
            authentication.log_in(db, req, usuario["username"], "ClaveF10a-123")
        assert exc.value.status == 429

    def test_refresh_rota_y_no_se_reutiliza(self, db, usuario) -> None:
        req = _peticion("10.9.8.3")
        _, tokens = authentication.log_in(db, req, usuario["username"], "ClaveF10a-123")
        nuevos = authentication.renew(db, req, tokens["refresh_token"])
        assert nuevos["refresh_token"] != tokens["refresh_token"]
        with pytest.raises(DomainError) as exc:
            authentication.renew(db, req, tokens["refresh_token"])
        assert exc.value.status == 401
        for crudo in (None, "no-es-un-jwt", tokens["access_token"]):
            with pytest.raises(DomainError) as exc:
                authentication.renew(db, req, crudo)
            assert exc.value.status == 401

    def test_cerrar_sesion(self, db, usuario) -> None:
        req = _peticion("10.9.8.4")
        with pytest.raises(DomainError) as exc:
            authentication.log_out(req, None, None)
        assert exc.value.detail == "No hay sesión activa"
        _, tokens = authentication.log_in(db, req, usuario["username"], "ClaveF10a-123")
        authentication.log_out(req, None, tokens["refresh_token"])
        with pytest.raises(DomainError):
            authentication.renew(db, req, tokens["refresh_token"])

    def test_perfil_y_cambio_de_password(self, db, usuario) -> None:
        req = _peticion("10.9.8.5")
        perfil = authentication.profile(db, usuario["id"])
        assert perfil["rol_nombre"] == "ingeniero" and "hashed_password" not in perfil
        with pytest.raises(DomainError) as exc:
            authentication.profile(db, 999999999)
        assert exc.value.status == 404
        with pytest.raises(DomainError) as exc:
            authentication.change_password(db, req, usuario, "incorrecta", "NuevaClave-456")
        assert exc.value.status == 400
        r = authentication.change_password(db, req, usuario, "ClaveF10a-123", "NuevaClave-456")
        assert r["usuario_id"] == usuario["id"]
        authentication.log_in(db, req, usuario["username"], "NuevaClave-456")

    def test_desbloquear_y_bitacora(self, db, usuario) -> None:
        req = _peticion("10.9.8.6")
        with pytest.raises(DomainError) as exc:
            authentication.unlock(req, usuario, "ip", "10.255.255.254")
        assert exc.value.status == 404
        with pytest.raises(DomainError):
            authentication.log_in(db, req, usuario["username"], "mala")
        r = authentication.unlock(req, usuario, "ip", " 10.9.8.6 ")
        assert r == {"tipo": "ip", "valor": "10.9.8.6", "fallos_previos": 1, "desbloqueado": True}
        accesos = authentication.accesses(db, 10, "login_desbloqueado", usuario["id"])
        assert accesos["total"] >= 1 and accesos["datos"][0]["recurso"] == "ip:10.9.8.6"
        assert authentication.lockouts(usuario)["maximo_fallos"] == sessions.LOGIN_MAX_FAILURES


# ─── Alertas, auditoría, panel general y visitas ─────────────────────────────


class TestServiciosRestantes:
    def test_alertas_crear_atender_y_no_dos_veces(self, db, usuario) -> None:
        nodo = db.execute(text("SELECT id FROM nodes WHERE network_id = 1 LIMIT 1")).scalar()
        a = alerts.create(
            db,
            AlertCreate(nodo_id=nodo, tipo="presion_baja", severidad="warning", descripcion="Prueba de servicio F10a"),
            usuario,
        )
        assert a["creado_por"] == usuario["username"]
        assert alerts.detail(db, a["id"])["tipo"] == "presion_baja"
        r = alerts.attend(db, a["id"], AlertUpdate(accion_sugerida="Revisar"), usuario)
        assert r["alerta_id"] == a["id"]
        with pytest.raises(DomainError) as exc:
            alerts.attend(db, a["id"], AlertUpdate(), usuario)
        assert exc.value.status == 400 and "YA fue atendida" in exc.value.detail
        with pytest.raises(DomainError):
            alerts.detail(db, 999999999)

    def test_alertas_filtros_y_total(self, db) -> None:
        r = alerts.list_items(
            db, severity=None, kind=None, acknowledged=None, network_id=1, active=None, source=None, limit=5, offset=0
        )
        total = db.execute(text("SELECT COUNT(*) FROM alerts WHERE network_id = 1")).scalar()
        assert r["total"] == total and len(r["alertas"]) <= 5

    def test_auditoria_reglas_y_verificacion(self, db) -> None:
        for body, mensaje in (
            (RuleIn(valor_min=5, valor_max=1, estado_confirmacion="confirmado"), "mayor"),
            (RuleIn(estado_confirmacion="confirmado"), "sin valor"),
            (RuleIn(valor_min=-1, estado_confirmacion="pendiente_revision_ingeniero"), "negativos"),
        ):
            with pytest.raises(DomainError) as exc:
                projects.update_rule(db, "P_MIN", body, 1)
            assert exc.value.status == 422 and mensaje in exc.value.detail
        with pytest.raises(DomainError) as exc:
            projects.update_rule(db, "NO_EXISTE", RuleIn(valor_min=1, estado_confirmacion="confirmado"), 1)
        assert exc.value.status == 404
        with pytest.raises(DomainError) as exc:
            projects.verify(db, "abc")
        assert exc.value.status == 400
        with pytest.raises(DomainError) as exc:
            projects.verify(db, "0" * 64)
        assert exc.value.status == 404
        with pytest.raises(DomainError):
            projects.project(db, 999999999)

    def test_run_publico_solo_campos_publicos(self) -> None:
        run = {c: c for c in projects.PUBLIC_RUN_FIELDS} | {"pdf_ruta": "/secreto", "iniciado_en": None}
        out = projects.public_run(run)
        assert "pdf_ruta" not in out and out["iniciado_en"] is None and out["completado_en"] is None

    def test_panel_general(self, db) -> None:
        t = overview.dashboard(db, 1)
        assert isinstance(t["sin_datos"], bool) and t["modelo_epanet"]["nodos"] >= 1
        assert t["ia"]["deteccion_disponible"] in (True, False)
        linea = overview.timeline(db, 1, 2)
        assert len(linea["eventos"]) <= 2
        assert [e["timestamp"] for e in linea["eventos"]] == sorted(
            (e["timestamp"] for e in linea["eventos"]), reverse=True
        )

    def test_visitas_hoja_de_plan_inexistente(self, db, usuario) -> None:
        with pytest.raises(visits.PlanError) as exc:
            visit_workflow.pdf_sheet(db, _peticion(), 999999999, None, 7, usuario)
        assert exc.value.status == 404
