# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Justified exception by the signing engineer on a RECHAZADO opinion (F24c, D-M2-5).

Technical criterion of the reviewing civil engineer (ADR 0017): when the only thing that
rejects an opinion is that the project takes existing users below the absolute limit of
art. 61 with a drop at or above the review threshold, the signing engineer may issue
APROBADO CON OBSERVACIONES by writing the technical justification and the mitigation
measures. Never for a breach of the project itself.

The opinion keeps the original automatic verdict and shows the exception with name and
license number. The exception is issued before signing: a signed opinion is immutable (it
is voided and replaced, and the exception is issued on the replacement).
"""

from __future__ import annotations

import json
import logging
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.column_lists import columns
from api.core.errors import DomainError
from api.services import documents, professional_profile, signature
from api.services.audit import opinion, rules_engine

logger = logging.getLogger(__name__)

MIN_CHARACTERS = 20


def issue(
    db: Session, pid: int, run_id: int, user_id: int, justification: str, mitigation: str, password: str
) -> dict[str, Any]:
    """Records the justified exception and regenerates the opinion pending signature.

    409 if the audit is not RECHAZADA, if anything besides existing users rejects it, if it
    already has an exception or if the opinion is already signed; 422 without justification or
    mitigation; 403 with a wrong password or without a professional profile that can sign.
    """
    justification, mitigation = (justification or "").strip(), (mitigation or "").strip()
    if len(justification) < MIN_CHARACTERS or len(mitigation) < MIN_CHARACTERS:
        raise DomainError(
            422,
            f"La justificación técnica y las medidas de mitigación son obligatorias (al menos {MIN_CHARACTERS} "
            "caracteres cada una)",
        )
    run = (
        db.execute(
            text(f"SELECT {columns('audit_runs')} FROM audit_runs WHERE id = :r AND project_id = :p FOR UPDATE"),
            {"r": run_id, "p": pid},
        )
        .mappings()
        .first()
    )
    if not run:
        raise DomainError(404, "Auditoría no encontrada")
    if run["estado"] != "completado" or run["veredicto"] != "RECHAZADO":
        raise DomainError(409, "La excepción justificada solo se emite sobre un dictamen RECHAZADO")
    if run["excepcion"]:
        raise DomainError(409, "Esta auditoría ya tiene una excepción justificada")
    if not (run["resumen"] or {}).get("excepcion_posible"):
        raise DomainError(
            409,
            "La excepción solo cabe cuando lo único que rechaza el dictamen son usuarios existentes llevados por "
            "debajo del límite absoluto del art. 61; un incumplimiento del propio proyecto no admite excepción",
        )
    doc = signature.reference_items(db, "dictamen_auditoria", run_id)
    if not doc or doc["estado"] != "pendiente_firma":
        raise DomainError(
            409, "El dictamen ya está firmado: anúlelo y reemplácelo antes de emitir una excepción justificada"
        )
    signature.reauthenticate(db, user_id, password)
    profile = professional_profile.signer_profile(db, user_id)
    ok, reason = professional_profile.can_sign(profile)
    if not ok or profile is None:
        raise DomainError(403, reason or "Solo un ingeniero que puede firmar emite una excepción justificada")

    complete = db.execute(
        text("SELECT render_data AS datos_render FROM signed_documents WHERE id = :i"), {"i": doc["id"]}
    )
    render_data = complete.scalar_one()
    result = render_data["resultado"]
    users = sorted(
        h["elemento_id"]
        for h in result["hallazgos"]
        if h["severidad"] == "incumple" and h["elemento_tipo"] == "red_existente"
    )
    exception = {
        "justificacion": justification[:4000],
        "mitigacion": mitigation[:4000],
        "usuario_id": user_id,
        "perfil_id": profile["id"],
        "nombre": profile["nombre_completo"],
        "profesion": profile["profesion"],
        "matricula": profile["matricula"],
        "emitida_en": datetime.now(UTC).isoformat(),
        "veredicto_automatico": run["veredicto"],
        "usuarios_existentes": users,
    }
    result = {
        **result,
        "veredicto_automatico": run["veredicto"],
        "veredicto": "APROBADO_CON_OBSERVACIONES",
        "excepcion": exception,
    }
    fp = rules_engine.fingerprint({"huella_original": run["huella_sha256"], "excepcion": exception})
    render_data = {
        **render_data,
        "resultado": result,
        "huella": fp,
        "url_verificacion": signature.verification_url(fp),
    }
    render_data = json.loads(json.dumps(render_data, default=str))

    work = Path(tempfile.mkdtemp(prefix="aq_excepcion_"))
    try:
        path = str(work / f"dictamen_{run['id_visible']}_excepcion.pdf")
        opinion.generate_pdf(
            path,
            {
                **render_data,
                "firma": None,
                "aval": signature.endorsement_status(db, doc["reglas_version"]),
                "reglas_version": doc["reglas_version"],
            },
        )
        pdf_sha = opinion.file_sha256(path)
        ref = documents.save_file(
            path, f"auditoria/{pid}/dictamen_{run['id_visible']}_excepcion.pdf", content_type="application/pdf"
        )
    finally:
        shutil.rmtree(work, ignore_errors=True)

    db.execute(
        text("""
            UPDATE audit_runs SET verdict = 'APROBADO_CON_OBSERVACIONES', automatic_verdict = :va,
                exception = CAST(:e AS jsonb), fingerprint_sha256 = :h, pdf_path = :p, pdf_sha256 = :s
            WHERE id = :i
        """),
        {"va": run["veredicto"], "e": json.dumps(exception), "h": fp, "p": ref, "s": pdf_sha, "i": run_id},
    )
    db.execute(
        text("""
            UPDATE signed_documents SET content_hash = :h, render_data = CAST(:d AS jsonb),
                base_pdf_path = :p, base_pdf_sha256 = :s
            WHERE id = :i AND status = 'pendiente_firma'
        """),
        {"h": fp, "d": json.dumps(render_data), "p": ref, "s": pdf_sha, "i": doc["id"]},
    )
    db.commit()
    logger.info("Excepción justificada en la auditoría %s por el usuario %s", run_id, user_id)
    return exception
