# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tool ``compute_confidence_band``: enqueues read-only Monte Carlo confidence band calculation."""

from __future__ import annotations

from pydantic import Field
from sqlalchemy import text

from api.core.tool_session import organization_session
from api.services.agent_ledger import sha256_canonical
from api.services.confidence import MC_SAMPLES, MC_SAMPLES_MIN
from api.services.tools.base import (
    PG_INT4_MAX,
    LaunchedTaskOutput,
    ToolDefinition,
    ToolInput,
)
from api.services.tools.provenance import (
    build_provenance,
    hydraulic_engine_version,
    network_provenance_info,
)
from api.services.tools.task_dispatch import dispatch_idempotent_task

TOOL_NAME = "compute_confidence_band"
TOOL_VERSION = "1.0.0"
CELERY_TASK = "api.tasks.tool_tasks.compute_confidence_band"


class ComputeConfidenceBandInput(ToolInput):
    """Input parameters for ``compute_confidence_band``."""

    network_id: int = Field(..., ge=1, le=PG_INT4_MAX, description="Identificador de la red")
    target_hour: int | None = Field(
        default=None,
        ge=0,
        le=23,
        description="Hora objetivo del patrón (0 a 23); si falta se usa la hora pico de demanda",
    )
    samples: int = Field(
        default=MC_SAMPLES,
        ge=MC_SAMPLES_MIN,
        le=MC_SAMPLES,
        description=f"Cantidad de muestras Monte Carlo ({MC_SAMPLES_MIN} a {MC_SAMPLES})",
    )
    retry: bool = Field(default=False, description="Si la tarea anterior falló, crea un nuevo intento")


def _execute(inp: ComputeConfidenceBandInput, organization_id: int) -> LaunchedTaskOutput:
    with organization_session(organization_id) as db:
        meta = network_provenance_info(db, inp.network_id, require_model=True)
        # The demand variation of each node depends on its level, which changes with every field measurement
        levels = db.execute(
            text("SELECT node_id, level FROM node_confidence WHERE network_id = :r ORDER BY node_id"),
            {"r": inp.network_id},
        ).all()
        prov = build_provenance(
            tool_name=TOOL_NAME,
            tool_version=TOOL_VERSION,
            classification="estimado",
            engine_version=hydraulic_engine_version(),
            model_version_id=meta["model_version_id"],
            model_sha256=meta["model_sha256"],
            is_demo_network=meta["is_demo"],
            note="Banda de sensibilidad Monte Carlo sobre copia temporal; no guarda cambios ni es medición.",
        )
        return dispatch_idempotent_task(
            db,
            tool_name=TOOL_NAME,
            tool_version=TOOL_VERSION,
            organization_id=organization_id,
            normalized_input=inp.model_dump(mode="json"),
            state={"levels_sha256": sha256_canonical([[str(n), int(level)] for n, level in levels])},
            celery_task=CELERY_TASK,
            kind="confianza_herramienta",
            reference_id=inp.network_id,
            network_id=inp.network_id,
            task_kwargs={
                "network_id": inp.network_id,
                "target_hour": inp.target_hour,
                "samples": inp.samples,
            },
            retry=inp.retry,
            provenance=prov,
        )


DEFINITION = ToolDefinition(
    name=TOOL_NAME,
    title="Calcular banda de confianza Monte Carlo",
    description=(
        "Encola un cálculo Monte Carlo de solo lectura (percentiles p05–p95 en mca) sobre una copia "
        "temporal del modelo activo y devuelve un task_id para consultar con task_status. "
        "No guarda la banda en la base ni modifica el modelo."
    ),
    version=TOOL_VERSION,
    input_model=ComputeConfidenceBandInput,
    output_model=LaunchedTaskOutput,
    scope="herramientas:calcular",
    level="A1",
    mode="tarea",
    read_only=True,
    requires_approval=False,
    celery_task=CELERY_TASK,
    execute=_execute,
)
