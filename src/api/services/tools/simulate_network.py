# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tool ``simulate_network``: enqueues a read-only EPANET/WNTR simulation on a copy of the active model."""

from __future__ import annotations

from pydantic import Field, model_validator

from api.core.tool_session import organization_session
from api.services.regulatory import RegulatoryService
from api.services.tools.base import (
    PG_INT4_MAX,
    LaunchedTaskOutput,
    ToolDefinition,
    ToolInput,
)
from api.services.tools.provenance import (
    build_provenance,
    current_rules_version,
    hydraulic_engine_version,
    network_provenance_info,
)
from api.services.tools.task_dispatch import dispatch_idempotent_task

TOOL_NAME = "simulate_network"
TOOL_VERSION = "1.0.0"
CELERY_TASK = "api.tasks.tool_tasks.simulate_network"


class SimulateNetworkInput(ToolInput):
    """Input parameters for ``simulate_network``."""

    network_id: int = Field(..., ge=1, le=PG_INT4_MAX, description="Identificador de la red")
    hour: int = Field(default=12, ge=0, le=168, description="Hora objetivo de evaluación (0 a 168 h)")
    duration_hours: int = Field(default=24, ge=1, le=168, description="Duración total de simulación en horas (1 a 168)")
    min_pressure_mwc: float | None = Field(
        default=None,
        ge=0.0,
        le=200.0,
        description="Umbral opcional de presión mínima en mca; si falta se usa la regla vigente de la red",
    )
    retry: bool = Field(default=False, description="Si la tarea anterior falló, crea un nuevo intento")

    @model_validator(mode="after")
    def _check_hour_within_duration(self) -> SimulateNetworkInput:
        if self.hour > self.duration_hours:
            raise ValueError("hour debe ser menor o igual que duration_hours")
        return self


def _execute(inp: SimulateNetworkInput, organization_id: int) -> LaunchedTaskOutput:
    with organization_session(organization_id) as db:
        meta = network_provenance_info(db, inp.network_id, require_model=True)
        rules_ver = current_rules_version(db)
        threshold = inp.min_pressure_mwc
        if threshold is None:
            threshold = RegulatoryService(db).network_pressure_thresholds(inp.network_id)["minima"]["valor"]
        prov = build_provenance(
            tool_name=TOOL_NAME,
            tool_version=TOOL_VERSION,
            classification="simulado",
            engine_version=hydraulic_engine_version(),
            model_version_id=meta["model_version_id"],
            model_sha256=meta["model_sha256"],
            rules_version=rules_ver,
            is_demo_network=meta["is_demo"],
        )
        return dispatch_idempotent_task(
            db,
            tool_name=TOOL_NAME,
            tool_version=TOOL_VERSION,
            organization_id=organization_id,
            normalized_input=inp.model_dump(mode="json"),
            state={"min_pressure_mwc": float(threshold) if threshold is not None else None},
            celery_task=CELERY_TASK,
            kind="simulacion_herramienta",
            reference_id=inp.network_id,
            network_id=inp.network_id,
            task_kwargs={
                "network_id": inp.network_id,
                "hour": inp.hour,
                "duration_hours": inp.duration_hours,
                "min_pressure_mwc": inp.min_pressure_mwc,
            },
            retry=inp.retry,
            provenance=prov,
        )


DEFINITION = ToolDefinition(
    name=TOOL_NAME,
    title="Simular red hidráulica",
    description=(
        "Encola una simulación EPANET/WNTR de solo lectura sobre una copia temporal del modelo activo "
        "y devuelve un task_id para consultar con task_status. Presiones en mca. "
        "No guarda resultados en la base, no modifica el modelo activo y no estima pérdidas (IANC)."
    ),
    version=TOOL_VERSION,
    input_model=SimulateNetworkInput,
    output_model=LaunchedTaskOutput,
    scope="herramientas:calcular",
    level="A1",
    mode="tarea",
    read_only=True,
    requires_approval=False,
    celery_task=CELERY_TASK,
    execute=_execute,
)
