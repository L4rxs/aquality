# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Router of the two-way SCADA remote control (Phase 10.4).

Endpoints:
    POST   /api/v1/scada/control/valvula/{valvula_id}    → request an operation
    GET    /api/v1/scada/control/comandos                → list the commands
    POST   /api/v1/scada/control/comandos/{id}/aprobar   → approve a command
    POST   /api/v1/scada/control/comandos/{id}/rechazar  → reject a command
    WS     /api/v1/scada/ws/{red_id}                     → real-time stream

Flow of a SCADA command:
    1. An ingeniero asks to operate a valve (POST)
    2. A record is created in scada_commands (status: pendiente_simulacion)
    3. A Celery task simulates the impact beforehand (WNTR)
    4. If is_high_risk → rejected automatically
    5. If it is fine → pendiente_aprobacion
    6. An ingeniero approves or rejects it
    7. ejecutado ← only if approved

Security:
    - Required role: ingeniero or admin
    - Mandatory confirmation (confirmar: true in the body)
    - Simulation before any execution
"""

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from api.core import access_log, realtime
from api.core.security import require_role
from api.deps import get_db
from api.schemas.remote_control import OperateValveRequest, RejectRequest
from api.services import remote_control as svc

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/scada/control", tags=["SCADA Tele-Control"])

# Remote control (commands and their real-time stream)
REMOTE_CONTROL_ROLES = ["admin", "ingeniero"]


@router.post(
    "/valvula/{valvula_id}",
    status_code=202,
    summary="Solicitar operación de válvula con simulación previa",
    response_description="Comando creado, simulación en progreso",
)
def operate_valve(
    valvula_id: str,
    data: OperateValveRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(REMOTE_CONTROL_ROLES)),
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
    order = svc.submit(db, valvula_id, data.estado, data.confirmar, data.red_codigo, current_user)
    command_id = order["comando_id"]
    access_log.register(
        access_log.REMOTE_CONTROL_REQUESTED,
        request=request,
        user=current_user,
        detail={"comando_id": command_id, "valvula_id": valvula_id, "estado_solicitado": data.estado},
    )
    return JSONResponse(
        status_code=202,
        content={
            "mensaje": "Comando recibido, simulación previa en progreso",
            "comando_id": command_id,
            "valvula_id": valvula_id,
            "estado_solicitado": data.estado,
            "estado": "pendiente_simulacion",
            "creado_en": order["creado_en"],
            "proximo_paso": f"GET /api/v1/scada/control/comandos/{command_id} para ver resultado de simulación",
        },
    )


@router.get("/comandos", summary="Listar comandos SCADA de la red", response_model=None)
def list_commands(
    red_codigo: str = Query(...),
    estado: str | None = Query(default=None),
    limite: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(REMOTE_CONTROL_ROLES)),
) -> list[dict[str, Any]]:
    """
    Listar comandos SCADA con filtro por estado.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    return svc.list_items(db, red_codigo, estado, limite)


@router.get("/comandos/{comando_id}", summary="Detalle de un comando SCADA", response_model=None)
def get_command(
    comando_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(REMOTE_CONTROL_ROLES)),
) -> dict[str, Any]:
    """
    Detalle completo de un comando SCADA con resultado de simulación previa.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    return svc.get(db, comando_id)


@router.post(
    "/comandos/{comando_id}/aprobar", summary="Aprobar y registrar una orden de telecontrol", response_model=None
)
def approve_command(
    comando_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(REMOTE_CONTROL_ROLES)),
) -> dict[str, Any]:
    """
    Aprobar un comando que pasó la simulación previa.

    Solo se puede aprobar un comando en estado 'simulacion_exitosa'.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    order = svc.approve(db, comando_id, current_user)
    access_log.register(
        access_log.REMOTE_CONTROL_APPROVED,
        request=request,
        user=current_user,
        detail={
            "comando_id": comando_id,
            "valvula_id": order["valvula_id"],
            "estado_solicitado": order["estado_solicitado"],
        },
    )
    return {"mensaje": "Orden aprobada y registrada", **order, "estado": "ejecutado"}


@router.post("/comandos/{comando_id}/rechazar", summary="Rechazar comando SCADA", response_model=None)
def reject_command(
    comando_id: int,
    data: RejectRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(REMOTE_CONTROL_ROLES)),
) -> dict[str, Any]:
    """
    Rechazar un comando manualmente con motivo.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    svc.reject(db, comando_id, data.motivo, current_user)
    access_log.register(
        access_log.REMOTE_CONTROL_REJECTED,
        request=request,
        user=current_user,
        detail={"comando_id": comando_id, "motivo": data.motivo},
    )
    return {"mensaje": "Comando rechazado", "comando_id": comando_id, "estado": "rechazado"}


# WebSocket /ws/{red_id} — summary of the remote control every 5 s

WS_INTERVAL_S = 5.0

# Active WebSocket connections
_ws_connections: dict[int, list[WebSocket]] = {}


async def _reject_handshake(websocket: WebSocket, code: int, detail: Any) -> None:
    """Rejects the handshake with an HTTP response (401/403) instead of accepting it."""
    try:
        await websocket.send_denial_response(JSONResponse(status_code=code, content={"detail": detail}))
    except RuntimeError:
        # Server without the websocket.http.response extension: policy close (HTTP 403)
        await websocket.close(code=1008)


@router.websocket("/ws/{red_id}")
async def websocket_scada(websocket: WebSocket, red_id: int) -> None:
    """
    WebSocket that streams SCADA data in real time.

    Every WS_INTERVAL_S seconds it sends the pending commands, the active alerts and the
    last recorded command. If the connection fails, the frontend uses HTTP polling.

    Security (F2 and S0): it requires the session of the httpOnly cookie `access_token`
    (never a token in the query string, which ends up in the logs). See `api.core.realtime`:
    the rejections of the handshake and the access check on every send (close 1008).
    The synchronous work (Redis and PostgreSQL) runs in a thread: it does not block the *event loop*.
    """
    try:
        user = await asyncio.to_thread(realtime.authorize, websocket, REMOTE_CONTROL_ROLES, red_id)
    except HTTPException as exc:
        await _reject_handshake(websocket, exc.status_code, exc.detail)
        return

    await websocket.accept()
    _ws_connections.setdefault(red_id, []).append(websocket)
    logger.info("SCADA WS: Conexión abierta para red %d (total: %d)", red_id, len(_ws_connections[red_id]))
    try:
        while True:
            data = await asyncio.to_thread(realtime.run_query, user, REMOTE_CONTROL_ROLES, red_id, svc.real_time_data)
            if data is None:
                logger.info("SCADA WS: Acceso terminado de %s a la red %d", user["username"], red_id)
                await websocket.close(code=1008)
                return
            await websocket.send_json(data)
            await asyncio.sleep(WS_INTERVAL_S)
    except WebSocketDisconnect:
        logger.info("SCADA WS: Conexión cerrada para red %d", red_id)
    except Exception as e:
        # If the access cannot be checked (e.g. Redis down), it stops sending
        logger.error("SCADA WS: Error en red %d: %s", red_id, e, exc_info=True)
    finally:
        remaining = [ws for ws in _ws_connections.get(red_id, []) if ws != websocket]
        if remaining:
            _ws_connections[red_id] = remaining
        else:
            _ws_connections.pop(red_id, None)
