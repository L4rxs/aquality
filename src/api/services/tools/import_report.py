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
from api.services.tools.base import ToolDefinition, ToolError, ToolInput, ToolOutput, public_error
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
    progress_stage: str | None
    progress_pct: int | None
    element_counts: dict[str, int]
    warning_count: int
    warnings: list[str]
    crs_status: str | None
    detected_crs: str | None
    crs_candidates: list[str]
    is_suitable: bool | None
    error: str | None


def _extract_counts(report: dict[str, Any]) -> dict[str, int]:
    elements = report.get("elements") or {}
    return {str(k): v for k, v in elements.items() if isinstance(v, int) and not isinstance(v, bool)}


def _extract_warnings(report: dict[str, Any]) -> list[str]:
    """Messages of the diagnosis and of what the import does not support (never the examples)."""
    items = [str(p["message"]) for p in (report.get("diagnosis") or {}).get("problems") or []]
    items += [f"{u['element']}: {u['detail']}" for u in report.get("unsupported") or []]
    return [item[:240] for item in items]


def _execute(inp: ImportReportInput, organization_id: int) -> ImportReportOutput:
    with organization_session(organization_id) as db:
        try:
            data = network_registration.get_import(db, str(inp.import_id))
        except DomainError as exc:
            raise ToolError("not_found" if exc.status == 404 else "domain_error", exc.detail) from exc

        progress = data.get("progress")
        progress_stage: str | None = None
        progress_pct: int | None = None
        if isinstance(progress, dict):
            if progress.get("stage") is not None:
                progress_stage = str(progress["stage"])
            if progress.get("percentage") is not None:
                progress_pct = int(progress["percentage"])

        report = data["report"] or {}
        all_warnings = _extract_warnings(report)
        coordinates = report.get("coordinates") or {}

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
            progress_stage=progress_stage,
            progress_pct=progress_pct,
            element_counts=_extract_counts(report),
            warning_count=len(all_warnings),
            warnings=all_warnings[:MAX_WARNINGS],
            crs_status=coordinates.get("status"),
            detected_crs=coordinates.get("detected_crs"),
            crs_candidates=[str(c["code"]) for c in coordinates.get("candidates") or []],
            is_suitable=report.get("is_suitable"),
            error=public_error(str(data["error"])) if data.get("error") else None,
            provenance=prov,
        )


DEFINITION = ToolDefinition(
    name=TOOL_NAME,
    title="Consultar informe de importación de red",
    description=(
        "Devuelve el estado, progreso, conteos de elementos, avisos y sistema de coordenadas "
        "detectado o candidato de una importación de red. Nunca expone el nombre del archivo cargado ni coordenadas "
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
