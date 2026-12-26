# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
"Añadir red" en dos pasos (F25), con nombres sin colisiones (alcance de F13).

1. `crear_importacion`: guarda el archivo en ``network_imports`` en estado
   ``analizando`` y encola el **informe previo** (`analizar_importacion`, en la
   tarea ``api.tasks.redes_tasks.analizar_importacion``). El análisis de una red
   de 5.000 nodos puede pasar de 30 s (paso 0A de F27): la pantalla sigue el
   progreso con ``GET /redes/importaciones/{id}``. No crea ninguna red ni
   ninguna versión de modelo.
2. `confirmar`: con la decisión del usuario (nombre, población del Art. 61,
   sistema de coordenadas o puntos de control, demostración) crea la red
   inactiva, registra el modelo (UTF-8) como versión activa en el repositorio de
   modelos (F11, ``ModelStore``) y encola la carga; la tarea la activa al
   terminar bien.

Nombres: el código interno se deriva del nombre con transliteración (``Cereté``
→ ``cerete``, ``Ñuñoa`` → ``nunoa``). Si choca con **otra** red se agrega un
sufijo único (``red_norte_2``); nunca se ofrece reemplazarla. El reemplazo solo
ocurre si el usuario eligió explícitamente una red existente y escribió su
nombre exacto como confirmación; el modelo anterior queda en el historial de
versiones de la red (origen ``reemplazo``).
Hasta F13 (organizaciones) el código es único en toda la instalación.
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

from api.core.errores import ErrorDeDominio
from api.schemas.redes import ConfirmarImportacion, EditarRed
from api.services.ingesta import crs as crs_mod
from api.services.ingesta.informe import construir_informe, resolver_georreferencia, sha256_bytes
from api.services.ingesta.lector import ErrorLectura, leer_inp

logger = logging.getLogger(__name__)

LARGO_CODIGO = 50
MAX_BYTES = 50 * 1024 * 1024
TAREA_CARGA = "api.tasks.redes_tasks.run_red_upload_pipeline"
TAREA_ANALISIS = "api.tasks.redes_tasks.analizar_importacion"
_EXTRA_TRANSLITERACION = {"ß": "ss", "æ": "ae", "ø": "o", "œ": "oe", "đ": "d", "ł": "l", "þ": "th"}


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
    # El código es único en toda la plataforma (F13): la RLS solo deja ver las redes de
    # la organización, así que los ocupados se piden a una función que ve todas.
    existentes = {
        r[0]
        for r in db.execute(
            text("SELECT aq_taken_network_codes(:p)"),
            {"p": base[: LARGO_CODIGO - 4]},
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


def nombre_libre(db: Session, nombre: str, excepto: int | None = None) -> None:
    """409 si otra red de la organización ya usa ese nombre visible (D-F11-4, F13).

    La comparación ignora mayúsculas y espacios en los extremos, como el índice
    ``uq_networks_organization_name``. La RLS solo deja ver las redes de la
    organización, así que dos organizaciones pueden tener una red con el mismo nombre.
    """
    otra = db.execute(
        text(
            "SELECT id FROM networks WHERE lower(btrim(name)) = lower(btrim(:n)) "
            "AND (CAST(:e AS INTEGER) IS NULL OR id <> :e) LIMIT 1"
        ),
        {"n": nombre, "e": excepto},
    ).scalar()
    if otra is not None:
        raise ErrorDeDominio(409, f"Ya hay una red llamada «{nombre.strip()}» en su organización", red_id=int(otra))


# ─── Paso 1: informe previo ─────────────────────────────────────────────────


def crear_importacion(db: Session, contenido: bytes, nombre_archivo: str, usuario_id: int | None) -> dict[str, Any]:
    """Guarda el archivo y encola su análisis previo. No crea la red.

    Aquí solo se rechaza lo evidente (extensión, archivo vacío, tamaño); la
    lectura, las coordenadas, el diagnóstico y la simulación de prueba corren en
    la tarea, que deja el informe o el motivo del error en la importación.
    """
    from core.tareas import encolar

    if not (nombre_archivo or "").lower().endswith(".inp"):
        raise ErrorDeDominio(400, "Solo se aceptan archivos con extensión .inp")
    if not contenido.strip():
        raise ErrorDeDominio(400, "El archivo está vacío")
    if len(contenido) > MAX_BYTES:
        raise ErrorDeDominio(413, f"El archivo supera el máximo de {MAX_BYTES // (1024 * 1024)} MB")
    fila = db.execute(
        text("""
        INSERT INTO network_imports (user_id, file_name, sha256, content, report, status, progress)
        VALUES (:u, :n, :sha, :c, NULL, 'analizando', CAST(:prog AS JSONB))
        RETURNING id, created_at AS creado_en
    """),
        {
            "u": usuario_id,
            "n": nombre_archivo[:255],
            "sha": sha256_bytes(contenido),
            "c": contenido,
            "prog": json.dumps({"etapa": "en_cola", "porcentaje": 0, "mensaje": "En cola para analizar"}),
        },
    ).one()
    importacion_id = str(fila[0])

    def vincular(task_id: str) -> None:
        db.execute(
            text("UPDATE network_imports SET task_id = :t WHERE id = CAST(:i AS UUID)"),
            {"t": task_id, "i": importacion_id},
        )

    task_id = encolar(
        db,
        TAREA_ANALISIS,
        tipo="analisis_importacion",
        referencia_id=0,  # la importación tiene UUID; va en los argumentos
        red_id=None,
        kwargs={"importacion_id": importacion_id},
        antes_de_enviar=vincular,
    )
    logger.info(
        "Importación %s: %s (%s bytes) en análisis, tarea %s", importacion_id, nombre_archivo, len(contenido), task_id
    )
    return {
        "id": importacion_id,
        "estado": "analizando",
        "creado_en": fila[1].isoformat(),
        "task_id": task_id,
        "status_url": f"/api/v1/redes/importaciones/{importacion_id}",
        "informe": None,
    }


def guardar_progreso(db: Session, importacion_id: str, etapa: str, porcentaje: int, mensaje: str) -> None:
    """Progreso del análisis. Quien llama lo confirma aparte: la pantalla lo lee mientras sigue."""
    db.execute(
        text("UPDATE network_imports SET progress = CAST(:p AS JSONB) WHERE id = CAST(:i AS UUID)"),
        {"p": json.dumps({"etapa": etapa, "porcentaje": porcentaje, "mensaje": mensaje}), "i": importacion_id},
    )


ProgresoAnalisis = Callable[[str, int, str], None]


def analizar_importacion(db: Session, importacion_id: str, progreso: ProgresoAnalisis | None = None) -> dict[str, Any]:
    """Arma el informe previo de una importación en estado ``analizando`` (lo llama la tarea).

    Si el archivo no se puede leer, la importación queda en ``error`` con el
    motivo en español y sus detalles (p. ej. los identificadores largos); no se
    lanza nada, porque es un resultado esperado del análisis, no una falla.
    """
    imp = _importacion(db, importacion_id)
    if imp["estado"] != "analizando":
        logger.info("Importación %s ya está %s: no se vuelve a analizar", importacion_id, imp["estado"])
        return {"id": importacion_id, "estado": imp["estado"]}
    contenido = bytes(imp["contenido"])

    def en_la_sesion(etapa: str, porcentaje: int, mensaje: str) -> None:
        guardar_progreso(db, importacion_id, etapa, porcentaje, mensaje)

    progreso = progreso or en_la_sesion
    progreso("lectura", 5, "Leyendo el archivo (codificación, secciones y modelo)")
    try:
        leido = leer_inp(contenido, MAX_BYTES)
    except ErrorLectura as exc:
        detalle = {"mensaje": str(exc), "http_status": exc.http_status, **exc.extra}
        db.execute(
            text("""
            UPDATE network_imports SET status = 'error', error = :e, progress = NULL,
                   report = CAST(:d AS JSONB), analyzed_at = now()
             WHERE id = CAST(:i AS UUID)
        """),
            {"e": str(exc), "d": json.dumps({"error_lectura": detalle}, default=str), "i": importacion_id},
        )
        db.commit()
        logger.info("Importación %s no legible: %s", importacion_id, exc)
        return {"id": importacion_id, "estado": "error", "error": str(exc)}
    informe = construir_informe(contenido, imp["nombre_archivo"], leido, progreso=progreso)
    informe["codigo_sugerido"] = codigo_unico(db, codigo_desde_nombre(informe["nombre_sugerido"]))
    db.execute(
        text("""
        UPDATE network_imports SET status = 'pendiente', report = CAST(:inf AS JSONB),
               progress = CAST(:p AS JSONB), error = NULL, analyzed_at = now()
         WHERE id = CAST(:i AS UUID) AND status = 'analizando'
    """),
        {
            "inf": json.dumps(informe, default=str),
            "p": json.dumps({"etapa": "listo", "porcentaje": 100, "mensaje": "Informe previo listo"}),
            "i": importacion_id,
        },
    )
    db.commit()
    logger.info(
        "Importación %s analizada en %s s (apto=%s)", importacion_id, informe["segundos_analisis"], informe["apto"]
    )
    return {"id": importacion_id, "estado": "pendiente", "apto": informe["apto"]}


def _importacion(db: Session, importacion_id: str, para_actualizar: bool = False) -> dict[str, Any]:
    try:
        consulta = (
            "SELECT id, status AS estado, file_name AS nombre_archivo, content AS contenido, report AS informe, network_id AS red_id, decision, created_at AS creado_en, "
            "task_id, progress AS progreso, error, analyzed_at AS analizado_en "
            "FROM network_imports WHERE id = CAST(:i AS UUID)"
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
        "informe": r["informe"] if r["estado"] != "error" else None,
        "task_id": r["task_id"],
        "progreso": r["progreso"],
        "error": r["error"],
        "error_detalle": (r["informe"] or {}).get("error_lectura") if r["estado"] == "error" else None,
        "analizado_en": r["analizado_en"].isoformat() if r["analizado_en"] else None,
    }


def descartar(db: Session, importacion_id: str) -> dict[str, Any]:
    """Descarta una importación pendiente, en análisis o con error (no se crea nada)."""
    r = _importacion(db, importacion_id, para_actualizar=True)
    if r["estado"] not in ("pendiente", "analizando", "error"):
        raise ErrorDeDominio(409, f"La importación ya está {r['estado']}")
    db.execute(
        text("UPDATE network_imports SET status = 'descartada', content = ''::bytea WHERE id = :i"),
        {"i": r["id"]},
    )
    db.commit()
    return {"id": str(r["id"]), "estado": "descartada"}


# ─── Paso 2: confirmación ───────────────────────────────────────────────────


def redes_existentes(db: Session) -> list[dict[str, Any]]:
    """Redes que se pueden elegir para reemplazar: nombre, nodos y fecha de la última carga."""
    filas = db.execute(
        text("""
        SELECT m.id, m.code AS codigo, m.name AS nombre, m.is_active AS activo, m.is_demo AS es_demostracion,
               m.updated_at AS actualizado_en,
               (SELECT COUNT(*) FROM nodes n WHERE n.network_id = m.id) AS nodos
          FROM networks m
         ORDER BY m.name
    """)
    ).mappings()
    return [
        {**dict(f), "actualizado_en": f["actualizado_en"].isoformat() if f["actualizado_en"] else None} for f in filas
    ]


def _registrar_modelo(db: Session, red_id: int, texto: str, reemplazo: bool, usuario_id: int | None) -> int:
    """Registra el modelo (UTF-8) como versión activa de la red y devuelve el id de la versión.

    F11: reemplaza la escritura de ``epanet/modelos/<código>/red_activa.inp``; el
    modelo anterior, si lo había, queda en el historial de versiones.
    """
    from api.services.modelos import ModelStore

    version = ModelStore(db).promover(
        red_id,
        texto.encode("utf-8"),
        origen="reemplazo" if reemplazo else "importacion",
        aprobado_por=usuario_id,
    )
    return version.id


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
        db.execute(
            text("SELECT id, code AS codigo, name AS nombre FROM networks WHERE id = :i"), {"i": datos.red_existente_id}
        )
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
    if imp["estado"] == "analizando":
        raise ErrorDeDominio(409, "El informe previo todavía se está preparando")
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
    nombre_libre(db, nombre, excepto=int(reemplazo["id"]) if reemplazo else None)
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
            UPDATE networks SET name = :nombre, department = :depto, population = :pob,
                   is_demo = :demo, source_crs = :crs, georeference = CAST(:georef AS JSONB)
             WHERE id = :id
        """),
            {**campos, "id": red_id},
        )
    else:
        codigo = codigo_unico(db, codigo_desde_nombre(nombre))
        red_id = db.execute(
            text("""
            INSERT INTO networks (code, name, department, population, is_active,
                                    is_demo, source_crs, georeference)
            VALUES (:codigo, :nombre, :depto, :pob, FALSE, :demo, :crs, CAST(:georef AS JSONB))
            RETURNING id
        """),
            {**campos, "codigo": codigo},
        ).scalar_one()
    version_id = _registrar_modelo(db, red_id, leido.texto_wntr, reemplazo is not None, usuario.get("id"))
    decision = {
        "nombre": nombre,
        "codigo": codigo,
        "poblacion": poblacion,
        "departamento": datos.departamento,
        "es_demostracion": datos.es_demostracion,
        "georreferencia": georreferencia,
        "reemplaza_red_id": reemplazo["id"] if reemplazo else None,
        "modelo_sha256": sha256_bytes(leido.texto_wntr.encode("utf-8")),
        "modelo_version_id": version_id,
        "usuario_id": usuario.get("id"),
    }
    db.execute(
        text("""
        UPDATE network_imports SET status = 'confirmada', network_id = :r, decision = CAST(:d AS JSONB),
               confirmed_at = now()
         WHERE id = :i
    """),
        {"r": red_id, "d": json.dumps(decision), "i": imp["id"]},
    )
    task_id = encolar(
        db,
        TAREA_CARGA,
        tipo="upload_red",
        referencia_id=red_id,
        red_id=red_id,
        kwargs={
            # F11: el worker toma la versión activa del repositorio de modelos
            "inp_path": None,
            "red_id": red_id,
            "red_codigo": codigo,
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
    columnas = {"poblacion": "population", "departamento": "department", "es_demostracion": "is_demo"}
    asignaciones = ", ".join(f"{columnas[k]} = :{k}" for k in cambios)
    fila = (
        db.execute(
            text(
                f"UPDATE networks SET {asignaciones} WHERE id = :id "  # noqa: S608 - columnas de una lista cerrada
                "RETURNING id, code AS codigo, name AS nombre, population AS poblacion, department AS departamento, is_demo AS es_demostracion"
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
