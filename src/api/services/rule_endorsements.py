# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Professional endorsement of the rule set (F27).

An engineer with a validated and current profile endorses the current version of the audit
rule set (``signature.rules_version`` over the rules the audit evaluates). Each opinion stores
the version it was computed with and, if that version has no endorsement, visibly says
"reglas sin aval profesional".

Changing a rule changes the version: the endorsement is not carried over.

F27b (D-F11-12): an endorsement is revoked with a reason (by the engineer who gave it or an
admin); the revocation is immutable. An endorsement that is revoked, or from a profile that is
inactive, not validated or with an expired certificate, no longer endorses **new** opinions;
those already signed keep the endorsement they were signed with.
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.core.stored_json import to_api
from api.services import professional_profile

logger = logging.getLogger(__name__)

ENDORSEMENT_STATEMENT = (
    "Declaro que revisé los valores, el tipo de fuente (normativa con su artículo, o criterio con su justificación) "
    "y el estado de cada regla de esta versión del conjunto de reglas, y que los avalo para calcular los dictámenes "
    "de auditoría de esta instalación."
)


def _current_rules(db: Session) -> list[dict[str, Any]]:
    from api.services.audit.service import current_rules

    return list(current_rules(db).values())


def current_version(db: Session) -> str:
    from api.services.signature import rules_version

    return rules_version(_current_rules(db))


def _current_endorsement(row: dict[str, Any], today: date | None = None) -> tuple[bool, str | None]:
    """Whether an endorsement still endorses new opinions, and why not."""
    if row.get("revoked_at"):
        return False, "revocado"
    profile = {"status": row["profile_status"], "certificate_expires_on": row["certificate_expires_on"]}
    if row.get("profile_active") is False:
        return False, "perfil desactivado"
    if profile["status"] != "validado":
        return False, "perfil no validado"
    if professional_profile.validity_status(profile, today)["validity"] in ("vencido", "sin_certificado"):
        return False, "certificado de vigencia vencido"
    return True, None


_SQL_ENDORSEMENTS = """
    SELECT a.id, a.rules_version, a.engineer, a.engineer_id,
           a.profile_id, a.endorsed_at,
           r.revoked_at, r.reason AS revocation_reason,
           p.is_active AS profile_active, p.status AS profile_status, p.certificate_expires_on
    FROM rule_endorsements a
    LEFT JOIN endorsement_revocations r ON r.endorsement_id = a.id
    LEFT JOIN professional_profiles p ON p.id = a.profile_id
"""


def endorsement_for_version(db: Session, rules_version: str) -> dict[str, Any]:
    """Most recent current endorsement of that version (``{"avalado": False}`` if none endorses it today)."""
    rows = (
        db.execute(
            text(_SQL_ENDORSEMENTS + " WHERE a.rules_version = :v ORDER BY a.endorsed_at DESC, a.id DESC"),
            {"v": rules_version},
        )
        .mappings()
        .all()
    )
    for row in rows:
        if not _current_endorsement(dict(row))[0]:
            continue
        engineer = row["engineer"]
        return {
            "avalado": True,
            "reglas_version": rules_version,
            "aval_id": row["id"],
            "nombre": engineer["nombre"],
            "matricula": engineer["matricula"],
            "fecha": row["endorsed_at"].date().isoformat(),
        }
    return {"avalado": False, "reglas_version": rules_version}


def status(db: Session) -> dict[str, Any]:
    """Current version of the rule set, its endorsement and the endorsement history (with revocations)."""
    version = current_version(db)
    history = db.execute(text(_SQL_ENDORSEMENTS + " ORDER BY a.endorsed_at DESC, a.id DESC LIMIT 20")).mappings().all()
    out = []
    for h in history:
        current, reason = _current_endorsement(dict(h))
        out.append(
            {
                "id": h["id"],
                "rules_version": h["rules_version"],
                "name": h["engineer"]["nombre"],
                "license_number": h["engineer"]["matricula"],
                "engineer_id": h["engineer_id"],
                "endorsed_at": h["endorsed_at"].isoformat() if isinstance(h["endorsed_at"], datetime) else None,
                "is_current": h["rules_version"] == version,
                "endorses": current,
                "not_endorsing_reason": reason,
                "revoked_at": h["revoked_at"].isoformat() if isinstance(h["revoked_at"], datetime) else None,
                "revocation_reason": h["revocation_reason"],
            }
        )
    return {
        "rules_version": version,
        "endorsement": to_api(endorsement_for_version(db, version)),
        "statement": ENDORSEMENT_STATEMENT,
        "history": out,
    }


def revoke(
    db: Session, endorsement_id: int, user_id: int, is_admin: bool, reason: str, password: str
) -> dict[str, Any]:
    """Revokes an endorsement (whoever gave it or an admin), with a reason and the password again.

    409 if it was already revoked.

    Opinions already signed do not change: they keep the endorsement they were signed with.
    """
    reason = (reason or "").strip()
    if len(reason) < 5:
        raise DomainError(422, "Indique el motivo de la revocación (al menos 5 caracteres)")
    row = (
        db.execute(
            text(
                "SELECT a.engineer_id, r.id AS revocation_id FROM rule_endorsements a "
                "LEFT JOIN endorsement_revocations r ON r.endorsement_id = a.id WHERE a.id = :i"
            ),
            {"i": endorsement_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise DomainError(404, "Aval no encontrado")
    if not is_admin and row["engineer_id"] != user_id:
        raise DomainError(403, "Solo el ingeniero que dio el aval o un administrador pueden revocarlo")
    if row["revocation_id"]:
        raise DomainError(409, "Ese aval ya está revocado")
    from api.services.signature import reauthenticate

    reauthenticate(db, user_id, password, action="la revocación del aval")
    db.execute(
        text("INSERT INTO endorsement_revocations (endorsement_id, revoked_by, reason) VALUES (:a, :u, :m)"),
        {"a": endorsement_id, "u": user_id, "m": reason},
    )
    db.commit()
    logger.info("Aval %s revocado por el usuario %s", endorsement_id, user_id)
    return status(db)


def endorse(db: Session, user_id: int, password: str, accepts_statement: bool, reviewed_version: str) -> dict[str, Any]:
    """Endorses the current version. 409 if the version changed during the review or was already endorsed by them."""
    if not accepts_statement:
        raise DomainError(422, "Debe aceptar la declaración para avalar el conjunto de reglas")
    rules = _current_rules(db)
    from api.services.signature import reauthenticate, rules_version

    current = rules_version(rules)
    if reviewed_version != current:
        raise DomainError(409, "El conjunto de reglas cambió mientras lo revisaba: revise la versión nueva")
    reauthenticate(db, user_id, password)
    profile = professional_profile.signer_profile(db, user_id)
    ok, reason = professional_profile.can_sign(profile)
    if not ok or profile is None:
        raise DomainError(403, reason or "No puede avalar")
    already = db.execute(
        text("SELECT 1 FROM rule_endorsements WHERE rules_version = :v AND profile_id = :p"),
        {"v": current, "p": profile["id"]},
    ).first()
    if already:
        raise DomainError(409, "Usted ya avaló esta versión del conjunto de reglas")
    engineer = {
        "nombre": profile["full_name"],
        "profesion": profile["profession"],
        "matricula": profile["license_number"],
    }
    db.execute(
        text("""
            INSERT INTO rule_endorsements (rules_version, rules, engineer_id, profile_id, engineer, statement)
            VALUES (:v, CAST(:r AS jsonb), :u, :p, CAST(:i AS jsonb), :d)
        """),
        {
            "v": current,
            "r": json.dumps(rules, default=str),
            "u": user_id,
            "p": profile["id"],
            "i": json.dumps(engineer),
            "d": ENDORSEMENT_STATEMENT,
        },
    )
    db.commit()
    logger.info("Conjunto de reglas %s avalado por el usuario %s", current, user_id)
    return status(db)
