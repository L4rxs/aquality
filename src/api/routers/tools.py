# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Thin router for the deterministic tools catalog and chained agent ledger (E2b, G-E2-06)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.schemas.tools import (
    AgentLedgerPage,
    AgentLedgerVerificationOut,
    ToolDetail,
)
from api.services import tools_catalog

router = APIRouter(tags=["Herramientas y registro de agentes"])

_CATALOG_ROLES = require_role(["admin", "ingeniero"])
_ADMIN_ONLY = require_role(["admin"])


@router.get("/tools", response_model=list[ToolDetail])
def list_tools(
    current_user: dict[str, Any] = Depends(_CATALOG_ROLES),
) -> list[dict[str, Any]]:
    """Lista las herramientas deterministas registradas con su versión, alcance, modo y esquemas."""
    return tools_catalog.list_tools()


@router.get("/tools/{name}", response_model=ToolDetail)
def get_tool(
    name: str,
    current_user: dict[str, Any] = Depends(_CATALOG_ROLES),
) -> dict[str, Any]:
    """Devuelve el detalle y los esquemas JSON de una herramienta registrada."""
    return tools_catalog.get_tool_detail(name)


@router.get("/agent-ledger", response_model=AgentLedgerPage)
def list_agent_ledger(
    execution_id: str | None = Query(None, description="Filtrar por identificador UUID de ejecución"),
    tool_name: str | None = Query(None, description="Filtrar por nombre de herramienta"),
    event_type: str | None = Query(None, description="Filtrar por tipo de evento"),
    is_error: bool | None = Query(None, description="Filtrar por eventos con error"),
    from_date: datetime | None = Query(None, description="Fecha y hora inicial (ISO 8601)"),
    to_date: datetime | None = Query(None, description="Fecha y hora final (ISO 8601)"),
    limit: int = Query(50, ge=1, le=200, description="Cantidad máxima de eventos por página"),
    offset: int = Query(0, ge=0, description="Desplazamiento para paginación"),
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(_ADMIN_ONLY),
) -> dict[str, Any]:
    """Lista los eventos del registro encadenado de agentes de la organización del administrador."""
    return tools_catalog.list_agent_ledger_events(
        db,
        execution_id=execution_id,
        tool_name=tool_name,
        event_type=event_type,
        is_error=is_error,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset,
    )


@router.post("/agent-ledger/verify", response_model=AgentLedgerVerificationOut)
def verify_agent_ledger(
    current_user: dict[str, Any] = Depends(_ADMIN_ONLY),
) -> dict[str, Any]:
    """Verifica criptográficamente la cadena del registro de agentes solo para la organización del usuario."""
    return tools_catalog.verify_organization_ledger(int(current_user["organization_id"]))
