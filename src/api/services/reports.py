# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Regulatory reports (NRW + water quality): request, stored file and history (E0i3).

It used to live in the reports router. The PDF is built by ``api.tasks.report_tasks``.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.core.stored_json import to_api
from api.services import documents
from core.tracked_task import enqueue


@dataclass(frozen=True)
class ReportFile:
    """PDF of a report, already checked against its SHA-256."""

    content: bytes
    filename: str
    sha256: str


def enqueue_weekly(db: Session, network_code: str) -> str:
    """Enqueues the weekly report of the network; returns the ``task_id``. 404 if the network does not exist."""
    network = db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": network_code}).fetchone()
    if not network:
        raise DomainError(404, "Red hidráulica no encontrada")
    return enqueue(
        db,
        "api.tasks.report_tasks.generate_weekly_pdf",
        kind="reporte_pdf",
        reference_id=network[0],
        network_id=network[0],
        args=[network_code],
    )


def read_file(db: Session, report_id: int) -> ReportFile:
    """PDF of a report. 404 if it is not there, 403 if its path is not a report's and 409 if it was altered."""
    row = db.execute(
        text("""
        SELECT rg.file_path, rg.sha256, m.code, rg.public_id
        FROM generated_reports rg JOIN networks m ON m.id = rg.network_id WHERE rg.id = :id
    """),
        {"id": report_id},
    ).fetchone()
    if not row or not row.file_path:
        raise DomainError(404, "Reporte no encontrado o aún procesando")

    # F11: reference to the object storage; a row from before F11 is only valid if its path is inside the reports folder
    # (it is translated to a ``reportes/…`` key)
    ref = str(row.file_path)
    if not documents.is_reference(ref) and not (documents.key_for(ref) or "").startswith("reportes/"):
        raise DomainError(403, "Ruta de archivo inválida")
    # F13: the row already went through RLS (only reports of networks visible to the user)
    try:
        content = documents.read(ref)
    except documents.DocumentNotFound:
        raise DomainError(404, "El archivo del reporte no está disponible") from None
    sha256 = hashlib.sha256(content).hexdigest()
    if row.sha256 and sha256 != row.sha256:
        raise DomainError(409, "El archivo no coincide con la huella SHA-256 registrada; no se entrega")
    return ReportFile(content, f"reporte_regulatorio_{row.code}_{row.public_id}.pdf", sha256)


def history(db: Session, network_code: str | None) -> dict[str, Any]:
    """Latest reports with their status, SHA-256, real indicators and signable document (10 per network; 20 of all)."""
    network_filter = "WHERE m.code = :c" if network_code else ""
    rows = db.execute(
        text(f"""
        SELECT rg.id, m.name, m.code, rg.period_start, rg.period_end, rg.generated_at,
               rg.status, rg.sha256, rg.indicators_snapshot, df.id, df.status, df.signature_hash
        FROM generated_reports rg JOIN networks m ON rg.network_id = m.id
        LEFT JOIN LATERAL (
            SELECT id, status, signature_hash FROM signed_documents
            WHERE type = 'reporte_regulatorio' AND reference_id = rg.id AND status <> 'anulado'
            ORDER BY id DESC LIMIT 1
        ) df ON TRUE
        {network_filter}
        ORDER BY rg.generated_at DESC LIMIT {10 if network_code else 20}
    """),
        {"c": network_code} if network_code else {},
    ).fetchall()
    return {
        "total": len(rows),
        "data": [
            {
                "id": r[0],
                "network": r[1],
                "network_code": r[2],
                "period": f"{r[3]} a {r[4]}",
                "period_start": str(r[3]),
                "period_end": str(r[4]),
                "generated": r[5].isoformat(),
                "status": r[6],
                "sha256": r[7],
                "indicators": to_api(r[8]),
                # F27: signable document of the report (None in reports from before F27)
                "signature": {"document_id": r[9], "status": r[10], "signature_hash": r[11]} if r[9] else None,
            }
            for r in rows
        ],
    }
