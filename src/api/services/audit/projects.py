# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Audit projects: queries, connections, execution, rules and public verification (F10a).

It used to live in the audit router. The ingestion of the ``.inp`` stays in
``ingestion.py``, the persistence and the engine in ``service.py``; here are the rules of
the endpoints: which connections can be confirmed, when an audit can run, the limits when
editing a regulatory rule and what the public verification of an opinion shows (only its
authenticity, nothing about the network).
"""

from __future__ import annotations

import json
from typing import Any, cast

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.core.stored_json import to_api
from api.schemas.audit import RuleIn
from api.services import signature
from api.services.regulatory import RegulatoryService

PUBLIC_RUN_FIELDS = (
    "id",
    "status",
    "verdict",
    "fingerprint_sha256",
    "pdf_sha256",
    "hydraulic_mode",
    "scenarios",
    "summary",
    "error",
    # F24c: justified exception of the signing engineer and the automatic verdict it keeps
    "automatic_verdict",
    "exception",
)


def _f(v: Any) -> float | None:
    return float(v) if v is not None else None


def project(db: Session, pid: int) -> dict[str, Any]:
    """Project row; 404 if it does not exist."""
    row = db.execute(text("SELECT * FROM audit_projects WHERE id = :i"), {"i": pid}).mappings().first()
    if not row:
        raise DomainError(404, "Proyecto de auditoría no encontrado")
    return dict(row)


def public_run(run: dict[str, Any]) -> dict[str, Any]:
    """Audit fields shown to the client, with ISO dates."""
    out = {k: to_api(run.get(k)) for k in PUBLIC_RUN_FIELDS}
    out["started_at"] = run["started_at"].isoformat() if run.get("started_at") else None
    out["completed_at"] = run["completed_at"].isoformat() if run.get("completed_at") else None
    return out


def list_items(db: Session) -> dict[str, Any]:
    """Projects, most recent first, with the status of their latest audit."""
    rows = (
        db.execute(
            text("""
        SELECT p.id, p.name, p.type, p.status, p.target_network_id,
               m.name AS existing_network,
               p.node_count, p.pipe_count, p.source_crs,
               p.created_at,
               r.id AS run_id, r.status AS run_status, r.verdict
        FROM audit_projects p
        LEFT JOIN networks m ON m.id = p.target_network_id
        LEFT JOIN LATERAL (SELECT id, status, verdict FROM audit_runs WHERE project_id = p.id
                           ORDER BY started_at DESC LIMIT 1) r ON true
        ORDER BY p.created_at DESC
    """)
        )
        .mappings()
        .all()
    )
    return {"projects": [{**dict(r), "created_at": r["created_at"].isoformat()} for r in rows]}


def detail(db: Session, pid: int) -> dict[str, Any]:
    """Project (without the file path) with its existing network and its latest audit."""
    p = project(db, pid)
    run = (
        db.execute(
            text("SELECT * FROM audit_runs WHERE project_id = :i ORDER BY started_at DESC LIMIT 1"),
            {"i": pid},
        )
        .mappings()
        .first()
    )
    network = None
    if p["target_network_id"]:
        network = db.execute(text("SELECT name FROM networks WHERE id = :m"), {"m": p["target_network_id"]}).scalar()
    p.pop("file_path", None)
    for key in ("diagnosis", "network_geojson", "connections", "existing_demand"):
        p[key] = to_api(p[key])
    p["created_at"] = p["created_at"].isoformat()
    p["existing_network"] = network
    p["last_audit"] = public_run(dict(run)) if run else None
    return p


def confirm_connections(
    db: Session, pid: int, confirmed: list[str], replaced_demand: list[str] | None = None
) -> dict[str, Any]:
    """Marks the given connections as confirmed and, if present, the existing demand the project replaces.

    422 if any connection or node was not detected in the preliminary report (F27b, D-F11-8).
    """
    p = project(db, pid)
    available = {e["nodo_proyecto"] for e in p["connections"]}
    unknown_items = set(confirmed) - available
    if unknown_items:
        raise DomainError(422, f"No son empalmes detectados: {sorted(unknown_items)}")
    connections = [{**e, "confirmado": e["nodo_proyecto"] in set(confirmed)} for e in p["connections"]]
    demand = list(p.get("existing_demand") or [])
    if replaced_demand is not None:
        candidates = {d["nodo"] for d in demand}
        foreign = set(replaced_demand) - candidates
        if foreign:
            raise DomainError(422, f"No son nudos con demanda dentro del área del proyecto: {sorted(foreign)[:20]}")
        demand = [{**d, "confirmado": d["nodo"] in set(replaced_demand)} for d in demand]
    db.execute(
        text(
            "UPDATE audit_projects SET connections = CAST(:e AS jsonb), existing_demand = CAST(:d AS jsonb) WHERE id = :i"
        ),
        {"e": json.dumps(connections), "d": json.dumps(demand), "i": pid},
    )
    db.commit()
    return {"id": pid, "connections": to_api(connections), "existing_demand": to_api(demand)}


def enqueue_execution(db: Session, pid: int, user_id: int) -> dict[str, Any]:
    """Creates the audit and enqueues it in the audit queue.

    409 if one is already running; 422 for an extension without confirmed connections; 503 if
    the broker does not answer.
    """
    from core.tracked_task import enqueue

    p = project(db, pid)
    if p["status"] == "auditando":
        raise DomainError(409, "Ya hay una auditoría en curso para este proyecto")
    if p["type"] == "ampliacion" and not any(e.get("confirmado") for e in p["connections"]):
        raise DomainError(422, "Confirme al menos un empalme con la red existente")
    run_id = db.execute(
        text("INSERT INTO audit_runs (project_id, status, started_by) VALUES (:p, 'pendiente', :u) RETURNING id"),
        {"p": pid, "u": user_id},
    ).scalar_one()

    def _bind(task_id: str) -> None:
        db.execute(text("UPDATE audit_runs SET task_id = :t WHERE id = :i"), {"t": task_id, "i": run_id})

    # F3: the run, its task_id and the record in async_tasks are committed together before the task is sent (the
    # cleanup finds them if the worker dies).
    try:
        task_id = enqueue(
            db,
            "api.tasks.audit_tasks.run_audit_task",
            kind="auditoria",
            reference_id=run_id,
            network_id=p.get("target_network_id"),
            args=[run_id],
            before_send=_bind,
        )
    except Exception as exc:
        raise DomainError(503, "No se pudo encolar la auditoría; intente de nuevo") from exc
    return {"project_id": pid, "run_id": run_id, "task_id": task_id}


def result(db: Session, pid: int, run_id: int, severity: str | None, scenario: str | None) -> dict[str, Any]:
    """Audit with its findings (breaches first), with optional filters."""
    run = (
        db.execute(
            text("SELECT * FROM audit_runs WHERE id = :r AND project_id = :p"),
            {"r": run_id, "p": pid},
        )
        .mappings()
        .first()
    )
    if not run:
        raise DomainError(404, "Auditoría no encontrada")
    filter_sql = ""
    params: dict[str, Any] = {"r": run_id}
    if severity:
        filter_sql += " AND severity = :s"
        params["s"] = severity
    if scenario:
        filter_sql += " AND scenario = :e"
        params["e"] = scenario
    findings = (
        db.execute(
            text(f"""
        SELECT scenario, rule_code, article, source_type, severity, element_type, element_id,
               value, limit_value, unit, hour, message, lon, lat
        FROM audit_findings WHERE run_id = :r {filter_sql}
        ORDER BY CASE severity WHEN 'incumple' THEN 0 WHEN 'advertencia' THEN 1 ELSE 2 END, scenario, element_id
    """),
            params,
        )
        .mappings()
        .all()
    )
    doc = signature.reference_items(db, "dictamen_auditoria", run_id)
    return {
        **public_run(dict(run)),
        # F27: signature status of this run's opinion
        "signature": (
            {
                "document_id": doc["id"],
                "status": doc["status"],
                "signature_hash": doc["signature_hash"],
                "rules_version": doc["rules_version"],
                "signer": signature.detail(db, doc["id"])["signer"],
            }
            if doc
            else None
        ),
        "findings": [
            {
                **{k: v for k, v in h.items() if k != "limit_value"},
                "value": _f(h["value"]),
                "limit": _f(h["limit_value"]),
                "hour": _f(h["hour"]),
            }
            for h in findings
        ],
    }


def _verified_content(ref: str, sha: str | None) -> bytes:
    """PDF from the storage (or from a path earlier than F11) checked against its SHA-256; 404 or 409 otherwise."""
    from api.services import documents

    try:
        content = documents.read(ref)
    except documents.DocumentNotFound as exc:
        raise DomainError(404, "El PDF del dictamen no está disponible") from exc
    if sha and documents.sha256_bytes(content) != sha:
        raise DomainError(409, "El PDF no coincide con su SHA-256 registrado: el archivo fue alterado")
    return content


def opinion(db: Session, pid: int) -> dict[str, Any]:
    """Verified content, fingerprints and download name (``dictamen_AUD-….pdf``) of the latest opinion."""
    project(db, pid)  # 404 if the project does not exist
    run = db.execute(
        text("""
        SELECT id, pdf_path, pdf_sha256, fingerprint_sha256,
               public_id FROM audit_runs
        WHERE project_id = :p AND status = 'completado' ORDER BY completed_at DESC LIMIT 1
    """),
        {"p": pid},
    ).fetchone()
    if not run or not run[1]:
        raise DomainError(404, "El proyecto aún no tiene un dictamen generado")
    # F27: if the opinion is already signed, the signed PDF is downloaded (checked against its SHA-256)
    doc = signature.reference_items(db, "dictamen_auditoria", run[0])
    if doc and doc["status"] == "firmado":
        content, sha, _ = signature.pdf(db, doc["id"])
        return {
            "content": content,
            "name": f"dictamen_{run[4]}_firmado.pdf",
            "pdf_sha256": sha,
            "fingerprint_sha256": doc["signature_hash"],
            "document_id": doc["id"],
            "signature_status": "firmado",
        }
    return {
        "document_id": doc["id"] if doc else None,
        "signature_status": doc["status"] if doc else None,
        "content": _verified_content(run[1], run[2]),
        "name": f"dictamen_{run[4]}.pdf",
        "pdf_sha256": run[2],
        "fingerprint_sha256": run[3],
    }


def _changes_regulatory_requirement(current: dict[str, Any], body: RuleIn) -> bool:
    """Does the change touch a regulatory requirement (values, status or activation)? The article and the note do not
    count.
    """

    def _num(v: Any) -> float | None:
        return None if v is None else round(float(v), 4)

    return (
        _num(current["valor_min"]) != _num(body.min_value)
        or _num(current["valor_max"]) != _num(body.max_value)
        or current["estado_confirmacion"] != body.confirmation_status
        or bool(current["activo"]) != bool(body.is_active)
    )


def update_rule(db: Session, code: str, body: RuleIn, user_id: int, role: str | None = "admin") -> int:
    """Adjusts a rule's thresholds and raises its version; returns the new version.

    Saving the rule is the engineer's decision: it clears its ``review_warning`` (F26 step 0,
    e.g. the discrepancy in the fire flow).

    422 if the range is invalid, if it is confirmed without a value (except
    ``CONTINUIDAD_TANQUES``) or a threshold is negative; 404 if the rule does not exist.
    """
    if body.min_value is not None and body.max_value is not None and body.min_value > body.max_value:
        raise DomainError(422, "El valor mínimo no puede ser mayor que el máximo")
    if (
        body.confirmation_status == "confirmado"
        and body.min_value is None
        and body.max_value is None
        and code != "CONTINUIDAD_TANQUES"
    ):
        raise DomainError(422, "No se puede confirmar una regla sin valor")
    for v in (body.min_value, body.max_value):
        if v is not None and v < 0:
            raise DomainError(422, "Los umbrales no pueden ser negativos")
    # A single reader of the table (F5): the regulatory service; it includes the inactive rules
    current = RegulatoryService(db).rules().get(code)
    if not current:
        raise DomainError(404, "Regla no encontrada")
    # F24c (D-M2-5, item 5): regulatory requirements (e.g. 15/12/10 mwc of art. 61) are not changed by the engineer.
    # Only the administrator can, as a new version of the set (without endorsement until it is endorsed), with the
    # source article and the justification (for another standard or another country).
    if current["tipo_fuente"] == "normativa" and _changes_regulatory_requirement(dict(current), body):
        if role != "admin":
            raise DomainError(
                403,
                "Es un requisito normativo: solo el administrador lo cambia, como versión nueva del conjunto de "
                "reglas con su artículo fuente y su justificación. El ingeniero ajusta los criterios técnicos",
            )
        if not (body.article or current["articulo"]) or len((body.change_justification or "").strip()) < 10:
            raise DomainError(
                422,
                "Para cambiar un requisito normativo indique el artículo fuente y la justificación del cambio "
                "(al menos 10 caracteres): queda en la bitácora",
            )
    row = db.execute(
        text("""
        UPDATE audit_rules SET min_value = :vmin, max_value = :vmax, confirmation_status = :est,
               article = COALESCE(:art, article), note = COALESCE(:note, note), is_active = :act,
               review_notice = NULL, version = version + 1, updated_by = :u, updated_at = NOW()
        WHERE code = :c RETURNING code, version
    """),
        {
            "vmin": body.min_value,
            "vmax": body.max_value,
            "est": body.confirmation_status,
            "art": body.article,
            "note": body.note,
            "act": body.is_active,
            "u": user_id,
            "c": code,
        },
    ).fetchone()
    if not row:
        raise DomainError(404, "Regla no encontrada")
    db.commit()
    return int(row[1])


def verify(db: Session, fingerprint: str) -> dict[str, Any]:
    """Authenticity of an opinion by its fingerprint (destination of the QR); no network data."""
    if len(fingerprint) != 64 or any(c not in "0123456789abcdef" for c in fingerprint.lower()):
        raise DomainError(400, "Huella inválida")
    # F27: the QR fingerprint of a signed document (opinion or report) shows its signer and status
    signed = signature.verify(db, fingerprint.lower())
    if signed:
        return signed
    row = db.execute(
        text("""
        SELECT r.id, r.verdict, r.completed_at, r.pdf_sha256, p.name,
               p.file_sha256
        FROM audit_runs r JOIN audit_projects p ON p.id = r.project_id
        WHERE r.fingerprint_sha256 = :h AND r.status = 'completado'
    """),
        {"h": fingerprint.lower()},
    ).fetchone()
    if not row:
        raise DomainError(404, "No existe un dictamen con esa huella")
    doc = signature.reference_items(db, "dictamen_auditoria", row[0])
    return {
        # F27: without a signature, the authentic opinion has no technical validity yet
        "signature_status": doc["status"] if doc else "sin_documento_firmable",
        "signature_hash": doc["signature_hash"] if doc else None,
        "is_valid": True,
        "audit_id": row[0],
        "project": row[4],
        "verdict": row[1],
        "issued_at": row[2].isoformat() if row[2] else None,
        "pdf_sha256": row[3],
        "audited_file_sha256": row[5],
        "fingerprint_sha256": fingerprint.lower(),
    }


# Answer of the printed address: whoever scans the QR of a PDF reads this JSON, so it stays as it was when it was
# printed, in Spanish. Key of ``verify`` → printed key.
PRINTED_KEYS = {
    "is_valid": "valido",
    "document": "documento",
    "title": "titulo",
    "status": "estado",
    "signed_at": "firmado_en",
    "signature_type": "firma_tipo",
    "signer": "firmante",
    "name": "nombre",
    "profession": "profesion",
    "license_number": "matricula",
    "rules_version": "reglas_version",
    "endorsed_rules": "reglas_avaladas",
    "signature_hash": "huella_firma",
    "content_hash": "huella_contenido",
    "voided_at": "anulado_en",
    "void_reason": "motivo_anulacion",
    "replaced_by": "reemplazado_por",
    "signature_status": "estado_firma",
    "audit_id": "auditoria_id",
    "project": "proyecto",
    "verdict": "veredicto",
    "issued_at": "emitido_en",
    "audited_file_sha256": "archivo_auditado_sha256",
    "fingerprint_sha256": "huella_sha256",
}


def printed_verification(db: Session, fingerprint: str) -> dict[str, Any]:
    """``verify`` with the keys that the printed QR codes have always shown."""

    def printed(value: Any) -> Any:
        return {PRINTED_KEYS.get(k, k): printed(v) for k, v in value.items()} if isinstance(value, dict) else value

    return cast(dict[str, Any], printed(verify(db, fingerprint)))
