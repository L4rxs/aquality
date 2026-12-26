#!/usr/bin/env python3
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Aquality — Respaldos y restauración (F7): lo que corre dentro de la imagen `api`.

Lo llaman ``scripts/respaldo.sh`` y ``scripts/restore.sh`` desde el host con
``docker compose run``/``exec``. Solo lee la base y los volúmenes; la única
escritura es ``post-restauracion``.

Subcomandos:

``manifiesto``
    JSON con lo que el respaldo promete reproducir: los dictámenes completados
    (huella y SHA-256 del PDF), los reportes (SHA-256), los `.inp` auditados,
    las migraciones aplicadas, conteos de tablas y las tareas abiertas en ese
    momento. Incluye ``problemas_origen``: inconsistencias que ya existían en
    el origen (un archivo faltante, por ejemplo), para que la verificación de
    la restauración no las confunda con un daño del respaldo.

``exportar-almacen`` / ``importar-almacen``
    F11: los modelos, dictámenes, PDF firmados, reportes y perfiles viven en el
    almacén de objetos (local, S3 o Azure). ``exportar-almacen`` escribe en
    stdout un tar con cada objeto (``almacen/<clave>``) y un índice
    ``almacen.json`` (SHA-256 y si es inmutable). ``importar-almacen`` lo lee de
    stdin y vuelve a subir cada objeto; los inmutables, con bloqueo. Un objeto
    bloqueado que ya existe con el mismo contenido no se toca (S3 y Azure no
    dejan borrarlo); con otro contenido es un fallo.

``revisar-almacen``
    F27b: revisión del almacén sin cambiar nada. Cuenta los objetos por prefijo
    (cuántos, cuánto ocupan, cuántos bloqueados) y comprueba lo que la base
    promete: que cada versión de modelo esté en ``modelos/<sha256>.inp`` con
    ese SHA-256, que cada PDF firmado exista con su SHA-256 y bloqueado. Sale
    con 1 si falta algo. Los objetos sin fila que los mencione (posteriores a
    un respaldo restaurado) solo se cuentan; su conciliación queda para F20.

``secuencias``
    JSON con el último valor de cada secuencia y el último ``id`` de
    ``audit_runs`` y ``generated_reports`` de la base actual. ``restore.sh`` lo
    toma **antes** de reemplazarla.

``post-restauracion --respaldo NOMBRE [--antes RUTA|-]``
    Redis no se respalda (ver docs/operacion/GUIA_BACKUP_RESTORE.md, "Redis"). Las
    tareas que el respaldo dejó en cola o en curso no tienen mensaje en el
    Redis restaurado, así que nunca terminarían: se marcan ``error`` con un
    motivo explícito para que el usuario las vuelva a lanzar. También pasan a
    error, en cascada, el run de auditoría, la calibración y el escenario
    ligados. Registra la restauración en ``access_logs``. Con ``--antes``
    (la salida de ``secuencias``), avanza cada secuencia por encima del valor
    que tenía la base reemplazada y registra el evento ``restaurado_desde``:
    ningún número ya entregado se repite en un documento nuevo (F11).

``verificar [--manifiesto RUTA|-] [--url-api URL]``
    Recalcula el SHA-256 de cada dictamen, reporte, documento firmado y `.inp` auditado contra lo
    registrado en la base. Con manifiesto: cada dictamen y reporte del
    respaldo existe con las mismas huellas, cada archivo respaldado tiene el
    mismo SHA-256, cada objeto del almacén respaldado está con el mismo SHA-256
    (y bloqueado si lo estaba) y los conteos no bajan. Con ``--url-api``: la verificación
    pública de cada dictamen (``/auditoria/verificar/{huella}``) responde
    ``valido`` con el mismo SHA-256 del PDF. Sale con código 1 si algo falla.

Uso (dentro de la imagen):
    python -m scripts.respaldo manifiesto > manifiesto_bd.json
    python -m scripts.respaldo post-restauracion --respaldo aquality_20261123T020000Z
    python -m scripts.respaldo verificar --manifiesto - --url-api http://localhost:8000 < manifiesto.json
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sys
import tarfile
import urllib.error
import urllib.request
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import text

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

from api.core.bitacora import RESTAURACION_RESPALDO, RESTAURADO_DESDE  # noqa: E402
from api.core.database import engine  # noqa: E402
from api.services import documentos  # noqa: E402
from api.services.almacen import ObjetoInmutable, almacen  # noqa: E402

# Volúmenes anteriores a F11, relativos a /app en la imagen: se siguen respaldando para las
# filas que guardan la ruta vieja y para la migración al almacén (``migracion_almacen``)
CARPETAS_RESPALDADAS = ("epanet/modelos", "epanet/calibrados", "epanet/auditoria", "reportes")

# Tablas cuyo conteo se registra; tras restaurar no puede bajar
TABLAS_CONTEO = (
    "networks",
    "users",
    "nodes",
    "pipes",
    "audit_projects",
    "audit_runs",
    "audit_findings",
    "signed_documents",
    "model_versions",
    "generated_reports",
    "calibrations",
    "scenarios",
    "field_measurements",
    "access_logs",
    "async_tasks",
)

ESTADOS_TAREA_ABIERTA = ("PENDIENTE", "PENDING", "IN_PROGRESS")


def nombre_actual(nombre: str) -> str:
    """Nombre de hoy de una tabla o secuencia. E0i2 las pasó al inglés: los respaldos anteriores traen el viejo."""
    from alembic.script import ScriptDirectory

    from scripts.migraciones import configuracion

    revision = ScriptDirectory.from_config(configuracion("postgresql://x@localhost/x")).get_revision(
        "0020b_english_schema"
    )
    return str(revision.module.english(nombre))


def sha256_archivo(ruta: str) -> str | None:
    """SHA-256 del documento o None si no existe.

    F11: una referencia ``obj:`` o una ruta de un volumen anterior se lee del
    almacén de objetos (y, si no está, del disco); otra ruta, del disco.
    """
    if documentos.clave_de(ruta) is not None:
        return documentos.sha256(ruta)
    try:
        h = hashlib.sha256()
        with open(ruta, "rb") as f:
            for bloque in iter(lambda: f.read(1 << 20), b""):
                h.update(bloque)
        return h.hexdigest()
    except FileNotFoundError:
        return None


# ─── Lectura de la base ──────────────────────────────────────────────────────


def _dictamenes(conn) -> list[dict]:
    filas = (
        conn.execute(
            text("""
        SELECT id, project_id, verdict AS veredicto, fingerprint_sha256 AS huella_sha256, pdf_sha256,
               pdf_path AS pdf_ruta
          FROM audit_runs
         WHERE status = 'completado' AND fingerprint_sha256 IS NOT NULL
         ORDER BY id
    """)
        )
        .mappings()
        .all()
    )
    return [
        {
            "run_id": f["id"],
            "proyecto_id": f["project_id"],
            "veredicto": f["veredicto"],
            "huella_sha256": f["huella_sha256"],
            "pdf_sha256": f["pdf_sha256"],
            "pdf_ruta": f["pdf_ruta"],
        }
        for f in filas
    ]


def _reportes(conn) -> list[dict]:
    filas = (
        conn.execute(
            text("""
        SELECT id, sha256 AS sha256_hash, file_path AS ruta_archivo, status AS estado
          FROM generated_reports
         WHERE file_path IS NOT NULL
         ORDER BY id
    """)
        )
        .mappings()
        .all()
    )
    return [
        {"id": f["id"], "sha256": f["sha256_hash"], "ruta": f["ruta_archivo"], "estado": f["estado"]} for f in filas
    ]


def _firmados(conn) -> list[dict]:
    """PDF base y firmado de cada documento de firma (F27). Sin la tabla falla: callarlo sería no verificar los firmados."""
    filas = (
        conn.execute(
            text("""
        SELECT id, status AS estado, base_pdf_path AS pdf_base_ruta, base_pdf_sha256 AS pdf_base_sha256,
               signed_pdf_path AS pdf_firmado_ruta, signed_pdf_sha256 AS pdf_firmado_sha256
          FROM signed_documents ORDER BY id
    """)
        )
        .mappings()
        .all()
    )
    return [dict(f) for f in filas]


def _proyectos(conn) -> list[dict]:
    filas = (
        conn.execute(
            text("""
        SELECT id, file_sha256 AS archivo_sha256, file_path AS archivo_ruta
          FROM audit_projects
         WHERE COALESCE(file_path, '') <> ''
         ORDER BY id
    """)
        )
        .mappings()
        .all()
    )
    return [{"id": f["id"], "archivo_sha256": f["archivo_sha256"], "ruta": f["archivo_ruta"]} for f in filas]


def _conteos(conn) -> dict[str, int]:
    conteos = {}
    for tabla in TABLAS_CONTEO:
        # Nombre de tabla de una lista fija del código, nunca de la entrada
        if conn.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": f"public.{tabla}"}).scalar():
            conteos[tabla] = conn.execute(text(f"SELECT COUNT(*) FROM {tabla}")).scalar()
    return conteos


def _migraciones(conn) -> list[str]:
    """Archivos de la cadena legada registrados por el `init` anterior a F9 (vacío en bases nuevas)."""
    if not conn.execute(text("SELECT to_regclass('public.migraciones_sql') IS NOT NULL")).scalar():
        return []
    return [r[0] for r in conn.execute(text("SELECT archivo FROM migraciones_sql ORDER BY archivo"))]


def _version_alembic(conn) -> str | None:
    """Revisión de Alembic de la base (F9); None en una base anterior a F9."""
    if not conn.execute(text("SELECT to_regclass('public.alembic_version') IS NOT NULL")).scalar():
        return None
    return conn.execute(text("SELECT version_num FROM alembic_version")).scalar()


def problemas_de_integridad(conn) -> list[str]:
    """Archivos registrados en la base que faltan o no coinciden con su SHA-256."""
    problemas = []
    for d in _dictamenes(conn):
        if not d["pdf_ruta"]:
            continue
        sha = sha256_archivo(d["pdf_ruta"])
        if sha is None:
            problemas.append(f"dictamen run {d['run_id']}: falta {d['pdf_ruta']}")
        elif d["pdf_sha256"] and sha != d["pdf_sha256"]:
            problemas.append(f"dictamen run {d['run_id']}: SHA-256 distinto en {d['pdf_ruta']}")
    for r in _reportes(conn):
        sha = sha256_archivo(r["ruta"])
        if sha is None:
            problemas.append(f"reporte {r['id']}: falta {r['ruta']}")
        elif r["sha256"] and sha != r["sha256"]:
            problemas.append(f"reporte {r['id']}: SHA-256 distinto en {r['ruta']}")
    for f in _firmados(conn):
        for parte in ("base", "firmado"):
            ruta, esperado = f[f"pdf_{parte}_ruta"], f[f"pdf_{parte}_sha256"]
            if not ruta:
                continue
            sha = sha256_archivo(ruta)
            if sha is None:
                problemas.append(f"documento firmado {f['id']} ({parte}): falta {ruta}")
            elif esperado and sha != esperado:
                problemas.append(f"documento firmado {f['id']} ({parte}): SHA-256 distinto en {ruta}")
    for p in _proyectos(conn):
        sha = sha256_archivo(p["ruta"])
        if sha is None:
            problemas.append(f"proyecto {p['id']}: falta {p['ruta']}")
        elif p["archivo_sha256"] and sha != p["archivo_sha256"]:
            problemas.append(f"proyecto {p['id']}: SHA-256 distinto en {p['ruta']}")
    return problemas


def manifiesto() -> dict:
    with engine.connect() as conn:
        abiertas = conn.execute(
            text("""
            SELECT COUNT(*) FROM async_tasks WHERE status = ANY(:e)
        """),
            {"e": list(ESTADOS_TAREA_ABIERTA)},
        ).scalar()
        return {
            "generado_en": datetime.now(UTC).isoformat(),
            # F9: revisión de Alembic; `migraciones` queda para respaldos de bases
            # anteriores a F9 (y para las que se estamparon, con su registro viejo)
            "alembic_version": _version_alembic(conn),
            "migraciones": _migraciones(conn),
            "conteos": _conteos(conn),
            "dictamenes": _dictamenes(conn),
            "reportes": _reportes(conn),
            "proyectos": _proyectos(conn),
            "firmados": [
                {"id": f["id"], "estado": f["estado"], "pdf_firmado_sha256": f["pdf_firmado_sha256"]}
                for f in _firmados(conn)
            ],
            "tareas_abiertas": abiertas,
            "problemas_origen": problemas_de_integridad(conn),
        }


# ─── Almacén de objetos (F11) ────────────────────────────────────────────────


def indice_almacen() -> dict[str, dict]:
    """{clave: {sha256, inmutable, tamano}} de todos los objetos del almacén."""
    a = almacen()
    indice = {}
    for clave in a.listar(""):
        datos = a.leer(clave)
        indice[clave] = {
            "sha256": hashlib.sha256(datos).hexdigest(),
            "inmutable": a.es_inmutable(clave),
            "tamano": len(datos),
        }
    return indice


def revisar_almacen() -> dict:
    """Resumen por prefijo y comprobación de modelos y firmados contra la base (solo lectura)."""
    a = almacen()
    prefijos: dict[str, dict[str, int]] = {}
    claves = set()
    for clave in a.listar(""):
        claves.add(clave)
        partes = clave.split("/")
        # F13: lo nuevo va bajo org/<id>/<tipo>/…; se agrupa por organización y tipo
        pre = "/".join(partes[:3]) if partes[0] == "org" and len(partes) > 3 else partes[0]
        d = prefijos.setdefault(pre, {"objetos": 0, "bytes": 0, "bloqueados": 0})
        d["objetos"] += 1
        d["bytes"] += len(a.leer(clave))
        d["bloqueados"] += int(a.es_inmutable(clave))
    problemas: list[str] = []
    with engine.connect() as conn:
        versiones = conn.execute(
            text(
                "SELECT id, network_id AS red_id, number AS numero, sha256, object_key AS clave_objeto FROM model_versions ORDER BY id"
            )
        ).all()
        firmados = conn.execute(
            text("""
            SELECT id, signed_pdf_path AS pdf_firmado_ruta,
                   signed_pdf_sha256 AS pdf_firmado_sha256 FROM signed_documents
             WHERE status IN ('firmado', 'anulado') AND signed_pdf_path IS NOT NULL ORDER BY id
        """)
        ).all()
    for v in versiones:
        clave = str(v.clave_objeto)
        if clave not in claves:
            problemas.append(f"Modelo versión {v.numero} de la red {v.red_id}: falta {clave}")
        elif hashlib.sha256(a.leer(clave)).hexdigest() != v.sha256:
            problemas.append(f"Modelo versión {v.numero} de la red {v.red_id}: {clave} no tiene ese SHA-256")
    for f in firmados:
        clave_doc = documentos.clave_de(f.pdf_firmado_ruta)
        if not clave_doc:
            continue
        clave = clave_doc
        if clave not in claves:
            problemas.append(f"Documento firmado {f.id}: falta {clave}")
            continue
        if hashlib.sha256(a.leer(clave)).hexdigest() != f.pdf_firmado_sha256:
            problemas.append(f"Documento firmado {f.id}: {clave} no tiene el SHA-256 de la base")
        if not a.es_inmutable(clave):
            problemas.append(f"Documento firmado {f.id}: {clave} no está bloqueado")
    return {
        "almacen": a.descripcion(),
        "objetos": len(claves),
        "por_prefijo": dict(sorted(prefijos.items())),
        "modelos_en_la_base": len(versiones),
        "firmados_en_la_base": len(firmados),
        "problemas": problemas,
        "ok": not problemas,
    }


def exportar_almacen(salida) -> dict[str, dict]:
    """Escribe en ``salida`` un tar con cada objeto y el índice ``almacen.json``."""
    a = almacen()
    indice: dict[str, dict] = {}
    with tarfile.open(fileobj=salida, mode="w|") as tar:
        for clave in a.listar(""):
            datos = a.leer(clave)
            indice[clave] = {
                "sha256": hashlib.sha256(datos).hexdigest(),
                "inmutable": a.es_inmutable(clave),
                "tamano": len(datos),
            }
            info = tarfile.TarInfo(f"almacen/{clave}")
            info.size = len(datos)
            tar.addfile(info, io.BytesIO(datos))
        cuerpo = json.dumps({"almacen": a.descripcion(), "objetos": indice}, ensure_ascii=False, indent=1).encode()
        info = tarfile.TarInfo("almacen.json")
        info.size = len(cuerpo)
        tar.addfile(info, io.BytesIO(cuerpo))
    return indice


def importar_almacen(entrada) -> dict[str, int]:
    """Sube los objetos de un tar de `exportar_almacen` (los inmutables, con bloqueo)."""
    a = almacen()
    a.preparar()
    conteo = {"subidos": 0, "iguales": 0, "conflictos": 0}
    datos_por_clave: dict[str, bytes] = {}
    indice: dict[str, dict] = {}
    with tarfile.open(fileobj=entrada, mode="r|") as tar:
        for m in tar:
            if not m.isfile():
                continue
            f = tar.extractfile(m)
            contenido = f.read() if f else b""
            if m.name == "almacen.json":
                indice = json.loads(contenido)["objetos"]
            elif m.name.startswith("almacen/"):
                datos_por_clave[m.name[len("almacen/") :]] = contenido
    for clave, datos in sorted(datos_por_clave.items()):
        meta = indice.get(clave, {})
        if meta.get("sha256") and hashlib.sha256(datos).hexdigest() != meta["sha256"]:
            raise ValueError(f"El objeto {clave} del respaldo no coincide con su SHA-256")
        if a.existe(clave) and a.leer(clave) == datos and (not meta.get("inmutable") or a.es_inmutable(clave)):
            conteo["iguales"] += 1
            continue
        try:
            a.guardar(clave, datos, inmutable=bool(meta.get("inmutable")))
            conteo["subidos"] += 1
        except ObjetoInmutable:
            print(f"CONFLICTO: {clave} ya existe bloqueado con otro contenido", file=sys.stderr)
            conteo["conflictos"] += 1
    return conteo


def secuencias() -> dict:
    """Último valor de cada secuencia y último id de dictámenes y reportes de la base actual."""
    with engine.connect() as conn:
        seqs = {
            f"{r[0]}.{r[1]}": int(r[2])
            for r in conn.execute(
                text("SELECT schemaname, sequencename, last_value FROM pg_sequences WHERE last_value IS NOT NULL")
            )
        }
        ultimos = {}
        # Con los nombres anteriores a E0i2 si la base que se reemplaza aún no se ha actualizado
        for tabla in ("audit_runs", "generated_reports", "auditoria_corridas", "reportes_generados"):
            if conn.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": f"public.{tabla}"}).scalar():
                ultimos[tabla] = conn.execute(text(f"SELECT MAX(id) FROM {tabla}")).scalar()  # noqa: S608
    return {"secuencias": seqs, "ultimo_id": ultimos, "tomado_en": datetime.now(UTC).isoformat()}


def avanzar_secuencias(conn, antes: dict) -> dict[str, int]:
    """Lleva cada secuencia al menos al valor que tenía la base reemplazada; devuelve las que avanzó."""
    avanzadas = {}
    actuales = {
        f"{r[0]}.{r[1]}": r[2]
        for r in conn.execute(text("SELECT schemaname, sequencename, last_value FROM pg_sequences"))
    }
    for anterior, previo in (antes.get("secuencias") or {}).items():
        esquema_anterior, _, secuencia = anterior.partition(".")
        nombre = f"{esquema_anterior}.{nombre_actual(secuencia)}"
        if nombre not in actuales:
            continue
        if actuales[nombre] is None or int(actuales[nombre]) < int(previo):
            esquema, seq = nombre.split(".", 1)
            conn.execute(
                text("SELECT setval(format('%I.%I', CAST(:e AS text), CAST(:s AS text)), :v, true)"),
                {"e": esquema, "s": seq, "v": int(previo)},
            )
            avanzadas[nombre] = int(previo)
    return avanzadas


# ─── Después de restaurar ────────────────────────────────────────────────────


def mensaje_restauracion(respaldo: str) -> str:
    return (
        f"Restauración del respaldo {respaldo}: la tarea estaba en cola o en curso cuando se "
        f"tomó el respaldo y la cola de Redis no se respalda. Se marcó como error; vuelva a lanzarla."
    )


def post_restauracion(respaldo: str, ids: Iterable[str] | None = None, antes: dict | None = None) -> dict[str, int]:
    """
    Cierra con error explícito lo que quedó abierto en el respaldo. ``ids``
    limita la acción a esos ``async_tasks.id`` (lo usan las pruebas). Con
    ``antes`` (salida de `secuencias` de la base reemplazada) avanza las
    secuencias y registra ``restaurado_desde``.
    """
    from core.tareas import marcar_dominio_error

    msg = mensaje_restauracion(respaldo)
    filtro = None if ids is None else list(ids)
    conteo = {"tareas_async": 0, "auditoria_corridas": 0, "calibraciones": 0, "escenarios": 0}
    with engine.begin() as conn:
        abiertas = (
            conn.execute(
                text("""
            UPDATE async_tasks SET status = 'FAILED', error = :e, updated_at = NOW()
             WHERE status = ANY(:estados)
               AND (CAST(:ids AS text[]) IS NULL OR id = ANY(CAST(:ids AS text[])))
         RETURNING id, task_type AS tipo_tarea, reference_id AS referencia_id
        """),
                {"e": msg, "estados": list(ESTADOS_TAREA_ABIERTA), "ids": filtro},
            )
            .mappings()
            .all()
        )
        conteo["tareas_async"] = len(abiertas)
        for t in abiertas:
            marcar_dominio_error(conn, t["id"], msg)
            if t["tipo_tarea"] == "escenario":
                conteo["escenarios"] += conn.execute(
                    text("""
                    UPDATE scenarios SET status = 'error', result_notes = :e
                     WHERE id = :id AND status = 'simulando'
                """),
                    {"id": t["referencia_id"], "e": msg},
                ).rowcount

        if filtro is None:
            # Runs y calibraciones sin registro de tarea (anteriores a F3)
            proyectos = (
                conn.execute(
                    text("""
                UPDATE audit_runs SET status = 'error', error = :e, completed_at = NOW()
                 WHERE status IN ('pendiente', 'ejecutando')
             RETURNING project_id
            """),
                    {"e": msg},
                )
                .scalars()
                .all()
            )
            conteo["auditoria_corridas"] = len(proyectos)
            if proyectos:
                conn.execute(
                    text("""
                    UPDATE audit_projects SET status = 'error'
                     WHERE id = ANY(:ids) AND status = 'auditando'
                """),
                    {"ids": list(proyectos)},
                )
            conteo["calibraciones"] = conn.execute(
                text("""
                UPDATE calibrations SET status = 'error', completed_at = NOW()
                 WHERE status = 'ejecutando'
            """)
            ).rowcount

        conn.execute(
            text("""
            INSERT INTO access_logs (username, action, succeeded, resource, detail)
            VALUES ('sistema', :a, TRUE, :r, CAST(:d AS jsonb))
        """),
            {"a": RESTAURACION_RESPALDO, "r": respaldo, "d": json.dumps({"respaldo": respaldo, "cerradas": conteo})},
        )
        if antes is not None:
            avanzadas = avanzar_secuencias(conn, antes)
            conteo["secuencias_avanzadas"] = len(avanzadas)
            fecha = _fecha_de_nombre(respaldo)
            conn.execute(
                text("""
                INSERT INTO access_logs (username, action, succeeded, resource, detail)
                VALUES ('sistema', :a, TRUE, :r, CAST(:d AS jsonb))
            """),
                {
                    "a": RESTAURADO_DESDE,
                    "r": respaldo,
                    "d": json.dumps(
                        {
                            "respaldo": respaldo,
                            "fecha_respaldo": fecha,
                            "ultimo_id_antes": antes.get("ultimo_id") or {},
                            "secuencias_avanzadas": avanzadas,
                        },
                        default=str,
                    ),
                },
            )
    return conteo


def _fecha_de_nombre(respaldo: str) -> str | None:
    """Fecha ISO del nombre ``aquality_AAAAMMDDTHHMMSSZ`` (None si no tiene ese formato)."""
    try:
        return datetime.strptime(respaldo, "aquality_%Y%m%dT%H%M%SZ").replace(tzinfo=UTC).isoformat()
    except ValueError:
        return None


# ─── Verificación ────────────────────────────────────────────────────────────


def _verificar_publica(url_api: str, huella: str) -> dict:
    url = f"{url_api.rstrip('/')}/api/v1/auditoria/verificar/{huella}"
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return {"status": r.status, **json.loads(r.read().decode("utf-8"))}
    except urllib.error.HTTPError as e:
        return {"status": e.code}
    except (urllib.error.URLError, OSError) as e:
        return {"status": None, "error": str(e)}


def verificar(manif: dict | None = None, url_api: str | None = None, raiz_app: str = "/app") -> dict:
    fallos: list[str] = []
    with engine.connect() as conn:
        problemas = problemas_de_integridad(conn)
        dictamenes = {d["run_id"]: d for d in _dictamenes(conn)}
        reportes = {r["id"]: r for r in _reportes(conn)}
        conteos = _conteos(conn)

    previos = set((manif or {}).get("problemas_origen", []))
    nuevos = [p for p in problemas if p not in previos]
    fallos.extend(nuevos)

    revisados = {"dictamenes": 0, "reportes": 0, "archivos": 0, "objetos": 0, "verificacion_publica": 0}
    if manif:
        for d in manif.get("dictamenes", []):
            actual = dictamenes.get(d["run_id"])
            if actual is None:
                fallos.append(f"dictamen run {d['run_id']}: no está en la base restaurada")
            elif (actual["huella_sha256"], actual["pdf_sha256"]) != (d["huella_sha256"], d["pdf_sha256"]):
                fallos.append(f"dictamen run {d['run_id']}: huella o SHA-256 del PDF distintos")
            revisados["dictamenes"] += 1
        for r in manif.get("reportes", []):
            actual = reportes.get(r["id"])
            if actual is None or actual["sha256"] != r["sha256"]:
                fallos.append(f"reporte {r['id']}: falta o su SHA-256 cambió")
            revisados["reportes"] += 1
        for ruta, sha in sorted(manif.get("archivos", {}).items()):
            real = sha256_archivo(os.path.join(raiz_app, ruta))
            if real != sha:
                fallos.append(f"archivo {ruta}: {'falta' if real is None else 'SHA-256 distinto'}")
            revisados["archivos"] += 1
        if manif.get("objetos"):
            a = almacen()
            for clave, meta in sorted(manif["objetos"].items()):
                real = hashlib.sha256(a.leer(clave)).hexdigest() if a.existe(clave) else None
                if real != meta["sha256"]:
                    fallos.append(f"objeto {clave}: {'falta' if real is None else 'SHA-256 distinto'}")
                elif meta.get("inmutable") and not a.es_inmutable(clave):
                    fallos.append(f"objeto {clave}: estaba bloqueado y ya no lo está")
                revisados["objetos"] += 1
        for anterior, n in manif.get("conteos", {}).items():
            tabla = nombre_actual(anterior)
            if conteos.get(tabla, 0) < n:
                fallos.append(f"tabla {tabla}: {conteos.get(tabla, 0)} filas, el respaldo tenía {n}")

    if url_api:
        lista = (manif or {}).get("dictamenes") or list(dictamenes.values())
        for d in lista:
            r = _verificar_publica(url_api, d["huella_sha256"])
            if r.get("status") != 200 or not r.get("valido") or r.get("pdf_sha256") != d["pdf_sha256"]:
                fallos.append(f"verificación pública de {d['huella_sha256'][:16]}…: {r}")
            revisados["verificacion_publica"] += 1

    return {
        "ok": not fallos,
        "fallos": fallos,
        "revisados": revisados,
        "problemas_origen": sorted(previos),
        "conteos": conteos,
    }


# ─── CLI ─────────────────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    from api.core import rls

    rls.usar_por_defecto(rls.SISTEMA)  # F13: herramienta del operador, recorre todas las organizaciones
    p = argparse.ArgumentParser(prog="scripts.respaldo", description=__doc__.split("\n")[1])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("manifiesto")
    sub.add_parser("exportar-almacen")
    sub.add_parser("importar-almacen")
    sub.add_parser("indice-almacen")
    sub.add_parser("revisar-almacen")
    sub.add_parser("secuencias")
    pr = sub.add_parser("post-restauracion")
    pr.add_argument("--respaldo", required=True)
    pr.add_argument("--antes", help="salida de `secuencias` de la base reemplazada (ruta o -)")
    pv = sub.add_parser("verificar")
    pv.add_argument("--manifiesto")
    pv.add_argument("--url-api")
    a = p.parse_args(argv)

    if a.cmd == "manifiesto":
        json.dump(manifiesto(), sys.stdout, ensure_ascii=False, indent=1, default=str)
        print()
        return 0
    if a.cmd == "exportar-almacen":
        indice = exportar_almacen(sys.stdout.buffer)
        print(f"{len(indice)} objetos exportados", file=sys.stderr)
        return 0
    if a.cmd == "importar-almacen":
        conteo = importar_almacen(sys.stdin.buffer)
        print(json.dumps(conteo, ensure_ascii=False))
        return 1 if conteo["conflictos"] else 0
    if a.cmd == "indice-almacen":
        json.dump(indice_almacen(), sys.stdout, ensure_ascii=False, indent=1)
        print()
        return 0
    if a.cmd == "revisar-almacen":
        res = revisar_almacen()
        json.dump(res, sys.stdout, ensure_ascii=False, indent=1)
        print()
        return 0 if res["ok"] else 1
    if a.cmd == "secuencias":
        json.dump(secuencias(), sys.stdout, ensure_ascii=False, default=str)
        print()
        return 0
    if a.cmd == "post-restauracion":
        antes = None
        if a.antes:
            fuente = sys.stdin if a.antes == "-" else open(a.antes, encoding="utf-8")
            with fuente:
                texto = fuente.read().strip()
            antes = json.loads(texto) if texto else {}
        # E0i2: el respaldo puede traer los nombres anteriores; se actualiza antes de consultarlo
        from scripts.migraciones import migrar_esquema

        migrar_esquema()
        print(json.dumps(post_restauracion(a.respaldo, antes=antes), ensure_ascii=False))
        return 0
    manif = None
    if a.manifiesto:
        fuente = sys.stdin if a.manifiesto == "-" else open(a.manifiesto, encoding="utf-8")
        with fuente:
            manif = json.load(fuente)
    res = verificar(manif, a.url_api)
    json.dump(res, sys.stdout, ensure_ascii=False, indent=1, default=str)
    print()
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
