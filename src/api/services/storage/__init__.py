# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Object storage behind our own interface (F11, ADR 0015).

The ``.inp`` models, the opinions, the reports and other files that used to live in volumes
shared by several containers go to an object storage. That way the API and the workers can run
on different servers without any common volume.

The provider is chosen **by configuration, without touching code** (requirement of F20 and
F21):

``ALMACEN_TIPO=local``
    Folder on disk (``ALMACEN_DIR``). For development, tests and a single-server
    installation.
``ALMACEN_TIPO=s3``
    Any server with the S3 API: SeaweedFS on your own servers (ADR 0015) or Amazon S3.
    ``ALMACEN_S3_ENDPOINT`` (empty on AWS), ``ALMACEN_S3_BUCKET``, ``ALMACEN_S3_REGION`` and
    the standard credentials ``AWS_ACCESS_KEY_ID`` / ``AWS_SECRET_ACCESS_KEY`` (or the
    instance's role).
``ALMACEN_TIPO=azure``
    Azure Blob Storage, which does not speak S3: ``ALMACEN_AZURE_CONEXION`` (connection
    string) or ``ALMACEN_AZURE_CUENTA`` (managed identity) and
    ``ALMACEN_AZURE_CONTENEDOR``.

**Immutability.** An object saved as immutable (signed opinions and reports, F27) cannot be
overwritten or deleted during ``ALMACEN_RETENCION_DIAS`` (3,650 by default): object lock in
COMPLIANCE mode on S3, locked immutability policy on Azure and a read-only file the storage
refuses to replace on local disk. ``ALMACEN_BLOQUEO=obligatorio`` (default) makes the save fail
if the provider does not apply the lock: a signed document is never silently left without it.
``desactivado`` exists only for emulators that do not implement it (Azurite).
"""

from __future__ import annotations

import os
import threading
from collections.abc import Iterator
from typing import Protocol, runtime_checkable

__all__ = [
    "StorageError",
    "ObjectStorage",
    "ImmutableObject",
    "ObjectNotFound",
    "storage",
    "reset",
    "validate_key",
]


class StorageError(RuntimeError):
    """Error of the object storage (configuration, network or provider)."""


class ObjectNotFound(StorageError):
    """The key does not exist in the storage."""


class ImmutableObject(StorageError):
    """The object has a current lock: it cannot be overwritten or deleted."""


@runtime_checkable
class ObjectStorage(Protocol):
    """Operations the platform needs from any provider.

    Keys are relative paths with ``/`` (``modelos/<sha256>.inp``, ``auditoria/firmados/…pdf``).
    Saving an existing key with the same content is idempotent, also when it is immutable.
    """

    kind: str

    def save(self, key: str, data: bytes, *, immutable: bool = False, content_type: str | None = None) -> None:
        """Writes the object; with ``immutable`` it locks it. Replacing a locked one raises `ImmutableObject`."""
        ...

    def read(self, key: str) -> bytes:
        """Content of the object; `ObjectNotFound` if it does not exist."""
        ...

    def exists(self, key: str) -> bool:
        """True if the key exists."""
        ...

    def delete(self, key: str) -> None:
        """Deletes the object (does not fail if it does not exist); `ImmutableObject` if it has a current lock."""
        ...

    def list_items(self, prefix: str = "") -> Iterator[str]:
        """Keys that start with ``prefix``, in order."""
        ...

    def is_immutable(self, key: str) -> bool:
        """True if the object has a current lock."""
        ...

    def prepare(self) -> None:
        """Creates the bucket or container if it does not exist (with object lock enabled). Idempotent."""
        ...

    def description(self) -> str:
        """Short text for logs and for ``/health`` (without credentials)."""
        ...


def validate_key(key: str) -> str:
    """Normalizes and validates a key: relative, without ``..`` or empty parts."""
    c = key.replace("\\", "/").strip()
    parts = c.split("/")
    if not c or c.startswith("/") or any(p in ("", ".", "..") for p in parts):
        raise StorageError(f"Clave de objeto no válida: {key!r}")
    return c


def mandatory_block() -> bool:
    """``ALMACEN_BLOQUEO``: ``obligatorio`` (default) or ``desactivado`` (emulators only)."""
    value = os.getenv("ALMACEN_BLOQUEO", "obligatorio").strip().lower()
    if value not in ("obligatorio", "desactivado"):
        raise StorageError("ALMACEN_BLOQUEO debe ser 'obligatorio' o 'desactivado'")
    return value == "obligatorio"


def retention_days() -> int:
    """Retention days of the lock of immutable objects (``ALMACEN_RETENCION_DIAS``, 3,650)."""
    return int(os.getenv("ALMACEN_RETENCION_DIAS", "3650"))


_instance: ObjectStorage | None = None
_signature: tuple[str, ...] | None = None
_lock = threading.Lock()


def _config_signature() -> tuple[str, ...]:
    keys = (
        "ALMACEN_TIPO",
        "ALMACEN_DIR",
        "ALMACEN_S3_ENDPOINT",
        "ALMACEN_S3_BUCKET",
        "ALMACEN_S3_REGION",
        "ALMACEN_AZURE_CONEXION",
        "ALMACEN_AZURE_CUENTA",
        "ALMACEN_AZURE_CONTENEDOR",
        "ALMACEN_BLOQUEO",
    )
    return tuple(os.getenv(k, "") for k in keys)


def build(kind: str | None = None) -> ObjectStorage:
    """Builds the configured storage (or the requested ``kind``) from the environment."""
    t = (kind or os.getenv("ALMACEN_TIPO") or "local").strip().lower()
    if t == "local":
        from api.services.storage.local import LocalStorage

        return LocalStorage.from_env()
    if t == "s3":
        from api.services.storage.s3 import S3Storage

        return S3Storage.from_env()
    if t == "azure":
        from api.services.storage.azure import AzureStorage

        return AzureStorage.from_env()
    raise StorageError(f"ALMACEN_TIPO desconocido: {t!r} (use local, s3 o azure)")


def storage() -> ObjectStorage:
    """The process's storage, according to the environment's configuration (rebuilt if it changes)."""
    global _instance, _signature
    signature = _config_signature()
    with _lock:
        if _instance is None or signature != _signature:
            _instance = build()
            _signature = signature
        return _instance


def reset() -> None:
    """Forgets the cached instance (tests)."""
    global _instance, _signature
    with _lock:
        _instance = None
        _signature = None
