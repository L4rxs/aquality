# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Fase 10.4 Sprint 4: Router de Tele-Control SCADA Bidireccional.

Endpoints:
    POST   /api/v1/scada/control/valvula/{valvula_id}  → Solicitar operación
    GET    /api/v1/scada/control/comandos               → Listar comandos
    POST   /api/v1/scada/control/comandos/{id}/aprobar   → Aprobar comando
    POST   /api/v1/scada/control/comandos/{id}/rechazar  → Rechazar comando
    WS     /api/v1/scada/ws/{municipio_id}               → Stream tiempo real

Flujo de un comando SCADA:
    1. Ingeniero solicita operar válvula (POST)
    2. Se crea registro en comandos_scada (estado: pendiente_simulacion)
    3. Tarea Celery simula impacto previo (WNTR)
    4. Si riesgo_alto → rechazado automáticamente
    5. Si OK → pendiente_aprobacion
    6. Ingeniero aprueba/rechaza
    7. Ejecutado ← solo si aprobado

Seguridad:
    - Rol requerido: ingeniero o admin
    - Confirmación obligatoria (confirmar: true en body)
    - Simulación previa antes de cualquier ejecución

Fecha: 2026-05
Versión: 1.0.0
"""

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from api.core import bitacora
from api.core.security import require_role, rol_de_usuario, usuario_de_websocket
from api.deps import get_db
from api.schemas.telecontrol import OperarValvulaRequest, RechazoRequest
from api.services import telecontrol as svc

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/scada/control", tags=["SCADA Tele-Control"])

# Telecontrol (órdenes y su stream en tiempo real)
ROLES_TELECONTROL = ["admin", "ingeniero"]


@router.post(
    "/valvula/{valvula_id}",
    status_code=202,
    summary="Solicitar operación de válvula con simulación previa",
    response_description="Comando creado, simulación en progreso",
)
def operar_valvula(
    valvula_id: str,
    data: OperarValvulaRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_TELECONTROL)),
) -> JSONResponse:
    """
    Solicitar apertura o cierre de una válvula.

    El sistema ejecutará automáticamente:
    1. Crear registro del comando (estado: pendiente_simulacion)
    2. Encolar simulación previa en Celery
    3. Si riesgo_alto → rechazar automáticamente
    4. Si OK → pasar a pendiente_aprobacion

    **Confirmación obligatoria:** `confirmar` debe ser `true`.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    orden = svc.solicitar(db, valvula_id, data.estado, data.confirmar, data.municipio_codigo, current_user)
    comando_id = orden["comando_id"]
    bitacora.registrar(
        bitacora.TELECONTROL_SOLICITADO,
        request=request,
        usuario=current_user,
        detalle={"comando_id": comando_id, "valvula_id": valvula_id, "estado_solicitado": data.estado},
    )
    return JSONResponse(
        status_code=202,
        content={
            "mensaje": "Comando recibido, simulación previa en progreso",
            "comando_id": comando_id,
            "valvula_id": valvula_id,
            "estado_solicitado": data.estado,
            "estado": "pendiente_simulacion",
            "creado_en": orden["creado_en"],
            "proximo_paso": f"GET /api/v1/scada/control/comandos/{comando_id} para ver resultado de simulación",
        },
    )


@router.get("/comandos", summary="Listar comandos SCADA del municipio", response_model=None)
def listar_comandos(
    municipio_codigo: str = Query(default="cerete"),
    estado: str | None = Query(default=None),
    limite: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_TELECONTROL)),
) -> list[dict[str, Any]]:
    """
    Listar comandos SCADA con filtro por estado.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    return svc.listar(db, municipio_codigo, estado, limite)


@router.get("/comandos/{comando_id}", summary="Detalle de un comando SCADA", response_model=None)
def obtener_comando(
    comando_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_TELECONTROL)),
) -> dict[str, Any]:
    """
    Detalle completo de un comando SCADA con resultado de simulación previa.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    return svc.obtener(db, comando_id)


@router.post("/comandos/{comando_id}/aprobar", summary="Aprobar y ejecutar comando SCADA", response_model=None)
def aprobar_comando(
    comando_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_TELECONTROL)),
) -> dict[str, Any]:
    """
    Aprobar un comando que pasó la simulación previa.

    Solo se puede aprobar un comando en estado 'simulacion_exitosa'.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    orden = svc.aprobar(db, comando_id, current_user)
    bitacora.registrar(
        bitacora.TELECONTROL_APROBADO,
        request=request,
        usuario=current_user,
        detalle={
            "comando_id": comando_id,
            "valvula_id": orden["valvula_id"],
            "estado_solicitado": orden["estado_solicitado"],
        },
    )
    return {"mensaje": "Comando aprobado y ejecutado", **orden, "estado": "ejecutado"}


@router.post("/comandos/{comando_id}/rechazar", summary="Rechazar comando SCADA", response_model=None)
def rechazar_comando(
    comando_id: int,
    data: RechazoRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_TELECONTROL)),
) -> dict[str, Any]:
    """
    Rechazar un comando manualmente con motivo.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    svc.rechazar(db, comando_id, data.motivo, current_user)
    bitacora.registrar(
        bitacora.TELECONTROL_RECHAZADO,
        request=request,
        usuario=current_user,
        detalle={"comando_id": comando_id, "motivo": data.motivo},
    )
    return {"mensaje": "Comando rechazado", "comando_id": comando_id, "estado": "rechazado"}


# WebSocket /ws/{municipio_id} — resumen del telecontrol cada 5 s

# Registro de conexiones WebSocket activas
_ws_connections: dict[int, list[WebSocket]] = {}


async def _rechazar_handshake(websocket: WebSocket, codigo: int, detalle: Any) -> None:
    """Rechaza el handshake con una respuesta HTTP (401/403) en vez de aceptarlo."""
    try:
        await websocket.send_denial_response(JSONResponse(status_code=codigo, content={"detail": detalle}))
    except RuntimeError:
        # Servidor sin la extensión websocket.http.response: cierre de política (HTTP 403)
        await websocket.close(code=1008)


def _obtener_datos_realtime(db: Session, municipio_id: int) -> dict[str, Any]:
    """
    Resumen del telecontrol de la red.

    Termina la transacción de lectura después de cada envío, para que la
    conexión vuelva al *pool* durante la espera de 5 s (la sesión de
    ``get_db`` vive lo que dure el WebSocket).
    """
    try:
        return svc.datos_tiempo_real(db, municipio_id)
    finally:
        db.rollback()


@router.websocket("/ws/{municipio_id}")
async def websocket_scada(websocket: WebSocket, municipio_id: int, db: Session = Depends(get_db)) -> None:
    """
    WebSocket para streaming de datos SCADA en tiempo real.

    Envía cada 5 segundos las órdenes pendientes, las alertas activas y la
    última orden ejecutada. Si la conexión falla, el frontend usa sondeo HTTP.

    Seguridad (F2): exige la sesión de la cookie httpOnly `access_token`
    (nunca un token en la query string, que termina en los logs) y un rol de
    ROLES_TELECONTROL. Sin sesión válida el handshake responde 401; con un
    rol no permitido, 403. No se acepta la conexión en ningún caso.
    """
    try:
        usuario = usuario_de_websocket(websocket)
    except HTTPException as exc:
        await _rechazar_handshake(websocket, exc.status_code, exc.detail)
        return
    if rol_de_usuario(usuario["id"]) not in ROLES_TELECONTROL:
        await _rechazar_handshake(websocket, 403, "Tu rol no tiene acceso al telecontrol")
        return

    await websocket.accept()
    _ws_connections.setdefault(municipio_id, []).append(websocket)
    logger.info(
        "SCADA WS: Conexión abierta para municipio %d (total: %d)", municipio_id, len(_ws_connections[municipio_id])
    )
    try:
        while True:
            await websocket.send_json(_obtener_datos_realtime(db, municipio_id))
            await asyncio.sleep(5)
    except WebSocketDisconnect:
        logger.info("SCADA WS: Conexión cerrada para municipio %d", municipio_id)
    except Exception as e:
        logger.error("SCADA WS: Error en municipio %d: %s", municipio_id, e, exc_info=True)
    finally:
        if municipio_id in _ws_connections:
            _ws_connections[municipio_id] = [ws for ws in _ws_connections[municipio_id] if ws != websocket]
