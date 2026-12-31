# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tool ``compare_field_data``: reads aggregate field-vs-model pressure validation metrics."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from api.core.tool_session import organization_session
from api.services import field_measurements
from api.services.tools.base import PG_INT4_MAX, ToolDefinition, ToolInput, ToolOutput
from api.services.tools.provenance import (
    SQL_ENGINE_VERSION,
    build_provenance,
    current_rules_version,
    network_provenance_info,
)

TOOL_NAME = "compare_field_data"
TOOL_VERSION = "1.0.0"


class CompareFieldDataInput(ToolInput):
    """Input parameters for ``compare_field_data``."""

    network_id: int = Field(..., ge=1, le=PG_INT4_MAX, description="Identificador de la red")


class CompareFieldDataOutput(ToolOutput):
    """Aggregate field measurement vs. model comparison metrics (in mwc)."""

    network_id: int
    measurements: int
    compared: int
    mae_mwc: float | None
    rmse_mwc: float | None
    bias_mwc: float | None
    measured_nodes: int
    total_nodes: int
    measured_nodes_pct: float
    by_type: dict[str, int]
    pct_within_warning: float | None
    pct_within_alarm: float | None
    since: datetime | None
    until: datetime | None


def _parse_iso(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        return datetime.fromisoformat(val)
    except ValueError:
        return None


def _execute(inp: CompareFieldDataInput, organization_id: int) -> CompareFieldDataOutput:
    with organization_session(organization_id) as db:
        meta = network_provenance_info(db, inp.network_id, require_model=False)
        rules_ver = current_rules_version(db)
        data = field_measurements.metrics(db, inp.network_id)

        since_dt = _parse_iso(data.get("since"))
        until_dt = _parse_iso(data.get("until"))

        prov = build_provenance(
            tool_name=TOOL_NAME,
            tool_version=TOOL_VERSION,
            classification="medido" if data["measurements"] else "sin_datos",
            engine_version=SQL_ENGINE_VERSION,
            model_version_id=meta["model_version_id"],
            model_sha256=meta["model_sha256"],
            rules_version=rules_ver,
            data_until=until_dt,
            is_demo_network=meta["is_demo"],
            note=None if data["measurements"] else "Sin datos: la red no tiene mediciones de campo.",
        )
        return CompareFieldDataOutput(
            network_id=int(data["network_id"]),
            measurements=int(data["measurements"]),
            compared=int(data["compared"]),
            mae_mwc=float(data["mae_mwc"]) if data.get("mae_mwc") is not None else None,
            rmse_mwc=float(data["rmse_mwc"]) if data.get("rmse_mwc") is not None else None,
            bias_mwc=float(data["bias_mwc"]) if data.get("bias_mwc") is not None else None,
            measured_nodes=int(data["measured_nodes"]),
            total_nodes=int(data["total_nodes"]),
            measured_nodes_pct=float(data["measured_nodes_percentage"]),
            by_type={str(k): int(v) for k, v in (data.get("by_type") or {}).items()},
            pct_within_warning=float(data["pct_within_warning"])
            if data.get("pct_within_warning") is not None
            else None,
            pct_within_alarm=float(data["pct_within_alarm"]) if data.get("pct_within_alarm") is not None else None,
            since=since_dt,
            until=until_dt,
            provenance=prov,
        )


DEFINITION = ToolDefinition(
    name=TOOL_NAME,
    title="Comparar mediciones de campo contra el modelo",
    description=(
        "Devuelve métricas agregadas de validación en campo (MAE, RMSE, sesgo en mca y cobertura de nodos) "
        "para una red. No devuelve datos de operadores de campo ni mediciones individuales."
    ),
    version=TOOL_VERSION,
    input_model=CompareFieldDataInput,
    output_model=CompareFieldDataOutput,
    scope="herramientas:leer",
    level="A1",
    mode="sincrona",
    read_only=True,
    requires_approval=False,
    execute=_execute,
)
