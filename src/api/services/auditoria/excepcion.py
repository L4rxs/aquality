# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Excepción justificada del ingeniero firmante sobre un dictamen RECHAZADO (F24c, D-M2-5).

Criterio técnico del ingeniero civil revisor (ADR 0017): cuando lo único que rechaza un
dictamen es que el proyecto lleva a usuarios existentes por debajo del límite absoluto
del art. 61 con una caída mayor o igual al umbral de revisión, el ingeniero firmante puede
emitir APROBADO CON OBSERVACIONES escribiendo la justificación técnica y las medidas de
mitigación. Nunca para un incumplimiento del propio proyecto.

El dictamen conserva el veredicto automático original y muestra la excepción con nombre y
matrícula. La excepción se emite antes de firmar: un dictamen firmado es inmutable (se
anula y se reemplaza, y la excepción se emite sobre el reemplazo).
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
from api.core.errores import ErrorDeDominio
from api.services import documentos, firma, perfil_profesional
from api.services.auditoria import dictamen, motor

logger = logging.getLogger(__name__)

MIN_CARACTERES = 20


def emitir(
    db: Session, pid: int, run_id: int, usuario_id: int, justificacion: str, mitigacion: str, password: str
) -> dict[str, Any]:
    """Registra la excepción justificada y regenera el dictamen pendiente de firma.

    409 si la auditoría no está RECHAZADA, si algo más que usuarios existentes la rechaza, si ya
    tiene una excepción o si el dictamen ya está firmado; 422 sin justificación o mitigación;
    403 con contraseña incorrecta o sin un perfil profesional que pueda firmar.
    """
    justificacion, mitigacion = (justificacion or "").strip(), (mitigacion or "").strip()
    if len(justificacion) < MIN_CARACTERES or len(mitigacion) < MIN_CARACTERES:
        raise ErrorDeDominio(
            422,
            f"La justificación técnica y las medidas de mitigación son obligatorias (al menos {MIN_CARACTERES} "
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
        raise ErrorDeDominio(404, "Auditoría no encontrada")
    if run["estado"] != "completado" or run["veredicto"] != "RECHAZADO":
        raise ErrorDeDominio(409, "La excepción justificada solo se emite sobre un dictamen RECHAZADO")
    if run["excepcion"]:
        raise ErrorDeDominio(409, "Esta auditoría ya tiene una excepción justificada")
    if not (run["resumen"] or {}).get("excepcion_posible"):
        raise ErrorDeDominio(
            409,
            "La excepción solo cabe cuando lo único que rechaza el dictamen son usuarios existentes llevados por "
            "debajo del límite absoluto del art. 61; un incumplimiento del propio proyecto no admite excepción",
        )
    doc = firma.de_referencia(db, "dictamen_auditoria", run_id)
    if not doc or doc["estado"] != "pendiente_firma":
        raise ErrorDeDominio(
            409, "El dictamen ya está firmado: anúlelo y reemplácelo antes de emitir una excepción justificada"
        )
    firma.reautenticar(db, usuario_id, password)
    perfil = perfil_profesional.perfil_firmante(db, usuario_id)
    ok, motivo = perfil_profesional.puede_firmar(perfil)
    if not ok or perfil is None:
        raise ErrorDeDominio(403, motivo or "Solo un ingeniero que puede firmar emite una excepción justificada")

    completo = db.execute(
        text("SELECT render_data AS datos_render FROM signed_documents WHERE id = :i"), {"i": doc["id"]}
    )
    datos_render = completo.scalar_one()
    resultado = datos_render["resultado"]
    usuarios = sorted(
        h["elemento_id"]
        for h in resultado["hallazgos"]
        if h["severidad"] == "incumple" and h["elemento_tipo"] == "red_existente"
    )
    excepcion = {
        "justificacion": justificacion[:4000],
        "mitigacion": mitigacion[:4000],
        "usuario_id": usuario_id,
        "perfil_id": perfil["id"],
        "nombre": perfil["nombre_completo"],
        "profesion": perfil["profesion"],
        "matricula": perfil["matricula"],
        "emitida_en": datetime.now(UTC).isoformat(),
        "veredicto_automatico": run["veredicto"],
        "usuarios_existentes": usuarios,
    }
    resultado = {
        **resultado,
        "veredicto_automatico": run["veredicto"],
        "veredicto": "APROBADO_CON_OBSERVACIONES",
        "excepcion": excepcion,
    }
    hu = motor.huella({"huella_original": run["huella_sha256"], "excepcion": excepcion})
    datos_render = {
        **datos_render,
        "resultado": resultado,
        "huella": hu,
        "url_verificacion": firma.url_verificacion(hu),
    }
    datos_render = json.loads(json.dumps(datos_render, default=str))

    trabajo = Path(tempfile.mkdtemp(prefix="aq_excepcion_"))
    try:
        ruta = str(trabajo / f"dictamen_{run['id_visible']}_excepcion.pdf")
        dictamen.generar_pdf(
            ruta,
            {
                **datos_render,
                "firma": None,
                "aval": firma.estado_aval(db, doc["reglas_version"]),
                "reglas_version": doc["reglas_version"],
            },
        )
        pdf_sha = dictamen.sha256_archivo(ruta)
        ref = documentos.guardar_archivo(
            ruta, f"auditoria/{pid}/dictamen_{run['id_visible']}_excepcion.pdf", tipo_contenido="application/pdf"
        )
    finally:
        shutil.rmtree(trabajo, ignore_errors=True)

    db.execute(
        text("""
            UPDATE audit_runs SET verdict = 'APROBADO_CON_OBSERVACIONES', automatic_verdict = :va,
                exception = CAST(:e AS jsonb), fingerprint_sha256 = :h, pdf_path = :p, pdf_sha256 = :s
            WHERE id = :i
        """),
        {"va": run["veredicto"], "e": json.dumps(excepcion), "h": hu, "p": ref, "s": pdf_sha, "i": run_id},
    )
    db.execute(
        text("""
            UPDATE signed_documents SET content_hash = :h, render_data = CAST(:d AS jsonb),
                base_pdf_path = :p, base_pdf_sha256 = :s
            WHERE id = :i AND status = 'pendiente_firma'
        """),
        {"h": hu, "d": json.dumps(datos_render), "p": ref, "s": pdf_sha, "i": doc["id"]},
    )
    db.commit()
    logger.info("Excepción justificada en la auditoría %s por el usuario %s", run_id, usuario_id)
    return excepcion
