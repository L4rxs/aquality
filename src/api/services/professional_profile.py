# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Professional profile of the signing engineer (F27).

An opinion only has technical and legal value if it is signed by an engineer with a current
professional license (Ley 842 de 2003, COPNIA). The engineer uploads their profile (license
number, certificate of validity in PDF and scanned handwritten signature) and an ``admin``
other than them validates it. Only a **validated profile with a current certificate** can
sign.

Personal data (Ley 1581 de 2012):

- **stated purpose**, which the holder accepts when saving the profile; the date and the
  version of the text are stored;
- **access by role**: the holder sees and edits their own; an ``admin`` sees and validates
  them; nobody else. The public verification of the QR only shows what the signed document
  already shows (name, profession and license number);
- **nothing in the logs**: the ``logging`` messages and the detail of the access log carry
  identifiers (user, profile), never name, license number or files.

The files go to the object storage (F11) with the key ``auditoria/perfiles/<user_id>/…``,
which is included in the F7 backups.
"""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.column_lists import columns
from api.core.errors import DomainError

logger = logging.getLogger(__name__)

PURPOSE_VERSION = "2026-12-05"
PURPOSE = (
    "Autorizo a Aquality y al prestador que opera esta instalación a tratar mi nombre, profesión, número y fecha "
    "de expedición de la matrícula profesional, mi certificado de vigencia y mi firma manuscrita escaneada con "
    "una única finalidad: identificarme como ingeniero responsable de los dictámenes y reportes que firme en la "
    "plataforma, permitir su verificación pública (nombre, profesión y matrícula, mediante el código QR del "
    "documento firmado) y conservar la trazabilidad exigida por la Ley 527 de 1999 y el Decreto 2364 de 2012. "
    "Solo un administrador de la instalación accede al certificado y a la firma para validarlos. Puedo conocer, "
    "actualizar y rectificar mis datos desde esta pantalla (Ley 1581 de 2012). Los documentos ya firmados se "
    "conservan con los datos con que se firmaron."
)
STATUSES = ("pendiente_validacion", "validado", "rechazado")
EXPIRY_NOTICE_DAYS = 30
MAX_CERTIFICATE_BYTES = 5 * 1024 * 1024
MAX_SIGNATURE_BYTES = 1024 * 1024
_LICENSE_NUMBER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .\-/]{2,39}$")
_SIGNATURE_MAGIC = {b"\x89PNG\r\n\x1a\n": ("image/png", "png"), b"\xff\xd8\xff": ("image/jpeg", "jpg")}


def _today() -> date:
    return datetime.now(UTC).date()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def signature_type_of(data: bytes) -> tuple[str, str]:
    """MIME type and extension of the signature image (PNG or JPEG); 422 if it is neither or does not open."""
    for magic, kind in _SIGNATURE_MAGIC.items():
        if data.startswith(magic):
            try:
                from io import BytesIO

                from PIL import Image

                with Image.open(BytesIO(data)) as im:
                    im.verify()
            except Exception as exc:
                raise DomainError(422, "La imagen de la firma está dañada o no se puede leer") from exc
            return kind
    raise DomainError(422, "La firma escaneada debe ser una imagen PNG o JPEG")


def _save(user_id: int, name: str, data: bytes) -> str:
    """F11: certificate and signature in the storage (``auditoria/perfiles/<user>/…``); returns the reference."""
    from api.services import documents

    return documents.save_bytes(f"auditoria/perfiles/{user_id}/{name}", data)


def validity_status(profile: dict[str, Any], today: date | None = None) -> dict[str, Any]:
    """Validity of the certificate: ``vigente`` / ``por_vencer`` (≤ 30 days) / ``vencido`` / ``sin_certificado``."""
    today = today or _today()
    expires_at = profile.get("certificado_vence")
    if isinstance(expires_at, str):
        expires_at = date.fromisoformat(expires_at)
    if not expires_at:
        return {"vigencia": "sin_certificado", "dias_para_vencer": None, "aviso": "Falta el certificado de vigencia."}
    day_count = (expires_at - today).days
    if day_count < 0:
        return {
            "vigencia": "vencido",
            "dias_para_vencer": day_count,
            "aviso": "El certificado de vigencia de la matrícula está vencido: no puede firmar hasta cargar uno nuevo.",
        }
    if day_count <= EXPIRY_NOTICE_DAYS:
        return {
            "vigencia": "por_vencer",
            "dias_para_vencer": day_count,
            "aviso": f"El certificado de vigencia vence en {day_count} días: cargue uno nuevo antes de esa fecha.",
        }
    return {"vigencia": "vigente", "dias_para_vencer": day_count, "aviso": None}


def can_sign(profile: dict[str, Any] | None, today: date | None = None) -> tuple[bool, str | None]:
    """A profile can sign only if it is validated and its certificate is current."""
    if not profile:
        return False, "No tiene un perfil profesional. Cárguelo en «Perfil profesional»."
    if profile.get("activo") is False:
        return False, "Su perfil profesional está desactivado por un administrador."
    if profile["estado"] != "validado":
        return False, "Su perfil profesional no está validado por un administrador."
    if validity_status(profile, today)["vigencia"] in ("vencido", "sin_certificado"):
        return False, "El certificado de vigencia de su matrícula está vencido."
    return True, None


def _row(db: Session, user_id: int) -> dict[str, Any] | None:
    row = (
        db.execute(
            text(f"SELECT {columns('professional_profiles')} FROM professional_profiles WHERE user_id = :u"),
            {"u": user_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def _public_url(p: dict[str, Any]) -> dict[str, Any]:
    """What the API returns of the profile: no file paths."""
    out = {
        k: (v.isoformat() if isinstance(v, (date, datetime)) else v)
        for k, v in p.items()
        if k not in ("certificado_ruta", "firma_ruta")
    }
    out["tiene_certificado"] = bool(p.get("certificado_ruta"))
    out["tiene_firma"] = bool(p.get("firma_ruta"))
    out.update(validity_status(p))
    ok, reason = can_sign(p)
    out["puede_firmar"], out["motivo_no_firma"] = ok, reason
    return out


def get(db: Session, user_id: int) -> dict[str, Any]:
    """The user's profile (or ``{"perfil": None}``), with the purpose they have to accept."""
    p = _row(db, user_id)
    return {
        "perfil": _public_url(p) if p else None,
        "finalidad": PURPOSE,
        "finalidad_version": PURPOSE_VERSION,
    }


def signer_profile(db: Session, user_id: int) -> dict[str, Any] | None:
    """Full row of the profile (with paths), for the signature."""
    return _row(db, user_id)


def save(
    db: Session,
    user_id: int,
    data: dict[str, Any],
    certificate: bytes | None,
    signature: bytes | None,
) -> dict[str, Any]:
    """Creates or updates the holder's profile. Any change returns it to ``pendiente_validacion``.

    ``data``: full name, profession, license number, issue date of the license, issue and expiry
    dates of the certificate, and the acceptance of the data processing (it must be True).
    """
    if not data.get("acepto_tratamiento"):
        raise DomainError(422, "Debe aceptar la finalidad y el tratamiento de sus datos (Ley 1581 de 2012)")
    license_number = (data.get("matricula") or "").strip()
    if not _LICENSE_NUMBER.match(license_number):
        raise DomainError(422, "Número de matrícula profesional inválido")
    today = _today()
    if data["matricula_expedida"] > today:
        raise DomainError(422, "La fecha de expedición de la matrícula no puede ser futura")
    exp, expires_at = data.get("certificado_expedido"), data.get("certificado_vence")
    if exp and exp > today:
        raise DomainError(422, "La fecha de expedición del certificado no puede ser futura")
    if exp and expires_at and expires_at <= exp:
        raise DomainError(422, "El vencimiento del certificado debe ser posterior a su expedición")
    previous = _row(db, user_id)
    if certificate is not None:
        if len(certificate) > MAX_CERTIFICATE_BYTES:
            raise DomainError(413, "El certificado supera 5 MB")
        if not certificate.startswith(b"%PDF-"):
            raise DomainError(422, "El certificado de vigencia debe ser un PDF")
    if signature is not None and len(signature) > MAX_SIGNATURE_BYTES:
        raise DomainError(413, "La firma escaneada supera 1 MB")
    if not previous and (certificate is None or signature is None):
        raise DomainError(422, "Cargue el certificado de vigencia (PDF) y la firma escaneada (PNG o JPEG)")
    if certificate is not None and not (exp and expires_at):
        raise DomainError(422, "Indique la fecha de expedición y de vencimiento del certificado")

    values: dict[str, Any] = {
        "u": user_id,
        "nombre": data["nombre_completo"].strip(),
        "profesion": data["profesion"].strip(),
        "matricula": license_number,
        "m_exp": data["matricula_expedida"],
        "c_exp": exp or (previous or {}).get("certificado_expedido"),
        "c_vence": expires_at or (previous or {}).get("certificado_vence"),
        "fv": PURPOSE_VERSION,
        "c_ruta": (previous or {}).get("certificado_ruta"),
        "c_sha": (previous or {}).get("certificado_sha256"),
        "f_ruta": (previous or {}).get("firma_ruta"),
        "f_sha": (previous or {}).get("firma_sha256"),
        "f_tipo": (previous or {}).get("firma_tipo"),
    }
    if certificate is not None:
        values["c_sha"] = _sha(certificate)
        values["c_ruta"] = _save(user_id, f"certificado_{values['c_sha'][:12]}.pdf", certificate)
    if signature is not None:
        kind, ext = signature_type_of(signature)
        values["f_sha"], values["f_tipo"] = _sha(signature), kind
        values["f_ruta"] = _save(user_id, f"firma_{values['f_sha'][:12]}.{ext}", signature)
    other = db.execute(
        text("SELECT 1 FROM professional_profiles WHERE upper(license_number) = upper(:m) AND user_id <> :u"),
        {"m": license_number, "u": user_id},
    ).first()
    if other:
        raise DomainError(409, "Esa matrícula ya está registrada en otro perfil")
    db.execute(
        text("""
            INSERT INTO professional_profiles (
                user_id, full_name, profession, license_number, license_issued_on,
                certificate_path, certificate_sha256, certificate_issued_on, certificate_expires_on,
                signature_path, signature_sha256, signature_type, consented_at, purpose_version, status)
            VALUES (:u, :nombre, :profesion, :matricula, :m_exp, :c_ruta, :c_sha, :c_exp, :c_vence,
                    :f_ruta, :f_sha, :f_tipo, NOW(), :fv, 'pendiente_validacion')
            ON CONFLICT (user_id) DO UPDATE SET
                full_name = EXCLUDED.full_name, profession = EXCLUDED.profession,
                license_number = EXCLUDED.license_number, license_issued_on = EXCLUDED.license_issued_on,
                certificate_path = EXCLUDED.certificate_path, certificate_sha256 = EXCLUDED.certificate_sha256,
                certificate_issued_on = EXCLUDED.certificate_issued_on, certificate_expires_on = EXCLUDED.certificate_expires_on,
                signature_path = EXCLUDED.signature_path, signature_sha256 = EXCLUDED.signature_sha256,
                signature_type = EXCLUDED.signature_type, consented_at = NOW(),
                purpose_version = EXCLUDED.purpose_version, status = 'pendiente_validacion',
                validated_by = NULL, validated_at = NULL, rejection_reason = NULL, updated_at = NOW()
        """),
        values,
    )
    db.commit()
    p = _row(db, user_id)
    assert p is not None
    logger.info("Perfil profesional %s guardado (usuario %s): pendiente de validación", p["id"], user_id)
    return _public_url(p)


def list_items(db: Session) -> dict[str, Any]:
    """Every profile, for the admin: pending ones first."""
    rows = (
        db.execute(
            text(f"""
            SELECT {columns("professional_profiles", "p")}, u.username FROM professional_profiles p JOIN users u ON u.id = p.user_id
            ORDER BY (p.status = 'pendiente_validacion') DESC, p.updated_at DESC
        """)
        )
        .mappings()
        .all()
    )
    return {"perfiles": [_public_url(dict(f)) for f in rows]}


def by_id(db: Session, profile_id: int) -> dict[str, Any]:
    row = (
        db.execute(
            text(f"SELECT {columns('professional_profiles')} FROM professional_profiles WHERE id = :i"),
            {"i": profile_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise DomainError(404, "Perfil profesional no encontrado")
    return dict(row)


def validate(db: Session, profile_id: int, admin_id: int, approve: bool, reason: str | None) -> dict[str, Any]:
    """An admin other than the holder validates or rejects the profile (409 if it is not pending)."""
    p = by_id(db, profile_id)
    if p["usuario_id"] == admin_id:
        raise DomainError(403, "Nadie puede validar su propio perfil profesional")
    if p["estado"] != "pendiente_validacion":
        raise DomainError(409, "El perfil no está pendiente de validación")
    if approve:
        if not (p["certificado_ruta"] and p["firma_ruta"] and p["certificado_vence"]):
            raise DomainError(422, "El perfil no tiene certificado de vigencia y firma")
        if validity_status(p)["vigencia"] == "vencido":
            raise DomainError(422, "El certificado de vigencia está vencido: no se puede validar")
    elif not (reason or "").strip():
        raise DomainError(422, "Indique el motivo del rechazo")
    db.execute(
        text("""
            UPDATE professional_profiles SET status = :e, validated_by = :a, validated_at = NOW(),
                   rejection_reason = :m, updated_at = NOW()
            WHERE id = :i
        """),
        {
            "e": "validado" if approve else "rechazado",
            "a": admin_id if approve else None,
            "m": None if approve else reason,
            "i": profile_id,
        },
    )
    db.commit()
    logger.info(
        "Perfil profesional %s %s por el admin %s", profile_id, "validado" if approve else "rechazado", admin_id
    )
    return _public_url(by_id(db, profile_id))


def set_active(db: Session, profile_id: int, admin_id: int, is_active: bool, reason: str | None) -> dict[str, Any]:
    """F27b (D-F11-13): an admin deactivates (with a reason) or reactivates a professional profile.

    While inactive it neither signs nor endorses new opinions; its signed documents and the
    access log are kept. 409 if it was already in that status.
    """
    p = by_id(db, profile_id)
    if bool(p.get("activo", True)) == is_active:
        raise DomainError(409, f"El perfil ya está {'activo' if is_active else 'desactivado'}")
    if not is_active and len((reason or "").strip()) < 5:
        raise DomainError(422, "Indique el motivo de la desactivación (al menos 5 caracteres)")
    db.execute(
        text("""
            UPDATE professional_profiles SET is_active = :act,
                   deactivated_at = CASE WHEN :act THEN NULL ELSE NOW() END,
                   deactivated_by = CASE WHEN :act THEN NULL ELSE CAST(:a AS INTEGER) END,
                   deactivation_reason = CASE WHEN :act THEN NULL ELSE CAST(:m AS TEXT) END,
                   updated_at = NOW()
            WHERE id = :i
        """),
        {"act": is_active, "a": admin_id, "m": (reason or "").strip() or None, "i": profile_id},
    )
    db.commit()
    logger.info(
        "Perfil profesional %s %s por el admin %s", profile_id, "reactivado" if is_active else "desactivado", admin_id
    )
    return _public_url(by_id(db, profile_id))


def file(db: Session, profile_id: int, which: str, user_id: int, is_admin: bool) -> tuple[bytes, str, str]:
    """Content, type and download name of the certificate or the signature: only the holder or an admin."""
    from api.services import documents

    p = by_id(db, profile_id)
    if not is_admin and p["usuario_id"] != user_id:
        raise DomainError(403, "Solo el titular o un administrador pueden ver estos archivos")
    if which == "certificado":
        path, kind, name = p["certificado_ruta"], "application/pdf", f"certificado_perfil_{profile_id}.pdf"
        sha = p["certificado_sha256"]
    else:
        path, kind = p["firma_ruta"], p["firma_tipo"] or "image/png"
        name, sha = f"firma_perfil_{profile_id}.{'png' if kind == 'image/png' else 'jpg'}", p["firma_sha256"]
    try:
        content = documents.read(path) if path else None
    except documents.DocumentNotFound:
        content = None
    if content is None:
        raise DomainError(404, "El archivo no está disponible")
    if _sha(content) != sha:
        raise DomainError(409, "El archivo no coincide con su SHA-256 registrado")
    return content, kind, name


def expiring(db: Session, today: date | None = None) -> list[dict[str, Any]]:
    """Validated profiles whose certificate expires in ≤ 30 days or already expired (admin notice)."""
    rows = (
        db.execute(
            text(
                f"SELECT {columns('professional_profiles')} FROM professional_profiles WHERE status = 'validado' AND is_active ORDER BY certificate_expires_on"
            )
        )
        .mappings()
        .all()
    )
    return [
        {"perfil_id": f["id"], "usuario_id": f["usuario_id"], **validity_status(dict(f), today)}
        for f in rows
        if validity_status(dict(f), today)["vigencia"] in ("por_vencer", "vencido")
    ]
