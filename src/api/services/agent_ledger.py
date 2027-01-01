# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Immutable, SHA-256 chained event ledger for agents and tools (E2a, REG).

Design invariants (``G-REG-01``..``G-REG-10``):

- **Own connection, committed immediately:** ``record_event`` opens its own dedicated session via
  ``organization_session(...)`` so the ledger entry does not depend on the caller's transaction.
- **Fail closed:** if writing or committing to ``agent_ledger`` fails for any reason,
  ``AgentLedgerWriteError`` is raised. Callers MUST NOT return a tool result when recording fails.
- **No raw text:** questions, inputs and outputs are stored exclusively as SHA-256 digests
  (``question_sha256``, ``input_sha256``, ``output_sha256``), never raw free text, because the
  table is append-only (Ley 1581 de 2012, derecho de supresión).
- **Tamper detection limit (``G-REG-09``):** hash chaining detects partial tampering, deletions
  and gaps, including changes made with ``session_replication_role = replica``. However, without
  an external anchor (``anchor``), a PostgreSQL superuser who controls the database could rewrite
  the entire chain from position 1 and recompute every hash undetected. Production deployments
  should export the daily anchor JSON to immutable object storage (S3 Object Lock COMPLIANCE /
  locked Azure Blob) or an offline backup outside the database host.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import uuid
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.tool_session import organization_session

logger = logging.getLogger(__name__)

# Valid stored event_type values (kept in Spanish per ADR 0018)
EVENT_QUESTION = "pregunta"
EVENT_TOOL_CALL = "llamada_herramienta"
EVENT_RESPONSE = "respuesta"
EVENT_APPROVAL = "aprobacion"
EVENT_REJECTION = "rechazo"
EVENT_ERROR = "error"

VALID_EVENT_TYPES = frozenset(
    {
        EVENT_QUESTION,
        EVENT_TOOL_CALL,
        EVENT_RESPONSE,
        EVENT_APPROVAL,
        EVENT_REJECTION,
        EVENT_ERROR,
    }
)

GENESIS_FINGERPRINT = "0" * 64
LOCK_TIMEOUT = "5s"


class AgentLedgerWriteError(RuntimeError):
    """Writing to ``agent_ledger`` failed; callers must fail closed and return no result."""


def canonical_json(data: Any) -> str:
    """Deterministic JSON canon matching ``api.services.signature._canon``."""
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def sha256_text(value: str) -> str:
    """Lowercase hexadecimal SHA-256 of UTF-8 text."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def sha256_canonical(data: Any) -> str:
    """SHA-256 of the canonical JSON serialization of ``data``."""
    return sha256_text(canonical_json(data))


def keyed_fingerprint(key: bytes, execution_id: uuid.UUID | str, free_text: str) -> str:
    """HMAC-SHA-256 of a question or an answer with the secret key of its session (ADR 0021).

    The key is deleted with the text, so nobody can check afterwards whether a phrase matches. Until E3a the salt was
    the ``execution_id``, which is in the same row: those fingerprints stay as they are, because the chain covers them.
    """
    if len(key) < 32:
        raise ValueError("La clave de la sesión debe tener al menos 32 bytes")
    normalized = " ".join(free_text.split())
    return hmac.new(key, f"{execution_id}|{normalized}".encode(), hashlib.sha256).hexdigest()


def question_fingerprint(key: bytes, execution_id: uuid.UUID | str, question_text: str) -> str:
    """Fingerprint of a question (``G-REG-03``); the raw text is never stored in the ledger."""
    return keyed_fingerprint(key, execution_id, question_text)


def _pg_number_text(value: int | float | Decimal) -> str:
    """PostgreSQL ``numeric`` never prints an exponent: ``1e-07`` is ``0.0000001`` in ``jsonb``."""
    if isinstance(value, float):
        value = Decimal(repr(value))
    if isinstance(value, Decimal):
        return format(value, "f")
    return json.dumps(value)


def pg_jsonb_text(value: Any) -> str:
    """Independent Python serializer matching PostgreSQL ``jsonb::text`` output.

    PostgreSQL orders JSONB object keys by UTF-8 byte length first and then lexicographically by
    UTF-8 bytes, using ``": "`` and ``", "`` separators.
    """
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float, Decimal)):
        return _pg_number_text(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, uuid.UUID):
        return json.dumps(str(value), ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(pg_jsonb_text(item) for item in value) + "]"
    if isinstance(value, Mapping):
        items = sorted(value.items(), key=lambda kv: (len(str(kv[0]).encode("utf-8")), str(kv[0]).encode("utf-8")))
        parts = [f"{json.dumps(str(k), ensure_ascii=False)}: {pg_jsonb_text(v)}" for k, v in items]
        return "{" + ", ".join(parts) + "}"
    return json.dumps(str(value), ensure_ascii=False)


def _utc_microseconds(ts: datetime | str) -> str:
    if isinstance(ts, str):
        return ts
    dt = ts.astimezone(UTC) if ts.tzinfo is not None else ts.replace(tzinfo=UTC)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def compute_row_fingerprint(row: Mapping[str, Any]) -> str:
    """Independently computes ``row_fingerprint`` in Python from a database row."""
    canon_obj = {
        "organization_id": int(row["organization_id"]),
        "chain_position": int(row["chain_position"]),
        "execution_id": str(row["execution_id"]),
        "event_type": row["event_type"],
        "user_id": int(row["user_id"]) if row["user_id"] is not None else None,
        "service_account_id": int(row["service_account_id"]) if row["service_account_id"] is not None else None,
        "question_sha256": row["question_sha256"],
        "tool_name": row["tool_name"],
        "tool_version": row["tool_version"],
        "idempotency_key": row["idempotency_key"],
        "input_sha256": row["input_sha256"],
        "output_sha256": row["output_sha256"],
        "is_error": bool(row["is_error"]),
        "model_profile": row["model_profile"],
        "rules_version": row["rules_version"],
        "model_version_id": int(row["model_version_id"]) if row["model_version_id"] is not None else None,
        "approval": row["approval"],
        "detail": row["detail"] if row["detail"] is not None else {},
        "created_at": _utc_microseconds(row["created_at"]),
    }
    payload = f"{row['previous_fingerprint']}|{pg_jsonb_text(canon_obj)}"
    return sha256_text(payload)


def record_event(
    *,
    organization_id: int,
    execution_id: uuid.UUID | str,
    event_type: str,
    user_id: int | None = None,
    service_account_id: int | None = None,
    question_sha256: str | None = None,
    tool_name: str | None = None,
    tool_version: str | None = None,
    idempotency_key: str | None = None,
    input_sha256: str | None = None,
    output_sha256: str | None = None,
    is_error: bool = False,
    model_profile: str | None = None,
    rules_version: str | None = None,
    model_version_id: int | None = None,
    approval: dict[str, Any] | None = None,
    detail: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Inserts one chained event on its own committed connection; fails closed on any error."""
    if event_type not in VALID_EVENT_TYPES:
        raise ValueError(f"Tipo de evento no válido para el registro de agentes: {event_type!r}")
    if user_id is None and service_account_id is None:
        raise ValueError("El evento del registro de agentes requiere user_id o service_account_id")

    exec_uuid = str(uuid.UUID(str(execution_id)))
    try:
        with organization_session(organization_id, user_id=user_id, service_account_id=service_account_id) as db:
            db.execute(text("SELECT set_config('lock_timeout', :t, TRUE)"), {"t": LOCK_TIMEOUT})
            row = (
                db.execute(
                    text("""
                    INSERT INTO agent_ledger (
                        organization_id, execution_id, event_type,
                        user_id, service_account_id, question_sha256,
                        tool_name, tool_version, idempotency_key,
                        input_sha256, output_sha256, is_error,
                        model_profile, rules_version, model_version_id,
                        approval, detail
                    )
                    VALUES (
                        :org_id, CAST(:exec_id AS uuid), :event_type,
                        :user_id, :sa_id, :q_sha,
                        :tool_name, :tool_version, :idem_key,
                        :in_sha, :out_sha, :is_error,
                        :model_profile, :rules_version, :model_version_id,
                        CAST(:approval AS JSONB), CAST(:detail AS JSONB)
                    )
                    RETURNING id, organization_id, chain_position, execution_id,
                              created_at, previous_fingerprint, row_fingerprint
                """),
                    {
                        "org_id": int(organization_id),
                        "exec_id": exec_uuid,
                        "event_type": event_type,
                        "user_id": user_id,
                        "sa_id": service_account_id,
                        "q_sha": question_sha256,
                        "tool_name": tool_name,
                        "tool_version": tool_version,
                        "idem_key": idempotency_key,
                        "in_sha": input_sha256,
                        "out_sha": output_sha256,
                        "is_error": bool(is_error),
                        "model_profile": model_profile,
                        "rules_version": rules_version,
                        "model_version_id": model_version_id,
                        "approval": json.dumps(approval, ensure_ascii=False, default=str)
                        if approval is not None
                        else None,
                        "detail": json.dumps(detail or {}, ensure_ascii=False, default=str),
                    },
                )
                .mappings()
                .one()
            )
            db.commit()
            return {
                "id": int(row["id"]),
                "organization_id": int(row["organization_id"]),
                "chain_position": int(row["chain_position"]),
                "execution_id": str(row["execution_id"]),
                "created_at": row["created_at"],
                "previous_fingerprint": row["previous_fingerprint"],
                "row_fingerprint": row["row_fingerprint"],
            }
    except Exception as exc:
        # Neither the message nor the log carry the statement's parameters (they could hold personal data)
        logger.error(
            "Error al escribir en agent_ledger (org=%s, tipo=%s, herramienta=%s): %s",
            organization_id,
            event_type,
            tool_name,
            type(getattr(exc, "orig", None) or exc).__name__,
        )
        raise AgentLedgerWriteError("No se pudo registrar el evento en la bitácora de agentes") from exc


@dataclass(frozen=True)
class LedgerIssue:
    """Single integrity violation found during verification."""

    organization_id: int
    chain_position: int | None
    row_id: int | None
    problem: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "organization_id": self.organization_id,
            "chain_position": self.chain_position,
            "row_id": self.row_id,
            "problem": self.problem,
        }


@dataclass(frozen=True)
class VerificationReport:
    """Result of verifying ``agent_ledger`` across one or all organizations."""

    ok: bool
    checked_organizations: int
    total_rows: int
    heads: dict[int, dict[str, Any]] = field(default_factory=dict)
    issues: list[LedgerIssue] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "checked_organizations": self.checked_organizations,
            "total_rows": self.total_rows,
            "heads": {str(k): v for k, v in sorted(self.heads.items())},
            "issues": [i.as_dict() for i in self.issues],
        }


def _fetch_heads(db: Session, organization_id: int | None = None) -> dict[int, dict[str, Any]]:
    if organization_id is not None:
        rows = (
            db.execute(
                text("""
                SELECT organization_id, last_position, last_fingerprint, updated_at
                  FROM aq_agent_ledger_heads()
                 WHERE organization_id = :org
            """),
                {"org": int(organization_id)},
            )
            .mappings()
            .all()
        )
    else:
        rows = (
            db.execute(
                text("""
                SELECT organization_id, last_position, last_fingerprint, updated_at
                  FROM aq_agent_ledger_heads()
            """)
            )
            .mappings()
            .all()
        )
    return {
        int(r["organization_id"]): {
            "last_position": int(r["last_position"]),
            "last_fingerprint": str(r["last_fingerprint"]),
            "updated_at": _utc_microseconds(r["updated_at"]) if r["updated_at"] is not None else None,
        }
        for r in rows
    }


def export_anchor(db: Session, organization_id: int | None = None) -> dict[str, Any]:
    """Builds an external anchor JSON payload with the current head per organization."""
    heads = _fetch_heads(db, organization_id=organization_id)
    return {
        "version": 1,
        "generated_at": _utc_microseconds(datetime.now(UTC)),
        "organizations": {str(org_id): data for org_id, data in sorted(heads.items())},
    }


def verify(
    db: Session,
    *,
    organization_id: int | None = None,
    anchor: Mapping[str, Any] | None = None,
) -> VerificationReport:
    """Verifies ``agent_ledger`` end-to-end (sequence, links, Python SHA-256, DB hash, head, anchor).

    Must be called with a session that can read the target organizations (system mode or owner).
    """
    heads = _fetch_heads(db, organization_id=organization_id)
    where = "WHERE r.organization_id = :org" if organization_id is not None else ""
    params: dict[str, Any] = {"org": int(organization_id)} if organization_id is not None else {}
    rows = (
        db.execute(
            text(f"""
            SELECT r.id, r.organization_id, r.chain_position, r.execution_id, r.event_type,
                   r.user_id, r.service_account_id, r.question_sha256,
                   r.tool_name, r.tool_version, r.idempotency_key,
                   r.input_sha256, r.output_sha256, r.is_error,
                   r.model_profile, r.rules_version, r.model_version_id,
                   r.approval, r.detail, r.created_at,
                   r.previous_fingerprint, r.row_fingerprint,
                   aq_agent_ledger_fingerprint(r) AS db_fingerprint
              FROM agent_ledger r
              {where}
             ORDER BY r.organization_id, r.chain_position, r.id
        """),
            params,
        )
        .mappings()
        .all()
    )

    by_org: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_org[int(r["organization_id"])].append(dict(r))

    anchor_orgs: dict[int, Mapping[str, Any]] = {}
    if anchor is not None:
        raw_orgs = anchor.get("organizations", {})
        if not isinstance(raw_orgs, Mapping):
            raise ValueError("El ancla externa no tiene un objeto 'organizations' válido")
        for key, val in raw_orgs.items():
            oid = int(key)
            if organization_id is None or oid == int(organization_id):
                anchor_orgs[oid] = val

    all_orgs = sorted(set(by_org.keys()) | set(heads.keys()) | set(anchor_orgs.keys()))
    issues: list[LedgerIssue] = []

    for org_id in all_orgs:
        org_rows = by_org.get(org_id, [])
        expected_pos = 1
        expected_prev = GENESIS_FINGERPRINT
        pos_to_fp: dict[int, str] = {}

        for entry in org_rows:
            pos = int(entry["chain_position"])
            row_id = int(entry["id"])
            stored_fp = str(entry["row_fingerprint"])
            prev_fp = str(entry["previous_fingerprint"])
            db_fp = str(entry["db_fingerprint"])
            py_fp = compute_row_fingerprint(entry)

            if pos != expected_pos:
                issues.append(
                    LedgerIssue(
                        organization_id=org_id,
                        chain_position=pos,
                        row_id=row_id,
                        problem=f"hueco o secuencia inesperada: se esperaba {expected_pos} y llegó {pos}",
                    )
                )
            if prev_fp != expected_prev:
                issues.append(
                    LedgerIssue(
                        organization_id=org_id,
                        chain_position=pos,
                        row_id=row_id,
                        problem="no enlaza con la huella de la fila anterior",
                    )
                )
            if stored_fp != py_fp:
                issues.append(
                    LedgerIssue(
                        organization_id=org_id,
                        chain_position=pos,
                        row_id=row_id,
                        problem="la huella guardada no coincide con el recálculo en Python",
                    )
                )
            if stored_fp != db_fp:
                issues.append(
                    LedgerIssue(
                        organization_id=org_id,
                        chain_position=pos,
                        row_id=row_id,
                        problem="la huella guardada no coincide con aq_agent_ledger_fingerprint()",
                    )
                )
            pos_to_fp[pos] = stored_fp
            expected_pos = pos + 1
            expected_prev = stored_fp

        actual_last_pos = int(org_rows[-1]["chain_position"]) if org_rows else 0
        actual_last_fp = str(org_rows[-1]["row_fingerprint"]) if org_rows else GENESIS_FINGERPRINT
        head = heads.get(org_id)
        if org_rows and head is None:
            issues.append(
                LedgerIssue(
                    organization_id=org_id,
                    chain_position=actual_last_pos,
                    row_id=None,
                    problem="falta la fila de cabeza en agent_ledger_heads",
                )
            )
        elif head is not None:
            head_pos = int(head["last_position"])
            head_fp = str(head["last_fingerprint"])
            if head_pos != actual_last_pos or head_fp != actual_last_fp:
                issues.append(
                    LedgerIssue(
                        organization_id=org_id,
                        chain_position=actual_last_pos,
                        row_id=None,
                        problem=(
                            f"diferencia con la cabeza: tabla en posición {actual_last_pos} "
                            f"({actual_last_fp[:12]}…) frente a cabeza {head_pos} ({head_fp[:12]}…)"
                        ),
                    )
                )

        if org_id in anchor_orgs:
            a_entry = anchor_orgs[org_id]
            a_pos = int(a_entry["last_position"])
            a_fp = str(a_entry["last_fingerprint"])
            if a_pos > 0:
                if a_pos not in pos_to_fp:
                    issues.append(
                        LedgerIssue(
                            organization_id=org_id,
                            chain_position=a_pos,
                            row_id=None,
                            problem=f"ancla externa no coincide: falta la posición anclada {a_pos}",
                        )
                    )
                elif pos_to_fp[a_pos] != a_fp:
                    issues.append(
                        LedgerIssue(
                            organization_id=org_id,
                            chain_position=a_pos,
                            row_id=None,
                            problem="ancla externa no coincide: la cadena fue reescrita",
                        )
                    )

    return VerificationReport(
        ok=len(issues) == 0,
        checked_organizations=len(all_orgs),
        total_rows=len(rows),
        heads=heads,
        issues=issues,
    )
