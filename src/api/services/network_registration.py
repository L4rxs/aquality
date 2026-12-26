# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
"Add network" in two steps (F25), with names that never collide (scope of F13).

1. `create_import`: stores the file in ``network_imports`` with status ``analizando`` and
   enqueues the **preliminary report** (`analyze_import`, in the task
   ``api.tasks.network_tasks.analyze_import``). Analysing a 5,000-node network can take more
   than 30 s (F27 step 0A): the screen follows the progress with
   ``GET /redes/importaciones/{id}``. It creates no network and no model version.
2. `confirm`: with the user's decision (name, art. 61 population, coordinate system or
   control points, demonstration) it creates the inactive network, registers the model
   (UTF-8) as the active version in the model repository (F11, ``ModelStore``) and enqueues
   the load; the task activates the network when it ends well.

Names: the internal code is derived from the name with transliteration (``Cereté`` →
``cerete``, ``Ñuñoa`` → ``nunoa``). If it collides with **another** network a unique suffix
is added (``red_norte_2``); replacing that network is never offered. A replacement only
happens if the user explicitly chose an existing network and typed its exact name as
confirmation; the previous model stays in the network's version history (source
``reemplazo``). The code is unique in the whole installation.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from collections.abc import Callable
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.schemas.networks import ConfirmImport, EditNetwork
from api.services.ingestion import crs as crs_mod
from api.services.ingestion.import_report import build_report, resolve_georeference, sha256_bytes
from api.services.ingestion.reader import ReadError, read_inp

logger = logging.getLogger(__name__)

CODE_LENGTH = 50
MAX_BYTES = 50 * 1024 * 1024
UPLOAD_TASK = "api.tasks.redes_tasks.run_red_upload_pipeline"
ANALYSIS_TASK = "api.tasks.redes_tasks.analizar_importacion"
_EXTRA_TRANSLITERATION = {"ß": "ss", "æ": "ae", "ø": "o", "œ": "oe", "đ": "d", "ł": "l", "þ": "th"}


# ─── Network codes ──────────────────────────────────────────────────────────


def code_from_name(name: str) -> str:
    """Internal code ``[a-z][a-z0-9_]*`` (max. 50) with transliteration of accents and eñes."""
    base = "".join(_EXTRA_TRANSLITERATION.get(c, c) for c in name.strip().lower())
    base = unicodedata.normalize("NFKD", base)
    base = "".join(c for c in base if not unicodedata.combining(c))
    base = re.sub(r"[^a-z0-9]+", "_", base).strip("_")
    if not base:
        base = "red"
    if not base[0].isalpha():
        base = f"red_{base}"
    return base[:CODE_LENGTH].rstrip("_")


def unique_code(db: Session, base: str) -> str:
    """``base`` if it is free; otherwise ``base_2``, ``base_3``… without exceeding 50 characters."""
    # The code is unique in the whole platform (F13): RLS only shows the organization's networks, so the taken ones are
    # asked to a function that sees them all.
    existing_items = {
        r[0]
        for r in db.execute(
            text("SELECT aq_taken_network_codes(:p)"),
            {"p": base[: CODE_LENGTH - 4]},
        )
    }
    if base not in existing_items:
        return base
    n = 2
    while True:
        suffix = f"_{n}"
        candidate = base[: CODE_LENGTH - len(suffix)].rstrip("_") + suffix
        if candidate not in existing_items:
            return candidate
        n += 1


def free_name(db: Session, name: str, except_id: int | None = None) -> None:
    """409 if another network of the organization already uses that visible name (D-F11-4, F13).

    The comparison ignores case and surrounding spaces, like the index
    ``uq_networks_organization_name``. RLS only shows the organization's networks, so two
    organizations can have a network with the same name.
    """
    other = db.execute(
        text(
            "SELECT id FROM networks WHERE lower(btrim(name)) = lower(btrim(:n)) "
            "AND (CAST(:e AS INTEGER) IS NULL OR id <> :e) LIMIT 1"
        ),
        {"n": name, "e": except_id},
    ).scalar()
    if other is not None:
        raise DomainError(409, f"Ya hay una red llamada «{name.strip()}» en su organización", red_id=int(other))


# ─── Paso 1: informe previo ─────────────────────────────────────────────────


def create_import(db: Session, content: bytes, file_name: str, user_id: int | None) -> dict[str, Any]:
    """Stores the file and enqueues its preliminary analysis. It does not create the network.

    Only the obvious is rejected here (extension, empty file, size); the reading, coordinates,
    diagnosis and trial simulation run in the task, which leaves the report or the reason of the
    error in the import.
    """
    from core.tracked_task import enqueue

    if not (file_name or "").lower().endswith(".inp"):
        raise DomainError(400, "Solo se aceptan archivos con extensión .inp")
    if not content.strip():
        raise DomainError(400, "El archivo está vacío")
    if len(content) > MAX_BYTES:
        raise DomainError(413, f"El archivo supera el máximo de {MAX_BYTES // (1024 * 1024)} MB")
    row = db.execute(
        text("""
        INSERT INTO network_imports (user_id, file_name, sha256, content, report, status, progress)
        VALUES (:u, :n, :sha, :c, NULL, 'analizando', CAST(:prog AS JSONB))
        RETURNING id, created_at AS creado_en
    """),
        {
            "u": user_id,
            "n": file_name[:255],
            "sha": sha256_bytes(content),
            "c": content,
            "prog": json.dumps({"etapa": "en_cola", "porcentaje": 0, "mensaje": "En cola para analizar"}),
        },
    ).one()
    import_id = str(row[0])

    def bind_context(task_id: str) -> None:
        db.execute(
            text("UPDATE network_imports SET task_id = :t WHERE id = CAST(:i AS UUID)"),
            {"t": task_id, "i": import_id},
        )

    task_id = enqueue(
        db,
        ANALYSIS_TASK,
        kind="analisis_importacion",
        reference_id=0,  # the import has a UUID; it goes in the arguments
        network_id=None,
        kwargs={"importacion_id": import_id},
        before_send=bind_context,
    )
    logger.info("Importación %s: %s (%s bytes) en análisis, tarea %s", import_id, file_name, len(content), task_id)
    return {
        "id": import_id,
        "estado": "analizando",
        "creado_en": row[1].isoformat(),
        "task_id": task_id,
        "status_url": f"/api/v1/redes/importaciones/{import_id}",
        "informe": None,
    }


def save_progress(db: Session, import_id: str, stage: str, percentage: int, message: str) -> None:
    """Progress of the analysis. The caller commits it separately: the screen reads it meanwhile."""
    db.execute(
        text("UPDATE network_imports SET progress = CAST(:p AS JSONB) WHERE id = CAST(:i AS UUID)"),
        {"p": json.dumps({"etapa": stage, "porcentaje": percentage, "mensaje": message}), "i": import_id},
    )


AnalysisProgress = Callable[[str, int, str], None]


def analyze_import(db: Session, import_id: str, progress: AnalysisProgress | None = None) -> dict[str, Any]:
    """Builds the preliminary report of an import with status ``analizando`` (called by the task).

    If the file cannot be read, the import ends as ``error`` with the reason in Spanish and its
    details (e.g. the long identifiers); nothing is raised, because it is an expected result of
    the analysis, not a failure.
    """
    imp = _import_row(db, import_id)
    if imp["estado"] != "analizando":
        logger.info("Importación %s ya está %s: no se vuelve a analizar", import_id, imp["estado"])
        return {"id": import_id, "estado": imp["estado"]}
    content = bytes(imp["contenido"])

    def in_session(stage: str, percentage: int, message: str) -> None:
        save_progress(db, import_id, stage, percentage, message)

    progress = progress or in_session
    progress("lectura", 5, "Leyendo el archivo (codificación, secciones y modelo)")
    try:
        parsed = read_inp(content, MAX_BYTES)
    except ReadError as exc:
        detail = {"mensaje": str(exc), "http_status": exc.http_status, **exc.extra}
        db.execute(
            text("""
            UPDATE network_imports SET status = 'error', error = :e, progress = NULL,
                   report = CAST(:d AS JSONB), analyzed_at = now()
             WHERE id = CAST(:i AS UUID)
        """),
            {"e": str(exc), "d": json.dumps({"error_lectura": detail}, default=str), "i": import_id},
        )
        db.commit()
        logger.info("Importación %s no legible: %s", import_id, exc)
        return {"id": import_id, "estado": "error", "error": str(exc)}
    report = build_report(content, imp["nombre_archivo"], parsed, progress=progress)
    report["codigo_sugerido"] = unique_code(db, code_from_name(report["nombre_sugerido"]))
    db.execute(
        text("""
        UPDATE network_imports SET status = 'pendiente', report = CAST(:inf AS JSONB),
               progress = CAST(:p AS JSONB), error = NULL, analyzed_at = now()
         WHERE id = CAST(:i AS UUID) AND status = 'analizando'
    """),
        {
            "inf": json.dumps(report, default=str),
            "p": json.dumps({"etapa": "listo", "porcentaje": 100, "mensaje": "Informe previo listo"}),
            "i": import_id,
        },
    )
    db.commit()
    logger.info("Importación %s analizada en %s s (apto=%s)", import_id, report["segundos_analisis"], report["apto"])
    return {"id": import_id, "estado": "pendiente", "apto": report["apto"]}


def _import_row(db: Session, import_id: str, for_update: bool = False) -> dict[str, Any]:
    try:
        query = (
            "SELECT id, status AS estado, file_name AS nombre_archivo, content AS contenido, report AS informe, network_id AS red_id, decision, created_at AS creado_en, "
            "task_id, progress AS progreso, error, analyzed_at AS analizado_en "
            "FROM network_imports WHERE id = CAST(:i AS UUID)"
        )
        row = db.execute(text(query + (" FOR UPDATE" if for_update else "")), {"i": import_id})
        r = row.mappings().first()
    except Exception as exc:  # malformed UUID → DataError from the driver
        db.rollback()
        raise DomainError(404, "Importación no encontrada") from exc
    if r is None:
        raise DomainError(404, "Importación no encontrada")
    return dict(r)


def get_import(db: Session, import_id: str) -> dict[str, Any]:
    """Report and status of an import (without the file's content)."""
    r = _import_row(db, import_id)
    return {
        "id": str(r["id"]),
        "estado": r["estado"],
        "nombre_archivo": r["nombre_archivo"],
        "creado_en": r["creado_en"].isoformat(),
        "red_id": r["red_id"],
        "decision": r["decision"],
        "informe": r["informe"] if r["estado"] != "error" else None,
        "task_id": r["task_id"],
        "progreso": r["progreso"],
        "error": r["error"],
        "error_detalle": (r["informe"] or {}).get("error_lectura") if r["estado"] == "error" else None,
        "analizado_en": r["analizado_en"].isoformat() if r["analizado_en"] else None,
    }


def discard(db: Session, import_id: str) -> dict[str, Any]:
    """Discards an import that is pending, being analysed or in error (nothing is created)."""
    r = _import_row(db, import_id, for_update=True)
    if r["estado"] not in ("pendiente", "analizando", "error"):
        raise DomainError(409, f"La importación ya está {r['estado']}")
    db.execute(
        text("UPDATE network_imports SET status = 'descartada', content = ''::bytea WHERE id = :i"),
        {"i": r["id"]},
    )
    db.commit()
    return {"id": str(r["id"]), "estado": "descartada"}


# ─── Step 2: confirmation ───────────────────────────────────────────────────


def existing_networks(db: Session) -> list[dict[str, Any]]:
    """Networks that can be chosen for replacement: name, nodes and date of the last load."""
    rows = db.execute(
        text("""
        SELECT m.id, m.code AS codigo, m.name AS nombre, m.is_active AS activo, m.is_demo AS es_demostracion,
               m.updated_at AS actualizado_en,
               (SELECT COUNT(*) FROM nodes n WHERE n.network_id = m.id) AS nodos
          FROM networks m
         ORDER BY m.name
    """)
    ).mappings()
    return [
        {**dict(f), "actualizado_en": f["actualizado_en"].isoformat() if f["actualizado_en"] else None} for f in rows
    ]


def _register_model(db: Session, network_id: int, text_value: str, replacement: bool, user_id: int | None) -> int:
    """Registers the model (UTF-8) as the network's active version and returns the version's id.

    F11: replaces writing ``epanet/modelos/<code>/red_activa.inp``; the previous model, if any,
    stays in the version history.
    """
    from api.services.model_versions import ModelStore

    version = ModelStore(db).promote(
        network_id,
        text_value.encode("utf-8"),
        source="reemplazo" if replacement else "importacion",
        approved_by=user_id,
    )
    return version.id


def _population(data: ConfirmImport) -> int | None:
    if data.poblacion is None and not data.poblacion_desconocida:
        raise DomainError(
            422,
            "Indique la población servida (elige la presión mínima del Art. 61) o confirme que no se conoce",
            campo="poblacion",
        )
    return data.poblacion


def _network_to_replace(db: Session, data: ConfirmImport) -> dict[str, Any] | None:
    if data.red_existente_id is None:
        return None
    network = (
        db.execute(
            text("SELECT id, code AS codigo, name AS nombre FROM networks WHERE id = :i"), {"i": data.red_existente_id}
        )
        .mappings()
        .first()
    )
    if network is None:
        raise DomainError(404, "La red elegida para reemplazar no existe")
    if (data.confirmacion_texto or "").strip() != network["nombre"]:
        raise DomainError(
            422,
            f"Para reemplazar la red escriba su nombre exacto: «{network['nombre']}»",
            campo="confirmacion_texto",
            nombre_esperado=network["nombre"],
        )
    return dict(network)


def confirm(db: Session, import_id: str, data: ConfirmImport, user: dict[str, Any]) -> dict[str, Any]:
    """Creates (or replaces, if chosen) the network and enqueues its load. See the module's docstring."""
    from core.tracked_task import enqueue

    imp = _import_row(db, import_id, for_update=True)
    if imp["estado"] == "analizando":
        raise DomainError(409, "El informe previo todavía se está preparando")
    if imp["estado"] != "pendiente":
        raise DomainError(409, f"La importación ya está {imp['estado']}")
    report = imp["informe"]
    if not report.get("apto"):
        raise DomainError(
            422,
            "El modelo tiene errores bloqueantes o EPANET no pudo resolverlo: corríjalo y vuelva a subirlo",
            diagnostico=report.get("diagnostico"),
            simulacion_prueba=report.get("simulacion_prueba"),
        )
    population = _population(data)
    parsed = read_inp(bytes(imp["contenido"]), MAX_BYTES)
    try:
        georeference = resolve_georeference(
            parsed,
            crs=data.crs,
            control_points=[p.model_dump() for p in data.puntos_control] if data.puntos_control else None,
            unmapped=data.sin_mapa,
        )
    except crs_mod.CrsError as exc:
        raise DomainError(422, str(exc), **exc.extra) from exc
    replacement = _network_to_replace(db, data)
    name = data.nombre.strip()
    free_name(db, name, except_id=int(replacement["id"]) if replacement else None)
    fields = {
        "nombre": name,
        "depto": data.departamento,
        "pob": population,
        "demo": data.es_demostracion,
        "crs": crs_mod.source_crs(georeference),
        "georef": json.dumps(georeference),
    }
    if replacement:
        code, network_id = replacement["codigo"], int(replacement["id"])
        db.execute(
            text("""
            UPDATE networks SET name = :nombre, department = :depto, population = :pob,
                   is_demo = :demo, source_crs = :crs, georeference = CAST(:georef AS JSONB)
             WHERE id = :id
        """),
            {**fields, "id": network_id},
        )
    else:
        code = unique_code(db, code_from_name(name))
        network_id = db.execute(
            text("""
            INSERT INTO networks (code, name, department, population, is_active,
                                    is_demo, source_crs, georeference)
            VALUES (:codigo, :nombre, :depto, :pob, FALSE, :demo, :crs, CAST(:georef AS JSONB))
            RETURNING id
        """),
            {**fields, "codigo": code},
        ).scalar_one()
    version_id = _register_model(db, network_id, parsed.wntr_text, replacement is not None, user.get("id"))
    decision = {
        "nombre": name,
        "codigo": code,
        "poblacion": population,
        "departamento": data.departamento,
        "es_demostracion": data.es_demostracion,
        "georreferencia": georeference,
        "reemplaza_red_id": replacement["id"] if replacement else None,
        "modelo_sha256": sha256_bytes(parsed.wntr_text.encode("utf-8")),
        "modelo_version_id": version_id,
        "usuario_id": user.get("id"),
    }
    db.execute(
        text("""
        UPDATE network_imports SET status = 'confirmada', network_id = :r, decision = CAST(:d AS JSONB),
               confirmed_at = now()
         WHERE id = :i
    """),
        {"r": network_id, "d": json.dumps(decision), "i": imp["id"]},
    )
    task_id = enqueue(
        db,
        UPLOAD_TASK,
        kind="upload_red",
        reference_id=network_id,
        network_id=network_id,
        kwargs={
            # F11: the worker takes the active version from the model repository
            "inp_path": None,
            "red_id": network_id,
            "red_codigo": code,
            "activar_ia": False,
            "usuario_id": user.get("id"),
        },
    )
    logger.info("Importación %s confirmada: red %s (%s), tarea %s", imp["id"], code, network_id, task_id)
    return {
        "mensaje": "Importación confirmada. Carga y simulación inicial en curso.",
        "importacion_id": str(imp["id"]),
        "red_id": network_id,
        "codigo_red": code,
        "reemplazo": replacement is not None,
        "georreferencia": georeference,
        "task_id": task_id,
        "status_url": f"/api/v1/tareas/{task_id}",
    }


def edit_network(db: Session, network_id: int, data: EditNetwork) -> dict[str, Any]:
    """Population, department or demonstration mark of an existing network."""
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise DomainError(422, "No hay cambios")
    columns = {"poblacion": "population", "departamento": "department", "es_demostracion": "is_demo"}
    assignments = ", ".join(f"{columns[k]} = :{k}" for k in changes)
    row = (
        db.execute(
            text(
                f"UPDATE networks SET {assignments} WHERE id = :id "  # noqa: S608 - columns from a closed list
                "RETURNING id, code AS codigo, name AS nombre, population AS poblacion, department AS departamento, is_demo AS es_demostracion"
            ),
            {**changes, "id": network_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        raise DomainError(404, "Red no encontrada")
    db.commit()
    return dict(row)


def coordinate_systems() -> list[dict[str, Any]]:
    """Catalogue for the interface's selector (checked against pyproj)."""
    return [
        {"codigo": s.code, "nombre": s.name, "area": s.area_name, "geografico": s.geographic}
        for s in sorted(crs_mod.catalog().values(), key=lambda s: crs_mod._order(s.code))
    ]
