# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tool ``suggest_field_visits``: prioritizes nodes for field visits without exposing coordinates."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from api.core.errors import DomainError
from api.core.tool_session import organization_session
from api.services import visits
from api.services.tools.base import PG_INT4_MAX, ToolDefinition, ToolError, ToolInput, ToolOutput
from api.services.tools.provenance import SQL_ENGINE_VERSION, build_provenance, network_provenance_info

TOOL_NAME = "suggest_field_visits"
TOOL_VERSION = "1.1.0"


class SuggestFieldVisitsInput(ToolInput):
    """Input parameters for ``suggest_field_visits``."""

    network_id: int = Field(..., ge=1, le=PG_INT4_MAX, description="Identificador de la red")
    limit: int = Field(default=10, ge=1, le=50, description="Máximo de nodos sugeridos (1 a 50)")


class VisitReasonItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str
    detail: str
    weight: float | None = None


class VisitSuggestionItem(BaseModel):
    """Suggested node for field validation (explicitly omits lat/lon coordinates)."""

    model_config = ConfigDict(extra="forbid")

    node_id: str
    score: float
    # None: "Sin datos" (the network has no confidence levels yet, e.g. a node that only comes from a shutdown)
    level: int | str | None
    reasons: list[VisitReasonItem]


class SuggestFieldVisitsOutput(ToolOutput):
    """Ranked list of field visit suggestions for a network."""

    network_id: int
    candidates: int
    nodes_with_band: int
    grouped: int
    criterion: str
    suggestions: list[VisitSuggestionItem]


def _map_reason(raw: object) -> VisitReasonItem:
    if isinstance(raw, dict):
        cat = str(raw.get("tipo") or raw.get("category") or raw.get("fuente") or "evidencia")
        det = str(raw.get("texto") or raw.get("detail") or raw.get("motivo") or raw.get("descripcion") or cat)[:240]
        w = raw.get("puntos") if raw.get("puntos") is not None else raw.get("weight")
        return VisitReasonItem(category=cat, detail=det, weight=float(w) if w is not None else None)
    return VisitReasonItem(category="evidencia", detail=str(raw)[:240])


def _execute(inp: SuggestFieldVisitsInput, organization_id: int) -> SuggestFieldVisitsOutput:
    with organization_session(organization_id) as db:
        meta = network_provenance_info(db, inp.network_id, require_model=False)
        try:
            data = visits.suggest(db, inp.network_id, limit=inp.limit)
        except DomainError as exc:
            raise ToolError("not_found" if exc.status == 404 else "domain_error", exc.detail) from exc

        suggestions = [
            VisitSuggestionItem(
                node_id=str(item["node_id"]),
                score=float(item["score"]),
                level=item["level"],
                reasons=[_map_reason(r) for r in (item.get("reasons") or [])[:10]],
            )
            for item in (data.get("suggestions") or [])[: inp.limit]
        ]

        prov = build_provenance(
            tool_name=TOOL_NAME,
            tool_version=TOOL_VERSION,
            classification="estimado",
            engine_version=SQL_ENGINE_VERSION,
            model_version_id=meta["model_version_id"],
            model_sha256=meta["model_sha256"],
            is_demo_network=meta["is_demo"],
        )
        return SuggestFieldVisitsOutput(
            network_id=int(data["network_id"]),
            candidates=int(data["candidates"]),
            nodes_with_band=int(data["nodes_with_band"]),
            grouped=int(data.get("grouped") or 0),
            criterion=str(data["criterion"]),
            suggestions=suggestions,
            provenance=prov,
        )


DEFINITION = ToolDefinition(
    name=TOOL_NAME,
    title="Sugerir puntos para visitas de campo",
    description=(
        "Prioriza nodos candidatos para medición en campo según confianza del modelo, hallazgos de auditoría, "
        "alertas vigentes y cierres recientes. No devuelve coordenadas ni crea planes de visita."
    ),
    version=TOOL_VERSION,
    input_model=SuggestFieldVisitsInput,
    output_model=SuggestFieldVisitsOutput,
    scope="herramientas:leer",
    level="A1",
    mode="sincrona",
    read_only=True,
    requires_approval=False,
    execute=_execute,
)
