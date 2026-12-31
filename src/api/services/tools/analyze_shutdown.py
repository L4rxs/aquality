# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tool ``analyze_shutdown``: enqueues pipe shutdown analysis using the existing Celery task."""

from __future__ import annotations

from pydantic import Field
from sqlalchemy import text

from api.core.tool_session import organization_session
from api.services.regulatory import RegulatoryService
from api.services.tools.base import (
    PG_INT4_MAX,
    LaunchedTaskOutput,
    ToolDefinition,
    ToolError,
    ToolInput,
)
from api.services.tools.provenance import (
    build_provenance,
    current_rules_version,
    hydraulic_engine_version,
    network_provenance_info,
)
from api.services.tools.task_dispatch import dispatch_idempotent_task

TOOL_NAME = "analyze_shutdown"
TOOL_VERSION = "1.0.0"
CELERY_TASK = "api.tasks.scenarios.analyze_shutdown"


class AnalyzeShutdownInput(ToolInput):
    """Input parameters for ``analyze_shutdown``."""

    network_id: int = Field(..., ge=1, le=PG_INT4_MAX, description="Identificador de la red")
    pipe_id: str = Field(..., min_length=1, max_length=120, description="Identificador de la tubería a cerrar")
    retry: bool = Field(default=False, description="Si la tarea anterior falló, crea un nuevo intento")


def _execute(inp: AnalyzeShutdownInput, organization_id: int) -> LaunchedTaskOutput:
    with organization_session(organization_id) as db:
        meta = network_provenance_info(db, inp.network_id, require_model=True)
        pipe = db.execute(
            text("""
                SELECT COALESCE(type, 'pipe')
                  FROM pipes
                 WHERE network_id = :network AND id = :pipe_id AND is_active
            """),
            {"network": inp.network_id, "pipe_id": inp.pipe_id},
        ).first()
        if not pipe:
            raise ToolError("not_found", f"La tubería '{inp.pipe_id}' no existe en la red {inp.network_id}")
        if pipe[0] != "pipe":
            raise ToolError("invalid_arguments", f"'{inp.pipe_id}' no es una tubería ({pipe[0]})")

        rules_ver = current_rules_version(db)
        regulatory = RegulatoryService(db)
        minimum = regulatory.network_pressure_thresholds(inp.network_id)["minima"]["valor"]
        drop = regulatory.critical_drop()["valor"]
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
            state={
                "min_pressure_mwc": float(minimum) if minimum is not None else None,
                "critical_drop_mwc": float(drop) if drop is not None else None,
            },
            celery_task=CELERY_TASK,
            kind="cierre",
            reference_id=inp.network_id,
            network_id=inp.network_id,
            task_kwargs={"network_id": inp.network_id, "pipe_id": inp.pipe_id, "user_id": None},
            retry=inp.retry,
            provenance=prov,
        )


DEFINITION = ToolDefinition(
    name=TOOL_NAME,
    title="Analizar cierre de tubería",
    description=(
        "Encola el análisis hidráulico del cierre de una tubería sobre una copia del modelo activo "
        "y devuelve un task_id para consultar con task_status. Presiones y caídas en mca. "
        "No opera válvulas ni escribe órdenes en SCADA/OT."
    ),
    version=TOOL_VERSION,
    input_model=AnalyzeShutdownInput,
    output_model=LaunchedTaskOutput,
    scope="herramientas:calcular",
    level="A1",
    mode="tarea",
    read_only=True,
    requires_approval=False,
    celery_task=CELERY_TASK,
    execute=_execute,
)
