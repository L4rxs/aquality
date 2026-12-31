# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tool ``import_report``: reads a network import diagnostic report without exposing file names."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import Field

from api.core.errors import DomainError
from api.core.tool_session import organization_session
from api.services import network_registration
from api.services.tools.base import ToolDefinition, ToolError, ToolInput, ToolOutput
from api.services.tools.provenance import SQL_ENGINE_VERSION, build_provenance

TOOL_NAME = "import_report"
TOOL_VERSION = "1.0.0"
MAX_WARNINGS = 20


class ImportReportInput(ToolInput):
    """Input parameters for ``import_report``."""

    import_id: UUID = Field(..., description="Identificador UUID de la importación de red")


class ImportReportOutput(ToolOutput):
    """Diagnostic summary of a network import (never returns file names or coordinates)."""

    import_id: str
    status: str
    network_id: int | None
    decision_label: str | None
    progress_stage: str | None
    progress_pct: int | None
    element_counts: dict[str, int]
    warning_count: int
    warnings: list[str]
    candidate_crs: str | None
    error: str | None


def _extract_counts(report: dict[str, Any] | None) -> dict[str, int]:
    if not isinstance(report, dict):
        return {}
    raw = report.get("counts") or report.get("summary") or report.get("elements") or {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, int] = {}
    for k, v in raw.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out[str(k)] = int(v)
    return out


def _extract_warnings(report: dict[str, Any] | None) -> list[str]:
    if not isinstance(report, dict):
        return []
    raw = report.get("warnings") or report.get("notices") or []
    if not isinstance(raw, list):
        return []
    items: list[str] = []
    for entry in raw:
        if isinstance(entry, str):
            items.append(entry[:240])
        elif isinstance(entry, dict):
            msg = entry.get("message") or entry.get("detail") or entry.get("title") or entry.get("code")
            if msg:
                items.append(str(msg)[:240])
    return items


def _execute(inp: ImportReportInput, organization_id: int) -> ImportReportOutput:
    with organization_session(organization_id) as db:
        try:
            data = network_registration.get_import(db, str(inp.import_id))
        except DomainError as exc:
            raise ToolError("not_found" if exc.status == 404 else "domain_error", exc.detail) from exc

        decision = data.get("decision")
        decision_label: str | None = None
        if isinstance(decision, str):
            decision_label = decision
        elif isinstance(decision, dict):
            val = decision.get("status") or decision.get("decision") or decision.get("action")
            decision_label = str(val) if val is not None else None

        progress = data.get("progress")
        progress_stage: str | None = None
        progress_pct: int | None = None
        if isinstance(progress, dict):
            if progress.get("stage") is not None:
                progress_stage = str(progress["stage"])
            if progress.get("percentage") is not None:
                progress_pct = int(progress["percentage"])

        report = data.get("report") if isinstance(data.get("report"), dict) else None
        all_warnings = _extract_warnings(report)
        candidate_crs: str | None = None
        if report is not None:
            crs_obj = report.get("detected_crs") or report.get("crs") or report.get("source_crs")
            if isinstance(crs_obj, str):
                candidate_crs = crs_obj
            elif isinstance(crs_obj, dict) and crs_obj.get("code"):
                candidate_crs = str(crs_obj["code"])

        data_until: datetime | None = None
        raw_ts = data.get("analyzed_at") or data.get("created_at")
        if isinstance(raw_ts, str):
            try:
                data_until = datetime.fromisoformat(raw_ts)
            except ValueError:
                data_until = None

        prov = build_provenance(
            tool_name=TOOL_NAME,
            tool_version=TOOL_VERSION,
            classification="importado",
            engine_version=SQL_ENGINE_VERSION,
            data_until=data_until,
        )
        return ImportReportOutput(
            import_id=str(data["id"]),
            status=str(data["status"]),
            network_id=int(data["network_id"]) if data.get("network_id") is not None else None,
            decision_label=decision_label,
            progress_stage=progress_stage,
            progress_pct=progress_pct,
            element_counts=_extract_counts(report),
            warning_count=len(all_warnings),
            warnings=all_warnings[:MAX_WARNINGS],
            candidate_crs=candidate_crs,
            error=str(data["error"])[:300] if data.get("error") else None,
            provenance=prov,
        )


DEFINITION = ToolDefinition(
    name=TOOL_NAME,
    title="Consultar informe de importación de red",
    description=(
        "Devuelve el estado, decisión, progreso, conteos de elementos, avisos y sistema de coordenadas "
        "candidato de una importación de red. Nunca expone el nombre del archivo cargado ni coordenadas "
        "de elementos. Solo lectura."
    ),
    version=TOOL_VERSION,
    input_model=ImportReportInput,
    output_model=ImportReportOutput,
    scope="herramientas:leer",
    level="A0",
    mode="sincrona",
    read_only=True,
    requires_approval=False,
    execute=_execute,
)
