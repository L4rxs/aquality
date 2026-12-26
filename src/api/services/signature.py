# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Electronic signature of opinions and reports (F27; Ley 527 de 1999 and Decreto 2364 de 2012).

Flow:

1. When generated, the audit opinion or the regulatory report goes into ``signed_documents``
   as **pending signature** (:func:`register_pending`), with its base PDF and the data to draw
   it again.
2. The engineer reviews it, **accepts the statement of responsibility**, **types their
   password again** and signs. Only a validated professional profile with a current
   certificate can sign.
3. The signature's **SHA-256 fingerprint** covers the document's content, the signer's data
   (name, profession, license number), the statement, the version of the rule set and its
   endorsement, and the date of the signature. The signed PDF carries the signature block and
   a QR to the public verification.
4. A signed document is **immutable** (trigger in the database): correcting it requires
   **voiding it with a reason and replacing it** (:func:`void_and_replace`).

Signing, failing the re-authentication, voiding and trying to modify go to the access log
(the router writes it). No ``logging`` message carries name, license number or password.

The signature is **electronic** (type ``'electronica'``). The PAdES digital signature with a
certificate from a body accredited by ONAC comes in through
:mod:`api.services.digital_signature` without changing this flow.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from api.core.column_lists import columns
from api.core.errors import DomainError
from api.core.security import verify_password
from api.services import documents, professional_profile
from api.services.signature_pdf import RESPONSIBILITY_TEXT, responsibility_text

logger = logging.getLogger(__name__)

TYPES = ("dictamen_auditoria", "reporte_regulatorio")
STATEMENT = (
    "Declaro que revisé este documento, sus datos de entrada, los escenarios y los resultados, y que asumo la "
    "responsabilidad técnica de su contenido. " + RESPONSIBILITY_TEXT
)
# F27b: the signed regulatory report says "reporte", not "dictamen". The statement of the opinions does not change
# (those already signed keep theirs and their fingerprint stays the same).
REPORT_STATEMENT = (
    "Declaro que revisé este documento, sus datos de entrada, los escenarios y los resultados, y que asumo la "
    "responsabilidad técnica de su contenido. " + responsibility_text("reporte")
)


def statement(kind: str) -> str:
    """Statement of responsibility accepted by whoever signs a document of that type."""
    return REPORT_STATEMENT if kind == "reporte_regulatorio" else STATEMENT


MAX_REAUTHENTICATION_FAILURES = 5
FAILURE_WINDOW_S = 15 * 60


# F11: the PDFs go to the object storage; the signed ones with an object lock (immutable in the storage too, not only
# in the database).
SIGNED_PREFIX = "auditoria/firmados"


def _file_sha(ref: str) -> str | None:
    """SHA-256 of a storage reference or of a path from before F11 (None if it does not exist)."""
    return documents.sha256(ref)


def visible_id(db: Session, kind: str, reference_id: int) -> str:
    """Non-sequential identifier of the opinion (``AUD-…``) or the report (``REP-…``) (F11)."""
    table = "audit_runs" if kind == "dictamen_auditoria" else "generated_reports"
    v = db.execute(text(f"SELECT public_id FROM {table} WHERE id = :i"), {"i": reference_id}).scalar()  # noqa: S608
    return str(v) if v else str(reference_id)


def _canon(data: Any) -> str:
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def rules_version(rules: list[dict[str, Any]]) -> str:
    """Version of the rule set: short fingerprint of each rule (code, version, values and status).

    Changing any rule changes the version, and with it the endorsement is lost.
    """
    keys = ("codigo", "version", "valor_min", "valor_max", "estado_confirmacion", "activo", "tipo_fuente")
    rows = sorted(
        ([str(r.get(k)) if r.get(k) is not None else None for k in keys] for r in rules), key=lambda f: f[0] or ""
    )
    return "R-" + hashlib.sha256(_canon(rows).encode()).hexdigest()[:12]


def signature_hash(
    doc: dict[str, Any], signer: dict[str, Any], endorsement: dict[str, Any], signed_at: datetime
) -> str:
    """SHA-256 of what is signed: document content + signer + statement + rules and endorsement + date."""
    return hashlib.sha256(
        _canon(
            {
                "tipo": doc["tipo"],
                "referencia_id": doc["referencia_id"],
                "huella_contenido": doc["huella_contenido"],
                "pdf_base_sha256": doc["pdf_base_sha256"],
                "reglas_version": doc.get("reglas_version"),
                "aval": endorsement,
                "firmante": signer,
                "declaracion": statement(doc["tipo"]),
                "firmado_en": signed_at.isoformat(),
            }
        ).encode()
    ).hexdigest()


def verification_url(fingerprint: str) -> str:
    base = os.getenv("PUBLIC_API_URL", "http://localhost:8000").rstrip("/")
    return f"{base}/api/v1/auditoria/verificar/{fingerprint}"


# ─────────────────────────────── aval (F27, bloque 4) ──────────────────────


def endorsement_status(db: Session, rules_version: str | None) -> dict[str, Any]:
    """Current endorsement of the rule set of that version (``{"avalado": False}`` if it has none)."""
    if not rules_version:
        return {"avalado": False}
    from api.services import rule_endorsements

    return rule_endorsements.endorsement_for_version(db, rules_version)


# ─────────────────────────────── registro ─────────────────────────────────


def register_pending(
    db: Session,
    *,
    kind: str,
    reference_id: int,
    title: str,
    content_hash: str,
    render_data: dict[str, Any],
    base_pdf_path: str,
    rules_version: str | None = None,
    replaces_id: int | None = None,
) -> int:
    """Leaves the newly generated document pending signature (does not commit the transaction)."""
    if kind not in TYPES:
        raise ValueError(f"Tipo de documento firmable desconocido: {kind}")
    return int(
        db.execute(
            text("""
                INSERT INTO signed_documents (type, reference_id, title, content_hash, render_data,
                                                 base_pdf_path, base_pdf_sha256, rules_version, replaces_id)
                VALUES (:t, :r, :ti, :h, CAST(:d AS jsonb), :p, :ps, :v, :ra)
                RETURNING id
            """),
            {
                "t": kind,
                "r": reference_id,
                "ti": title[:300],
                "h": content_hash,
                "d": json.dumps(render_data, default=str),
                "p": base_pdf_path,
                "ps": _file_sha(base_pdf_path),
                "v": rules_version,
                "ra": replaces_id,
            },
        ).scalar_one()
    )


# ─────────────────────────────── lectura ──────────────────────────────────

_PUBLIC_COLUMNS = (
    "id, type AS tipo, reference_id AS referencia_id, title AS titulo, status AS estado, "
    "content_hash AS huella_contenido, rules_version AS reglas_version, signer AS firmante, "
    "rule_endorsement AS aval_reglas, signature_type AS firma_tipo, signature_hash AS huella_firma, "
    "signed_pdf_sha256 AS pdf_firmado_sha256, base_pdf_sha256 AS pdf_base_sha256, signed_at AS firmado_en, "
    "voided_at AS anulado_en, void_reason AS motivo_anulacion, replaces_id AS reemplaza_a, "
    "replaced_by_id AS reemplazado_por, created_at AS creado_en, signer_id AS firmante_id, "
    "statement AS declaracion"
)
# F27b: /firma shows the visible identifier (AUD-…, REP-…), not the sequential number
_VISIBLE_ID = (
    "CASE type WHEN 'dictamen_auditoria' "
    "THEN (SELECT ar.public_id FROM audit_runs ar WHERE ar.id = reference_id) "
    "ELSE (SELECT rg.public_id FROM generated_reports rg WHERE rg.id = reference_id) END AS id_visible"
)


def _public_url(f: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in f.items()}
    signer: dict[str, Any] | None = f.get("firmante")
    if signer:
        out["firmante"] = {k: signer[k] for k in ("nombre", "profesion", "matricula")}
    return out


def list_items(db: Session, status: str | None = None, kind: str | None = None, limit: int = 100) -> dict[str, Any]:
    """Signable documents, most recent first (without paths or drawing data)."""
    rows = (
        db.execute(
            text(f"""
            SELECT {_PUBLIC_COLUMNS}, {_VISIBLE_ID} FROM signed_documents
            WHERE (CAST(:e AS text) IS NULL OR status = :e) AND (CAST(:t AS text) IS NULL OR type = :t)
            ORDER BY created_at DESC, id DESC LIMIT :l
        """),
            {"e": status, "t": kind, "l": limit},
        )
        .mappings()
        .all()
    )
    return {
        "documentos": [_public_url(dict(f)) for f in rows],
        "declaracion": STATEMENT,
        "declaraciones": {t: statement(t) for t in TYPES},
    }


def _row(db: Session, doc_id: int, lock_out: bool = False) -> dict[str, Any]:
    row = (
        db.execute(
            text(
                f"SELECT {columns('signed_documents')} FROM signed_documents WHERE id = :i{' FOR UPDATE' if lock_out else ''}"
            ),
            {"i": doc_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise DomainError(404, "Documento no encontrado")
    return dict(row)


def detail(db: Session, doc_id: int) -> dict[str, Any]:
    f = _row(db, doc_id)
    out = _public_url({k: f[k] for k in (c.split(" AS ")[-1] for c in _PUBLIC_COLUMNS.split(", "))})
    out["id_visible"] = visible_id(db, f["tipo"], f["referencia_id"])
    return out


def reference_items(db: Session, kind: str, reference_id: int) -> dict[str, Any] | None:
    """The current document (the last one, not voided) of an opinion or report."""
    row = (
        db.execute(
            text(f"""
            SELECT {_PUBLIC_COLUMNS}, base_pdf_path AS pdf_base_ruta, signed_pdf_path AS pdf_firmado_ruta FROM signed_documents
            WHERE type = :t AND reference_id = :r AND status <> 'anulado' ORDER BY id DESC LIMIT 1
        """),
            {"t": kind, "r": reference_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def pdf(db: Session, doc_id: int) -> tuple[bytes, str, str]:
    """Content, SHA-256 and name of the document's current PDF (the signed one if any); 409 if it changed."""
    f = _row(db, doc_id)
    ref, sha = (
        (f["pdf_firmado_ruta"], f["pdf_firmado_sha256"])
        if f["estado"] in ("firmado", "anulado")
        else (f["pdf_base_ruta"], f["pdf_base_sha256"])
    )
    try:
        content = documents.read(ref) if ref else None
    except documents.DocumentNotFound:
        content = None
    if content is None:
        raise DomainError(404, "El PDF del documento no está disponible")
    if documents.sha256_bytes(content) != sha:
        logger.error("Documento %s: el PDF no coincide con su SHA-256 registrado", doc_id)
        raise DomainError(409, "El PDF no coincide con su SHA-256 registrado: el archivo fue alterado")
    suffix = {"firmado": "firmado", "anulado": "ANULADO"}.get(f["estado"], "pendiente_firma")
    return content, sha, f"{f['tipo']}_{visible_id(db, f['tipo'], f['referencia_id'])}_doc{doc_id}_{suffix}.pdf"


# ─────────────────────────────── firma ────────────────────────────────────


def _failures_key(user_id: int) -> str:
    return f"aq:firma:fallos:{user_id}"


def reauthenticate(db: Session, user_id: int, password: str) -> None:
    """Checks the signer's password again; 403 if it does not match and 429 after 5 failures in 15 min.

    403 and not 401: the session is still valid; a 401 would make the client take it as expired.
    """
    from api.core.sessions import redis_client

    cli = redis_client()
    key = _failures_key(user_id)
    if int(cli.get(key) or 0) >= MAX_REAUTHENTICATION_FAILURES:
        raise DomainError(429, "Demasiados intentos de firma con contraseña incorrecta: espere 15 minutos")
    h = db.execute(text("SELECT hashed_password FROM users WHERE id = :u"), {"u": user_id}).scalar()
    if not h or not verify_password(password, h):
        n = cli.incr(key)
        if n == 1:
            cli.expire(key, FAILURE_WINDOW_S)
        raise DomainError(403, "Contraseña incorrecta: no se registró la firma")
    cli.delete(key)


def _render(doc: dict[str, Any], path: str, signature: dict[str, Any] | None, endorsement: dict[str, Any]) -> None:
    data = doc["datos_render"]
    if doc["tipo"] == "dictamen_auditoria":
        from api.services.audit import opinion

        opinion.generate_pdf(
            path, {**data, "firma": signature, "aval": endorsement, "reglas_version": doc["reglas_version"]}
        )
    else:
        from api.tasks.report_tasks import _construir_pdf

        _construir_pdf(
            Path(path), data["red"], data["ind"], datetime.fromisoformat(data["generado"]), signature, None, None
        )


def sign(db: Session, doc_id: int, user_id: int, password: str, accepts_statement: bool) -> dict[str, Any]:
    """Signs a pending document. 409 if it is already signed or voided (it is immutable)."""
    if not accepts_statement:
        raise DomainError(422, "Debe aceptar la declaración de responsabilidad para firmar")
    doc = _row(db, doc_id, lock_out=True)
    if doc["estado"] != "pendiente_firma":
        raise DomainError(
            409,
            f"El documento está {doc['estado']}: un documento firmado es inmutable; solo se puede anular y reemplazar",
        )
    reauthenticate(db, user_id, password)
    profile = professional_profile.signer_profile(db, user_id)
    ok, reason = professional_profile.can_sign(profile)
    if not ok or profile is None:
        raise DomainError(403, reason or "No puede firmar")
    if not profile["firma_ruta"] or _file_sha(profile["firma_ruta"]) != profile["firma_sha256"]:
        raise DomainError(409, "La firma escaneada del perfil no está disponible o fue alterada")
    if _file_sha(doc["pdf_base_ruta"]) != doc["pdf_base_sha256"]:
        raise DomainError(409, "El PDF pendiente de firma fue alterado: no se firma")
    from api.services import digital_signature

    digital_signature.configured_provider()  # 503 before drawing if PAdES is requested without a provider

    signed_at = datetime.now(UTC)
    signer = {
        "usuario_id": user_id,
        "perfil_id": profile["id"],
        "nombre": profile["nombre_completo"],
        "profesion": profile["profesion"],
        "matricula": profile["matricula"],
        "certificado_vence": profile["certificado_vence"].isoformat(),
    }
    endorsement = endorsement_status(db, doc["reglas_version"])
    fp = signature_hash(doc, signer, endorsement, signed_at)
    name = f"{doc['tipo']}_{visible_id(db, doc['tipo'], doc['referencia_id'])}_doc{doc_id}_{fp[:12]}.pdf"
    work = tempfile.mkdtemp(prefix="aq_firma_")
    path = os.path.join(work, name)
    _render(
        doc,
        path,
        {
            **signer,
            "firma_ruta": str(documents.local_path(profile["firma_ruta"], profile["firma_sha256"])),
            "firmado_en": signed_at,
            "huella_firma": fp,
            "url_verificacion": verification_url(fp),
            "declaracion": statement(doc["tipo"]),
        },
        endorsement,
    )
    signature_type = digital_signature.apply(path, signer)
    content = Path(path).read_bytes()
    sha = documents.sha256_bytes(content)
    # Immutable in the storage (object lock) before being marked as signed in the database
    ref = documents.save_bytes(f"{SIGNED_PREFIX}/{name}", content, immutable=True, content_type="application/pdf")
    Path(path).unlink(missing_ok=True)
    os.rmdir(work)
    db.execute(
        text("""
            UPDATE signed_documents SET status = 'firmado', signer_id = :u, profile_id = :p,
                signer = CAST(:f AS jsonb), statement = :d, rule_endorsement = CAST(:a AS jsonb), signature_type = :ft,
                signature_hash = :h, signed_pdf_path = :r, signed_pdf_sha256 = :s, signed_at = :en
            WHERE id = :i
        """),
        {
            "u": user_id,
            "p": profile["id"],
            "f": _canon(signer),
            "d": statement(doc["tipo"]),
            "a": _canon(endorsement),
            "ft": signature_type,
            "h": fp,
            "r": ref,
            "s": sha,
            "en": signed_at,
            "i": doc_id,
        },
    )
    db.commit()
    logger.info("Documento %s (%s) firmado por el usuario %s", doc_id, doc["tipo"], user_id)
    return detail(db, doc_id)


def modify_title(db: Session, doc_id: int, title: str) -> dict[str, Any]:
    """Changes the title of a pending document. The database rejects a signed or voided one (409)."""
    _row(db, doc_id)
    try:
        db.execute(text("UPDATE signed_documents SET title = :t WHERE id = :i"), {"t": title[:300], "i": doc_id})
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        if "documento_firmado_inmutable" in str(exc.orig):
            raise DomainError(
                409, "Un documento firmado es inmutable: no se puede modificar, solo anular y reemplazar"
            ) from exc
        raise
    return detail(db, doc_id)


def void_and_replace(db: Session, doc_id: int, user_id: int, is_admin: bool, reason: str) -> dict[str, Any]:
    """Voids a signed document with its reason and issues a new one, pending signature, that replaces it.

    Whoever signed it or an admin can do it. The replacement starts with the same content; the
    engineer signs it again (or the audit or the report is run again, which leaves its own pending
    document).
    """
    reason = (reason or "").strip()
    if len(reason) < 5:
        raise DomainError(422, "Escriba el motivo de la anulación (al menos 5 caracteres)")
    doc = _row(db, doc_id, lock_out=True)
    if doc["estado"] != "firmado":
        raise DomainError(409, f"Solo se anula un documento firmado (este está {doc['estado']})")
    if not is_admin and doc["firmante_id"] != user_id:
        raise DomainError(403, "Solo quien firmó el documento o un administrador pueden anularlo")
    copied = documents.save_bytes(
        f"{SIGNED_PREFIX}/{doc['tipo']}_{visible_id(db, doc['tipo'], doc['referencia_id'])}"
        f"_reemplazo_de_{doc_id}_base.pdf",
        documents.read(doc["pdf_base_ruta"]),
        content_type="application/pdf",
    )
    new_item = register_pending(
        db,
        kind=doc["tipo"],
        reference_id=doc["referencia_id"],
        title=doc["titulo"],
        content_hash=doc["huella_contenido"],
        render_data=doc["datos_render"],
        base_pdf_path=copied,
        rules_version=doc["reglas_version"],
        replaces_id=doc_id,
    )
    db.execute(
        text("""
            UPDATE signed_documents SET status = 'anulado', voided_by = :u, voided_at = NOW(),
                void_reason = :m, replaced_by_id = :n
            WHERE id = :i
        """),
        {"u": user_id, "m": reason[:1000], "n": new_item, "i": doc_id},
    )
    db.commit()
    logger.info("Documento %s anulado por el usuario %s; lo reemplaza el %s", doc_id, user_id, new_item)
    return {"anulado": detail(db, doc_id), "reemplazo": detail(db, new_item)}


def verify(db: Session, fingerprint: str) -> dict[str, Any] | None:
    """Public verification of a signed document by its signature fingerprint (None if it is not one)."""
    row = (
        db.execute(
            text(f"SELECT {columns('signed_documents')} FROM signed_documents WHERE signature_hash = :h"),
            {"h": fingerprint},
        )
        .mappings()
        .first()
    )
    if not row:
        return None
    f = dict(row)
    replacement = None
    if f["reemplazado_por"]:
        replacement = db.execute(
            text("SELECT status AS estado, signature_hash AS huella_firma FROM signed_documents WHERE id = :i"),
            {"i": f["reemplazado_por"]},
        ).first()
    return {
        "valido": f["estado"] == "firmado",
        "documento": f["tipo"],
        "titulo": f["titulo"],
        "estado": f["estado"],
        "firmado_en": f["firmado_en"].isoformat(),
        "firma_tipo": f["firma_tipo"],
        "firmante": {k: f["firmante"][k] for k in ("nombre", "profesion", "matricula")},
        "reglas_version": f["reglas_version"],
        "reglas_avaladas": bool((f["aval_reglas"] or {}).get("avalado")),
        "pdf_sha256": f["pdf_firmado_sha256"],
        "huella_firma": f["huella_firma"],
        "huella_contenido": f["huella_contenido"],
        "anulado_en": f["anulado_en"].isoformat() if f["anulado_en"] else None,
        "motivo_anulacion": f["motivo_anulacion"],
        "reemplazado_por": ({"estado": replacement[0], "huella_firma": replacement[1]} if replacement else None),
    }
