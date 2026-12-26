# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Migration of the data from before F11 to the model repository and the object storage.

``init`` runs it on each start (``scripts.initialize_platform``); it is idempotent and works
the same for a new installation, for an F27 one with data and for an F27 backup just restored
(its volumes return to disk and here they move to the storage):

1. Prepares the storage (creates the bucket or container with object lock).
2. Each network without a version adopts its ``red_activa.inp`` as the first version, **with
   the same content and the same SHA-256** (`ModelStore.adopt`). The file is not touched.
3. Uploads each file of the old volumes (``epanet/auditoria``, ``reportes``,
   ``epanet/calibrados`` and ``epanet/modelos``) to the key with its same relative path
   (``documents.key_for``), so the rows that store the old path (among them those of signed
   documents, which the database does not allow rewriting) can still be read and verified with
   their SHA-256. The **signed** PDFs (and the voided ones, which were signed) are uploaded with
   an object lock: their immutability also holds in the storage.

F27b: step 3 reads every file and compares it with the storage, which makes each start longer
in an installation with years of reports. When it ends, a mark (``MARKER_KEY``) is left in the
storage with the fingerprint of the volumes' listing (path, size and date of each file, without
reading them) and of the signed keys. If the fingerprint is the same on the next start, there
is nothing new to upload and the step is skipped. A restored backup, a new file or an empty
storage change the fingerprint (or delete the mark) and the step runs again.
``INIT_FORZAR_MIGRACION=1`` forces it.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from typing import Any

from sqlalchemy import Engine, text

from api.services import documents
from api.services.storage import ImmutableObject, storage

logger = logging.getLogger(__name__)


def signed_keys(conn: Any) -> set[str]:
    """Keys of the signed or voided PDFs (documents that were signed)."""
    rows = conn.execute(
        text("""
        SELECT signed_pdf_path AS pdf_firmado_ruta FROM signed_documents
         WHERE status IN ('firmado', 'anulado') AND signed_pdf_path IS NOT NULL
    """)
    ).scalars()
    return {c for c in (documents.key_for(r) for r in rows) if c}


def adopt_models(engine: Engine) -> list[str]:
    """Each network without a version adopts its ``red_activa.inp`` (one transaction per network)."""
    from api.services.model_versions import ModelStore

    with engine.connect() as conn:
        networks = [
            r[0] for r in conn.execute(text("SELECT code AS codigo FROM networks WHERE model_version_id IS NULL"))
        ]
    adopted = []
    for code in networks:
        with engine.begin() as conn:
            version = ModelStore(conn).adopt(code)
        if version is not None:
            adopted.append(code)
            logger.info("Red %s: modelo adoptado como versión %s (%s…)", code, version.number, version.sha256[:12])
    return adopted


MARKER_KEY = "sistema/migracion-volumenes.json"


def volumes_fingerprint(engine: Engine) -> str:
    """Fingerprint of the volumes' listing and of the signed keys (without reading the files)."""
    with engine.connect() as conn:
        signed_items = sorted(signed_keys(conn))
    h = hashlib.sha256()
    for prefix in documents.volume_prefixes():
        root = next((r for r in documents.volume_roots(prefix) if r.is_dir()), None)
        if root is None:
            continue
        for path in sorted(p for p in root.rglob("*") if p.is_file()):
            relative = path.relative_to(root)
            if any(part.startswith(".") for part in relative.parts):
                continue
            st = path.stat()
            h.update(f"{prefix}/{relative.as_posix()}\0{st.st_size}\0{st.st_mtime_ns}\n".encode())
    h.update(b"firmadas\n")
    for key in signed_items:
        h.update(f"{key}\n".encode())
    return h.hexdigest()


def _current_marker(a: Any, fingerprint: str) -> bool:
    if os.getenv("INIT_FORZAR_MIGRACION") == "1" or not a.exists(MARKER_KEY):
        return False
    try:
        return bool(json.loads(a.read(MARKER_KEY)).get("huella") == fingerprint)
    except ValueError, AttributeError:
        return False


def upload_volumes(engine: Engine) -> dict[str, int]:
    """Uploads the files of the volumes from before F11 (the signed ones, immutable)."""
    a = storage()
    with engine.connect() as conn:
        signed_items = signed_keys(conn)
    count_value = {"subidos": 0, "ya_estaban": 0, "bloqueados": 0, "conflictos": 0}
    for prefix in documents.volume_prefixes():
        root = next((r for r in documents.volume_roots(prefix) if r.is_dir()), None)
        if root is None:
            continue
        for path in sorted(p for p in root.rglob("*") if p.is_file()):
            if any(part.startswith(".") for part in path.relative_to(root).parts):
                continue
            key = f"{prefix}/{path.relative_to(root).as_posix()}"
            immutable = key in signed_items
            data = path.read_bytes()
            existed = a.exists(key)
            try:
                if existed and a.read(key) == data and (not immutable or a.is_immutable(key)):
                    count_value["ya_estaban"] += 1
                    continue
                a.save(key, data, immutable=immutable)
            except ImmutableObject:
                # There is already a different locked object with that key: it is not touched and a warning is given
                logger.error("Migración: %s ya existe bloqueado con otro contenido; se conserva", key)
                count_value["conflictos"] += 1
                continue
            count_value["subidos" if not existed else "ya_estaban"] += 1
            count_value["bloqueados"] += int(immutable)
    # Signed files already in the storage without a lock (e.g. uploaded with the lock disabled)
    for key in sorted(signed_items):
        if a.exists(key) and not a.is_immutable(key):
            a.save(key, a.read(key), immutable=True)
            count_value["bloqueados"] += 1
    return count_value


def migrate(engine: Engine) -> dict[str, Any]:
    """Prepares the storage, adopts the models and uploads the volumes. Idempotent."""
    a = storage()
    a.prepare()
    adopted = adopt_models(engine)
    fingerprint = volumes_fingerprint(engine)
    if _current_marker(a, fingerprint):
        files: dict[str, Any] = {"omitido": "sin cambios en los volúmenes desde el arranque anterior"}
    else:
        files = upload_volumes(engine)
        a.save(
            MARKER_KEY,
            json.dumps({"huella": fingerprint, "archivos": files}).encode(),
            content_type="application/json",
        )
    result = {"almacen": a.description(), "modelos_adoptados": adopted, "archivos": files}
    logger.info(
        "Almacén %s: %d modelos adoptados; archivos %s",
        a.description(),
        len(adopted),
        files,
    )
    return result
