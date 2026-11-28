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

``post-restauracion --respaldo NOMBRE``
    Redis no se respalda (ver docs/operacion/GUIA_BACKUP_RESTORE.md, "Redis"). Las
    tareas que el respaldo dejó en cola o en curso no tienen mensaje en el
    Redis restaurado, así que nunca terminarían: se marcan ``error`` con un
    motivo explícito para que el usuario las vuelva a lanzar. También pasan a
    error, en cascada, el run de auditoría, la calibración y el escenario
    ligados. Registra la restauración en ``bitacora_accesos``.

``verificar [--manifiesto RUTA|-] [--url-api URL]``
    Recalcula el SHA-256 de cada dictamen, reporte y `.inp` auditado contra lo
    registrado en la base. Con manifiesto: cada dictamen y reporte del
    respaldo existe con las mismas huellas, cada archivo respaldado tiene el
    mismo SHA-256 y los conteos no bajan. Con ``--url-api``: la verificación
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
import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import text

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

from api.core.bitacora import RESTAURACION_RESPALDO  # noqa: E402
from api.core.database import engine  # noqa: E402

# Volúmenes respaldados, relativos a /app en la imagen (ver docker-compose.prod.yml)
CARPETAS_RESPALDADAS = ("epanet/modelos", "epanet/calibrados", "epanet/auditoria", "reportes")

# Tablas cuyo conteo se registra; tras restaurar no puede bajar
TABLAS_CONTEO = (
    "municipios",
    "usuarios",
    "nodos",
    "tuberias",
    "audit_projects",
    "audit_runs",
    "audit_findings",
    "reportes_generados",
    "calibraciones",
    "escenarios",
    "mediciones_campo",
    "bitacora_accesos",
    "tareas_async",
)

ESTADOS_TAREA_ABIERTA = ("PENDIENTE", "PENDING", "IN_PROGRESS")


def sha256_archivo(ruta: str) -> str | None:
    """SHA-256 del archivo o None si no existe."""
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
        SELECT id, project_id, veredicto, huella_sha256, pdf_sha256, pdf_ruta
          FROM audit_runs
         WHERE estado = 'completado' AND huella_sha256 IS NOT NULL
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
        SELECT id, sha256_hash, ruta_archivo, estado
          FROM reportes_generados
         WHERE ruta_archivo IS NOT NULL
         ORDER BY id
    """)
        )
        .mappings()
        .all()
    )
    return [
        {"id": f["id"], "sha256": f["sha256_hash"], "ruta": f["ruta_archivo"], "estado": f["estado"]} for f in filas
    ]


def _proyectos(conn) -> list[dict]:
    filas = (
        conn.execute(
            text("""
        SELECT id, archivo_sha256, archivo_ruta
          FROM audit_projects
         WHERE COALESCE(archivo_ruta, '') <> ''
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
            SELECT COUNT(*) FROM tareas_async WHERE estado = ANY(:e)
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
            "tareas_abiertas": abiertas,
            "problemas_origen": problemas_de_integridad(conn),
        }


# ─── Después de restaurar ────────────────────────────────────────────────────


def mensaje_restauracion(respaldo: str) -> str:
    return (
        f"Restauración del respaldo {respaldo}: la tarea estaba en cola o en curso cuando se "
        f"tomó el respaldo y la cola de Redis no se respalda. Se marcó como error; vuelva a lanzarla."
    )


def post_restauracion(respaldo: str, ids: Iterable[str] | None = None) -> dict[str, int]:
    """
    Cierra con error explícito lo que quedó abierto en el respaldo. ``ids``
    limita la acción a esos ``tareas_async.id`` (lo usan las pruebas).
    """
    from core.tareas import marcar_dominio_error

    msg = mensaje_restauracion(respaldo)
    filtro = None if ids is None else list(ids)
    conteo = {"tareas_async": 0, "audit_runs": 0, "calibraciones": 0, "escenarios": 0}
    with engine.begin() as conn:
        abiertas = (
            conn.execute(
                text("""
            UPDATE tareas_async SET estado = 'FAILED', error = :e, actualizado_en = NOW()
             WHERE estado = ANY(:estados)
               AND (CAST(:ids AS text[]) IS NULL OR id = ANY(CAST(:ids AS text[])))
         RETURNING id, tipo_tarea, referencia_id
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
                    UPDATE escenarios SET estado = 'error', notas_resultado = :e
                     WHERE id = :id AND estado = 'simulando'
                """),
                    {"id": t["referencia_id"], "e": msg},
                ).rowcount

        if filtro is None:
            # Runs y calibraciones sin registro de tarea (anteriores a F3)
            proyectos = (
                conn.execute(
                    text("""
                UPDATE audit_runs SET estado = 'error', error = :e, completado_en = NOW()
                 WHERE estado IN ('pendiente', 'ejecutando')
             RETURNING project_id
            """),
                    {"e": msg},
                )
                .scalars()
                .all()
            )
            conteo["audit_runs"] = len(proyectos)
            if proyectos:
                conn.execute(
                    text("""
                    UPDATE audit_projects SET estado = 'error'
                     WHERE id = ANY(:ids) AND estado = 'auditando'
                """),
                    {"ids": list(proyectos)},
                )
            conteo["calibraciones"] = conn.execute(
                text("""
                UPDATE calibraciones SET estado = 'error', completado_en = NOW()
                 WHERE estado = 'ejecutando'
            """)
            ).rowcount

        conn.execute(
            text("""
            INSERT INTO bitacora_accesos (username, accion, exito, recurso, detalle)
            VALUES ('sistema', :a, TRUE, :r, CAST(:d AS jsonb))
        """),
            {"a": RESTAURACION_RESPALDO, "r": respaldo, "d": json.dumps({"respaldo": respaldo, "cerradas": conteo})},
        )
    return conteo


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

    revisados = {"dictamenes": 0, "reportes": 0, "archivos": 0, "verificacion_publica": 0}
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
        for tabla, n in manif.get("conteos", {}).items():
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
    p = argparse.ArgumentParser(prog="scripts.respaldo", description=__doc__.split("\n")[1])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("manifiesto")
    pr = sub.add_parser("post-restauracion")
    pr.add_argument("--respaldo", required=True)
    pv = sub.add_parser("verificar")
    pv.add_argument("--manifiesto")
    pv.add_argument("--url-api")
    a = p.parse_args(argv)

    if a.cmd == "manifiesto":
        json.dump(manifiesto(), sys.stdout, ensure_ascii=False, indent=1, default=str)
        print()
        return 0
    if a.cmd == "post-restauracion":
        print(json.dumps(post_restauracion(a.respaldo), ensure_ascii=False))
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
