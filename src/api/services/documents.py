# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""References to files in the object storage (F11).

The columns that used to hold an absolute path of a volume (``audit_runs.pdf_path``,
``generated_reports.file_path``, ``signed_documents.*_pdf_path``,
``audit_projects.file_path``, ``professional_profiles.*_path`` and the ``.inp`` files of
``calibrations``) now hold a **reference** ``obj:<key>``.

Rows from before F11 keep their path: a signed document is immutable in the database too
(F27 trigger) and its row cannot be rewritten. Those paths are translated to a key with the
same relative path inside its volume (`key_for`):
``/app/epanet/auditoria/firmados/x.pdf`` → ``auditoria/firmados/x.pdf``. The migration
(``storage_migration``) uploads the files of the volumes to those keys, and reading looks
first in the storage and only then on the local disk.

`local_path` leaves a copy in a read-only local cache for the code that needs a path (WNTR,
ReportLab), checking the SHA-256 when it is known.
"""

from __future__ import annotations

import hashlib
import logging
import os
import tempfile
from pathlib import Path

from api.core import rls
from api.services.storage import ObjectNotFound, storage

logger = logging.getLogger(__name__)

PREFIX = "obj:"
_REPO_ROOT = Path(__file__).resolve().parents[3]

# Volumes from before F11: key prefix → possible paths (variable, default in the repository and default in the image).
_VOLUMES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("auditoria", "AUDIT_DIR", (str(_REPO_ROOT / "epanet" / "auditoria"), "/app/epanet/auditoria")),
    ("reportes", "REPORTES_DIR", (str(_REPO_ROOT / "reportes"), "/app/reportes")),
    (
        "calibrados",
        "INP_BACKUP_DIR",
        (str(_REPO_ROOT / "epanet" / "calibrados"), "/app/epanet/calibrados"),
    ),
    ("legado/modelos", "INP_DIR", (str(_REPO_ROOT / "epanet" / "modelos"), "/app/epanet/modelos")),
)


class DocumentNotFound(FileNotFoundError):
    """The reference is neither in the storage nor on disk (or belongs to another organization)."""


# ─── Separation by organization (F13, ADR 0016) ─────────────────────────────
# New objects go under ``org/<id>/…``. Keys without that prefix are from before F13 (they are not moved: the signed
# rows that name them cannot be rewritten) and belong to the initial organization.

ORG_PREFIX = "org/"


def key_for_organization(key: str, organization_id: int | None = None) -> str:
    """``org/<id>/<key>`` with the given organization or the context's (without one, the key as it is)."""
    if key.startswith(ORG_PREFIX):
        return key
    org = organization_id if organization_id is not None else rls.current_organization()
    return f"{ORG_PREFIX}{org}/{key}" if org is not None else key


def organization_from_key(key: str) -> int | None:
    """Organization of a key ``org/<id>/…``; None if it is from before F13."""
    if not key.startswith(ORG_PREFIX):
        return None
    part = key[len(ORG_PREFIX) :].split("/", 1)[0]
    return int(part) if part.isdigit() else -1


def without_organization_prefix(key: str) -> str:
    """The key without ``org/<id>/`` (to recognize its type: ``reportes/…``, ``auditoria/…``)."""
    if organization_from_key(key) is None:
        return key
    return key[len(ORG_PREFIX) :].split("/", 1)[1] if "/" in key[len(ORG_PREFIX) :] else ""


def check_access(key: str) -> None:
    """DocumentNotFound if the context may not read or write ``key`` (it never says it exists)."""
    c = rls.current()
    if c.mode == "sistema":
        return
    org = organization_from_key(key)
    if c.mode == "organizacion" and (
        org == c.organization_id or (org is None and c.organization_id == rls.initial_organization())
    ):
        return
    raise DocumentNotFound(f"No existe en el almacén: {key}")


def sha256_bytes(data: bytes) -> str:
    """SHA-256 in hexadecimal."""
    return hashlib.sha256(data).hexdigest()


def ref(key: str) -> str:
    """Reference ``obj:<key>`` to store in the database."""
    return PREFIX + key


def is_reference(value: str | None) -> bool:
    """True if the value is a storage reference (not a path from before F11)."""
    return bool(value) and str(value).startswith(PREFIX)


def volume_roots(prefix: str) -> list[Path]:
    """Folders where the volume ``prefix`` may have been before F11 (the environment variable first)."""
    for p, variable, defaults in _VOLUMES:
        if p == prefix:
            seen: list[Path] = []
            for r in (os.getenv(variable), *defaults):
                if r and Path(r) not in seen:
                    seen.append(Path(r))
            return seen
    raise KeyError(prefix)


def volume_prefixes() -> list[str]:
    """Key prefixes of the volumes from before F11."""
    return [p for p, _, _ in _VOLUMES]


def key_for(value: str | None) -> str | None:
    """Storage key for a reference or a path from before F11 (None if it belongs to neither)."""
    if not value:
        return None
    v = str(value)
    if v.startswith(PREFIX):
        return v[len(PREFIX) :]
    path = Path(v)
    for prefix, _, _ in _VOLUMES:
        for root in volume_roots(prefix):
            try:
                rel = path.relative_to(root)
            except ValueError:
                continue
            if str(rel) not in ("", "."):
                return f"{prefix}/{rel.as_posix()}"
    return None


def save_bytes(key: str, data: bytes, *, immutable: bool = False, content_type: str | None = None) -> str:
    """Uploads ``data`` to ``key`` (under ``org/<id>/`` of the context's organization) and returns the reference."""
    key = key_for_organization(key)
    check_access(key)
    storage().save(key, data, immutable=immutable, content_type=content_type)
    return ref(key)


def save_file(path: str | Path, key: str, *, immutable: bool = False, content_type: str | None = None) -> str:
    """Uploads the local file ``path`` to ``key`` and returns the reference."""
    return save_bytes(key, Path(path).read_bytes(), immutable=immutable, content_type=content_type)


def read(value: str) -> bytes:
    """Content of a reference or path: first the storage, then the disk (rows from before F11)."""
    key = key_for(value)
    if key is not None:
        check_access(key)
        try:
            return storage().read(key)
        except ObjectNotFound:
            if is_reference(value):
                raise DocumentNotFound(f"No existe en el almacén: {key}") from None
    try:
        return Path(value).read_bytes()
    except FileNotFoundError, IsADirectoryError, NotADirectoryError:
        raise DocumentNotFound(f"No existe: {value}") from None


def exists(value: str | None) -> bool:
    """True if the reference or path can be read."""
    if not value:
        return False
    key = key_for(value)
    if key is not None:
        try:
            check_access(key)
        except DocumentNotFound:
            return False
        if storage().exists(key):
            return True
    return not is_reference(value) and Path(value).is_file()


def sha256(value: str | None) -> str | None:
    """SHA-256 of the content, or None if it does not exist."""
    if not value:
        return None
    try:
        return sha256_bytes(read(value))
    except DocumentNotFound:
        return None


def is_immutable(value: str) -> bool:
    """True if the object has a current lock in the storage."""
    key = key_for(value)
    if key is None:
        return False
    check_access(key)
    return storage().exists(key) and storage().is_immutable(key)


def cache_dir() -> Path:
    """Local object cache (``ALMACEN_CACHE_DIR``; by default in the system's temporary folder)."""
    d = Path(os.getenv("ALMACEN_CACHE_DIR") or (Path(tempfile.gettempdir()) / "aquality_objetos"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def local_path(value: str, expected_sha256: str | None = None, suffix: str = "") -> Path:
    """Read-only local path with the content (copied to the cache if needed).

    With ``expected_sha256`` the content is checked, and a cached copy that does not match is
    discarded. Do not write to the returned path.
    """
    a = storage()
    key = key_for(value)
    if key is not None:
        check_access(key)
    direct_path = getattr(a, "path_of", None)
    if key is not None and direct_path is not None and a.exists(key):
        direct = Path(direct_path(key))
        if expected_sha256 is None or sha256_bytes(direct.read_bytes()) == expected_sha256:
            return direct
    name = expected_sha256 or sha256_bytes((key or str(value)).encode())
    destination = cache_dir() / f"{name}{suffix or Path(key or value).suffix}"
    if destination.is_file():
        if expected_sha256 is None or sha256_bytes(destination.read_bytes()) == expected_sha256:
            if expected_sha256 is not None:
                return destination
        else:
            destination.unlink(missing_ok=True)
    data = read(value)
    if expected_sha256 is not None and sha256_bytes(data) != expected_sha256:
        raise ValueError(f"El contenido de {key or value} no coincide con su SHA-256 registrado")
    fd, temporary = tempfile.mkstemp(prefix=".tmp_", dir=destination.parent)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(temporary, destination)
    return destination


def name_of(value: str) -> str:
    """File name of a reference or path (last part)."""
    return Path(key_for(value) or value).name
