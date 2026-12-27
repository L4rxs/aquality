# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Router of the two-way SCADA remote control (Phase 10.4).

Endpoints:
    POST   /api/v1/scada/control/valves/{valve_id}    → request an operation
    GET    /api/v1/scada/control/commands                → list the commands
    POST   /api/v1/scada/control/commands/{id}/approve   → approve a command
    POST   /api/v1/scada/control/commands/{id}/reject  → reject a command
    WS     /api/v1/scada/ws/{network_id}                     → real-time stream

Flow of a SCADA command:
    1. An ingeniero asks to operate a valve (POST)
    2. A record is created in scada_commands (status: pendiente_simulacion)
    3. A Celery task simulates the impact beforehand (WNTR)
    4. If is_high_risk → rejected automatically
    5. If it is fine → pendiente_aprobacion
    6. An ingeniero approves or rejects it
    7. orden_registrada ← only if approved, with the password again (E0a); it acts on no equipment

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
from api.core.errors import DomainError
from api.core.security import require_role
from api.deps import get_db
from api.schemas.remote_control import ApproveCommandRequest, OperateValveRequest, RejectRequest
from api.services import remote_control as svc

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/scada/control", tags=["SCADA Tele-Control"])

# Remote control (commands and their real-time stream)
REMOTE_CONTROL_ROLES = ["admin", "ingeniero"]


@router.post(
    "/valves/{valve_id}",
    status_code=202,
    summary="Solicitar operación de válvula con simulación previa",
    response_description="Comando creado, simulación en progreso",
)
def operate_valve(
    valve_id: str,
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

    **Confirmación obligatoria:** `confirm` debe ser `true`.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    order = svc.submit(db, valve_id, data.status, data.confirm, data.network_code, current_user)
    command_id = order["command_id"]
    access_log.register(
        access_log.REMOTE_CONTROL_REQUESTED,
        request=request,
        user=current_user,
        detail={"comando_id": command_id, "valvula_id": valve_id, "estado_solicitado": data.status},
    )
    return JSONResponse(
        status_code=202,
        content={
            "message": "Comando recibido, simulación previa en progreso",
            "command_id": command_id,
            "valve_id": valve_id,
            "requested_status": data.status,
            "status": "pendiente_simulacion",
            "created_at": order["created_at"],
            "next_step": f"GET /api/v1/scada/control/commands/{command_id} para ver resultado de simulación",
        },
    )


@router.get("/commands", summary="Listar comandos SCADA de la red", response_model=None)
def list_commands(
    network_code: str = Query(...),
    status: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(REMOTE_CONTROL_ROLES)),
) -> list[dict[str, Any]]:
    """
    Listar comandos SCADA con filtro por estado.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    return svc.list_items(db, network_code, status, limit)


@router.get("/commands/{command_id}", summary="Detalle de un comando SCADA", response_model=None)
def get_command(
    command_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(REMOTE_CONTROL_ROLES)),
) -> dict[str, Any]:
    """
    Detalle completo de un comando SCADA con resultado de simulación previa.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    return svc.get(db, command_id)


@router.post(
    "/commands/{command_id}/approve", summary="Aprobar y registrar una orden de telecontrol", response_model=None
)
def approve_command(
    command_id: int,
    data: ApproveCommandRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(REMOTE_CONTROL_ROLES)),
) -> dict[str, Any]:
    """
    Aprobar un comando que pasó la simulación previa. La orden solo se registra: no actúa sobre equipos.

    Solo se puede aprobar un comando en estado 'simulacion_exitosa'. Pide la contraseña de nuevo: 422 si
    falta, 403 si no coincide y 429 al quinto fallo en 15 minutos. La sesión sigue abierta.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    try:
        order = svc.approve(db, command_id, current_user, data.password)
    except DomainError as e:
        db.rollback()
        access_log.register(
            access_log.REMOTE_CONTROL_APPROVED,
            request=request,
            user=current_user,
            success=False,
            detail={"comando_id": command_id, "estado_http": e.status, "motivo": e.detail},
        )
        raise
    access_log.register(
        access_log.REMOTE_CONTROL_APPROVED,
        request=request,
        user=current_user,
        detail={
            "comando_id": command_id,
            "valvula_id": order["valve_id"],
            "estado_solicitado": order["requested_status"],
        },
    )
    return {"message": "Orden registrada", **order, "status": "orden_registrada"}


@router.post("/commands/{command_id}/reject", summary="Rechazar comando SCADA", response_model=None)
def reject_command(
    command_id: int,
    data: RejectRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(REMOTE_CONTROL_ROLES)),
) -> dict[str, Any]:
    """
    Rechazar un comando manualmente con motivo.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    svc.reject(db, command_id, data.reason, current_user)
    access_log.register(
        access_log.REMOTE_CONTROL_REJECTED,
        request=request,
        user=current_user,
        detail={"comando_id": command_id, "motivo": data.reason},
    )
    return {"message": "Comando rechazado", "command_id": command_id, "status": "rechazado"}


# WebSocket /ws/{network_id} — summary of the remote control every 5 s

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


@router.websocket("/ws/{network_id}")
async def websocket_scada(websocket: WebSocket, network_id: int) -> None:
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
        user = await asyncio.to_thread(realtime.authorize, websocket, REMOTE_CONTROL_ROLES, network_id)
    except HTTPException as exc:
        await _reject_handshake(websocket, exc.status_code, exc.detail)
        return

    await websocket.accept()
    _ws_connections.setdefault(network_id, []).append(websocket)
    logger.info("SCADA WS: Conexión abierta para red %d (total: %d)", network_id, len(_ws_connections[network_id]))
    try:
        while True:
            data = await asyncio.to_thread(
                realtime.run_query, user, REMOTE_CONTROL_ROLES, network_id, svc.real_time_data
            )
            if data is None:
                logger.info("SCADA WS: Acceso terminado de %s a la red %d", user["username"], network_id)
                await websocket.close(code=1008)
                return
            await websocket.send_json(data)
            await asyncio.sleep(WS_INTERVAL_S)
    except WebSocketDisconnect:
        logger.info("SCADA WS: Conexión cerrada para red %d", network_id)
    except Exception as e:
        # If the access cannot be checked (e.g. Redis down), it stops sending
        logger.error("SCADA WS: Error en red %d: %s", network_id, e, exc_info=True)
    finally:
        remaining = [ws for ws in _ws_connections.get(network_id, []) if ws != websocket]
        if remaining:
            _ws_connections[network_id] = remaining
        else:
            _ws_connections.pop(network_id, None)
