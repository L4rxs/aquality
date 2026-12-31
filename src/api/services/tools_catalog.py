# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Service layer for the tools catalog and agent ledger HTTP endpoints (E2b, G-E2-06)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.core.tool_session import ledger_system_session
from api.services import agent_ledger
from api.services.tools import registry


def list_tools() -> list[dict[str, Any]]:
    """Returns all registered tools with their metadata and input/output JSON Schemas."""
    items: list[dict[str, Any]] = []
    for definition in registry.all():
        entry = definition.catalog_entry()
        entry["input_schema"] = definition.input_model.model_json_schema()
        entry["output_schema"] = definition.output_model.model_json_schema()
        items.append(entry)
    return items


def get_tool_detail(name: str) -> dict[str, Any]:
    """Returns one registered tool with its JSON Schemas, or raises 404."""
    try:
        definition = registry.get(name)
    except KeyError as exc:
        raise DomainError(404, f"Herramienta no registrada: '{name}'") from exc
    entry = definition.catalog_entry()
    entry["input_schema"] = definition.input_model.model_json_schema()
    entry["output_schema"] = definition.output_model.model_json_schema()
    return entry


def list_agent_ledger_events(
    db: Session,
    *,
    execution_id: str | None = None,
    tool_name: str | None = None,
    event_type: str | None = None,
    is_error: bool | None = None,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Lists ``agent_ledger`` rows under the caller's RLS session with filters and pagination."""
    clauses: list[str] = []
    params: dict[str, Any] = {"limit": int(limit), "offset": int(offset)}

    if execution_id is not None:
        try:
            params["execution_id"] = str(uuid.UUID(execution_id.strip()))
        except ValueError as exc:
            raise DomainError(400, "El parámetro 'execution_id' debe ser un UUID válido.") from exc
        clauses.append("execution_id = CAST(:execution_id AS uuid)")

    if tool_name is not None and tool_name.strip():
        params["tool_name"] = tool_name.strip()
        clauses.append("tool_name = :tool_name")

    if event_type is not None and event_type.strip():
        cleaned = event_type.strip()
        if cleaned not in agent_ledger.VALID_EVENT_TYPES:
            raise DomainError(400, f"Tipo de evento no válido: '{cleaned}'.")
        params["event_type"] = cleaned
        clauses.append("event_type = :event_type")

    if is_error is not None:
        params["is_error"] = bool(is_error)
        clauses.append("is_error = :is_error")

    if from_date is not None:
        params["from_date"] = from_date
        clauses.append("created_at >= :from_date")

    if to_date is not None:
        params["to_date"] = to_date
        clauses.append("created_at <= :to_date")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    total = int(
        db.execute(
            text(f"SELECT COUNT(*) FROM agent_ledger {where_sql}"),
            params,
        ).scalar()
        or 0
    )

    rows = (
        db.execute(
            text(f"""
                SELECT id, chain_position, execution_id, event_type,
                       user_id, service_account_id, question_sha256,
                       tool_name, tool_version, idempotency_key,
                       input_sha256, output_sha256, is_error,
                       model_profile, rules_version, model_version_id,
                       approval, detail, created_at,
                       previous_fingerprint, row_fingerprint
                  FROM agent_ledger
                  {where_sql}
                 ORDER BY chain_position DESC, id DESC
                 LIMIT :limit OFFSET :offset
            """),
            params,
        )
        .mappings()
        .all()
    )

    items = [
        {
            "id": int(r["id"]),
            "chain_position": int(r["chain_position"]),
            "execution_id": str(r["execution_id"]),
            "event_type": str(r["event_type"]),
            "user_id": int(r["user_id"]) if r["user_id"] is not None else None,
            "service_account_id": int(r["service_account_id"]) if r["service_account_id"] is not None else None,
            "question_sha256": r["question_sha256"],
            "tool_name": r["tool_name"],
            "tool_version": r["tool_version"],
            "idempotency_key": r["idempotency_key"],
            "input_sha256": r["input_sha256"],
            "output_sha256": r["output_sha256"],
            "is_error": bool(r["is_error"]),
            "model_profile": r["model_profile"],
            "rules_version": r["rules_version"],
            "model_version_id": int(r["model_version_id"]) if r["model_version_id"] is not None else None,
            "approval": r["approval"],
            "detail": r["detail"] if r["detail"] is not None else {},
            "created_at": r["created_at"],
            "previous_fingerprint": str(r["previous_fingerprint"]),
            "row_fingerprint": str(r["row_fingerprint"]),
        }
        for r in rows
    ]

    return {
        "items": items,
        "total": total,
        "limit": int(limit),
        "offset": int(offset),
    }


def verify_organization_ledger(organization_id: int) -> dict[str, Any]:
    """Verifies ``agent_ledger`` strictly for the caller's own organization using a system session."""
    org_id = int(organization_id)
    with ledger_system_session() as db:
        report = agent_ledger.verify(db, organization_id=org_id)

    head = report.heads.get(org_id)
    return {
        "organization_id": org_id,
        "rows": report.total_rows,
        "ok": report.ok,
        "issues": [
            {
                "chain_position": issue.chain_position,
                "row_id": issue.row_id,
                "problem": issue.problem,
            }
            for issue in report.issues
        ],
        "head_position": int(head["last_position"]) if head is not None else None,
        "head_fingerprint": str(head["last_fingerprint"]) if head is not None else None,
        "verified_at": datetime.now(UTC),
    }
