# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Aval profesional del conjunto de reglas (F27).

Un ingeniero con perfil validado y vigente avala la versión vigente del
conjunto de reglas de auditoría (``firma.version_reglas`` sobre las reglas que
evalúa la auditoría). Cada dictamen guarda la versión con que se calculó y,
si esa versión no tiene aval, dice visiblemente "reglas sin aval profesional".

Cambiar una regla cambia la versión: el aval no se arrastra.

F27b (D-F11-12): un aval se revoca con motivo (el ingeniero que lo dio o un
admin); la revocación es inmutable. Un aval revocado, o de un perfil
desactivado, no validado o con el certificado vencido, deja de avalar los
dictámenes **nuevos**; los ya firmados guardan el aval con que se firmaron.
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errores import ErrorDeDominio
from api.services import perfil_profesional

logger = logging.getLogger(__name__)

DECLARACION_AVAL = (
    "Declaro que revisé los valores, el tipo de fuente (normativa con su artículo, o criterio con su justificación) "
    "y el estado de cada regla de esta versión del conjunto de reglas, y que los avalo para calcular los dictámenes "
    "de auditoría de esta instalación."
)


def _reglas_vigentes(db: Session) -> list[dict[str, Any]]:
    from api.services.auditoria.servicio import reglas_actuales

    return list(reglas_actuales(db).values())


def version_vigente(db: Session) -> str:
    from api.services.firma import version_reglas

    return version_reglas(_reglas_vigentes(db))


def _aval_vigente(fila: dict[str, Any], hoy: date | None = None) -> tuple[bool, str | None]:
    """Si un aval sigue avalando dictámenes nuevos, y por qué no."""
    if fila.get("revocado_en"):
        return False, "revocado"
    perfil = {"estado": fila["perfil_estado"], "certificado_vence": fila["certificado_vence"]}
    if fila.get("perfil_activo") is False:
        return False, "perfil desactivado"
    if perfil["estado"] != "validado":
        return False, "perfil no validado"
    if perfil_profesional.estado_vigencia(perfil, hoy)["vigencia"] in ("vencido", "sin_certificado"):
        return False, "certificado de vigencia vencido"
    return True, None


_SQL_AVALES = """
    SELECT a.id, a.rules_version AS reglas_version, a.engineer AS ingeniero, a.engineer_id AS ingeniero_id,
           a.profile_id AS perfil_id, a.endorsed_at AS avalado_en,
           r.revoked_at AS revocado_en, r.reason AS motivo_revocacion,
           p.is_active AS perfil_activo, p.status AS perfil_estado, p.certificate_expires_on AS certificado_vence
    FROM rule_endorsements a
    LEFT JOIN endorsement_revocations r ON r.endorsement_id = a.id
    LEFT JOIN professional_profiles p ON p.id = a.profile_id
"""


def aval_de_version(db: Session, reglas_version: str) -> dict[str, Any]:
    """El aval vigente más reciente de esa versión (``{"avalado": False}`` si ninguno la avala hoy)."""
    filas = (
        db.execute(
            text(_SQL_AVALES + " WHERE a.rules_version = :v ORDER BY a.endorsed_at DESC, a.id DESC"),
            {"v": reglas_version},
        )
        .mappings()
        .all()
    )
    for row in filas:
        if not _aval_vigente(dict(row))[0]:
            continue
        ing = row["ingeniero"]
        return {
            "avalado": True,
            "reglas_version": reglas_version,
            "aval_id": row["id"],
            "nombre": ing["nombre"],
            "matricula": ing["matricula"],
            "fecha": row["avalado_en"].date().isoformat(),
        }
    return {"avalado": False, "reglas_version": reglas_version}


def estado(db: Session) -> dict[str, Any]:
    """Versión vigente del conjunto de reglas, su aval y el historial de avales (con revocaciones)."""
    version = version_vigente(db)
    historial = db.execute(text(_SQL_AVALES + " ORDER BY a.endorsed_at DESC, a.id DESC LIMIT 20")).mappings().all()
    out = []
    for h in historial:
        vigente, motivo = _aval_vigente(dict(h))
        out.append(
            {
                "id": h["id"],
                "reglas_version": h["reglas_version"],
                "nombre": h["ingeniero"]["nombre"],
                "matricula": h["ingeniero"]["matricula"],
                "ingeniero_id": h["ingeniero_id"],
                "avalado_en": h["avalado_en"].isoformat() if isinstance(h["avalado_en"], datetime) else None,
                "vigente": h["reglas_version"] == version,
                "avala": vigente,
                "motivo_no_avala": motivo,
                "revocado_en": h["revocado_en"].isoformat() if isinstance(h["revocado_en"], datetime) else None,
                "motivo_revocacion": h["motivo_revocacion"],
            }
        )
    return {
        "reglas_version": version,
        "aval": aval_de_version(db, version),
        "declaracion": DECLARACION_AVAL,
        "historial": out,
    }


def revocar(db: Session, aval_id: int, usuario_id: int, es_admin: bool, motivo: str) -> dict[str, Any]:
    """Revoca un aval (quien lo dio o un admin), con motivo. 409 si ya estaba revocado.

    Los dictámenes ya firmados no cambian: guardan el aval con que se firmaron.
    """
    motivo = (motivo or "").strip()
    if len(motivo) < 5:
        raise ErrorDeDominio(422, "Indique el motivo de la revocación (al menos 5 caracteres)")
    row = (
        db.execute(
            text(
                "SELECT a.engineer_id AS ingeniero_id, r.id AS revocacion FROM rule_endorsements a "
                "LEFT JOIN endorsement_revocations r ON r.endorsement_id = a.id WHERE a.id = :i"
            ),
            {"i": aval_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise ErrorDeDominio(404, "Aval no encontrado")
    if not es_admin and row["ingeniero_id"] != usuario_id:
        raise ErrorDeDominio(403, "Solo el ingeniero que dio el aval o un administrador pueden revocarlo")
    if row["revocacion"]:
        raise ErrorDeDominio(409, "Ese aval ya está revocado")
    db.execute(
        text("INSERT INTO endorsement_revocations (endorsement_id, revoked_by, reason) VALUES (:a, :u, :m)"),
        {"a": aval_id, "u": usuario_id, "m": motivo},
    )
    db.commit()
    logger.info("Aval %s revocado por el usuario %s", aval_id, usuario_id)
    return estado(db)


def avalar(
    db: Session, usuario_id: int, password: str, acepta_declaracion: bool, reglas_version: str
) -> dict[str, Any]:
    """Aval de la versión vigente. 409 si la versión cambió mientras se revisaba o si ya la avaló."""
    if not acepta_declaracion:
        raise ErrorDeDominio(422, "Debe aceptar la declaración para avalar el conjunto de reglas")
    reglas = _reglas_vigentes(db)
    from api.services.firma import reautenticar, version_reglas

    vigente = version_reglas(reglas)
    if reglas_version != vigente:
        raise ErrorDeDominio(409, "El conjunto de reglas cambió mientras lo revisaba: revise la versión nueva")
    reautenticar(db, usuario_id, password)
    perfil = perfil_profesional.perfil_firmante(db, usuario_id)
    ok, motivo = perfil_profesional.puede_firmar(perfil)
    if not ok or perfil is None:
        raise ErrorDeDominio(403, motivo or "No puede avalar")
    ya = db.execute(
        text("SELECT 1 FROM rule_endorsements WHERE rules_version = :v AND profile_id = :p"),
        {"v": vigente, "p": perfil["id"]},
    ).first()
    if ya:
        raise ErrorDeDominio(409, "Usted ya avaló esta versión del conjunto de reglas")
    ingeniero = {
        "nombre": perfil["nombre_completo"],
        "profesion": perfil["profesion"],
        "matricula": perfil["matricula"],
    }
    db.execute(
        text("""
            INSERT INTO rule_endorsements (rules_version, rules, engineer_id, profile_id, engineer, statement)
            VALUES (:v, CAST(:r AS jsonb), :u, :p, CAST(:i AS jsonb), :d)
        """),
        {
            "v": vigente,
            "r": json.dumps(reglas, default=str),
            "u": usuario_id,
            "p": perfil["id"],
            "i": json.dumps(ingeniero),
            "d": DECLARACION_AVAL,
        },
    )
    db.commit()
    logger.info("Conjunto de reglas %s avalado por el usuario %s", vigente, usuario_id)
    return estado(db)
