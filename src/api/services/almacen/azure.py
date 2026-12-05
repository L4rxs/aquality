# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Almacén de objetos en Azure Blob Storage (``ALMACEN_TIPO=azure``).

Azure Blob no habla S3; esta implementación usa ``azure-storage-blob``.

Conexión: ``ALMACEN_AZURE_CONEXION`` (cadena de conexión: clave de la cuenta,
SAS o el emulador Azurite) o ``ALMACEN_AZURE_CUENTA`` con identidad
administrada (``azure-identity`` en la imagen de la nube, F21). Contenedor:
``ALMACEN_AZURE_CONTENEDOR``.

**Inmutabilidad:** un blob inmutable recibe una política de inmutabilidad
**bloqueada** (``Locked``) con fecha de vencimiento: ni el dueño de la cuenta
la acorta ni borra el blob antes de tiempo. Exige que la cuenta o el
contenedor tengan habilitada la inmutabilidad a nivel de versión (WORM por
versión); ``preparar()`` lo crea así cuando crea el contenedor. El emulador
Azurite **no implementa** estas políticas (responde ``APINotImplemented``):
con él se prueba todo lo demás y ``ALMACEN_BLOQUEO=desactivado``.
"""

from __future__ import annotations

import contextlib
import logging
import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

from api.services.almacen import (
    AlmacenError,
    ObjetoInmutable,
    ObjetoNoEncontrado,
    bloqueo_obligatorio,
    retencion_dias,
    validar_clave,
)

logger = logging.getLogger(__name__)


class AlmacenAzure:
    """Objetos como blobs de un contenedor de Azure Storage."""

    tipo = "azure"

    def __init__(self, contenedor: str, *, conexion: str | None = None, cuenta: str | None = None) -> None:
        from azure.storage.blob import BlobServiceClient

        if not contenedor:
            raise AlmacenError("Falta ALMACEN_AZURE_CONTENEDOR")
        self.contenedor = contenedor
        if conexion:
            servicio = BlobServiceClient.from_connection_string(conexion)
        elif cuenta:
            try:
                from azure.identity import DefaultAzureCredential
            except ImportError as exc:  # pragma: no cover - solo en la imagen de nube
                raise AlmacenError("Con ALMACEN_AZURE_CUENTA hace falta el paquete azure-identity") from exc
            servicio = BlobServiceClient(f"https://{cuenta}.blob.core.windows.net", credential=DefaultAzureCredential())
        else:
            raise AlmacenError("Defina ALMACEN_AZURE_CONEXION o ALMACEN_AZURE_CUENTA")
        self.cuenta = servicio.account_name
        self._c: Any = servicio.get_container_client(contenedor)

    @classmethod
    def desde_entorno(cls) -> AlmacenAzure:
        """Configuración desde ``ALMACEN_AZURE_*``."""
        return cls(
            os.getenv("ALMACEN_AZURE_CONTENEDOR", ""),
            conexion=os.getenv("ALMACEN_AZURE_CONEXION") or None,
            cuenta=os.getenv("ALMACEN_AZURE_CUENTA") or None,
        )

    def _b(self, clave: str) -> Any:
        return self._c.get_blob_client(validar_clave(clave))

    def guardar(self, clave: str, datos: bytes, *, inmutable: bool = False, tipo_contenido: str | None = None) -> None:
        """Sube el blob; con ``inmutable`` le pone una política de inmutabilidad bloqueada."""
        from azure.storage.blob import ContentSettings

        if self.existe(clave):
            if self.leer(clave) == datos:
                if inmutable and not self.es_inmutable(clave):
                    self._bloquear(clave)
                return
            if self.es_inmutable(clave):
                raise ObjetoInmutable(f"El objeto {clave} es inmutable y no se puede reemplazar")
        ajustes = ContentSettings(content_type=tipo_contenido) if tipo_contenido else None
        try:
            self._b(clave).upload_blob(datos, overwrite=True, content_settings=ajustes)
        except Exception as exc:
            raise AlmacenError(f"No se pudo guardar {clave} en Azure ({type(exc).__name__})") from exc
        if inmutable:
            try:
                self._bloquear(clave)
            except AlmacenError:
                # Falla cerrado: no queda un objeto "inmutable" sin bloqueo
                with contextlib.suppress(Exception):
                    self._b(clave).delete_blob()
                raise

    def _bloquear(self, clave: str) -> None:
        if not bloqueo_obligatorio():
            return
        from azure.storage.blob import ImmutabilityPolicy

        politica = ImmutabilityPolicy(
            expiry_time=datetime.now(UTC) + timedelta(days=retencion_dias()), policy_mode="Locked"
        )
        try:
            self._b(clave).set_immutability_policy(politica)
        except Exception as exc:
            raise AlmacenError(
                f"Azure no aplicó la política de inmutabilidad a {clave} ({type(exc).__name__}). "
                "Habilite la inmutabilidad por versión en el contenedor"
            ) from exc

    def leer(self, clave: str) -> bytes:
        """Contenido del blob."""
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return bytes(self._b(clave).download_blob().readall())
        except ResourceNotFoundError as exc:
            raise ObjetoNoEncontrado(f"No existe el objeto {clave}") from exc

    def existe(self, clave: str) -> bool:
        """True si el blob existe."""
        return bool(self._b(clave).exists())

    def borrar(self, clave: str) -> None:
        """Borra el blob si no tiene política vigente."""
        from azure.core.exceptions import ResourceNotFoundError

        if self.es_inmutable(clave):
            raise ObjetoInmutable(f"El objeto {clave} es inmutable y no se puede borrar")
        try:
            self._b(clave).delete_blob()
        except ResourceNotFoundError:
            return

    def listar(self, prefijo: str = "") -> Iterator[str]:
        """Nombres de blobs con ``prefijo``."""
        yield from sorted(b.name for b in self._c.list_blobs(name_starts_with=prefijo or None))

    def es_inmutable(self, clave: str) -> bool:
        """True si la política de inmutabilidad vence en el futuro o hay retención legal."""
        from azure.core.exceptions import ResourceNotFoundError

        try:
            p = self._b(clave).get_blob_properties()
        except ResourceNotFoundError:
            return False
        politica = getattr(p, "immutability_policy", None)
        vence = getattr(politica, "expiry_time", None) if politica else None
        if vence is not None and vence > datetime.now(UTC):
            return True
        return bool(getattr(p, "has_legal_hold", False))

    def preparar(self) -> None:
        """Crea el contenedor si no existe y, si el bloqueo es obligatorio, comprueba la inmutabilidad por versión.

        La inmutabilidad por versión de un contenedor se habilita desde el plano de
        gestión de Azure (portal, CLI o Terraform de F21), no desde la API de datos:
        si falta, se informa en vez de dejar documentos firmados sin bloqueo.
        """
        from azure.core.exceptions import ResourceExistsError

        try:
            self._c.create_container()
            logger.info("Contenedor %s creado", self.contenedor)
        except ResourceExistsError:
            pass
        if bloqueo_obligatorio():
            props = self._c.get_container_properties()
            if not getattr(props, "immutable_storage_with_versioning_enabled", False):
                raise AlmacenError(
                    f"El contenedor {self.contenedor} no tiene inmutabilidad por versión (WORM): habilítela en Azure "
                    "(az storage container-rm create --enable-vlw) o use ALMACEN_BLOQUEO=desactivado solo en pruebas"
                )

    def descripcion(self) -> str:
        """``azure:<cuenta>/<contenedor>``."""
        return f"azure:{self.cuenta}/{self.contenedor}"
