# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
"Añadir red" en dos pasos (F25), con nombres sin colisiones (alcance de F13).

1. `crear_importacion`: guarda el archivo y su **informe previo**
   (`api.services.ingesta.informe`) en ``importaciones_red``. No crea ninguna
   red ni escribe en ``epanet/modelos``.
2. `confirmar`: con la decisión del usuario (nombre, población del Art. 61,
   sistema de coordenadas o puntos de control, demostración) crea la red
   inactiva, escribe su ``red_activa.inp`` en UTF-8 y encola la carga; la tarea
   la activa al terminar bien.

Nombres: el código interno se deriva del nombre con transliteración (``Cereté``
→ ``cerete``, ``Ñuñoa`` → ``nunoa``). Si choca con **otra** red se agrega un
sufijo único (``red_norte_2``); nunca se ofrece reemplazarla. El reemplazo solo
ocurre si el usuario eligió explícitamente una red existente y escribió su
nombre exacto como confirmación; el modelo anterior queda en ``backups/``.
Hasta F13 (organizaciones) el código es único en toda la instalación.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errores import ErrorDeDominio
from api.schemas.redes import ConfirmarImportacion, EditarRed
from api.services.ingesta import crs as crs_mod
from api.services.ingesta.informe import construir_informe, resolver_georreferencia, sha256_bytes
from api.services.ingesta.lector import ErrorLectura, leer_inp
from core.config import ROOT_DIR

logger = logging.getLogger(__name__)

LARGO_CODIGO = 50
MAX_BYTES = 50 * 1024 * 1024
TAREA_CARGA = "api.tasks.redes_tasks.run_red_upload_pipeline"
_EXTRA_TRANSLITERACION = {"ß": "ss", "æ": "ae", "ø": "o", "œ": "oe", "đ": "d", "ł": "l", "þ": "th"}


def dir_modelos() -> Path:
    """Carpeta de los modelos activos (la misma que leen el simulador y el importador)."""
    return ROOT_DIR / "epanet" / "modelos"


# ─── Códigos de red ─────────────────────────────────────────────────────────


def codigo_desde_nombre(nombre: str) -> str:
    """Código interno ``[a-z][a-z0-9_]*`` (máx. 50) con transliteración de tildes y eñes."""
    base = "".join(_EXTRA_TRANSLITERACION.get(c, c) for c in nombre.strip().lower())
    base = unicodedata.normalize("NFKD", base)
    base = "".join(c for c in base if not unicodedata.combining(c))
    base = re.sub(r"[^a-z0-9]+", "_", base).strip("_")
    if not base:
        base = "red"
    if not base[0].isalpha():
        base = f"red_{base}"
    return base[:LARGO_CODIGO].rstrip("_")


def codigo_unico(db: Session, base: str) -> str:
    """``base`` si está libre; si no, ``base_2``, ``base_3``… sin pasar de 50 caracteres."""
    existentes = {
        r[0]
        for r in db.execute(
            text("SELECT codigo FROM municipios WHERE codigo = :b OR codigo LIKE :p"),
            {"b": base, "p": base[: LARGO_CODIGO - 4] + "%"},
        )
    }
    if base not in existentes:
        return base
    n = 2
    while True:
        sufijo = f"_{n}"
        candidato = base[: LARGO_CODIGO - len(sufijo)].rstrip("_") + sufijo
        if candidato not in existentes:
            return candidato
        n += 1


# ─── Paso 1: informe previo ─────────────────────────────────────────────────


def crear_importacion(db: Session, contenido: bytes, nombre_archivo: str, usuario_id: int | None) -> dict[str, Any]:
    """Analiza el archivo y guarda la importación pendiente con su informe. No crea la red."""
    if not (nombre_archivo or "").lower().endswith(".inp"):
        raise ErrorDeDominio(400, "Solo se aceptan archivos con extensión .inp")
    try:
        leido = leer_inp(contenido, MAX_BYTES)
    except ErrorLectura as exc:
        raise ErrorDeDominio(exc.http_status, str(exc), **exc.extra) from exc
    informe = construir_informe(contenido, nombre_archivo, leido)
    informe["codigo_sugerido"] = codigo_unico(db, codigo_desde_nombre(informe["nombre_sugerido"]))
    fila = db.execute(
        text("""
        INSERT INTO importaciones_red (usuario_id, nombre_archivo, sha256, contenido, informe)
        VALUES (:u, :n, :sha, :c, CAST(:inf AS JSONB))
        RETURNING id, creado_en
    """),
        {
            "u": usuario_id,
            "n": nombre_archivo[:255],
            "sha": informe["archivo"]["sha256"],
            "c": contenido,
            "inf": json.dumps(informe, default=str),
        },
    ).one()
    db.commit()
    logger.info("Importación %s: %s (%s bytes)", fila[0], nombre_archivo, len(contenido))
    return {"id": str(fila[0]), "estado": "pendiente", "creado_en": fila[1].isoformat(), "informe": informe}


def _importacion(db: Session, importacion_id: str, para_actualizar: bool = False) -> dict[str, Any]:
    try:
        consulta = (
            "SELECT id, estado, nombre_archivo, contenido, informe, red_id, decision, creado_en "
            "FROM importaciones_red WHERE id = CAST(:i AS UUID)"
        )
        fila = db.execute(text(consulta + (" FOR UPDATE" if para_actualizar else "")), {"i": importacion_id})
        r = fila.mappings().first()
    except Exception as exc:  # UUID mal formado → DataError del driver
        db.rollback()
        raise ErrorDeDominio(404, "Importación no encontrada") from exc
    if r is None:
        raise ErrorDeDominio(404, "Importación no encontrada")
    return dict(r)


def obtener_importacion(db: Session, importacion_id: str) -> dict[str, Any]:
    """Informe y estado de una importación (sin el contenido del archivo)."""
    r = _importacion(db, importacion_id)
    return {
        "id": str(r["id"]),
        "estado": r["estado"],
        "nombre_archivo": r["nombre_archivo"],
        "creado_en": r["creado_en"].isoformat(),
        "red_id": r["red_id"],
        "decision": r["decision"],
        "informe": r["informe"],
    }


def descartar(db: Session, importacion_id: str) -> dict[str, Any]:
    """Descarta una importación pendiente (no se crea nada)."""
    r = _importacion(db, importacion_id, para_actualizar=True)
    if r["estado"] != "pendiente":
        raise ErrorDeDominio(409, f"La importación ya está {r['estado']}")
    db.execute(
        text("UPDATE importaciones_red SET estado = 'descartada', contenido = ''::bytea WHERE id = :i"),
        {"i": r["id"]},
    )
    db.commit()
    return {"id": str(r["id"]), "estado": "descartada"}


# ─── Paso 2: confirmación ───────────────────────────────────────────────────


def redes_existentes(db: Session) -> list[dict[str, Any]]:
    """Redes que se pueden elegir para reemplazar: nombre, nodos y fecha de la última carga."""
    filas = db.execute(
        text("""
        SELECT m.id, m.codigo, m.nombre, m.activo, m.es_demostracion, m.actualizado_en,
               (SELECT COUNT(*) FROM nodos n WHERE n.municipio_id = m.id) AS nodos
          FROM municipios m
         ORDER BY m.nombre
    """)
    ).mappings()
    return [
        {**dict(f), "actualizado_en": f["actualizado_en"].isoformat() if f["actualizado_en"] else None} for f in filas
    ]


def _escribir_modelo(codigo: str, texto: str, respaldar: bool) -> Path:
    """Escribe ``red_activa.inp`` (UTF-8) de forma atómica; respalda el anterior si se pide."""
    carpeta = dir_modelos() / codigo
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / "red_activa.inp"
    if respaldar and destino.exists():
        respaldos = carpeta / "backups"
        respaldos.mkdir(exist_ok=True)
        copia = respaldos / f"red_activa_{datetime.now():%Y%m%d_%H%M%S}.inp"
        shutil.copy2(destino, copia)
        logger.info("Respaldo del modelo anterior: %s", copia)
    temporal = carpeta / ".red_activa.inp.tmp"
    temporal.write_text(texto, encoding="utf-8", newline="\n")
    os.replace(temporal, destino)
    return destino


def _poblacion(datos: ConfirmarImportacion) -> int | None:
    if datos.poblacion is None and not datos.poblacion_desconocida:
        raise ErrorDeDominio(
            422,
            "Indique la población servida (elige la presión mínima del Art. 61) o confirme que no se conoce",
            campo="poblacion",
        )
    return datos.poblacion


def _red_a_reemplazar(db: Session, datos: ConfirmarImportacion) -> dict[str, Any] | None:
    if datos.red_existente_id is None:
        return None
    red = (
        db.execute(text("SELECT id, codigo, nombre FROM municipios WHERE id = :i"), {"i": datos.red_existente_id})
        .mappings()
        .first()
    )
    if red is None:
        raise ErrorDeDominio(404, "La red elegida para reemplazar no existe")
    if (datos.confirmacion_texto or "").strip() != red["nombre"]:
        raise ErrorDeDominio(
            422,
            f"Para reemplazar la red escriba su nombre exacto: «{red['nombre']}»",
            campo="confirmacion_texto",
            nombre_esperado=red["nombre"],
        )
    return dict(red)


def confirmar(db: Session, importacion_id: str, datos: ConfirmarImportacion, usuario: dict[str, Any]) -> dict[str, Any]:
    """Crea (o reemplaza, si se eligió) la red y encola su carga. Ver el docstring del módulo."""
    from core.tareas import encolar

    imp = _importacion(db, importacion_id, para_actualizar=True)
    if imp["estado"] != "pendiente":
        raise ErrorDeDominio(409, f"La importación ya está {imp['estado']}")
    informe = imp["informe"]
    if not informe.get("apto"):
        raise ErrorDeDominio(
            422,
            "El modelo tiene errores bloqueantes o EPANET no pudo resolverlo: corríjalo y vuelva a subirlo",
            diagnostico=informe.get("diagnostico"),
            simulacion_prueba=informe.get("simulacion_prueba"),
        )
    poblacion = _poblacion(datos)
    leido = leer_inp(bytes(imp["contenido"]), MAX_BYTES)
    try:
        georreferencia = resolver_georreferencia(
            leido,
            crs=datos.crs,
            puntos_control=[p.model_dump() for p in datos.puntos_control] if datos.puntos_control else None,
            sin_mapa=datos.sin_mapa,
        )
    except crs_mod.ErrorCRS as exc:
        raise ErrorDeDominio(422, str(exc), **exc.extra) from exc
    reemplazo = _red_a_reemplazar(db, datos)
    nombre = datos.nombre.strip()
    campos = {
        "nombre": nombre,
        "depto": datos.departamento,
        "pob": poblacion,
        "demo": datos.es_demostracion,
        "crs": crs_mod.crs_origen(georreferencia),
        "georef": json.dumps(georreferencia),
    }
    if reemplazo:
        codigo, red_id = reemplazo["codigo"], int(reemplazo["id"])
        db.execute(
            text("""
            UPDATE municipios SET nombre = :nombre, departamento = :depto, poblacion = :pob,
                   es_demostracion = :demo, crs_origen = :crs, georreferencia = CAST(:georef AS JSONB)
             WHERE id = :id
        """),
            {**campos, "id": red_id},
        )
    else:
        codigo = codigo_unico(db, codigo_desde_nombre(nombre))
        red_id = db.execute(
            text("""
            INSERT INTO municipios (codigo, nombre, departamento, poblacion, activo,
                                    es_demostracion, crs_origen, georreferencia)
            VALUES (:codigo, :nombre, :depto, :pob, FALSE, :demo, :crs, CAST(:georef AS JSONB))
            RETURNING id
        """),
            {**campos, "codigo": codigo},
        ).scalar_one()
    ruta = _escribir_modelo(codigo, leido.texto_wntr, respaldar=reemplazo is not None)
    decision = {
        "nombre": nombre,
        "codigo": codigo,
        "poblacion": poblacion,
        "departamento": datos.departamento,
        "es_demostracion": datos.es_demostracion,
        "georreferencia": georreferencia,
        "reemplaza_red_id": reemplazo["id"] if reemplazo else None,
        "modelo_sha256": sha256_bytes(leido.texto_wntr.encode("utf-8")),
        "usuario_id": usuario.get("id"),
    }
    db.execute(
        text("""
        UPDATE importaciones_red SET estado = 'confirmada', red_id = :r, decision = CAST(:d AS JSONB),
               confirmado_en = now()
         WHERE id = :i
    """),
        {"r": red_id, "d": json.dumps(decision), "i": imp["id"]},
    )
    task_id = encolar(
        db,
        TAREA_CARGA,
        tipo="upload_red",
        referencia_id=red_id,
        municipio_id=red_id,
        kwargs={
            "inp_path": str(ruta),
            "municipio_id": red_id,
            "municipio_codigo": codigo,
            "activar_ia": False,
            "usuario_id": usuario.get("id"),
        },
    )
    logger.info("Importación %s confirmada: red %s (%s), tarea %s", imp["id"], codigo, red_id, task_id)
    return {
        "mensaje": "Importación confirmada. Carga y simulación inicial en curso.",
        "importacion_id": str(imp["id"]),
        "red_id": red_id,
        "codigo_red": codigo,
        "reemplazo": reemplazo is not None,
        "georreferencia": georreferencia,
        "task_id": task_id,
        "status_url": f"/api/v1/tareas/{task_id}",
    }


def editar_red(db: Session, red_id: int, datos: EditarRed) -> dict[str, Any]:
    """Población, departamento o marca de demostración de una red ya creada."""
    cambios = datos.model_dump(exclude_unset=True)
    if not cambios:
        raise ErrorDeDominio(422, "No hay cambios")
    columnas = {"poblacion": "poblacion", "departamento": "departamento", "es_demostracion": "es_demostracion"}
    asignaciones = ", ".join(f"{columnas[k]} = :{k}" for k in cambios)
    fila = (
        db.execute(
            text(
                f"UPDATE municipios SET {asignaciones} WHERE id = :id "  # noqa: S608 - columnas de una lista cerrada
                "RETURNING id, codigo, nombre, poblacion, departamento, es_demostracion"
            ),
            {**cambios, "id": red_id},
        )
        .mappings()
        .first()
    )
    if fila is None:
        raise ErrorDeDominio(404, "Red no encontrada")
    db.commit()
    return dict(fila)


def sistemas_de_coordenadas() -> list[dict[str, Any]]:
    """Catálogo para el selector de la interfaz (verificado contra pyproj)."""
    return [
        {"codigo": s.codigo, "nombre": s.nombre, "area": s.area_nombre, "geografico": s.geografico}
        for s in sorted(crs_mod.catalogo().values(), key=lambda s: crs_mod._orden(s.codigo))
    ]
