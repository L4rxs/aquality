# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Auxiliary tool ``task_status``: polls ``async_tasks`` under RLS and returns a typed summary."""

from __future__ import annotations

from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from api.core.tool_session import organization_session
from api.services.tools.base import Classification, ToolDefinition, ToolInput, ToolOutput, public_error
from api.services.tools.provenance import (
    SQL_ENGINE_VERSION,
    build_provenance,
    hydraulic_engine_version,
    model_version_of,
)

TOOL_NAME = "task_status"
TOOL_VERSION = "1.1.0"
MAX_SHUTDOWN_NODES = 20


class TaskStatusInput(ToolInput):
    """Input parameters for ``task_status``."""

    task_id: UUID = Field(..., description="Identificador UUID de la tarea asíncrona")


class NodePressureItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_id: str
    pressure_mwc: float


class SimulateNetworkSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["simulate_network"] = "simulate_network"
    network_id: int
    hour: int
    duration_hours: int
    total_nodes: int
    min_pressure_mwc: float | None
    mean_pressure_mwc: float | None
    max_pressure_mwc: float | None
    min_pressure_threshold_mwc: float | None
    nodes_below_min: int | None
    worst_nodes: list[NodePressureItem]


class ShutdownNodeItem(BaseModel):
    """Node whose service worsens with the shutdown; ``None`` in a pressure means "Sin datos"."""

    model_config = ConfigDict(extra="forbid")

    node_id: str
    status: str
    base_min_pressure_mwc: float | None
    shutdown_min_pressure_mwc: float | None = Field(
        description="Presión mínima con el cierre en mca; null = sin datos, porque el nodo se queda sin fuente"
    )
    worst_change_mwc: float | None = Field(description="Cambio más desfavorable en mca (negativo = la presión baja)")
    worst_hour: float | None
    supply_loss_hour: float | None = Field(
        description="Hora de la simulación desde la que el nodo no tiene ninguna fuente (0 = desde el cierre); "
        "null = siempre tiene"
    )


class AnalyzeShutdownSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["analyze_shutdown"] = "analyze_shutdown"
    pipe_id: str | None
    isolation_mode: str | None
    total_nodes: int
    min_pressure_threshold_mwc: float | None = Field(
        description="Presión mínima aplicada en mca; null = sin población registrada: affected_nodes solo cuenta "
        "los nodos sin servicio"
    )
    affected_nodes: int
    nodes_by_status: dict[str, int]
    unserved_demand_ls: float | None
    worst_change_mwc: float | None = Field(
        description="Mayor caída en mca (negativa = la presión baja) entre los nodos que conservan una fuente; "
        "null = sin datos"
    )
    emptied_tanks: list[str] = Field(description="Tanques que se vacían por el cierre")
    worst_nodes: list[ShutdownNodeItem]


class ConfidenceUncertaintyItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_id: str
    p05_mwc: float
    p95_mwc: float
    reference_mwc: float
    band_width_mwc: float


class ComputeConfidenceBandSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["compute_confidence_band"] = "compute_confidence_band"
    network_id: int
    reference_hour: int
    samples_requested: int
    samples_completed: int
    samples_failed: int
    nodes_with_band: int
    min_band_width_mwc: float | None
    mean_band_width_mwc: float | None
    max_band_width_mwc: float | None
    highest_uncertainty_nodes: list[ConfidenceUncertaintyItem]


class GenericTaskSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["generic"] = "generic"
    message: str


TaskSummary = Annotated[
    SimulateNetworkSummary | AnalyzeShutdownSummary | ComputeConfidenceBandSummary | GenericTaskSummary,
    Field(discriminator="kind"),
]


class TaskStatusOutput(ToolOutput):
    """Typed status and compact summary for a tracked asynchronous task."""

    task_id: str
    status: str
    attempts: int
    source_tool: str | None = None
    summary: TaskSummary | None = None
    error: str | None = None


def _float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value), 3)
    except TypeError, ValueError:
        return None


def _int_or_none(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except TypeError, ValueError:
        return None


def _map_summary(
    task_name: str | None, result: Any
) -> tuple[str | None, TaskSummary | None, Classification, str, dict[str, Any]]:
    meta: dict[str, Any] = {}
    if not isinstance(result, dict):
        return None, None, "importado", SQL_ENGINE_VERSION, meta

    if task_name == "api.tasks.tool_tasks.simulate_network" or result.get("tool_name") == "simulate_network":
        meta = {
            "model_version_id": result.get("model_version_id"),
            "model_sha256": result.get("model_sha256"),
            "is_demo_network": result.get("is_demo_network"),
        }
        summary: TaskSummary = SimulateNetworkSummary(
            network_id=int(result["network_id"]),
            hour=int(result["hour"]),
            duration_hours=int(result["duration_hours"]),
            total_nodes=int(result["total_nodes"]),
            min_pressure_mwc=_float_or_none(result.get("min_pressure_mwc")),
            mean_pressure_mwc=_float_or_none(result.get("mean_pressure_mwc")),
            max_pressure_mwc=_float_or_none(result.get("max_pressure_mwc")),
            min_pressure_threshold_mwc=_float_or_none(result.get("min_pressure_threshold_mwc")),
            nodes_below_min=_int_or_none(result.get("nodes_below_min")),
            worst_nodes=[
                NodePressureItem(node_id=str(n["node_id"]), pressure_mwc=float(n["pressure_mwc"]))
                for n in (result.get("worst_nodes") or [])[:10]
            ],
        )
        return "simulate_network", summary, "simulado", hydraulic_engine_version(), meta

    if (
        task_name == "api.tasks.tool_tasks.compute_confidence_band"
        or result.get("tool_name") == "compute_confidence_band"
    ):
        meta = {
            "model_version_id": result.get("model_version_id"),
            "model_sha256": result.get("model_sha256"),
            "is_demo_network": result.get("is_demo_network"),
        }
        summary = ComputeConfidenceBandSummary(
            network_id=int(result["network_id"]),
            reference_hour=int(result["reference_hour"]),
            samples_requested=int(result["samples_requested"]),
            samples_completed=int(result["samples_completed"]),
            samples_failed=int(result["samples_failed"]),
            nodes_with_band=int(result["nodes_with_band"]),
            min_band_width_mwc=_float_or_none(result.get("min_band_width_mwc")),
            mean_band_width_mwc=_float_or_none(result.get("mean_band_width_mwc")),
            max_band_width_mwc=_float_or_none(result.get("max_band_width_mwc")),
            highest_uncertainty_nodes=[
                ConfidenceUncertaintyItem(
                    node_id=str(n["node_id"]),
                    p05_mwc=float(n["p05_mwc"]),
                    p95_mwc=float(n["p95_mwc"]),
                    reference_mwc=float(n["reference_mwc"]),
                    band_width_mwc=float(n["band_width_mwc"]),
                )
                for n in (result.get("highest_uncertainty_nodes") or [])[:10]
            ],
        )
        return "compute_confidence_band", summary, "estimado", hydraulic_engine_version(), meta

    if task_name == "api.tasks.scenarios.analyze_shutdown":
        totals = result["resumen"]
        # Nodes without service first; then, from the largest drop to the smallest. By drop and not by "afectado":
        # without a minimum pressure (network without population) nobody counts as affected and the drops remain.
        worst = sorted(
            (n for n in result["nodos"] if n["estado"] == "sin_servicio" or (n["delta_peor_mca"] or 0.0) < 0),
            key=lambda n: (n["estado"] != "sin_servicio", n["delta_peor_mca"] or 0.0, n["id"]),
        )
        meta = {"model_sha256": result.get("modelo_sha256")}
        summary = AnalyzeShutdownSummary(
            pipe_id=str(result["tuberia_id"]),
            isolation_mode=result["aislamiento"]["modo"],
            total_nodes=int(totals["total_nodos"]),
            min_pressure_threshold_mwc=_float_or_none(result["presion_minima_mca"]),
            affected_nodes=int(totals["afectados"]),
            nodes_by_status=totals["por_estado"],
            unserved_demand_ls=_float_or_none(totals["demanda_sin_servicio_ls"]),
            worst_change_mwc=_float_or_none(totals["caida_maxima_mca"]),
            emptied_tanks=[str(t["id"]) for t in totals.get("tanques_agotados") or []],
            worst_nodes=[
                ShutdownNodeItem(
                    node_id=str(n["id"]),
                    status=n["estado"],
                    base_min_pressure_mwc=_float_or_none(n["presion_base_min_mca"]),
                    shutdown_min_pressure_mwc=_float_or_none(n["presion_cierre_min_mca"]),
                    worst_change_mwc=_float_or_none(n["delta_peor_mca"]),
                    worst_hour=_float_or_none(n["hora_peor_h"]),
                    # Absent in the analyses stored before the field existed
                    supply_loss_hour=_float_or_none(n.get("hora_sin_suministro_h")),
                )
                for n in worst[:MAX_SHUTDOWN_NODES]
            ],
        )
        return "analyze_shutdown", summary, "simulado", hydraulic_engine_version(), meta

    return (
        task_name,
        GenericTaskSummary(message="Tarea completada sin resumen estructurado específico."),
        "importado",
        SQL_ENGINE_VERSION,
        meta,
    )


def _execute(inp: TaskStatusInput, organization_id: int) -> TaskStatusOutput:
    tid = str(inp.task_id)
    with organization_session(organization_id) as db:
        row = (
            db.execute(
                text("""
                SELECT t.status, t.result, t.error, t.attempts, t.task_name, t.updated_at,
                       t.network_id, n.is_demo
                  FROM async_tasks t
                  LEFT JOIN networks n ON n.id = t.network_id
                 WHERE t.id = :id
            """),
                {"id": tid},
            )
            .mappings()
            .first()
        )
        if row is None:
            # Under RLS, a task from another organization is indistinguishable from a pending/unknown one
            prov = build_provenance(
                tool_name=TOOL_NAME,
                tool_version=TOOL_VERSION,
                classification="sin_datos",
                engine_version=SQL_ENGINE_VERSION,
                note="Sin registro visible para esta organización; puede estar pendiente o no existir.",
            )
            return TaskStatusOutput(
                task_id=tid,
                status="PENDING",
                attempts=0,
                source_tool=None,
                summary=None,
                error=None,
                provenance=prov,
            )

        status = str(row["status"])
        task_name = str(row["task_name"]) if row["task_name"] is not None else None
        source_tool: str | None = None
        summary: TaskSummary | None = None
        classification: Classification = "importado"
        engine_ver = SQL_ENGINE_VERSION
        meta: dict[str, Any] = {}

        if status == "COMPLETED" and row["result"] is not None:
            source_tool, summary, classification, engine_ver, meta = _map_summary(task_name, row["result"])
        elif task_name == "api.tasks.tool_tasks.simulate_network":
            source_tool, classification, engine_ver = "simulate_network", "simulado", hydraulic_engine_version()
        elif task_name == "api.tasks.tool_tasks.compute_confidence_band":
            source_tool, classification, engine_ver = "compute_confidence_band", "estimado", hydraulic_engine_version()
        elif task_name == "api.tasks.scenarios.analyze_shutdown":
            source_tool, classification, engine_ver = "analyze_shutdown", "simulado", hydraulic_engine_version()

        # Only the model that the task really used; never the network's current one, which may be another
        model_sha256 = meta.get("model_sha256")
        model_version_id = meta.get("model_version_id")
        if model_sha256 is not None and model_version_id is None:
            model_version_id = model_version_of(db, row["network_id"], model_sha256)
        note = None
        if summary is not None and classification in ("simulado", "estimado") and model_sha256 is None:
            note = "Sin datos de la versión del modelo: la tarea es anterior a que se guardara su huella."
        prov = build_provenance(
            tool_name=TOOL_NAME,
            tool_version=TOOL_VERSION,
            classification=classification if summary is not None else "sin_datos",
            engine_version=engine_ver,
            model_version_id=model_version_id,
            model_sha256=model_sha256,
            data_until=row["updated_at"],
            is_demo_network=row["is_demo"],
            note=note,
        )
        return TaskStatusOutput(
            task_id=tid,
            status=status,
            attempts=int(row["attempts"] or 0),
            source_tool=source_tool,
            summary=summary,
            error=public_error(str(row["error"])) if row["error"] else None,
            provenance=prov,
        )


DEFINITION = ToolDefinition(
    name=TOOL_NAME,
    title="Consultar estado de tarea asíncrona",
    description=(
        "Consulta el estado y progreso de una tarea lanzada por herramientas largas "
        "(simulate_network, analyze_shutdown, compute_confidence_band) dentro de la organización actual. "
        "Si terminó, devuelve un resumen tipado y acotado; nunca expone resultados crudos ni tareas de otras organizaciones."
    ),
    version=TOOL_VERSION,
    input_model=TaskStatusInput,
    output_model=TaskStatusOutput,
    scope="herramientas:leer",
    level="A0",
    mode="sincrona",
    read_only=True,
    requires_approval=False,
    execute=_execute,
)
