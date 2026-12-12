# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Bitácora de accesos y acciones sensibles (F2). Tabla `bitacora_accesos`
(sql/legacy/023_bitacora_accesos.sql, hoy en la revisión base de Alembic).

Se escribe en una conexión propia y confirmada al instante: el registro queda
aunque la transacción de la petición falle o se revierta. Si la escritura
falla, se deja en el log de errores y la petición sigue (no se bloquea un login
por la bitácora).
"""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import Request
from sqlalchemy import text

from api.core.database import sesion_de_sistema

logger = logging.getLogger(__name__)

# Acciones registradas
LOGIN_OK = "login"
LOGIN_FALLIDO = "login_fallido"
LOGIN_BLOQUEADO = "login_bloqueado"
LOGOUT = "logout"
REFRESH_REUTILIZADO = "refresh_reutilizado"
CAMBIO_PASSWORD = "cambio_password"
CALIBRACION_APROBADA = "calibracion_aprobada"
REGLA_EDITADA = "regla_editada"
TELECONTROL_SOLICITADO = "telecontrol_solicitado"
TELECONTROL_APROBADO = "telecontrol_aprobado"
TELECONTROL_RECHAZADO = "telecontrol_rechazado"
# F7: restauración de un respaldo (la registra scripts.respaldo post-restauracion)
RESTAURACION_RESPALDO = "restauracion_respaldo"
# F11: restauración con las secuencias avanzadas por encima de la base reemplazada
RESTAURADO_DESDE = "restaurado_desde"
# F6: un admin levanta el bloqueo de login de una IP o de un usuario
LOGIN_DESBLOQUEADO = "login_desbloqueado"
# F12: planes de visita y su enlace de solo lectura para la cuadrilla
PLAN_VISITA_CREADO = "plan_visita_creado"
PLAN_VISITA_CERRADO = "plan_visita_cerrado"
ENLACE_VISITA_CREADO = "enlace_visita_creado"
ENLACE_VISITA_REVOCADO = "enlace_visita_revocado"
ENLACE_VISITA_USADO = "enlace_visita_usado"
ENLACE_VISITA_RECHAZADO = "enlace_visita_rechazado"
# Paso 0 de F10a: la hoja del plan se reimprime con el enlace vigente
ENLACE_VISITA_REIMPRESO = "enlace_visita_reimpreso"
# F27: perfil profesional, firma electrónica y aval de reglas (sin datos personales en el detalle)
PERFIL_GUARDADO = "perfil_profesional_guardado"
PERFIL_VALIDADO = "perfil_profesional_validado"
PERFIL_RECHAZADO = "perfil_profesional_rechazado"
DOCUMENTO_FIRMADO = "documento_firmado"
DOCUMENTO_FIRMA_FALLIDA = "documento_firma_fallida"
DOCUMENTO_ANULADO = "documento_anulado"
DOCUMENTO_MODIFICACION_RECHAZADA = "documento_modificacion_rechazada"
REGLAS_AVALADAS = "reglas_avaladas"
# F27b: gestión de usuarios y perfiles, revocación del aval y validaciones fallidas
USUARIO_CREADO = "usuario_creado"
USUARIO_DESACTIVADO = "usuario_desactivado"
USUARIO_REACTIVADO = "usuario_reactivado"
USUARIO_PASSWORD_RESTABLECIDA = "usuario_password_restablecida"
PERFIL_VALIDACION_RECHAZADA = "perfil_profesional_validacion_rechazada"
PERFIL_DESACTIVADO = "perfil_profesional_desactivado"
PERFIL_REACTIVADO = "perfil_profesional_reactivado"
REGLAS_AVAL_REVOCADO = "reglas_aval_revocado"
# F24c: excepción justificada del ingeniero firmante y cambio de una regla normativa denegado
EXCEPCION_JUSTIFICADA = "auditoria_excepcion_justificada"
REGLA_NORMATIVA_DENEGADA = "regla_normativa_denegada"


def ip_de(request: Request | None) -> str | None:
    """IP del cliente. Detrás de Caddy, uvicorn la toma de X-Forwarded-For (--proxy-headers)."""
    if request is None or request.client is None:
        return None
    return request.client.host


def registrar(
    accion: str,
    *,
    request: Request | None = None,
    usuario: dict[str, Any] | None = None,
    username: str | None = None,
    exito: bool = True,
    recurso: str | None = None,
    detalle: dict[str, Any] | None = None,
) -> None:
    try:
        # F13: la bitácora siempre se escribe (también antes de conocer la organización);
        # su organización la completa el disparador desde el usuario.
        with sesion_de_sistema() as db:
            db.execute(
                text("""
                INSERT INTO bitacora_accesos (usuario_id, username, ip, accion, exito, recurso, detalle)
                VALUES (:uid, :uname, :ip, :accion, :exito, :recurso, CAST(:detalle AS JSONB))
            """),
                {
                    "uid": usuario.get("id") if usuario else None,
                    "uname": ((username or (usuario or {}).get("username") or "")[:150] or None),
                    "ip": ip_de(request),
                    "accion": accion,
                    "exito": exito,
                    "recurso": recurso or (request.url.path if request is not None else None),
                    "detalle": json.dumps(detalle, default=str) if detalle else None,
                },
            )
            db.commit()
    except Exception as exc:  # la bitácora nunca tumba la petición
        logger.error("No se pudo escribir en bitacora_accesos (%s): %s", accion, exc, exc_info=True)
