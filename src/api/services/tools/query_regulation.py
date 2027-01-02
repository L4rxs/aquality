# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tool ``query_regulation``: queries active regulatory rules by parameter (discriminated union v1)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from api.core.tool_session import organization_session
from api.services.regulatory import RegulatoryService, choose_rule
from api.services.tools.base import PG_INT4_MAX, ToolDefinition, ToolError, ToolInput, ToolOutput
from api.services.tools.provenance import SQL_ENGINE_VERSION, build_provenance, current_rules_version

TOOL_NAME = "query_regulation"
TOOL_VERSION = "1.0.1"


class ParameterRegulationQuery(BaseModel):
    """First variant of the discriminated union (E5 will add regulation/article variants)."""

    model_config = ConfigDict(extra="forbid")

    query_type: Literal["parameter"] = "parameter"
    parameter: str = Field(..., min_length=1, max_length=80, description="Parámetro normativo (ej. presion, velocidad)")
    population: int | None = Field(default=None, ge=0, le=PG_INT4_MAX, description="Población de diseño o servida")
    scenario: str = Field(
        default="qmh", min_length=1, max_length=40, description="Escenario hidráulico (ej. qmh, estatica, operacion)"
    )
    zone: str | None = Field(default=None, max_length=40, description="Zona opcional (urbana/rural)")
    altitude_masl: float | None = Field(default=None, ge=0.0, le=6000.0, description="Altitud opcional en m s. n. m.")


class QueryRegulationInput(ToolInput):
    """Input envelope carrying a discriminated query variant so E5 can extend it cleanly."""

    query: ParameterRegulationQuery


class QueryRegulationOutput(ToolOutput):
    """Selected active regulatory rule for the requested parameter and scenario."""

    query_type: Literal["parameter"] = "parameter"
    found: bool
    rule_code: str | None = None
    rule_title: str | None = None
    parameter: str
    scenario: str
    min_value: float | None = None
    max_value: float | None = None
    unit: str | None = None
    article: str | None = None
    regulation_reference: str | None = None
    confirmation_status: str | None = None
    source_type: str | None = None
    note: str | None = None


def _execute(inp: QueryRegulationInput, organization_id: int) -> QueryRegulationOutput:
    q = inp.query
    with organization_session(organization_id) as db:
        svc = RegulatoryService(db)
        rules = svc.rules()
        rules_ver = current_rules_version(db)
        if not rules_ver:
            raise ToolError("no_rules", "No hay reglas normativas cargadas en el sistema")

        chosen = choose_rule(
            rules,
            q.parameter,
            q.scenario,
            population=q.population,
            zone=q.zone,
            altitude=q.altitude_masl,
        )
        prov = build_provenance(
            tool_name=TOOL_NAME,
            tool_version=TOOL_VERSION,
            classification="importado",
            engine_version=SQL_ENGINE_VERSION,
            rules_version=rules_ver,
        )
        if chosen is None:
            return QueryRegulationOutput(
                found=False,
                parameter=q.parameter,
                scenario=q.scenario,
                note="Sin datos: no existe una regla activa para el parámetro, escenario y condiciones indicadas.",
                provenance=prov,
            )

        return QueryRegulationOutput(
            found=True,
            rule_code=str(chosen["codigo"]),
            rule_title=str(chosen["nombre"]) if chosen.get("nombre") is not None else None,
            parameter=q.parameter,
            scenario=q.scenario,
            min_value=float(chosen["valor_min"]) if chosen.get("valor_min") is not None else None,
            max_value=float(chosen["valor_max"]) if chosen.get("valor_max") is not None else None,
            unit=str(chosen["unidad"]) if chosen.get("unidad") is not None else None,
            article=str(chosen["articulo"]) if chosen.get("articulo") is not None else None,
            regulation_reference=str(chosen["norma_referencia"])
            if chosen.get("norma_referencia") is not None
            else None,
            confirmation_status=str(chosen["estado_confirmacion"])
            if chosen.get("estado_confirmacion") is not None
            else None,
            source_type=str(chosen["tipo_fuente"]) if chosen.get("tipo_fuente") is not None else None,
            note=str(chosen["nota"]) if chosen.get("nota") is not None else None,
            provenance=prov,
        )


DEFINITION = ToolDefinition(
    name=TOOL_NAME,
    title="Consultar regla normativa vigente",
    description=(
        "Consulta la regla activa más estricta aplicable a un parámetro y escenario normativo "
        "desde RegulatoryService (Res. 0330/2017, Res. 0799/2021 y criterios técnicos). "
        "Si no aplica ninguna regla devuelve found=false sin inventar umbrales. No modifica reglas."
    ),
    version=TOOL_VERSION,
    input_model=QueryRegulationInput,
    output_model=QueryRegulationOutput,
    scope="herramientas:leer",
    level="A0",
    mode="sincrona",
    read_only=True,
    requires_approval=False,
    execute=_execute,
)
