# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Aval profesional del conjunto de reglas (F27).

Un ingeniero con perfil validado y vigente avala la versión vigente del
conjunto de reglas de auditoría (``firma.version_reglas`` sobre las reglas que
evalúa la auditoría). Cada dictamen guarda la versión con que se calculó y,
si esa versión no tiene aval, dice visiblemente "reglas sin aval profesional".

Cambiar una regla cambia la versión: el aval no se arrastra.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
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


def aval_de_version(db: Session, reglas_version: str) -> dict[str, Any]:
    """El aval más reciente de esa versión (``{"avalado": False}`` si ninguno la avaló)."""
    row = (
        db.execute(
            text("""
            SELECT id, ingeniero, avalado_en FROM avales_reglas
            WHERE reglas_version = :v ORDER BY avalado_en DESC, id DESC LIMIT 1
        """),
            {"v": reglas_version},
        )
        .mappings()
        .first()
    )
    if not row:
        return {"avalado": False, "reglas_version": reglas_version}
    ing = row["ingeniero"]
    return {
        "avalado": True,
        "reglas_version": reglas_version,
        "aval_id": row["id"],
        "nombre": ing["nombre"],
        "matricula": ing["matricula"],
        "fecha": row["avalado_en"].date().isoformat(),
    }


def estado(db: Session) -> dict[str, Any]:
    """Versión vigente del conjunto de reglas, su aval y el historial de avales."""
    version = version_vigente(db)
    historial = (
        db.execute(
            text(
                "SELECT id, reglas_version, ingeniero, avalado_en FROM avales_reglas ORDER BY avalado_en DESC LIMIT 20"
            )
        )
        .mappings()
        .all()
    )
    return {
        "reglas_version": version,
        "aval": aval_de_version(db, version),
        "declaracion": DECLARACION_AVAL,
        "historial": [
            {
                "id": h["id"],
                "reglas_version": h["reglas_version"],
                "nombre": h["ingeniero"]["nombre"],
                "matricula": h["ingeniero"]["matricula"],
                "avalado_en": h["avalado_en"].isoformat() if isinstance(h["avalado_en"], datetime) else None,
                "vigente": h["reglas_version"] == version,
            }
            for h in historial
        ],
    }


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
        text("SELECT 1 FROM avales_reglas WHERE reglas_version = :v AND perfil_id = :p"),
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
            INSERT INTO avales_reglas (reglas_version, reglas, ingeniero_id, perfil_id, ingeniero, declaracion)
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
