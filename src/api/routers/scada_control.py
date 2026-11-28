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

import json
import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core import bitacora
from api.core.database import SessionLocal
from api.core.security import require_role, rol_de_usuario, usuario_de_websocket
from api.deps import get_db

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────────
# Router principal
# ──────────────────────────────────────────────────────────────────────────

router = APIRouter(
    prefix="/scada/control",
    tags=["SCADA Tele-Control"],
)

# Telecontrol (órdenes y su stream en tiempo real)
ROLES_TELECONTROL = ["admin", "ingeniero"]

# ──────────────────────────────────────────────────────────────────────────
# Pydantic Schemas
# ──────────────────────────────────────────────────────────────────────────


class OperarValvulaRequest(BaseModel):
    """Solicitud para operar una válvula."""

    estado: str = Field(
        ...,
        description="Estado deseado: 'open' o 'closed'",
        pattern="^(open|closed)$",
    )
    confirmar: bool = Field(
        ...,
        description="Confirmación obligatoria del operador (debe ser true)",
    )
    municipio_codigo: str = Field(
        default="cerete",
        description="Código del municipio",
    )


class ComandoResponse(BaseModel):
    """Respuesta de un comando SCADA."""

    id: int
    valvula_id: str
    estado_solicitado: str
    estado: str
    riesgo_alto: bool
    nodos_afectados: int
    delta_max_negativo: float | None = None
    simulacion_previa: dict[str, Any] | None = None
    motivo_rechazo: str | None = None
    creado_en: str
    simulado_en: str | None = None
    ejecutado_en: str | None = None


# ══════════════════════════════════════════════════════════════════════════
# POST /valvula/{valvula_id} — Solicitar operación de válvula
# ══════════════════════════════════════════════════════════════════════════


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
):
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
    # Validar confirmación
    if not data.confirmar:
        raise HTTPException(
            status_code=400,
            detail={
                "detail": "Debe confirmar la operación (confirmar: true)",
                "error_code": "SCADA_NOT_CONFIRMED",
            },
        )

    # Verificar municipio
    mun_row = db.execute(
        text("SELECT id, codigo FROM municipios WHERE codigo = :cod"),
        {"cod": data.municipio_codigo},
    ).fetchone()

    if not mun_row:
        raise HTTPException(
            status_code=404,
            detail={
                "detail": f"Red hidráulica '{data.municipio_codigo}' no encontrada",
                "error_code": "SCADA_MUNICIPIO_NOT_FOUND",
            },
        )

    municipio_id = mun_row[0]

    # Crear comando SCADA
    result = db.execute(
        text("""
            INSERT INTO comandos_scada
                (valvula_id, estado_solicitado, estado, usuario_id, municipio_id, creado_en)
            VALUES
                (:valvula, :estado, 'pendiente_simulacion', :usuario, :municipio, NOW())
            RETURNING id, creado_en
        """),
        {
            "valvula": valvula_id,
            "estado": data.estado,
            "usuario": current_user["id"],
            "municipio": municipio_id,
        },
    ).one()

    comando_id = result[0]
    creado_en = result[1]
    db.commit()

    # Encolar simulación previa en Celery
    try:
        from core.celery_app import celery_app

        task = celery_app.send_task(
            "api.tasks.scada_tasks.simular_antes_de_operar",
            kwargs={
                "comando_id": comando_id,
                "valvula_id": valvula_id,
                "nuevo_estado": data.estado,
                "municipio_id": municipio_id,
                "municipio_codigo": data.municipio_codigo,
                "usuario_id": current_user["id"],
            },
        )

        logger.info(
            "SCADA: Comando %d creado, simulación encolada: task=%s valvula=%s → %s usuario=%s",
            comando_id,
            task.id,
            valvula_id,
            data.estado,
            current_user.get("username"),
        )
    except Exception as e:
        logger.error("SCADA: Error encolando simulación para comando %d: %s", comando_id, e, exc_info=True)
        # No revertimos el comando — quedará en pendiente_simulacion
        # y se puede reintentar manualmente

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
            "creado_en": creado_en.isoformat() if creado_en else datetime.now().isoformat(),
            "proximo_paso": f"GET /api/v1/scada/control/comandos/{comando_id} para ver resultado de simulación",
        },
    )


# ══════════════════════════════════════════════════════════════════════════
# GET /comandos — Listar comandos SCADA
# ══════════════════════════════════════════════════════════════════════════


@router.get(
    "/comandos",
    summary="Listar comandos SCADA del municipio",
)
def listar_comandos(
    municipio_codigo: str = Query(default="cerete"),
    estado: str | None = Query(default=None),
    limite: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_TELECONTROL)),
):
    """
    Listar comandos SCADA con filtro por estado.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    # Verificar tabla existe
    tabla_existe = db.execute(
        text("""
            SELECT EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = 'comandos_scada'
            )
        """)
    ).scalar()

    if not tabla_existe:
        return []

    query = """
        SELECT c.id, c.valvula_id, c.estado_solicitado, c.estado,
               c.riesgo_alto, c.nodos_afectados, c.delta_max_negativo,
               c.simulacion_previa, c.motivo_rechazo,
               c.creado_en, c.simulado_en, c.ejecutado_en
        FROM comandos_scada c
        JOIN municipios m ON c.municipio_id = m.id
        WHERE m.codigo = :codigo
    """
    params: dict[str, Any] = {"codigo": municipio_codigo}

    if estado:
        query += " AND c.estado = :estado"
        params["estado"] = estado

    query += " ORDER BY c.creado_en DESC LIMIT :limite"
    params["limite"] = limite

    rows = db.execute(text(query), params).fetchall()

    return [
        {
            "id": r[0],
            "valvula_id": r[1],
            "estado_solicitado": r[2],
            "estado": r[3],
            "riesgo_alto": r[4] or False,
            "nodos_afectados": r[5] or 0,
            "delta_max_negativo": float(r[6]) if r[6] is not None else None,
            "simulacion_previa": r[7]
            if isinstance(r[7], dict)
            else (json.loads(r[7]) if isinstance(r[7], str) else None),
            "motivo_rechazo": r[8],
            "creado_en": r[9].isoformat() if r[9] else None,
            "simulado_en": r[10].isoformat() if r[10] else None,
            "ejecutado_en": r[11].isoformat() if r[11] else None,
        }
        for r in rows
    ]


# ══════════════════════════════════════════════════════════════════════════
# GET /comandos/{id} — Detalle de un comando
# ══════════════════════════════════════════════════════════════════════════


@router.get(
    "/comandos/{comando_id}",
    summary="Detalle de un comando SCADA",
)
def obtener_comando(
    comando_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_TELECONTROL)),
):
    """
    Detalle completo de un comando SCADA con resultado de simulación previa.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    row = db.execute(
        text("""
            SELECT c.id, c.valvula_id, c.estado_solicitado, c.estado,
                   c.riesgo_alto, c.nodos_afectados, c.delta_max_negativo,
                   c.simulacion_previa, c.motivo_rechazo,
                   c.creado_en, c.simulado_en, c.ejecutado_en
            FROM comandos_scada c
            WHERE c.id = :id
        """),
        {"id": comando_id},
    ).fetchone()

    if not row:
        raise HTTPException(
            status_code=404,
            detail={"detail": f"Comando {comando_id} no encontrado", "error_code": "SCADA_CMD_NOT_FOUND"},
        )

    sim_previa = row[7]
    if isinstance(sim_previa, str):
        try:
            sim_previa = json.loads(sim_previa)
        except (json.JSONDecodeError, TypeError):
            sim_previa = None

    return {
        "id": row[0],
        "valvula_id": row[1],
        "estado_solicitado": row[2],
        "estado": row[3],
        "riesgo_alto": row[4] or False,
        "nodos_afectados": row[5] or 0,
        "delta_max_negativo": float(row[6]) if row[6] is not None else None,
        "simulacion_previa": sim_previa,
        "motivo_rechazo": row[8],
        "creado_en": row[9].isoformat() if row[9] else None,
        "simulado_en": row[10].isoformat() if row[10] else None,
        "ejecutado_en": row[11].isoformat() if row[11] else None,
    }


# ══════════════════════════════════════════════════════════════════════════
# POST /comandos/{id}/aprobar — Aprobar comando
# ══════════════════════════════════════════════════════════════════════════


@router.post(
    "/comandos/{comando_id}/aprobar",
    summary="Aprobar y ejecutar comando SCADA",
)
def aprobar_comando(
    comando_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_TELECONTROL)),
):
    """
    Aprobar un comando que pasó la simulación previa.

    Solo se puede aprobar un comando en estado 'simulacion_exitosa'.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    cmd = db.execute(
        text("SELECT id, estado, valvula_id, estado_solicitado FROM comandos_scada WHERE id = :id"),
        {"id": comando_id},
    ).fetchone()

    if not cmd:
        raise HTTPException(status_code=404, detail={"detail": "Comando no encontrado"})

    if cmd[1] != "simulacion_exitosa":
        raise HTTPException(
            status_code=400,
            detail={
                "detail": f"Comando en estado '{cmd[1]}', solo se puede aprobar desde 'simulacion_exitosa'",
                "error_code": "SCADA_INVALID_STATE",
            },
        )

    # Aprobar y marcar como ejecutado
    db.execute(
        text("""
            UPDATE comandos_scada
            SET estado = 'ejecutado', ejecutado_en = NOW()
            WHERE id = :id
        """),
        {"id": comando_id},
    )
    db.commit()

    logger.info(
        "SCADA: Comando %d aprobado y ejecutado: %s → %s por %s",
        comando_id,
        cmd[2],
        cmd[3],
        current_user.get("username"),
    )
    bitacora.registrar(
        bitacora.TELECONTROL_APROBADO,
        request=request,
        usuario=current_user,
        detalle={"comando_id": comando_id, "valvula_id": cmd[2], "estado_solicitado": cmd[3]},
    )

    return {
        "mensaje": "Comando aprobado y ejecutado",
        "comando_id": comando_id,
        "valvula_id": cmd[2],
        "estado_solicitado": cmd[3],
        "estado": "ejecutado",
    }


# ══════════════════════════════════════════════════════════════════════════
# POST /comandos/{id}/rechazar — Rechazar comando
# ══════════════════════════════════════════════════════════════════════════


class RechazoRequest(BaseModel):
    motivo: str = Field(..., min_length=5, max_length=500)


@router.post(
    "/comandos/{comando_id}/rechazar",
    summary="Rechazar comando SCADA",
)
def rechazar_comando(
    comando_id: int,
    data: RechazoRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_TELECONTROL)),
):
    """
    Rechazar un comando manualmente con motivo.

    **Roles requeridos:** `admin`, `ingeniero`
    """
    cmd = db.execute(
        text("SELECT id, estado FROM comandos_scada WHERE id = :id"),
        {"id": comando_id},
    ).fetchone()

    if not cmd:
        raise HTTPException(status_code=404, detail={"detail": "Comando no encontrado"})

    if cmd[1] in ("ejecutado", "rechazado", "rollback"):
        raise HTTPException(
            status_code=400,
            detail={"detail": f"Comando ya en estado final '{cmd[1]}'"},
        )

    db.execute(
        text("""
            UPDATE comandos_scada
            SET estado = 'rechazado', motivo_rechazo = :motivo
            WHERE id = :id
        """),
        {"id": comando_id, "motivo": data.motivo},
    )
    db.commit()

    logger.info("SCADA: Comando %d rechazado por %s: %s", comando_id, current_user.get("username"), data.motivo)
    bitacora.registrar(
        bitacora.TELECONTROL_RECHAZADO,
        request=request,
        usuario=current_user,
        detalle={"comando_id": comando_id, "motivo": data.motivo},
    )

    return {"mensaje": "Comando rechazado", "comando_id": comando_id, "estado": "rechazado"}


# ══════════════════════════════════════════════════════════════════════════
# WebSocket /ws/{municipio_id} — Stream de presiones en tiempo real
# ══════════════════════════════════════════════════════════════════════════

# Registro de conexiones WebSocket activas
_ws_connections: dict[int, list[WebSocket]] = {}


async def _rechazar_handshake(websocket: WebSocket, codigo: int, detalle: Any) -> None:
    """Rechaza el handshake con una respuesta HTTP (401/403) en vez de aceptarlo."""
    try:
        await websocket.send_denial_response(JSONResponse(status_code=codigo, content={"detail": detalle}))
    except RuntimeError:
        # Servidor sin la extensión websocket.http.response: cierre de política (HTTP 403)
        await websocket.close(code=1008)


@router.websocket("/ws/{municipio_id}")
async def websocket_scada(
    websocket: WebSocket,
    municipio_id: int,
):
    """
    WebSocket para streaming de datos SCADA en tiempo real.

    Envía cada 5 segundos:
    - Estado de válvulas
    - Presiones de nodos críticos
    - Alertas activas
    - Comandos pendientes

    Si la conexión falla, el frontend usa fallback a polling HTTP.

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

    # Registrar conexión
    if municipio_id not in _ws_connections:
        _ws_connections[municipio_id] = []
    _ws_connections[municipio_id].append(websocket)

    logger.info(
        "SCADA WS: Conexión abierta para municipio %d (total: %d)", municipio_id, len(_ws_connections[municipio_id])
    )

    try:
        import asyncio

        while True:
            # Enviar datos cada 5 segundos
            data = _obtener_datos_realtime(municipio_id)
            await websocket.send_json(data)
            await asyncio.sleep(5)

    except WebSocketDisconnect:
        logger.info("SCADA WS: Conexión cerrada para municipio %d", municipio_id)
    except Exception as e:
        logger.error("SCADA WS: Error en municipio %d: %s", municipio_id, e, exc_info=True)
    finally:
        # Limpiar conexión
        if municipio_id in _ws_connections:
            _ws_connections[municipio_id] = [ws for ws in _ws_connections[municipio_id] if ws != websocket]


def _obtener_datos_realtime(municipio_id: int) -> dict[str, Any]:
    """
    Obtener datos en tiempo real para el WebSocket.
    Lee estado actual de la red desde la BD.
    """
    db = SessionLocal()
    try:
        # Comandos pendientes
        comandos_pendientes = (
            db.execute(
                text("""
                SELECT COUNT(*) FROM comandos_scada
                WHERE municipio_id = :mun AND estado IN ('pendiente_simulacion', 'simulacion_exitosa')
            """),
                {"mun": municipio_id},
            ).scalar()
            or 0
        )

        # Alertas activas
        alertas_activas = 0
        tabla_alertas = db.execute(
            text("""
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_schema = 'public' AND table_name = 'alertas_anomalia'
                )
            """)
        ).scalar()

        if tabla_alertas:
            alertas_activas = (
                db.execute(
                    text("""
                    SELECT COUNT(*) FROM alertas_anomalia
                    WHERE municipio_id = :mun AND atendida = FALSE
                """),
                    {"mun": municipio_id},
                ).scalar()
                or 0
            )

        # Último comando ejecutado
        ultimo_cmd = db.execute(
            text("""
                SELECT valvula_id, estado_solicitado, ejecutado_en
                FROM comandos_scada
                WHERE municipio_id = :mun AND estado = 'ejecutado'
                ORDER BY ejecutado_en DESC LIMIT 1
            """),
            {"mun": municipio_id},
        ).fetchone()

        return {
            "tipo": "scada_update",
            "municipio_id": municipio_id,
            "timestamp": datetime.now().isoformat(),
            "comandos_pendientes": comandos_pendientes,
            "alertas_activas": alertas_activas,
            "ultimo_comando": {
                "valvula_id": ultimo_cmd[0],
                "estado": ultimo_cmd[1],
                "ejecutado_en": ultimo_cmd[2].isoformat() if ultimo_cmd[2] else None,
            }
            if ultimo_cmd
            else None,
        }

    except Exception as e:
        logger.error("SCADA WS: Error obteniendo datos RT: %s", e, exc_info=True)
        return {
            "tipo": "scada_error",
            "municipio_id": municipio_id,
            "error": str(e),
            "timestamp": datetime.now().isoformat(),
        }
    finally:
        db.close()
