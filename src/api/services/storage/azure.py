# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Object storage on Azure Blob Storage (``ALMACEN_TIPO=azure``).

Azure Blob does not speak S3; this implementation uses ``azure-storage-blob``.

Connection: ``ALMACEN_AZURE_CONEXION`` (connection string: account key, SAS or the Azurite
emulator) or ``ALMACEN_AZURE_CUENTA`` with managed identity (``azure-identity`` in the cloud
image, F21). Container: ``ALMACEN_AZURE_CONTENEDOR``.

**Immutability:** an immutable blob gets a **locked** immutability policy (``Locked``) with an
expiry date: not even the account owner can shorten it or delete the blob early. It requires
the account or the container to have version-level immutability enabled (version-level WORM);
``prepare()`` creates it that way when it creates the container. The Azurite emulator **does
not implement** these policies (it answers ``APINotImplemented``): with it everything else is
tested, with ``ALMACEN_BLOQUEO=desactivado``.
"""

from __future__ import annotations

import contextlib
import logging
import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

from api.services.storage import (
    ImmutableObject,
    ObjectNotFound,
    StorageError,
    mandatory_block,
    retention_days,
    validate_key,
)

logger = logging.getLogger(__name__)


class AzureStorage:
    """Objects as blobs of an Azure Storage container."""

    kind = "azure"

    def __init__(self, container: str, *, connection: str | None = None, account: str | None = None) -> None:
        from azure.storage.blob import BlobServiceClient

        if not container:
            raise StorageError("Falta ALMACEN_AZURE_CONTENEDOR")
        self.container = container
        if connection:
            service = BlobServiceClient.from_connection_string(connection)
        elif account:
            try:
                from azure.identity import DefaultAzureCredential
            except ImportError as exc:  # pragma: no cover - solo en la imagen de nube
                raise StorageError("Con ALMACEN_AZURE_CUENTA hace falta el paquete azure-identity") from exc
            service = BlobServiceClient(f"https://{account}.blob.core.windows.net", credential=DefaultAzureCredential())
        else:
            raise StorageError("Defina ALMACEN_AZURE_CONEXION o ALMACEN_AZURE_CUENTA")
        self.account = service.account_name
        self._c: Any = service.get_container_client(container)

    @classmethod
    def from_env(cls) -> AzureStorage:
        """Configuration from ``ALMACEN_AZURE_*``."""
        return cls(
            os.getenv("ALMACEN_AZURE_CONTENEDOR", ""),
            connection=os.getenv("ALMACEN_AZURE_CONEXION") or None,
            account=os.getenv("ALMACEN_AZURE_CUENTA") or None,
        )

    def _b(self, key: str) -> Any:
        return self._c.get_blob_client(validate_key(key))

    def save(self, key: str, data: bytes, *, immutable: bool = False, content_type: str | None = None) -> None:
        """Uploads the blob; with ``immutable`` it sets a locked immutability policy."""
        from azure.storage.blob import ContentSettings

        if self.exists(key):
            if self.read(key) == data:
                if immutable and not self.is_immutable(key):
                    self._lock(key)
                return
            if self.is_immutable(key):
                raise ImmutableObject(f"El objeto {key} es inmutable y no se puede reemplazar")
        adjustments = ContentSettings(content_type=content_type) if content_type else None
        try:
            self._b(key).upload_blob(data, overwrite=True, content_settings=adjustments)
        except Exception as exc:
            raise StorageError(f"No se pudo guardar {key} en Azure ({type(exc).__name__})") from exc
        if immutable:
            try:
                self._lock(key)
            except StorageError:
                # Fails closed: no "immutable" object is left without a lock
                with contextlib.suppress(Exception):
                    self._b(key).delete_blob()
                raise

    def _lock(self, key: str) -> None:
        if not mandatory_block():
            return
        from azure.storage.blob import ImmutabilityPolicy

        policy = ImmutabilityPolicy(
            expiry_time=datetime.now(UTC) + timedelta(days=retention_days()), policy_mode="Locked"
        )
        try:
            self._b(key).set_immutability_policy(policy)
        except Exception as exc:
            raise StorageError(
                f"Azure no aplicó la política de inmutabilidad a {key} ({type(exc).__name__}). "
                "Habilite la inmutabilidad por versión en el contenedor"
            ) from exc

    def read(self, key: str) -> bytes:
        """Content of the blob."""
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return bytes(self._b(key).download_blob().readall())
        except ResourceNotFoundError as exc:
            raise ObjectNotFound(f"No existe el objeto {key}") from exc

    def exists(self, key: str) -> bool:
        """True if the blob exists."""
        return bool(self._b(key).exists())

    def delete(self, key: str) -> None:
        """Deletes the blob if it has no current policy."""
        from azure.core.exceptions import ResourceNotFoundError

        if self.is_immutable(key):
            raise ImmutableObject(f"El objeto {key} es inmutable y no se puede borrar")
        try:
            self._b(key).delete_blob()
        except ResourceNotFoundError:
            return

    def list_items(self, prefix: str = "") -> Iterator[str]:
        """Names of blobs with ``prefix``."""
        yield from sorted(b.name for b in self._c.list_blobs(name_starts_with=prefix or None))

    def is_immutable(self, key: str) -> bool:
        """True if the immutability policy expires in the future or there is a legal hold."""
        from azure.core.exceptions import ResourceNotFoundError

        try:
            p = self._b(key).get_blob_properties()
        except ResourceNotFoundError:
            return False
        policy = getattr(p, "immutability_policy", None)
        expires_at = getattr(policy, "expiry_time", None) if policy else None
        if expires_at is not None and expires_at > datetime.now(UTC):
            return True
        return bool(getattr(p, "has_legal_hold", False))

    def prepare(self) -> None:
        """Creates the container if it does not exist and, if the lock is mandatory, checks version-level immutability.

        The version-level immutability of a container is enabled from Azure's management plane
        (portal, CLI or F21's Terraform), not from the data API: if it is missing, it is reported
        instead of leaving signed documents without a lock.
        """
        from azure.core.exceptions import ResourceExistsError

        try:
            self._c.create_container()
            logger.info("Contenedor %s creado", self.container)
        except ResourceExistsError:
            pass
        if mandatory_block():
            props = self._c.get_container_properties()
            if not getattr(props, "immutable_storage_with_versioning_enabled", False):
                raise StorageError(
                    f"El contenedor {self.container} no tiene inmutabilidad por versión (WORM): habilítela en Azure "
                    "(az storage container-rm create --enable-vlw) o use ALMACEN_BLOQUEO=desactivado solo en pruebas"
                )

    def description(self) -> str:
        """``azure:<cuenta>/<contenedor>``."""
        return f"azure:{self.account}/{self.container}"
