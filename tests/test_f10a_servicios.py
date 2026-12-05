"""
F10a (cierre): la lógica de negocio de los routers vive en `api/services/`.

Cada servicio se prueba directamente, sin pasar por HTTP: sus reglas lanzan
`ErrorDeDominio` con el código, el mensaje y el `error_code` que la API
devolvía antes, y el manejador RFC 9457 los responde igual que el
`HTTPException` de antes. Además, ningún router supera unas 300 líneas ni
ejecuta SQL propio.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from starlette.requests import Request

from api.core import sesiones
from api.core.database import SessionLocal
from api.core.errores import ErrorDeDominio
from api.core.security import hash_password
from api.schemas.alertas import AlertaCreate, AlertaUpdate
from api.schemas.auditoria import ReglaIn
from api.schemas.escenarios import EscenarioCreate, ModificacionCreate
from api.services import (
    alertas,
    autenticacion,
    calibracion,
    escenarios,
    panel_general,
    red_hidraulica,
    telecontrol,
    visitas,
    visitas_flujo,
)
from api.services.auditoria import proyectos

RAIZ = Path(__file__).resolve().parents[1]
ROUTERS = RAIZ / "src" / "api" / "routers"
CINCO_GRANDES = ["scenarios.py", "calibration.py", "scada_control.py", "red.py", "auth.py"]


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


def _error(exc: pytest.ExceptionInfo[ErrorDeDominio]) -> tuple[int, str, dict[str, Any]]:
    return exc.value.status, exc.value.detalle, exc.value.extra


@pytest.fixture
def usuario(db) -> dict[str, Any]:
    """Usuario `ingeniero` propio de cada prueba (se borra al final)."""
    nombre = f"f10a_{uuid.uuid4().hex[:8]}"
    rol = db.execute(text("SELECT id FROM roles WHERE nombre = 'ingeniero'")).scalar()
    uid = db.execute(
        text("""
        INSERT INTO usuarios (username, email, hashed_password, nombre_completo, rol_id, activo)
        VALUES (:u, :e, :h, 'Prueba F10a', :r, TRUE) RETURNING id
    """),
        {"u": nombre, "e": f"{nombre}@prueba.local", "h": hash_password("ClaveF10a-123"), "r": rol},
    ).scalar()
    db.commit()
    yield {"id": uid, "username": nombre, "email": f"{nombre}@prueba.local", "rol_id": rol}
    with SessionLocal() as s:
        for tabla, col in (
            ("comandos_scada", "usuario_id"),
            ("escenarios", "creado_por"),
            ("alertas", "creado_por"),
            ("bitacora_accesos", "usuario_id"),
        ):
            s.execute(text(f"DELETE FROM {tabla} WHERE {col} = :u"), {"u": uid})
        s.execute(text("DELETE FROM usuarios WHERE id = :u"), {"u": uid})
        s.commit()
    for clave in sesiones.cliente_redis().scan_iter("aq:login:fallos:*"):
        sesiones.cliente_redis().delete(clave)


# ─── Estructura: routers delgados ────────────────────────────────────────────


class TestRoutersDelgados:
    @pytest.mark.parametrize("archivo", sorted(p.name for p in ROUTERS.glob("*.py") if p.name != "__init__.py"))
    def test_ningun_router_pasa_de_unas_300_lineas(self, archivo: str) -> None:
        lineas = len((ROUTERS / archivo).read_text(encoding="utf-8").splitlines())
        assert lineas <= 330, f"{archivo} tiene {lineas} líneas: su lógica va en api/services/"

    @pytest.mark.parametrize("archivo", CINCO_GRANDES + ["overview.py", "alertas.py", "auditoria.py", "visitas.py"])
    def test_sin_sql_en_los_routers_refactorizados(self, archivo: str) -> None:
        fuente = (ROUTERS / archivo).read_text(encoding="utf-8")
        assert "text(" not in fuente, f"{archivo} ejecuta SQL: va en su servicio"
        assert not re.search(r"from sqlalchemy import text", fuente)

    def test_servicios_no_dependen_de_fastapi(self) -> None:
        nuevos = [
            "escenarios",
            "calibracion",
            "telecontrol",
            "red_hidraulica",
            "autenticacion",
            "alertas",
            "panel_general",
            "visitas_flujo",
            "auditoria/proyectos",
        ]
        for nombre in nuevos:
            fuente = (RAIZ / "src" / "api" / "services" / f"{nombre}.py").read_text(encoding="utf-8")
            assert "from fastapi" not in fuente and "HTTPException" not in fuente, nombre

    def test_servicios_nuevos_en_mypy_estricto(self) -> None:
        pyproject = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
        for modulo in ("api.core.errores", "api.services.escenarios", "api.services.autenticacion"):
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
        exc = ErrorDeDominio(429, "Espere", headers={"Retry-After": "30"}, error_code="X")
        assert exc.headers == {"Retry-After": "30"} and exc.extra == {"error_code": "X"} and str(exc) == "Espere"

    def test_plan_error_es_un_error_de_dominio(self) -> None:
        e = visitas.PlanError("El plan está cerrado", 409)
        assert isinstance(e, ErrorDeDominio) and e.status == 409 and e.http_status == 409
        assert visitas.PlanError("x").status == 422


# ─── Escenarios ──────────────────────────────────────────────────────────────


class TestServicioEscenarios:
    def test_tipo_fuera_de_la_lista_blanca(self) -> None:
        with pytest.raises(ErrorDeDominio) as exc:
            escenarios.validar_modificaciones([ModificacionCreate(tipo="volar", elemento_id="P1")])
        status, detalle, extra = _error(exc)
        assert status == 400 and "volar" in detalle
        assert extra["error_code"] == "SCENARIO_INVALID_MOD_TYPE" and extra["tipos_validos"] == escenarios.TIPOS_VALIDOS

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
        with pytest.raises(ErrorDeDominio) as exc:
            escenarios.validar_modificaciones([ModificacionCreate(tipo=tipo, elemento_id="P1")])
        status, detalle, extra = _error(exc)
        assert status == 400 and parametro in detalle
        assert extra["error_code"] == "SCENARIO_MISSING_PARAM" and parametro in extra["ejemplo"]
        escenarios.validar_modificaciones(
            [ModificacionCreate(tipo=tipo, elemento_id="P1", parametros=extra["ejemplo"])]
        )

    def test_red_inexistente(self, db, usuario) -> None:
        data = EscenarioCreate(
            nombre="Prueba",
            municipio_codigo="no_existe",
            modificaciones=[ModificacionCreate(tipo="x", elemento_id="1")],
        )
        with pytest.raises(ErrorDeDominio) as exc:
            escenarios.crear(db, data, usuario)
        assert exc.value.status == 404 and exc.value.extra["error_code"] == "SCENARIO_MUNICIPIO_NOT_FOUND"

    def test_ciclo_crear_listar_detalle_y_eliminar(self, db, usuario) -> None:
        data = EscenarioCreate(
            nombre="Cierre de prueba F10a",
            municipio_codigo="cerete",
            modificaciones=[
                ModificacionCreate(tipo="cerrar_valvula", elemento_id="P1"),
                ModificacionCreate(tipo="agregar_demanda", elemento_id="N1", parametros={"demanda_ls": 2.5}),
            ],
        )
        creado = escenarios.crear(db, data, usuario)
        assert creado["estado"] == "borrador" and creado["num_modificaciones"] == 2
        eid = creado["id"]

        listado = escenarios.listar(db, "cerete", "borrador", 100)
        assert any(e["id"] == eid and e["num_modificaciones"] == 2 for e in listado)

        detalle = escenarios.detalle(db, eid)
        assert detalle["resultados"] is None and detalle["resumen_resultados"] is None
        assert detalle["modificaciones"][1]["parametros"] == {"demanda_ls": 2.5}

        db.execute(text("UPDATE escenarios SET estado = 'simulando' WHERE id = :i"), {"i": eid})
        db.commit()
        with pytest.raises(ErrorDeDominio) as exc:
            escenarios.encolar_simulacion(db, eid, usuario)
        assert exc.value.status == 400 and exc.value.extra["estado_actual"] == "simulando"
        with pytest.raises(ErrorDeDominio) as exc:
            escenarios.eliminar(db, eid, usuario)
        assert exc.value.extra["error_code"] == "SCENARIO_SIMULATING"

        db.execute(text("UPDATE escenarios SET estado = 'borrador' WHERE id = :i"), {"i": eid})
        db.commit()
        escenarios.eliminar(db, eid, usuario)
        with pytest.raises(ErrorDeDominio) as exc:
            escenarios.detalle(db, eid)
        assert exc.value.status == 404

    def test_tuberias_para_cierre_sin_limite_y_solo_tuberias(self, db) -> None:
        fc = escenarios.tuberias_para_cierre(db, 1)
        esperadas = db.execute(
            text("SELECT COUNT(*) FROM tuberias WHERE municipio_id = 1 AND activo AND COALESCE(tipo,'pipe') = 'pipe'")
        ).scalar()
        assert fc["count"] == esperadas == len(fc["features"])
        with pytest.raises(ErrorDeDominio) as exc:
            escenarios.tuberias_para_cierre(db, 99999999)
        assert exc.value.status == 404

    def test_cierre_valida_la_tuberia(self, db, usuario) -> None:
        with pytest.raises(ErrorDeDominio) as exc:
            escenarios.encolar_cierre(db, 1, "NO_EXISTE", usuario)
        assert exc.value.status == 404 and "NO_EXISTE" in exc.value.detalle
        bomba = db.execute(text("SELECT id FROM tuberias WHERE municipio_id = 1 AND tipo = 'pump' LIMIT 1")).scalar()
        with pytest.raises(ErrorDeDominio) as exc:
            escenarios.encolar_cierre(db, 1, bomba, usuario)
        assert exc.value.status == 400 and "no es una tubería" in exc.value.detalle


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
        with pytest.raises(ErrorDeDominio) as exc:
            calibracion.validar_csv(nombre, contenido)
        assert exc.value.status == 400 and exc.value.extra["error_code"] == codigo and exc.value.extra["sugerencia"]

    def test_csv_valido_cuenta_filas_descartadas(self) -> None:
        csv = calibracion.validar_csv("Facturacion.CSV", CSV_OK)
        assert (csv.filas_originales, csv.filas_validas) == (3, 1) and csv.contenido == CSV_OK

    def test_red_por_id_o_por_codigo(self, db) -> None:
        por_id = calibracion.red(db, 1, "ignorado")
        assert por_id is not None and por_id["codigo"] == "cerete"
        assert calibracion.red(db, None, "cerete") == por_id
        assert calibracion.red(db, 99999999, "cerete") is None

    def test_historial_de_red_inexistente_vacio(self, db) -> None:
        assert calibracion.historial(db, None, "no_existe", 10) == {
            "municipio": "no_existe",
            "red_id": None,
            "total": 0,
            "calibraciones": [],
        }

    def test_detalle_y_versiones_inexistentes(self, db) -> None:
        with pytest.raises(ErrorDeDominio) as exc:
            calibracion.detalle(db, 999999999)
        assert exc.value.extra["error_code"] == "CALIBRATION_NOT_FOUND"
        with pytest.raises(ErrorDeDominio) as exc:
            calibracion.versiones(db, 99999999)
        assert exc.value.status == 404

    def test_versiones_con_el_sha_del_modelo_activo(self, db) -> None:
        v = calibracion.versiones(db, 1)
        ruta = RAIZ / "epanet" / "modelos" / "cerete" / "red_activa.inp"
        assert v["activo"]["sha256"] == hashlib.sha256(ruta.read_bytes()).hexdigest()
        assert calibracion.sha_activo("cerete") == v["activo"]["sha256"]

    def test_red_inexistente_al_encolar(self, db, usuario) -> None:
        csv = calibracion.validar_csv("a.csv", CSV_OK)
        with pytest.raises(ErrorDeDominio) as exc:
            calibracion.encolar_pipeline(db, csv, 99999999, "cerete", usuario)
        assert exc.value.detalle == "La red 99999999 no existe"
        assert exc.value.extra["error_code"] == "CALIBRATION_MUNICIPIO_NOT_FOUND"

    def test_aprobar_inexistente_responde_el_codigo_de_la_aprobacion(self, db, usuario) -> None:
        with pytest.raises(ErrorDeDominio) as exc:
            calibracion.aprobar(db, 999999999, usuario, False, None)
        assert exc.value.status == 404


# ─── Telecontrol ─────────────────────────────────────────────────────────────


class TestServicioTelecontrol:
    def test_sin_confirmacion_o_red_inexistente(self, db, usuario) -> None:
        with pytest.raises(ErrorDeDominio) as exc:
            telecontrol.solicitar(db, "V1", "closed", False, "cerete", usuario)
        assert exc.value.extra["error_code"] == "SCADA_NOT_CONFIRMED"
        with pytest.raises(ErrorDeDominio) as exc:
            telecontrol.solicitar(db, "V1", "closed", True, "no_existe", usuario)
        assert exc.value.status == 404 and exc.value.extra["error_code"] == "SCADA_MUNICIPIO_NOT_FOUND"

    def test_solicitar_registra_la_orden(self, db, usuario) -> None:
        orden = telecontrol.solicitar(db, "VALVULA_F10A", "closed", True, "cerete", usuario)
        fila = db.execute(
            text("SELECT valvula_id, estado_solicitado, usuario_id FROM comandos_scada WHERE id = :i"),
            {"i": orden["comando_id"]},
        ).fetchone()
        assert tuple(fila) == ("VALVULA_F10A", "closed", usuario["id"]) and orden["creado_en"]

    def test_ciclo_de_una_orden(self, db, usuario) -> None:
        # Se registra sin encolar: el worker real la simularía en paralelo
        cid = db.execute(
            text("""
            INSERT INTO comandos_scada (valvula_id, estado_solicitado, estado, usuario_id, municipio_id, creado_en)
            VALUES ('VALVULA_F10A', 'closed', 'pendiente_simulacion', :u, 1, NOW()) RETURNING id
        """),
            {"u": usuario["id"]},
        ).scalar()
        db.commit()
        detalle = telecontrol.obtener(db, cid)
        assert detalle["valvula_id"] == "VALVULA_F10A" and detalle["estado_solicitado"] == "closed"
        assert any(c["id"] == cid for c in telecontrol.listar(db, "cerete", None, 100))

        with pytest.raises(ErrorDeDominio) as exc:
            telecontrol.aprobar(db, cid, usuario)
        assert exc.value.status == 400 and exc.value.extra["error_code"] == "SCADA_INVALID_STATE"

        db.execute(text("UPDATE comandos_scada SET estado = 'simulacion_exitosa' WHERE id = :i"), {"i": cid})
        db.commit()
        assert telecontrol.aprobar(db, cid, usuario) == {
            "comando_id": cid,
            "valvula_id": "VALVULA_F10A",
            "estado_solicitado": "closed",
        }
        assert telecontrol.obtener(db, cid)["estado"] == "ejecutado"
        with pytest.raises(ErrorDeDominio) as exc:
            telecontrol.rechazar(db, cid, "Ya no aplica", usuario)
        assert exc.value.status == 400 and "estado final" in exc.value.detalle

    def test_inexistente(self, db, usuario) -> None:
        with pytest.raises(ErrorDeDominio) as exc:
            telecontrol.obtener(db, 999999999)
        assert exc.value.extra["error_code"] == "SCADA_CMD_NOT_FOUND"
        with pytest.raises(ErrorDeDominio):
            telecontrol.rechazar(db, 999999999, "motivo", usuario)

    def test_resumen_del_websocket(self, db) -> None:
        datos = telecontrol.datos_tiempo_real(db, 1)
        assert datos["tipo"] == "scada_update" and datos["municipio_id"] == 1
        assert isinstance(datos["comandos_pendientes"], int) and isinstance(datos["alertas_activas"], int)


# ─── Red hidráulica ──────────────────────────────────────────────────────────


class TestServicioRedHidraulica:
    def test_niveles_de_confianza(self) -> None:
        assert red_hidraulica.niveles_de_confianza("3, 1,1,") == [1, 3]
        for malo in ("a", "4", "-1"):
            with pytest.raises(ErrorDeDominio) as exc:
                red_hidraulica.niveles_de_confianza(malo)
            assert exc.value.status == 400

    def test_nodos_con_confianza(self, db) -> None:
        fc = red_hidraulica.nodos(db, 1, None, 5000, 0)
        activos = db.execute(text("SELECT COUNT(*) FROM nodos WHERE municipio_id = 1 AND activo")).scalar()
        assert fc["count"] == activos
        props = fc["features"][0]["properties"]
        assert 0 <= props["nivel"] <= 3 and isinstance(props["confianza_calculada"], bool)

    def test_tipo_de_enlace_invalido(self, db) -> None:
        with pytest.raises(ErrorDeDominio) as exc:
            red_hidraulica.tuberias(db, 1, None, "pipe,tubo", 10)
        assert exc.value.status == 400 and "tubo" in exc.value.detalle

    def test_estado_inicial_real_de_las_bombas(self, db) -> None:
        fc = red_hidraulica.tuberias(db, 1, None, "pump", 100)
        assert fc["count"] >= 1
        assert all(f["properties"]["estado_inicial"] in ("open", "closed") for f in fc["features"])
        assert red_hidraulica.estados_iniciales_enlaces(db, {"no_existe"}) == {}

    def test_serie_y_nodo_inexistentes(self, db) -> None:
        with pytest.raises(ErrorDeDominio) as exc:
            red_hidraulica.serie_nodo(db, 1, "NO_EXISTE", 24)
        assert exc.value.detalle == "Nodo 'NO_EXISTE' no existe en el municipio 1"
        with pytest.raises(ErrorDeDominio):
            red_hidraulica.nodo(db, "NO_EXISTE")

    def test_modelo_para_descarga_con_su_sha(self, db) -> None:
        ruta, sha = red_hidraulica.modelo_para_descarga(db, 1)
        assert ruta == red_hidraulica.ruta_modelo(db, "cerete")
        assert sha == hashlib.sha256(ruta.read_bytes()).hexdigest()
        with pytest.raises(ErrorDeDominio) as exc:
            red_hidraulica.modelo_para_descarga(db, 99999999)
        assert exc.value.status == 404

    def test_exigir_red(self, db) -> None:
        red_hidraulica.exigir_red(db, 1)
        with pytest.raises(ErrorDeDominio) as exc:
            red_hidraulica.exigir_red(db, 99999999, "Red hidráulica no encontrada")
        assert exc.value.detalle == "Red hidráulica no encontrada"


# ─── Autenticación ───────────────────────────────────────────────────────────


class TestServicioAutenticacion:
    def test_login_correcto_y_fallido(self, db, usuario) -> None:
        req = _peticion("10.9.8.1")
        u, tokens = autenticacion.iniciar_sesion(db, req, f"  {usuario['username']} ", "ClaveF10a-123")
        assert u["id"] == usuario["id"] and tokens["access_token"] and tokens["refresh_token"]
        with pytest.raises(ErrorDeDominio) as exc:
            autenticacion.iniciar_sesion(db, req, usuario["username"], "otra-clave")
        assert exc.value.status == 401 and exc.value.headers == {"WWW-Authenticate": "Bearer"}

    def test_bloqueo_al_maximo_de_fallos(self, db, usuario) -> None:
        req = _peticion("10.9.8.2")
        for _ in range(sesiones.LOGIN_MAX_FALLOS - 1):
            with pytest.raises(ErrorDeDominio) as exc:
                autenticacion.iniciar_sesion(db, req, usuario["username"], "mala")
            assert exc.value.status == 401
        with pytest.raises(ErrorDeDominio) as exc:
            autenticacion.iniciar_sesion(db, req, usuario["username"], "mala")
        assert exc.value.status == 429 and int(exc.value.headers["Retry-After"]) > 0
        # Bloqueado aunque la contraseña sea correcta
        with pytest.raises(ErrorDeDominio) as exc:
            autenticacion.iniciar_sesion(db, req, usuario["username"], "ClaveF10a-123")
        assert exc.value.status == 429

    def test_refresh_rota_y_no_se_reutiliza(self, db, usuario) -> None:
        req = _peticion("10.9.8.3")
        _, tokens = autenticacion.iniciar_sesion(db, req, usuario["username"], "ClaveF10a-123")
        nuevos = autenticacion.renovar(db, req, tokens["refresh_token"])
        assert nuevos["refresh_token"] != tokens["refresh_token"]
        with pytest.raises(ErrorDeDominio) as exc:
            autenticacion.renovar(db, req, tokens["refresh_token"])
        assert exc.value.status == 401
        for crudo in (None, "no-es-un-jwt", tokens["access_token"]):
            with pytest.raises(ErrorDeDominio) as exc:
                autenticacion.renovar(db, req, crudo)
            assert exc.value.status == 401

    def test_cerrar_sesion(self, db, usuario) -> None:
        req = _peticion("10.9.8.4")
        with pytest.raises(ErrorDeDominio) as exc:
            autenticacion.cerrar_sesion(req, None, None)
        assert exc.value.detalle == "No hay sesión activa"
        _, tokens = autenticacion.iniciar_sesion(db, req, usuario["username"], "ClaveF10a-123")
        autenticacion.cerrar_sesion(req, None, tokens["refresh_token"])
        with pytest.raises(ErrorDeDominio):
            autenticacion.renovar(db, req, tokens["refresh_token"])

    def test_perfil_y_cambio_de_password(self, db, usuario) -> None:
        req = _peticion("10.9.8.5")
        perfil = autenticacion.perfil(db, usuario["id"])
        assert perfil["rol_nombre"] == "ingeniero" and "hashed_password" not in perfil
        with pytest.raises(ErrorDeDominio) as exc:
            autenticacion.perfil(db, 999999999)
        assert exc.value.status == 404
        with pytest.raises(ErrorDeDominio) as exc:
            autenticacion.cambiar_password(db, req, usuario, "incorrecta", "NuevaClave-456")
        assert exc.value.status == 400
        r = autenticacion.cambiar_password(db, req, usuario, "ClaveF10a-123", "NuevaClave-456")
        assert r["usuario_id"] == usuario["id"]
        autenticacion.iniciar_sesion(db, req, usuario["username"], "NuevaClave-456")

    def test_desbloquear_y_bitacora(self, db, usuario) -> None:
        req = _peticion("10.9.8.6")
        with pytest.raises(ErrorDeDominio) as exc:
            autenticacion.desbloquear(req, usuario, "ip", "10.255.255.254")
        assert exc.value.status == 404
        with pytest.raises(ErrorDeDominio):
            autenticacion.iniciar_sesion(db, req, usuario["username"], "mala")
        r = autenticacion.desbloquear(req, usuario, "ip", " 10.9.8.6 ")
        assert r == {"tipo": "ip", "valor": "10.9.8.6", "fallos_previos": 1, "desbloqueado": True}
        accesos = autenticacion.accesos(db, 10, "login_desbloqueado", usuario["id"])
        assert accesos["total"] >= 1 and accesos["datos"][0]["recurso"] == "ip:10.9.8.6"
        assert autenticacion.bloqueos()["maximo_fallos"] == sesiones.LOGIN_MAX_FALLOS


# ─── Alertas, auditoría, panel general y visitas ─────────────────────────────


class TestServiciosRestantes:
    def test_alertas_crear_atender_y_no_dos_veces(self, db, usuario) -> None:
        nodo = db.execute(text("SELECT id FROM nodos WHERE municipio_id = 1 LIMIT 1")).scalar()
        a = alertas.crear(
            db,
            AlertaCreate(nodo_id=nodo, tipo="presion_baja", severidad="warning", descripcion="Prueba de servicio F10a"),
            usuario,
        )
        assert a["creado_por"] == usuario["username"]
        assert alertas.detalle(db, a["id"])["tipo"] == "presion_baja"
        r = alertas.atender(db, a["id"], AlertaUpdate(accion_sugerida="Revisar"), usuario)
        assert r["alerta_id"] == a["id"]
        with pytest.raises(ErrorDeDominio) as exc:
            alertas.atender(db, a["id"], AlertaUpdate(), usuario)
        assert exc.value.status == 400 and "YA fue atendida" in exc.value.detalle
        with pytest.raises(ErrorDeDominio):
            alertas.detalle(db, 999999999)

    def test_alertas_filtros_y_total(self, db) -> None:
        r = alertas.listar(
            db, severidad=None, tipo=None, atendida=None, municipio_id=1, activa=None, origen=None, limit=5, offset=0
        )
        total = db.execute(text("SELECT COUNT(*) FROM alertas WHERE municipio_id = 1")).scalar()
        assert r["total"] == total and len(r["alertas"]) <= 5

    def test_auditoria_reglas_y_verificacion(self, db) -> None:
        for body, mensaje in (
            (ReglaIn(valor_min=5, valor_max=1, estado_confirmacion="confirmado"), "mayor"),
            (ReglaIn(estado_confirmacion="confirmado"), "sin valor"),
            (ReglaIn(valor_min=-1, estado_confirmacion="pendiente_revision_ingeniero"), "negativos"),
        ):
            with pytest.raises(ErrorDeDominio) as exc:
                proyectos.actualizar_regla(db, "P_MIN", body, 1)
            assert exc.value.status == 422 and mensaje in exc.value.detalle
        with pytest.raises(ErrorDeDominio) as exc:
            proyectos.actualizar_regla(db, "NO_EXISTE", ReglaIn(valor_min=1, estado_confirmacion="confirmado"), 1)
        assert exc.value.status == 404
        with pytest.raises(ErrorDeDominio) as exc:
            proyectos.verificar(db, "abc")
        assert exc.value.status == 400
        with pytest.raises(ErrorDeDominio) as exc:
            proyectos.verificar(db, "0" * 64)
        assert exc.value.status == 404
        with pytest.raises(ErrorDeDominio):
            proyectos.proyecto(db, 999999999)

    def test_run_publico_solo_campos_publicos(self) -> None:
        run = {c: c for c in proyectos.CAMPOS_RUN_PUBLICO} | {"pdf_ruta": "/secreto", "iniciado_en": None}
        out = proyectos.run_publico(run)
        assert "pdf_ruta" not in out and out["iniciado_en"] is None and out["completado_en"] is None

    def test_panel_general(self, db) -> None:
        t = panel_general.tablero(db, 1)
        assert isinstance(t["sin_datos"], bool) and t["modelo_epanet"]["nodos"] >= 1
        assert t["ia"]["deteccion_disponible"] in (True, False)
        linea = panel_general.linea_de_tiempo(db, 1, 2)
        assert len(linea["eventos"]) <= 2
        assert [e["timestamp"] for e in linea["eventos"]] == sorted(
            (e["timestamp"] for e in linea["eventos"]), reverse=True
        )

    def test_visitas_hoja_de_plan_inexistente(self, db, usuario) -> None:
        with pytest.raises(visitas.PlanError) as exc:
            visitas_flujo.hoja_pdf(db, _peticion(), 999999999, None, 7, usuario)
        assert exc.value.status == 404
