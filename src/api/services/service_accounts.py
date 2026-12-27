# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Management of the service accounts of an organization (E0c, G-E0-26).

An ``admin`` creates and revokes them, with their password again. The key is in the answer of `create`
and nowhere else: the database has its SHA-256. An account is never deleted or reactivated; another one
is created.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.core.service_accounts import SCOPES, generate_key
from api.services.signature import reauthenticate

_SQL_ACCOUNTS = """
    SELECT a.id, a.name, a.scopes, a.token_prefix, a.created_at, c.username AS created_by,
           a.expires_at, a.last_used_at, a.revoked_at, r.username AS revoked_by, a.revocation_reason,
           CASE WHEN a.revoked_at IS NOT NULL THEN 'revocada'
                WHEN a.expires_at <= now() THEN 'vencida'
                ELSE 'vigente' END AS status
      FROM service_accounts a
      LEFT JOIN users c ON c.id = a.created_by
      LEFT JOIN users r ON r.id = a.revoked_by
"""


def _account(row: Any) -> dict[str, Any]:
    return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in dict(row).items()}


def list_items(db: Session) -> list[dict[str, Any]]:
    """Accounts of the organization, the ones in use first. Never the key nor its fingerprint."""
    rows = db.execute(text(_SQL_ACCOUNTS + " ORDER BY a.revoked_at IS NOT NULL, a.created_at DESC, a.id DESC"))
    return [_account(row) for row in rows.mappings()]


def _get(db: Session, account_id: int) -> dict[str, Any]:
    row = db.execute(text(_SQL_ACCOUNTS + " WHERE a.id = :i"), {"i": account_id}).mappings().first()
    if row is None:
        raise DomainError(404, "Cuenta de servicio no encontrada")
    return _account(row)


def create(
    db: Session, admin_id: int, *, name: str, scopes: Iterable[str], expires_at: datetime | None, password: str
) -> dict[str, Any]:
    """Creates the account in the admin's organization. The only answer with the key (``token``)."""
    name = name.strip()
    chosen = [s for s in SCOPES if s in set(scopes)]
    if len(name) < 3:
        raise DomainError(422, "El nombre debe tener al menos 3 caracteres")
    if not chosen:
        raise DomainError(422, "Elija al menos un alcance")
    if expires_at is not None and expires_at <= datetime.now(UTC):
        raise DomainError(422, "El vencimiento debe ser una fecha futura")
    reauthenticate(db, admin_id, password, action="la cuenta de servicio")
    key, sha256, prefix = generate_key()
    try:
        account_id = db.execute(
            text("""
                INSERT INTO service_accounts (name, scopes, token_sha256, token_prefix, created_by, expires_at)
                VALUES (:n, :s, :h, :p, :u, :e)
                RETURNING id
            """),
            {"n": name, "s": chosen, "h": sha256, "p": prefix, "u": admin_id, "e": expires_at},
        ).scalar_one()
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "uq_service_accounts_name" not in str(exc.orig):
            raise
        raise DomainError(409, f"Ya hay una cuenta de servicio sin revocar llamada «{name}»") from exc
    return {**_get(db, account_id), "token": key}


def revoke(db: Session, account_id: int, admin_id: int, *, reason: str, password: str) -> dict[str, Any]:
    """Revokes the account at once and for good. 409 if it already was."""
    reason = reason.strip()
    if len(reason) < 5:
        raise DomainError(422, "El motivo debe tener al menos 5 caracteres")
    if _get(db, account_id)["revoked_at"]:
        raise DomainError(409, "La cuenta de servicio ya estaba revocada")
    reauthenticate(db, admin_id, password, action="la revocación de la cuenta de servicio")
    revoked = db.execute(
        text("""
            UPDATE service_accounts SET revoked_at = now(), revoked_by = :u, revocation_reason = :r
             WHERE id = :i AND revoked_at IS NULL
            RETURNING id
        """),
        {"i": account_id, "u": admin_id, "r": reason},
    ).scalar()
    db.commit()
    if revoked is None:
        raise DomainError(409, "La cuenta de servicio ya estaba revocada")
    return _get(db, account_id)
