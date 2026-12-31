# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tool ``compute_ipuf_balance``: reads current aggregate IPUF balances without inventing formulas."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from api.core.errors import DomainError
from api.core.tool_session import organization_session
from api.services.analytics import ipuf_balance
from api.services.tools.base import PG_INT4_MAX, ToolDefinition, ToolError, ToolInput, ToolOutput
from api.services.tools.provenance import SQL_ENGINE_VERSION, build_provenance, network_provenance_info

TOOL_NAME = "compute_ipuf_balance"
TOOL_VERSION = "1.0.0"
MAX_BALANCES = 36


class ComputeIpufBalanceInput(ToolInput):
    """Input parameters for ``compute_ipuf_balance`` (read-only over current balances)."""

    network_id: int = Field(..., ge=1, le=PG_INT4_MAX, description="Identificador de la red")
    period_start: date | None = Field(default=None, description="Inicio opcional del rango de periodos (YYYY-MM-DD)")
    period_end: date | None = Field(default=None, description="Fin opcional del rango de periodos (YYYY-MM-DD)")
    sector_id: int | None = Field(
        default=None, ge=1, le=PG_INT4_MAX, description="Filtro opcional por sector hidráulico"
    )

    @model_validator(mode="after")
    def _check_dates(self) -> ComputeIpufBalanceInput:
        if self.period_start is not None and self.period_end is not None and self.period_end < self.period_start:
            raise ValueError("period_end debe ser igual o posterior a period_start")
        return self


class IpufBalanceItem(BaseModel):
    """Current aggregate IPUF balance entry (no subscriber PII, never model-derived NRW)."""

    model_config = ConfigDict(extra="forbid")

    balance_id: int
    sector_id: int | None
    sector_label: str | None
    period_start: date
    period_end: date
    inflow_m3: float
    inflow_source: str
    billed_m3: float
    billed_subscribers: int
    ipuf: float | None
    formula_version: str | None
    message: str


class ComputeIpufBalanceOutput(ToolOutput):
    """List of current aggregate IPUF balance records for the network."""

    network_id: int
    total_records: int
    ipuf: float | None = None
    formula_version: str | None = None
    formula_message: str
    balances: list[IpufBalanceItem]


def _execute(inp: ComputeIpufBalanceInput, organization_id: int) -> ComputeIpufBalanceOutput:
    with organization_session(organization_id) as db:
        meta = network_provenance_info(db, inp.network_id, require_model=False)
        try:
            rows = ipuf_balance.query(
                db,
                inp.network_id,
                period_start=inp.period_start,
                period_end=inp.period_end,
                sector_id=inp.sector_id,
                include_replaced=False,
            )
        except DomainError as exc:
            raise ToolError("not_found" if exc.status == 404 else "domain_error", exc.detail) from exc

        latest_created: datetime | None = None
        items: list[IpufBalanceItem] = []
        for row in rows[:MAX_BALANCES]:
            created = row.get("created_at")
            if isinstance(created, datetime) and (latest_created is None or created > latest_created):
                latest_created = created
            items.append(
                IpufBalanceItem(
                    balance_id=int(row["id"]),
                    sector_id=int(row["sector_id"]) if row.get("sector_id") is not None else None,
                    sector_label=str(row["sector_name"]) if row.get("sector_name") is not None else None,
                    period_start=row["period_start"],
                    period_end=row["period_end"],
                    inflow_m3=float(row["inflow_m3"]),
                    inflow_source=str(row["inflow_source"]),
                    billed_m3=float(row["billed_m3"]),
                    billed_subscribers=int(row["billed_subscribers"]),
                    ipuf=None,
                    formula_version=None,
                    message=ipuf_balance.PENDING_FORMULA_MESSAGE,
                )
            )

        prov = build_provenance(
            tool_name=TOOL_NAME,
            tool_version=TOOL_VERSION,
            classification="importado" if rows else "sin_datos",
            engine_version=SQL_ENGINE_VERSION,
            model_version_id=meta["model_version_id"],
            model_sha256=meta["model_sha256"],
            data_until=latest_created,
            is_demo_network=meta["is_demo"],
            note=ipuf_balance.PENDING_FORMULA_MESSAGE,
        )
        return ComputeIpufBalanceOutput(
            network_id=inp.network_id,
            total_records=len(rows),
            ipuf=None,
            formula_version=None,
            formula_message=ipuf_balance.PENDING_FORMULA_MESSAGE,
            balances=items,
            provenance=prov,
        )


DEFINITION = ToolDefinition(
    name=TOOL_NAME,
    title="Consultar balance hídrico IPUF vigente",
    description=(
        "Lee los balances hídricos agregados vigentes (macromedición y facturación agregada por periodo). "
        "No guarda filas ni calcula IANC a partir del modelo hidráulico. Mientras la fórmula oficial CRA "
        "no esté confirmada, devuelve ipuf=null con el aviso explícito."
    ),
    version=TOOL_VERSION,
    input_model=ComputeIpufBalanceInput,
    output_model=ComputeIpufBalanceOutput,
    scope="herramientas:leer",
    level="A1",
    mode="sincrona",
    read_only=True,
    requires_approval=False,
    execute=_execute,
)
