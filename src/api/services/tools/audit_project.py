# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tool ``audit_project``: read-only access to the latest (or specified) audit run of a project."""

from __future__ import annotations

from collections import Counter

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from api.core.errors import DomainError
from api.core.tool_session import organization_session
from api.services.audit import projects as audit_projects
from api.services.tools.base import PG_INT4_MAX, ToolDefinition, ToolError, ToolInput, ToolOutput
from api.services.tools.provenance import (
    build_provenance,
    hydraulic_engine_version,
    network_provenance_info,
)

TOOL_NAME = "audit_project"
TOOL_VERSION = "1.0.0"
MAX_FINDINGS = 20


class AuditProjectInput(ToolInput):
    """Input parameters for ``audit_project`` (read-only in E2)."""

    project_id: int = Field(..., ge=1, le=PG_INT4_MAX, description="Identificador del proyecto de auditoría")
    run_id: int | None = Field(
        default=None,
        ge=1,
        le=PG_INT4_MAX,
        description="Identificador de la corrida; si falta se consulta la más reciente",
    )
    severity: str | None = Field(
        default=None,
        pattern="^(incumple|advertencia|cumple)$",
        description="Filtro opcional por severidad",
    )
    scenario: str | None = Field(
        default=None,
        min_length=1,
        max_length=60,
        description="Filtro opcional por escenario",
    )


class AuditFindingItem(BaseModel):
    """Compact finding without coordinates or personal data."""

    model_config = ConfigDict(extra="forbid")

    scenario: str
    rule_code: str
    article: str | None
    severity: str
    element_type: str | None
    element_id: str | None
    value: float | None
    limit: float | None
    unit: str | None
    hour: float | None


class AuditProjectOutput(ToolOutput):
    """Read-only summary of an existing project audit run."""

    project_id: int
    run_id: int
    status: str
    verdict: str | None
    total_findings: int
    counts_by_severity: dict[str, int]
    counts_by_scenario: dict[str, int]
    findings: list[AuditFindingItem]
    is_signed: bool
    signature_hash: str | None


def _execute(inp: AuditProjectInput, organization_id: int) -> AuditProjectOutput:
    with organization_session(organization_id) as db:
        proj = (
            db.execute(
                text("SELECT id, target_network_id FROM audit_projects WHERE id = :pid"),
                {"pid": inp.project_id},
            )
            .mappings()
            .first()
        )
        if proj is None:
            raise ToolError("not_found", f"El proyecto de auditoría {inp.project_id} no existe en su organización")

        run_id = inp.run_id
        if run_id is None:
            latest = db.execute(
                text("SELECT id FROM audit_runs WHERE project_id = :pid ORDER BY id DESC LIMIT 1"),
                {"pid": inp.project_id},
            ).scalar()
            if latest is None:
                raise ToolError("not_found", f"El proyecto {inp.project_id} aún no tiene corridas de auditoría")
            run_id = int(latest)

        try:
            res = audit_projects.result(db, inp.project_id, run_id, inp.severity, inp.scenario)
        except DomainError as exc:
            raise ToolError("not_found" if exc.status == 404 else "domain_error", exc.detail) from exc

        raw_findings = res.get("findings") or []
        by_sev = Counter(str(f.get("severity") or "sin_dato") for f in raw_findings)
        by_scen = Counter(str(f.get("scenario") or "sin_dato") for f in raw_findings)

        mapped_findings = [
            AuditFindingItem(
                scenario=str(f.get("scenario") or ""),
                rule_code=str(f.get("rule_code") or ""),
                article=str(f["article"]) if f.get("article") is not None else None,
                severity=str(f.get("severity") or ""),
                element_type=str(f["element_type"]) if f.get("element_type") is not None else None,
                element_id=str(f["element_id"]) if f.get("element_id") is not None else None,
                value=float(f["value"]) if f.get("value") is not None else None,
                limit=float(f["limit"]) if f.get("limit") is not None else None,
                unit=str(f["unit"]) if f.get("unit") is not None else None,
                hour=float(f["hour"]) if f.get("hour") is not None else None,
            )
            for f in raw_findings[:MAX_FINDINGS]
        ]

        sig = res.get("signature")
        is_signed = bool(sig and sig.get("status") == "firmado")
        sig_hash = str(sig["signature_hash"]) if (sig and sig.get("signature_hash")) else None
        # Rules of the run (stored with its document), never the current ones
        rules_ver = str(sig["rules_version"]) if (sig and sig.get("rules_version")) else None

        net_meta = None
        if proj["target_network_id"] is not None:
            try:
                net_meta = network_provenance_info(db, int(proj["target_network_id"]), require_model=False)
            except ToolError:
                net_meta = None

        # The model that this run used, not the network's current one
        run_model = (
            db.execute(
                text("""
                SELECT r.model_version_id, mv.sha256
                  FROM audit_runs r LEFT JOIN model_versions mv ON mv.id = r.model_version_id
                 WHERE r.id = :run
            """),
                {"run": run_id},
            )
            .mappings()
            .one()
        )
        prov = build_provenance(
            tool_name=TOOL_NAME,
            tool_version=TOOL_VERSION,
            classification="simulado",
            engine_version=hydraulic_engine_version(),
            model_version_id=run_model["model_version_id"],
            model_sha256=run_model["sha256"],
            rules_version=rules_ver,
            is_demo_network=net_meta["is_demo"] if net_meta else None,
        )

        return AuditProjectOutput(
            project_id=inp.project_id,
            run_id=run_id,
            status=str(res.get("status") or ""),
            verdict=str(res["verdict"]) if res.get("verdict") is not None else None,
            total_findings=len(raw_findings),
            counts_by_severity=dict(sorted(by_sev.items())),
            counts_by_scenario=dict(sorted(by_scen.items())),
            findings=mapped_findings,
            is_signed=is_signed,
            signature_hash=sig_hash,
            provenance=prov,
        )


DEFINITION = ToolDefinition(
    name=TOOL_NAME,
    title="Consultar resultado de auditoría de proyecto",
    description=(
        "Lee el resultado y los primeros 20 hallazgos de una corrida de auditoría existente "
        "(por defecto la más reciente). No lanza nuevas auditorías ni crea documentos pendientes de firma; "
        "no devuelve coordenadas ni datos personales del firmante."
    ),
    version=TOOL_VERSION,
    input_model=AuditProjectInput,
    output_model=AuditProjectOutput,
    scope="herramientas:leer",
    level="A1",
    mode="sincrona",
    read_only=True,
    requires_approval=False,
    execute=_execute,
)
