# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Repository of network models (F11, ADR 0015): ``ModelStore``.

Each version of a network's ``.inp`` model is a row of ``model_versions`` and a
**content-addressed** object in the storage (``modelos/<sha256>.inp``, immutable). The active
version is ``networks.model_version_id``.

- `ModelStore.active_version` and the version list read the history.
- `ModelStore.promote` uploads the content (idempotent: same content, same key) and, **in one
  transaction with the network's row locked** (``SELECT … FOR UPDATE``), checks that the
  active version is still the expected one, inserts the new version and moves the pointer.
  There is never a half-written model: the file is already complete in the storage before
  the pointer changes, and the pointer either changes or does not. If two promotions start
  from the same base, the second waits for the lock, sees that the active one changed and
  fails with `PromotionConflict` (409).
- `active_path_in` (and ``api.tasks.active_model.active_path``) leaves the active model in the
  local cache (checked by SHA-256) for WNTR. That way a worker needs no shared volume: the
  database and the storage are enough.

**Migration from F27 and new networks of the repository:** a network without a version whose
``red_activa.inp`` exists in ``INP_DIR`` (the volume from before F11 or the repository's
``epanet/modelos``) **adopts** it as its first version, with the same content and so the same
SHA-256 (`adopt`). The file is never modified.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from api.core import rls
from api.core.errors import DomainError
from api.services import documents
from api.services.storage import storage

logger = logging.getLogger(__name__)

SOURCES = ("importacion", "reemplazo", "calibracion", "migracion")
_REPO_ROOT = Path(__file__).resolve().parents[3]

Database = Session | Connection


class PromotionConflict(DomainError):
    """The active version changed since the candidate was prepared."""

    def __init__(self, message: str) -> None:
        super().__init__(409, message)


class ModelNotFound(DomainError):
    """The network has no model (neither a registered version nor a ``red_activa.inp`` to adopt)."""

    def __init__(self, message: str) -> None:
        super().__init__(404, message)


@dataclass(frozen=True)
class ModelVersion:
    """A version of a network's model."""

    id: int
    network_id: int
    number: int
    sha256: str
    parent_id: int | None
    source: str
    approved_by: int | None
    calibration_id: int | None
    object_key: str
    size_bytes: int
    created_at: datetime
    metrics: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        """Representation for the API."""
        return {
            "id": self.id,
            "red_id": self.network_id,
            "numero": self.number,
            "sha256": self.sha256,
            "padre_id": self.parent_id,
            "origen": self.source,
            "aprobado_por": self.approved_by,
            "calibracion_id": self.calibration_id,
            "tamano_bytes": self.size_bytes,
            "creado_en": self.created_at.isoformat(),
            "metricas": self.metrics,
        }


_COLUMNS = (
    "id, network_id, number, sha256, parent_id, origin AS source, approved_by, calibration_id, object_key, "
    "size_bytes, created_at, metrics"
)


def _version(row: Any) -> ModelVersion:
    m = dict(row._mapping)
    m["metrics"] = m.get("metrics") or {}
    m["sha256"] = str(m["sha256"]).strip()
    return ModelVersion(**m)


def model_key(sha256: str, organization_id: int | None = None) -> str:
    """Key of a model's object, content-addressed.

    F13: ``org/<id>/modelos/<sha256>.inp`` (each organization has its models); without an
    organization, ``modelos/<sha256>.inp`` (versions from before F13 and adoption of
    ``red_activa.inp`` in ``init``, belonging to the initial organization).
    """
    base = f"modelos/{sha256}.inp"
    return documents.key_for_organization(base, organization_id) if organization_id is not None else base


def legacy_inp_dir() -> Path:
    """Folder of the ``red_activa.inp`` files from before F11 (``INP_DIR`` or the repository's ``epanet/modelos``)."""
    configured = os.getenv("INP_DIR")
    if configured and Path(configured).is_dir():
        return Path(configured)
    return _REPO_ROOT / "epanet" / "modelos"


def legacy_path(code: str) -> Path:
    """``<INP_DIR>/<code>/red_activa.inp`` (it may not exist)."""
    return legacy_inp_dir() / code / "red_activa.inp"


class ModelStore:
    """Versions of each network's model on the database (``model_versions``) and the object storage."""

    def __init__(self, db: Database) -> None:
        self.db = db

    # ── lectura ───────────────────────────────────────────────────────────
    def _network(self, network: int | str, lock_out: bool = False) -> tuple[int, str, int | None]:
        network_id, code, vid, _org = self._network_and_organization(network, lock_out)
        return network_id, code, vid

    def _network_and_organization(self, network: int | str, lock_out: bool = False) -> tuple[int, str, int | None, int]:
        field = "id" if isinstance(network, int) else "code"
        sql = (
            "SELECT id, code AS codigo, model_version_id AS modelo_version_id, organization_id AS organizacion_id "  # noqa: S608
            f"FROM networks WHERE {field} = :r"
        )
        if lock_out:
            sql += " FOR UPDATE"
        row = self.db.execute(text(sql), {"r": network}).first()
        if row is None:
            raise ModelNotFound(f"La red {network!r} no existe")
        return int(row[0]), str(row[1]), (int(row[2]) if row[2] is not None else None), int(row[3])

    def version(self, version_id: int) -> ModelVersion | None:
        """Version by id."""
        row = self.db.execute(
            text(f"SELECT {_COLUMNS} FROM model_versions WHERE id = :i"),  # noqa: S608 (columnas fijas)
            {"i": version_id},
        ).first()
        return _version(row) if row else None

    def active_version(self, network: int | str) -> ModelVersion | None:
        """Active version of the network (None if it has none yet)."""
        _, _, vid = self._network(network)
        return self.version(vid) if vid is not None else None

    def versions(self, network: int | str) -> list[ModelVersion]:
        """Version history of the network, most recent first."""
        network_id, _, _ = self._network(network)
        rows = self.db.execute(
            text(f"SELECT {_COLUMNS} FROM model_versions WHERE network_id = :r ORDER BY id DESC"),  # noqa: S608
            {"r": network_id},
        ).all()
        return [_version(f) for f in rows]

    def read(self, sha256: str, organization_id: int | None = None) -> bytes:
        """Content of a model by its SHA-256 (checked), of the organization or from before F13.

        Without an organization in the context (system mode: scheduled tasks, ``init``), it uses the
        key registered by its visible versions, which already names the organization.
        """
        org = organization_id if organization_id is not None else rls.current_organization()
        keys = [model_key(sha256, org)] if org is not None else []
        if org is None and self.db is not None:  # without a session: only the storage
            registered_items = self.db.execute(
                text(
                    "SELECT DISTINCT object_key AS clave_objeto FROM model_versions WHERE sha256 = :s ORDER BY object_key"
                ),
                {"s": sha256},
            ).scalars()
            keys.extend(str(c).removeprefix("obj:") for c in registered_items if c)
        keys.append(model_key(sha256))
        keys = list(dict.fromkeys(keys))
        data: bytes | None = None
        for key in keys:
            try:
                data = documents.read(documents.ref(key))
                break
            except documents.DocumentNotFound:
                continue
        if data is None:
            raise documents.DocumentNotFound(f"No existe el modelo {sha256[:12]}… en el almacén")
        if documents.sha256_bytes(data) != sha256:
            raise ValueError(f"El modelo {sha256[:12]}… del almacén no coincide con su SHA-256")
        return data

    @staticmethod
    def local_path(version: ModelVersion) -> Path:
        """Read-only local copy of the version's model, checked by SHA-256."""
        return documents.local_path(documents.ref(version.object_key), version.sha256, ".inp")

    # ── escritura ─────────────────────────────────────────────────────────
    @staticmethod
    def upload(content: bytes, organization_id: int | None = None) -> str:
        """Uploads the content to ``[org/<id>/]modelos/<sha256>.inp`` (immutable, idempotent) and returns the SHA-256."""
        sha = documents.sha256_bytes(content)
        key = model_key(sha, organization_id)
        documents.check_access(key)
        storage().save(key, content, immutable=True, content_type="text/plain")
        return sha

    def promote(
        self,
        network: int | str,
        content: bytes,
        *,
        source: str,
        expected_parent: str | None | bool = True,
        approved_by: int | None = None,
        calibration_id: int | None = None,
        metrics: dict[str, Any] | None = None,
    ) -> ModelVersion:
        """Registers ``content`` as a new version and makes it active, atomically.

        ``expected_parent``: SHA-256 the active version must have (``None`` = the network must not
        have a version yet); ``True`` (default) does not check. It locks the network's row until the
        end of the caller's transaction, and the caller commits (so the promotion and, for example,
        the calibration's status change are committed together).
        """
        if source not in SOURCES:
            raise ValueError(f"Origen de versión desconocido: {source}")
        _, _, _, organization = self._network_and_organization(network)
        sha = self.upload(content, organization)
        network_id, code, vid = self._network(network, lock_out=True)
        current = self.version(vid) if vid is not None else None
        if expected_parent is not True:
            current_sha = current.sha256 if current else None
            if current_sha != expected_parent:
                raise PromotionConflict(
                    f"El modelo activo de la red {code} cambió mientras se preparaba el candidato; vuelva a generarlo"
                )
        row = self.db.execute(
            text(f"""
            INSERT INTO model_versions (network_id, number, sha256, parent_id, origin, approved_by, calibration_id,
                                         metrics, object_key, size_bytes)
            SELECT :r, COALESCE(MAX(number), 0) + 1, :s, :p, :o, :a, :c, CAST(:m AS jsonb), :k, :t
            FROM model_versions WHERE network_id = :r
            RETURNING {_COLUMNS}
        """),  # noqa: S608 (columnas fijas)
            {
                "r": network_id,
                "s": sha,
                "p": current.id if current else None,
                "o": source,
                "a": approved_by,
                "c": calibration_id,
                "m": json.dumps(metrics or {}, default=str),
                "k": model_key(sha, organization),
                "t": len(content),
            },
        ).one()
        new_item = _version(row)
        self.db.execute(
            text("UPDATE networks SET model_version_id = :v WHERE id = :r"), {"v": new_item.id, "r": network_id}
        )
        logger.info(
            "Modelo de la red %s: versión %s (%s, %s…) activa; antes %s",
            code,
            new_item.number,
            source,
            sha[:12],
            current.number if current else "ninguna",
        )
        return new_item

    def adopt(self, network: int | str) -> ModelVersion | None:
        """Registers the ``red_activa.inp`` from before F11 as the first version (same content and SHA-256).

        If the latest approved calibration produced exactly that file, the version gets the source
        ``calibracion`` and is linked to it (its N2 is kept). It does not commit; returns None if the
        network already has a version or there is no file.
        """
        network_id, code, vid = self._network(network, lock_out=True)
        if vid is not None:
            return self.version(vid)
        path = legacy_path(code)
        if not path.is_file():
            return None
        content = path.read_bytes()
        sha = documents.sha256_bytes(content)
        cal = self.db.execute(
            text("""
            SELECT id, approved_by AS aprobado_por FROM calibrations
             WHERE network_id = :r AND status = 'aprobado' AND approved_model_sha256 = :s
             ORDER BY approved_at DESC NULLS LAST, id DESC LIMIT 1
        """),
            {"r": network_id, "s": sha},
        ).first()
        version = self.promote(
            network_id,
            content,
            source="calibracion" if cal else "migracion",
            expected_parent=None,
            approved_by=int(cal[1]) if cal and cal[1] is not None else None,
            calibration_id=int(cal[0]) if cal else None,
            metrics={"adoptado_de": f"{code}/red_activa.inp"},
        )
        if cal:
            self.db.execute(
                text("UPDATE calibrations SET model_version_id = :v WHERE id = :c"), {"v": version.id, "c": cal[0]}
            )
        # Earlier measurements and confidence were compared against this same model
        self.db.execute(
            text(
                "UPDATE field_measurements SET model_version_id = :v WHERE network_id = :r AND model_version_id IS NULL"
            ),
            {"v": version.id, "r": network_id},
        )
        return version


def active_path_in(db: Database, code: str) -> Path:
    """Local path of the network's active model, with the caller's session (WNTR).

    It does not adopt: if the network has no version it returns the path from before F11 (which
    may not exist), so the caller reports "model not found" as before. The lazy adoption, with
    its own session, is in ``api.tasks.active_model.active_path``; in an installation ``init``
    does it (``storage_migration``).
    """
    try:
        version = ModelStore(db).active_version(code)
    except ModelNotFound:
        version = None
    if version is None:
        return legacy_path(code)
    return ModelStore.local_path(version)


def active_version_id(db: Database, network_id: int) -> int | None:
    """Id of the active version of the network's model (None if it has none)."""
    v = db.execute(
        text("SELECT model_version_id AS modelo_version_id FROM networks WHERE id = :r"), {"r": network_id}
    ).scalar()
    return int(v) if v is not None else None
