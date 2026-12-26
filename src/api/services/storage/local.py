# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Object storage in a folder on disk (``ALMACEN_TIPO=local``).

For development, tests and a single-server installation. Writing is atomic (temporary file in
the same folder and ``os.replace``): there is never a half-written object. An immutable object
is left read-only (``0o444``) and the storage refuses to replace or delete it. There is no
dated retention: on local disk the lock lasts until a server administrator changes the
permissions, so a deployment with several servers or with a legal requirement of immutability
uses S3 or Azure.
"""

from __future__ import annotations

import logging
import os
import stat
import tempfile
from collections.abc import Iterator
from pathlib import Path

from api.services.storage import ImmutableObject, ObjectNotFound, validate_key

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[4]


class LocalStorage:
    """Objects as files under ``root`` (the key is the relative path)."""

    kind = "local"

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()

    @classmethod
    def from_env(cls) -> LocalStorage:
        """``ALMACEN_DIR`` or, by default, the repository's ``epanet/almacen``."""
        return cls(os.getenv("ALMACEN_DIR") or (_REPO_ROOT / "epanet" / "almacen"))

    def _path(self, key: str) -> Path:
        return self.root / validate_key(key)

    def path_of(self, key: str) -> Path:
        """Path of a key's file (read-only; the local cache uses it to avoid copying)."""
        return self._path(key)

    def save(self, key: str, data: bytes, *, immutable: bool = False, content_type: str | None = None) -> None:
        """Writes atomically; an existing immutable object only accepts the same content."""
        path = self._path(key)
        if path.exists():
            if path.read_bytes() == data:
                if immutable and not self.is_immutable(key):
                    path.chmod(0o444)
                return
            if self.is_immutable(key):
                raise ImmutableObject(f"El objeto {key} es inmutable y no se puede reemplazar")
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".tmp_", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(temporary, 0o444 if immutable else 0o644)
            os.replace(temporary, path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise

    def read(self, key: str) -> bytes:
        """Content of the file."""
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError as exc:
            raise ObjectNotFound(f"No existe el objeto {key}") from exc

    def exists(self, key: str) -> bool:
        """True if the file exists."""
        return self._path(key).is_file()

    def delete(self, key: str) -> None:
        """Deletes the file if it is not immutable."""
        path = self._path(key)
        if not path.exists():
            return
        if self.is_immutable(key):
            raise ImmutableObject(f"El objeto {key} es inmutable y no se puede borrar")
        path.unlink()

    def list_items(self, prefix: str = "") -> Iterator[str]:
        """Keys under the root that start with ``prefix`` (without temporary files)."""
        if not self.root.is_dir():
            return
        keys = []
        for r in self.root.rglob("*"):
            if r.is_file() and not r.name.startswith(".tmp_"):
                c = r.relative_to(self.root).as_posix()
                if c.startswith(prefix):
                    keys.append(c)
        yield from sorted(keys)

    def is_immutable(self, key: str) -> bool:
        """An immutable object has no write permission for its owner."""
        path = self._path(key)
        return path.is_file() and not (path.stat().st_mode & stat.S_IWUSR)

    def prepare(self) -> None:
        """Creates the root folder."""
        self.root.mkdir(parents=True, exist_ok=True)

    def description(self) -> str:
        """``local:<carpeta>``."""
        return f"local:{self.root}"
