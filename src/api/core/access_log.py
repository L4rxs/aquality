# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Log of accesses and sensitive actions (F2). Table `access_logs`
(sql/legacy/023_bitacora_accesos.sql, now in the Alembic base revision).

It is written on its own connection and committed at once: the record stays even if
the request's transaction fails or is rolled back. If the write fails, it goes to the
error log and the request continues (a login is never blocked by this log).

E0a: the rows are immutable and chained by the database (``0021``, ``0022``). The chain puts the
writes in line, so the wait for its turn is bounded.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import Request
from sqlalchemy import text

from api.core.database import system_session

logger = logging.getLogger(__name__)

# Longest wait for the turn in the chain; a normal write takes milliseconds
LOCK_TIMEOUT = "5s"

# Acciones registradas
LOGIN_OK = "login"
LOGIN_FAILED = "login_fallido"
LOGIN_LOCKED = "login_bloqueado"
LOGOUT = "logout"
REFRESH_REUSED = "refresh_reutilizado"
PASSWORD_CHANGED = "cambio_password"
CALIBRATION_APPROVED = "calibracion_aprobada"
RULE_EDITED = "regla_editada"
REMOTE_CONTROL_REQUESTED = "telecontrol_solicitado"
REMOTE_CONTROL_APPROVED = "telecontrol_aprobado"
REMOTE_CONTROL_REJECTED = "telecontrol_rechazado"
# F7: a backup was restored (recorded by scripts.backup post-restauracion)
BACKUP_RESTORED = "restauracion_respaldo"
# F11: restore whose sequences were moved past those of the replaced database
RESTORED_FROM = "restaurado_desde"
# F6: an admin lifts the login lockout of an IP or a user
LOGIN_UNLOCKED = "login_desbloqueado"
# F12: visit plans and their read-only link for the crew
VISIT_PLAN_CREATED = "plan_visita_creado"
VISIT_PLAN_CLOSED = "plan_visita_cerrado"
VISIT_LINK_CREATED = "enlace_visita_creado"
VISIT_LINK_REVOKED = "enlace_visita_revocado"
VISIT_LINK_USED = "enlace_visita_usado"
VISIT_LINK_REJECTED = "enlace_visita_rechazado"
# F10a step 0: the plan sheet is reprinted with the current link
VISIT_LINK_REPRINTED = "enlace_visita_reimpreso"
# F27: professional profile, electronic signature and rule endorsement (no personal data in the detail)
PROFILE_SAVED = "perfil_profesional_guardado"
PROFILE_VALIDATED = "perfil_profesional_validado"
PROFILE_REJECTED = "perfil_profesional_rechazado"
DOCUMENT_SIGNED = "documento_firmado"
DOCUMENT_SIGNATURE_FAILED = "documento_firma_fallida"
DOCUMENT_VOIDED = "documento_anulado"
DOCUMENT_CHANGE_REJECTED = "documento_modificacion_rechazada"
RULES_ENDORSED = "reglas_avaladas"
# F27b: user and profile management, endorsement revocation and failed validations
USER_CREATED = "usuario_creado"
USER_DEACTIVATED = "usuario_desactivado"
USER_REACTIVATED = "usuario_reactivado"
USER_PASSWORD_RESET = "usuario_password_restablecida"
PROFILE_VALIDATION_REJECTED = "perfil_profesional_validacion_rechazada"
PROFILE_DEACTIVATED = "perfil_profesional_desactivado"
PROFILE_REACTIVATED = "perfil_profesional_reactivado"
RULES_ENDORSEMENT_REVOKED = "reglas_aval_revocado"
# F24c: justified exception by the signing engineer, and denied change of a regulatory rule
EXCEPTION_JUSTIFIED = "auditoria_excepcion_justificada"
REGULATORY_RULE_DENIED = "regla_normativa_denegada"
# E0c: keys other systems connect with. The detail has the id of the account, never the key or its fingerprint
SERVICE_ACCOUNT_CREATED = "cuenta_servicio_creada"
SERVICE_ACCOUNT_REVOKED = "cuenta_servicio_revocada"
SERVICE_ACCOUNT_LISTED = "cuenta_servicio_listada"
SERVICE_ACCOUNT_REJECTED = "cuenta_servicio_rechazada"
# E3a: forged credential of the assistant, and change of the days an organization keeps its sessions
ASSISTANT_CREDENTIAL_REJECTED = "credencial_asistente_rechazada"
ASSISTANT_RETENTION_CHANGED = "asistente_conservacion_cambiada"


def ip_of(request: Request | None) -> str | None:
    """Client IP. Behind Caddy, uvicorn takes it from X-Forwarded-For (--proxy-headers)."""
    if request is None or request.client is None:
        return None
    return request.client.host


def register(
    action: str,
    *,
    request: Request | None = None,
    user: dict[str, Any] | None = None,
    username: str | None = None,
    success: bool = True,
    resource: str | None = None,
    detail: dict[str, Any] | None = None,
    organization_id: int | None = None,
) -> None:
    """Writes one entry. ``organization_id`` is for when there is no user to take it from (E0c)."""
    try:
        # F13: the log is always written (also before the organization is known); a trigger fills in its organization
        # from the user.
        with system_session() as db:
            db.execute(text("SELECT set_config('lock_timeout', :t, TRUE)"), {"t": LOCK_TIMEOUT})
            db.execute(
                text("""
                INSERT INTO access_logs (user_id, username, ip, action, succeeded, resource, detail, organization_id)
                VALUES (:uid, :uname, :ip, :action, :succeeded, :resource, CAST(:detail AS JSONB), :org)
            """),
                {
                    "uid": user.get("id") if user else None,
                    "uname": ((username or (user or {}).get("username") or "")[:150] or None),
                    "ip": ip_of(request),
                    "action": action,
                    "succeeded": success,
                    "resource": resource or (request.url.path if request is not None else None),
                    "detail": json.dumps(detail, default=str) if detail else None,
                    "org": organization_id,
                },
            )
            db.commit()
    except Exception as exc:  # the log never brings a request down
        logger.error("No se pudo escribir en access_logs (%s): %s", action, exc, exc_info=True)
