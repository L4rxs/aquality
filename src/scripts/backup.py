#!/usr/bin/env python3
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Aquality — Backups and restore (F7): what runs inside the `api` image.

``scripts/respaldo.sh`` and ``scripts/restore.sh`` call it from the host with
``docker compose run``/``exec``. It only reads the database and the volumes; the only
write is ``post-restauracion``.

E0c2: ``manifiesto``, ``secuencias`` and ``post-restauracion`` need the owner of the database, so they
run in the ``init`` service, the only one with its password. The others run in ``api``.

Subcommands:

``manifiesto``
    JSON with what the backup promises to reproduce: the completed audit opinions (hash
    and SHA-256 of the PDF), the reports (SHA-256), the audited `.inp` files, the applied
    migrations, table counts and the tasks open at that moment. It includes
    ``problemas_origen``: inconsistencies that already existed at the source (a missing
    file, for example), so the check of the restore does not take them for damage in the
    backup. ``cadena_accesos`` (E0a) is the last position of ``access_logs`` and its
    fingerprint: a copy of the head of the chain outside the database.

``exportar-almacen`` / ``importar-almacen``
    F11: models, audit opinions, signed PDFs, reports and profiles live in the object
    storage (local, S3 or Azure). ``exportar-almacen`` writes to stdout a tar with each
    object (``almacen/<key>``) and an index ``almacen.json`` (SHA-256 and whether it is
    immutable). ``importar-almacen`` reads it from stdin and uploads each object again;
    the immutable ones, locked. A locked object that already exists with the same content
    is not touched (S3 and Azure do not allow deleting it); with other content it is a
    failure.

``revisar-almacen``
    F27b: review of the storage that changes nothing. It counts the objects per prefix
    (how many, how much space, how many locked) and checks what the database promises:
    that each model version is at ``modelos/<sha256>.inp`` with that SHA-256, and that
    each signed PDF exists with its SHA-256 and locked. It exits with 1 if something is
    missing. Objects with no row that mentions them (later than a restored backup) are only
    counted; their reconciliation is left for F20.

``secuencias``
    JSON with the last value of each sequence and the last ``id`` of ``audit_runs`` and
    ``generated_reports`` in the current database. ``restore.sh`` takes it **before**
    replacing it.

``post-restauracion --respaldo NAME [--antes PATH|-]``
    Redis is not backed up (see docs/operacion/GUIA_BACKUP_RESTORE.md, "Redis"). The tasks
    the backup left queued or running have no message in the restored Redis, so they would
    never finish: they are marked ``error`` with an explicit reason, so the user can start
    them again. The audit run, the calibration and the scenario tied to them also go to
    error, in cascade. It records the restore in ``access_logs``. With ``--antes`` (the
    output of ``secuencias``), it moves each sequence past the value it had in the
    replaced database and records the event ``restaurado_desde``: no number already
    delivered is repeated in a new document (F11).

``verificar [--manifiesto PATH|-] [--url-api URL]``
    Recomputes the SHA-256 of each audit opinion, report, signed document and audited
    `.inp` against what the database recorded. With a manifest: each audit opinion and
    report of the backup exists with the same hashes, each backed-up file has the same
    SHA-256, each object of the backed-up storage is there with the same SHA-256 (and
    locked if it was) and the counts do not go down. The chain of ``access_logs`` matches
    and goes through the row the manifest noted (E0a). With ``--url-api``: the public
    verification of each audit opinion (``/audits/verify/{fingerprint}``) answers
    ``valido`` with the same SHA-256 of the PDF. It exits with code 1 if something fails.

Usage (inside the image):
    python -m scripts.backup manifiesto > manifiesto_bd.json
    python -m scripts.backup post-restauracion --respaldo aquality_20261123T020000Z
    python -m scripts.backup verificar --manifiesto - --url-api http://localhost:8000 < manifiesto.json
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
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from api.core.access_log import BACKUP_RESTORED, RESTORED_FROM  # noqa: E402
from api.core.connection import build_engine  # noqa: E402
from api.core.database import engine  # noqa: E402
from api.services import documents  # noqa: E402
from api.services.storage import ImmutableObject, storage  # noqa: E402
from api.services.storage_migration import MARKER_KEY  # noqa: E402

# Volumes from before F11, relative to /app in the image: still backed up for the rows that keep the old path and for
# the migration to the storage (``storage_migration``)
BACKED_UP_FOLDERS = ("epanet/modelos", "epanet/calibrados", "epanet/auditoria", "reportes")

# Tables whose count is recorded; after a restore it cannot go down
COUNTED_TABLES = (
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

# Enough to say where the chain breaks without filling the report
MAX_CHAIN_PROBLEMS = 20

OPEN_TASK_STATUSES = ("PENDIENTE", "PENDING", "IN_PROGRESS")


@contextmanager
def owner_engine() -> Iterator[Engine]:
    """Connection of the owner, without the modes of `api.core.rls`.

    The database being replaced, or a backup just restored, may lack the roles and their permissions. And without
    permission over a sequence, PostgreSQL answers NULL as its last value instead of an error.
    """
    from scripts.migrations import owner_url

    owner = build_engine(owner_url())
    try:
        yield owner
    finally:
        owner.dispose()


def current_name(name: str) -> str:
    """Today's name of a table or sequence. E0i2 moved them to English: earlier backups carry the old one."""
    from alembic.script import ScriptDirectory

    from scripts.migrations import configuration

    revision = ScriptDirectory.from_config(configuration("postgresql://x@localhost/x")).get_revision(
        "0020b_english_schema"
    )
    return str(revision.module.english(name))


def file_sha256(path: str) -> str | None:
    """SHA-256 of the document, or None if it does not exist.

    F11: an ``obj:`` reference or a path of an earlier volume is read from the object storage
    (and, if it is not there, from disk); any other path, from disk.
    """
    if documents.key_for(path) is not None:
        return documents.sha256(path)
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        return h.hexdigest()
    except FileNotFoundError:
        return None


# ─── Reading the database ────────────────────────────────────────────────────


def _opinions(conn) -> list[dict]:
    rows = (
        conn.execute(
            text("""
        SELECT id, project_id, verdict, fingerprint_sha256, pdf_sha256,
               pdf_path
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
            "veredicto": f["verdict"],
            "huella_sha256": f["fingerprint_sha256"],
            "pdf_sha256": f["pdf_sha256"],
            "pdf_ruta": f["pdf_path"],
        }
        for f in rows
    ]


def _reports(conn) -> list[dict]:
    rows = (
        conn.execute(
            text("""
        SELECT id, sha256, file_path, status
          FROM generated_reports
         WHERE file_path IS NOT NULL
         ORDER BY id
    """)
        )
        .mappings()
        .all()
    )
    return [{"id": f["id"], "sha256": f["sha256"], "ruta": f["file_path"], "estado": f["status"]} for f in rows]


def _signed_items(conn) -> list[dict]:
    """Base and signed PDF of each signature document (F27). It fails without the table: silence would mean not checking
    the signed ones.
    """
    rows = (
        conn.execute(
            text("""
        SELECT id, status, base_pdf_path, base_pdf_sha256,
               signed_pdf_path, signed_pdf_sha256
          FROM signed_documents ORDER BY id
    """)
        )
        .mappings()
        .all()
    )
    return [dict(f) for f in rows]


def _projects(conn) -> list[dict]:
    rows = (
        conn.execute(
            text("""
        SELECT id, file_sha256, file_path
          FROM audit_projects
         WHERE COALESCE(file_path, '') <> ''
         ORDER BY id
    """)
        )
        .mappings()
        .all()
    )
    return [{"id": f["id"], "archivo_sha256": f["file_sha256"], "ruta": f["file_path"]} for f in rows]


def _counts(conn) -> dict[str, int]:
    counts = {}
    for table in COUNTED_TABLES:
        # Table name from a fixed list in the code, never from the input
        if conn.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": f"public.{table}"}).scalar():
            counts[table] = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
    return counts


def _migrations(conn) -> list[str]:
    """Files of the legacy chain recorded by the `init` from before F9 (empty in new databases)."""
    if not conn.execute(text("SELECT to_regclass('public.migraciones_sql') IS NOT NULL")).scalar():
        return []
    return [r[0] for r in conn.execute(text("SELECT archivo FROM migraciones_sql ORDER BY archivo"))]


def _alembic_version(conn) -> str | None:
    """Alembic revision of the database (F9); None in a database from before F9."""
    if not conn.execute(text("SELECT to_regclass('public.alembic_version') IS NOT NULL")).scalar():
        return None
    return conn.execute(text("SELECT version_num FROM alembic_version")).scalar()


def integrity_problems(conn) -> list[str]:
    """Files recorded in the database that are missing or do not match their SHA-256."""
    problems = []
    for d in _opinions(conn):
        if not d["pdf_ruta"]:
            continue
        sha = file_sha256(d["pdf_ruta"])
        if sha is None:
            problems.append(f"dictamen run {d['run_id']}: falta {d['pdf_ruta']}")
        elif d["pdf_sha256"] and sha != d["pdf_sha256"]:
            problems.append(f"dictamen run {d['run_id']}: SHA-256 distinto en {d['pdf_ruta']}")
    for r in _reports(conn):
        sha = file_sha256(r["ruta"])
        if sha is None:
            problems.append(f"reporte {r['id']}: falta {r['ruta']}")
        elif r["sha256"] and sha != r["sha256"]:
            problems.append(f"reporte {r['id']}: SHA-256 distinto en {r['ruta']}")
    for f in _signed_items(conn):
        for column, part in (("base", "base"), ("signed", "firmado")):
            path, expected = f[f"{column}_pdf_path"], f[f"{column}_pdf_sha256"]
            if not path:
                continue
            sha = file_sha256(path)
            if sha is None:
                problems.append(f"documento firmado {f['id']} ({part}): falta {path}")
            elif expected and sha != expected:
                problems.append(f"documento firmado {f['id']} ({part}): SHA-256 distinto en {path}")
    for p in _projects(conn):
        sha = file_sha256(p["ruta"])
        if sha is None:
            problems.append(f"proyecto {p['id']}: falta {p['ruta']}")
        elif p["archivo_sha256"] and sha != p["archivo_sha256"]:
            problems.append(f"proyecto {p['id']}: SHA-256 distinto en {p['ruta']}")
    return problems


def access_log_problems(conn) -> list[str]:
    """Where the chain of ``access_logs`` breaks (E0a). Empty in a database from before ``0022``."""
    if conn.execute(text("SELECT to_regprocedure('aq_verify_access_logs()')")).scalar() is None:
        return []
    rows = conn.execute(
        text("SELECT chain_position, problem FROM aq_verify_access_logs() LIMIT :n"), {"n": MAX_CHAIN_PROBLEMS}
    ).all()
    return [f"registro de accesos, posición {place}: {problem}" for place, problem in rows]


def access_log_head(conn) -> dict | None:
    """Last position of ``access_logs`` and its fingerprint: a copy of it outside the database (E0a)."""
    if conn.execute(text("SELECT to_regclass('aq_access_log_head')")).scalar() is None:
        return None
    row = conn.execute(text("SELECT last_position, last_fingerprint FROM aq_access_log_head")).first()
    return {"posicion": row[0], "huella": row[1]} if row else None


def _head_problem(conn, head: dict) -> str | None:
    """The row the manifest points at must still have the same fingerprint, even if the whole chain was redone."""
    if not head["posicion"]:
        return None
    found = conn.execute(
        text("SELECT row_fingerprint FROM access_logs WHERE chain_position = :p"), {"p": head["posicion"]}
    ).scalar()
    if found == head["huella"]:
        return None
    reason = "falta la fila que" if found is None else "la huella no es la que"
    return f"registro de accesos, posición {head['posicion']}: {reason} anotó el respaldo"


def build_manifest() -> dict:
    with owner_engine() as owner, owner.connect() as conn:
        open_items = conn.execute(
            text("""
            SELECT COUNT(*) FROM async_tasks WHERE status = ANY(:e)
        """),
            {"e": list(OPEN_TASK_STATUSES)},
        ).scalar()
        return {
            "generado_en": datetime.now(UTC).isoformat(),
            # F9: Alembic revision; `migraciones` stays for backups of databases from before F9 (and for those that
            # were stamped, with their old record)
            "alembic_version": _alembic_version(conn),
            "migraciones": _migrations(conn),
            "conteos": _counts(conn),
            "dictamenes": _opinions(conn),
            "reportes": _reports(conn),
            "proyectos": _projects(conn),
            "firmados": [
                {"id": f["id"], "estado": f["status"], "pdf_firmado_sha256": f["signed_pdf_sha256"]}
                for f in _signed_items(conn)
            ],
            "tareas_abiertas": open_items,
            "cadena_accesos": access_log_head(conn),
            "problemas_origen": integrity_problems(conn) + access_log_problems(conn),
        }


# ─── Object storage (F11) ────────────────────────────────────────────────────


def storage_index() -> dict[str, dict]:
    """{key: {sha256, inmutable, tamano}} of every object of the storage."""
    a = storage()
    index = {}
    for key in a.list_items(""):
        data = a.read(key)
        index[key] = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "inmutable": a.is_immutable(key),
            "tamano": len(data),
        }
    return index


def review_storage() -> dict:
    """Summary per prefix, and check of models and signed documents against the database (read only)."""
    a = storage()
    prefixes: dict[str, dict[str, int]] = {}
    keys = set()
    for key in a.list_items(""):
        keys.add(key)
        parts = key.split("/")
        # F13: new objects go under org/<id>/<type>/…; they are grouped by organization and type
        pre = "/".join(parts[:3]) if parts[0] == "org" and len(parts) > 3 else parts[0]
        d = prefixes.setdefault(pre, {"objetos": 0, "bytes": 0, "bloqueados": 0})
        d["objetos"] += 1
        d["bytes"] += len(a.read(key))
        d["bloqueados"] += int(a.is_immutable(key))
    problems: list[str] = []
    with engine.connect() as conn:
        versions = conn.execute(
            text("SELECT id, network_id, number, sha256, object_key FROM model_versions ORDER BY id")
        ).all()
        signed_items = conn.execute(
            text("""
            SELECT id, signed_pdf_path,
                   signed_pdf_sha256 FROM signed_documents
             WHERE status IN ('firmado', 'anulado') AND signed_pdf_path IS NOT NULL ORDER BY id
        """)
        ).all()
    for v in versions:
        key = str(v.object_key)
        if key not in keys:
            problems.append(f"Modelo versión {v.number} de la red {v.network_id}: falta {key}")
        elif hashlib.sha256(a.read(key)).hexdigest() != v.sha256:
            problems.append(f"Modelo versión {v.number} de la red {v.network_id}: {key} no tiene ese SHA-256")
    for f in signed_items:
        doc_key = documents.key_for(f.signed_pdf_path)
        if not doc_key:
            continue
        key = doc_key
        if key not in keys:
            problems.append(f"Documento firmado {f.id}: falta {key}")
            continue
        if hashlib.sha256(a.read(key)).hexdigest() != f.signed_pdf_sha256:
            problems.append(f"Documento firmado {f.id}: {key} no tiene el SHA-256 de la base")
        if not a.is_immutable(key):
            problems.append(f"Documento firmado {f.id}: {key} no está bloqueado")
    return {
        "almacen": a.description(),
        "objetos": len(keys),
        "por_prefijo": dict(sorted(prefixes.items())),
        "modelos_en_la_base": len(versions),
        "firmados_en_la_base": len(signed_items),
        "problemas": problems,
        "ok": not problems,
    }


def export_storage(output) -> dict[str, dict]:
    """Writes to ``output`` a tar with each object and the index ``almacen.json``."""
    a = storage()
    index: dict[str, dict] = {}
    with tarfile.open(fileobj=output, mode="w|") as tar:
        for key in a.list_items(""):
            data = a.read(key)
            index[key] = {
                "sha256": hashlib.sha256(data).hexdigest(),
                "inmutable": a.is_immutable(key),
                "tamano": len(data),
            }
            info = tarfile.TarInfo(f"almacen/{key}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        body = json.dumps({"almacen": a.description(), "objetos": index}, ensure_ascii=False, indent=1).encode()
        info = tarfile.TarInfo("almacen.json")
        info.size = len(body)
        tar.addfile(info, io.BytesIO(body))
    return index


def import_storage(input_value) -> dict[str, int]:
    """Uploads the objects of a tar made by `export_storage` (the immutable ones, locked)."""
    a = storage()
    a.prepare()
    count_value = {"subidos": 0, "iguales": 0, "conflictos": 0}
    data_by_key: dict[str, bytes] = {}
    index: dict[str, dict] = {}
    with tarfile.open(fileobj=input_value, mode="r|") as tar:
        for m in tar:
            if not m.isfile():
                continue
            f = tar.extractfile(m)
            content = f.read() if f else b""
            if m.name == "almacen.json":
                index = json.loads(content)["objetos"]
            elif m.name.startswith("almacen/"):
                data_by_key[m.name[len("almacen/") :]] = content
    for key, data in sorted(data_by_key.items()):
        meta = index.get(key, {})
        if meta.get("sha256") and hashlib.sha256(data).hexdigest() != meta["sha256"]:
            raise ValueError(f"El objeto {key} del respaldo no coincide con su SHA-256")
        if a.exists(key) and a.read(key) == data and (not meta.get("inmutable") or a.is_immutable(key)):
            count_value["iguales"] += 1
            continue
        try:
            a.save(key, data, immutable=bool(meta.get("inmutable")))
            count_value["subidos"] += 1
        except ImmutableObject:
            print(f"CONFLICTO: {key} ya existe bloqueado con otro contenido", file=sys.stderr)
            count_value["conflictos"] += 1
    return count_value


def sequences() -> dict:
    """Last value of each sequence and last id of audit opinions and reports in the current database."""
    with owner_engine() as owner, owner.connect() as conn:
        seqs = {
            f"{r[0]}.{r[1]}": int(r[2])
            for r in conn.execute(
                text("SELECT schemaname, sequencename, last_value FROM pg_sequences WHERE last_value IS NOT NULL")
            )
        }
        latest_items = {}
        # With the names from before E0i2 if the database being replaced has not been updated yet
        for table in ("audit_runs", "generated_reports", "auditoria_corridas", "reportes_generados"):
            if conn.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": f"public.{table}"}).scalar():
                latest_items[table] = conn.execute(text(f"SELECT MAX(id) FROM {table}")).scalar()  # noqa: S608
    return {"secuencias": seqs, "ultimo_id": latest_items, "tomado_en": datetime.now(UTC).isoformat()}


def advance_sequences(conn, before: dict) -> dict[str, int]:
    """Takes each sequence to at least the value it had in the replaced database; returns those it moved."""
    advanced_items = {}
    current_items = {
        f"{r[0]}.{r[1]}": r[2]
        for r in conn.execute(text("SELECT schemaname, sequencename, last_value FROM pg_sequences"))
    }
    for previous, previous_value in (before.get("secuencias") or {}).items():
        previous_schema, _, sequence = previous.partition(".")
        name = f"{previous_schema}.{current_name(sequence)}"
        if name not in current_items:
            continue
        if current_items[name] is None or int(current_items[name]) < int(previous_value):
            schema, seq = name.split(".", 1)
            conn.execute(
                text("SELECT setval(format('%I.%I', CAST(:e AS text), CAST(:s AS text)), :v, true)"),
                {"e": schema, "s": seq, "v": int(previous_value)},
            )
            advanced_items[name] = int(previous_value)
    return advanced_items


# ─── After restoring ─────────────────────────────────────────────────────────


def restore_message(backup: str) -> str:
    return (
        f"Restauración del respaldo {backup}: la tarea estaba en cola o en curso cuando se "
        f"tomó el respaldo y la cola de Redis no se respalda. Se marcó como error; vuelva a lanzarla."
    )


def after_restore(backup: str, ids: Iterable[str] | None = None, before: dict | None = None) -> dict[str, int]:
    """
    Closes with an explicit error whatever was left open in the backup. ``ids``
    limits the action to those ``async_tasks.id`` (the tests use it). With ``before`` (output
    of `secuencias` from the replaced database) it moves the sequences and records
    ``restaurado_desde``.
    """
    from core.tracked_task import mark_domain_error

    msg = restore_message(backup)
    filter_sql = None if ids is None else list(ids)
    count_value = {"tareas_async": 0, "auditoria_corridas": 0, "calibraciones": 0, "escenarios": 0}
    with owner_engine() as owner, owner.begin() as conn:
        open_items = (
            conn.execute(
                text("""
            UPDATE async_tasks SET status = 'FAILED', error = :e, updated_at = NOW()
             WHERE status = ANY(:estados)
               AND (CAST(:ids AS text[]) IS NULL OR id = ANY(CAST(:ids AS text[])))
         RETURNING id, task_type, reference_id
        """),
                {"e": msg, "estados": list(OPEN_TASK_STATUSES), "ids": filter_sql},
            )
            .mappings()
            .all()
        )
        count_value["tareas_async"] = len(open_items)
        for t in open_items:
            mark_domain_error(conn, t["id"], msg)
            if t["task_type"] == "escenario":
                count_value["escenarios"] += conn.execute(
                    text("""
                    UPDATE scenarios SET status = 'error', result_notes = :e
                     WHERE id = :id AND status = 'simulando'
                """),
                    {"id": t["reference_id"], "e": msg},
                ).rowcount

        if filter_sql is None:
            # Runs and calibrations without a task record (from before F3)
            projects = (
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
            count_value["auditoria_corridas"] = len(projects)
            if projects:
                conn.execute(
                    text("""
                    UPDATE audit_projects SET status = 'error'
                     WHERE id = ANY(:ids) AND status = 'auditando'
                """),
                    {"ids": list(projects)},
                )
            count_value["calibraciones"] = conn.execute(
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
            {"a": BACKUP_RESTORED, "r": backup, "d": json.dumps({"respaldo": backup, "cerradas": count_value})},
        )
        if before is not None:
            advanced_items = advance_sequences(conn, before)
            count_value["secuencias_avanzadas"] = len(advanced_items)
            date = _date_from_name(backup)
            conn.execute(
                text("""
                INSERT INTO access_logs (username, action, succeeded, resource, detail)
                VALUES ('sistema', :a, TRUE, :r, CAST(:d AS jsonb))
            """),
                {
                    "a": RESTORED_FROM,
                    "r": backup,
                    "d": json.dumps(
                        {
                            "respaldo": backup,
                            "fecha_respaldo": date,
                            "ultimo_id_antes": before.get("ultimo_id") or {},
                            "secuencias_avanzadas": advanced_items,
                        },
                        default=str,
                    ),
                },
            )
    return count_value


def _date_from_name(backup: str) -> str | None:
    """ISO date of the name ``aquality_YYYYMMDDTHHMMSSZ`` (None if it does not have that format)."""
    try:
        return datetime.strptime(backup, "aquality_%Y%m%dT%H%M%SZ").replace(tzinfo=UTC).isoformat()
    except ValueError:
        return None


# ─── Verification ────────────────────────────────────────────────────────────


def _verify_public(url_api: str, fingerprint: str) -> dict:
    url = f"{url_api.rstrip('/')}/api/v1/audits/verify/{fingerprint}"
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return {"status": r.status, **json.loads(r.read().decode("utf-8"))}
    except urllib.error.HTTPError as e:
        return {"status": e.code}
    except (urllib.error.URLError, OSError) as e:
        return {"status": None, "error": str(e)}


def verify(manifest: dict | None = None, url_api: str | None = None, app_root: str = "/app") -> dict:
    failures: list[str] = []
    with engine.connect() as conn:
        problems = integrity_problems(conn) + access_log_problems(conn)
        head = (manifest or {}).get("cadena_accesos")
        if head and (problem := _head_problem(conn, head)):
            failures.append(problem)
        opinions = {d["run_id"]: d for d in _opinions(conn)}
        reports = {r["id"]: r for r in _reports(conn)}
        counts = _counts(conn)

    previous_items = set((manifest or {}).get("problemas_origen", []))
    new_items = [p for p in problems if p not in previous_items]
    failures.extend(new_items)

    reviewed = {"dictamenes": 0, "reportes": 0, "archivos": 0, "objetos": 0, "verificacion_publica": 0}
    if manifest:
        for d in manifest.get("dictamenes", []):
            current = opinions.get(d["run_id"])
            if current is None:
                failures.append(f"dictamen run {d['run_id']}: no está en la base restaurada")
            elif (current["huella_sha256"], current["pdf_sha256"]) != (d["huella_sha256"], d["pdf_sha256"]):
                failures.append(f"dictamen run {d['run_id']}: huella o SHA-256 del PDF distintos")
            reviewed["dictamenes"] += 1
        for r in manifest.get("reportes", []):
            current = reports.get(r["id"])
            if current is None or current["sha256"] != r["sha256"]:
                failures.append(f"reporte {r['id']}: falta o su SHA-256 cambió")
            reviewed["reportes"] += 1
        for path, sha in sorted(manifest.get("archivos", {}).items()):
            real = file_sha256(os.path.join(app_root, path))
            if real != sha:
                failures.append(f"archivo {path}: {'falta' if real is None else 'SHA-256 distinto'}")
            reviewed["archivos"] += 1
        if manifest.get("objetos"):
            a = storage()
            for key, meta in sorted(manifest["objetos"].items()):
                if key == MARKER_KEY:
                    # Working mark of `init`: it rewrites it on startup when there are new signed documents. It holds
                    # no user data, so a different content is not a failed restore.
                    continue
                real = hashlib.sha256(a.read(key)).hexdigest() if a.exists(key) else None
                if real != meta["sha256"]:
                    failures.append(f"objeto {key}: {'falta' if real is None else 'SHA-256 distinto'}")
                elif meta.get("inmutable") and not a.is_immutable(key):
                    failures.append(f"objeto {key}: estaba bloqueado y ya no lo está")
                reviewed["objetos"] += 1
        for previous, n in manifest.get("conteos", {}).items():
            table = current_name(previous)
            if counts.get(table, 0) < n:
                failures.append(f"tabla {table}: {counts.get(table, 0)} filas, el respaldo tenía {n}")

    if url_api:
        items = (manifest or {}).get("dictamenes") or list(opinions.values())
        for d in items:
            r = _verify_public(url_api, d["huella_sha256"])
            if r.get("status") != 200 or not r.get("is_valid") or r.get("pdf_sha256") != d["pdf_sha256"]:
                failures.append(f"verificación pública de {d['huella_sha256'][:16]}…: {r}")
            reviewed["verificacion_publica"] += 1

    return {
        "ok": not failures,
        "fallos": failures,
        "revisados": reviewed,
        "problemas_origen": sorted(previous_items),
        "conteos": counts,
    }


# ─── CLI ─────────────────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    from api.core import rls

    rls.use_defaults(rls.SYSTEM)  # F13: operator tool, it goes through every organization
    p = argparse.ArgumentParser(
        prog="scripts.backup",
        description="Aquality — Respaldos y restauración (F7): lo que corre dentro de la imagen `api`.",
    )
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
        json.dump(build_manifest(), sys.stdout, ensure_ascii=False, indent=1, default=str)
        print()
        return 0
    if a.cmd == "exportar-almacen":
        index = export_storage(sys.stdout.buffer)
        print(f"{len(index)} objetos exportados", file=sys.stderr)
        return 0
    if a.cmd == "importar-almacen":
        count_value = import_storage(sys.stdin.buffer)
        print(json.dumps(count_value, ensure_ascii=False))
        return 1 if count_value["conflictos"] else 0
    if a.cmd == "indice-almacen":
        json.dump(storage_index(), sys.stdout, ensure_ascii=False, indent=1)
        print()
        return 0
    if a.cmd == "revisar-almacen":
        res = review_storage()
        json.dump(res, sys.stdout, ensure_ascii=False, indent=1)
        print()
        return 0 if res["ok"] else 1
    if a.cmd == "secuencias":
        json.dump(sequences(), sys.stdout, ensure_ascii=False, default=str)
        print()
        return 0
    if a.cmd == "post-restauracion":
        before = None
        if a.antes:
            source = sys.stdin if a.antes == "-" else open(a.antes, encoding="utf-8")
            with source:
                text_value = source.read().strip()
            before = json.loads(text_value) if text_value else {}
        # E0i2: the backup may carry the earlier names; it is updated before querying it
        from scripts.migrations import migrate_schema

        migrate_schema()
        print(json.dumps(after_restore(a.respaldo, before=before), ensure_ascii=False))
        return 0
    manifest = None
    if a.manifiesto:
        source = sys.stdin if a.manifiesto == "-" else open(a.manifiesto, encoding="utf-8")
        with source:
            manifest = json.load(source)
    res = verify(manifest, a.url_api)
    json.dump(res, sys.stdout, ensure_ascii=False, indent=1, default=str)
    print()
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
