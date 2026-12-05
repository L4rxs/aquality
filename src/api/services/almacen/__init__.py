# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Almacenamiento de objetos detrás de una interfaz propia (F11, ADR 0015).

Los modelos ``.inp``, los dictámenes, los reportes y demás archivos que antes
vivían en volúmenes compartidos por varios contenedores van a un almacén de
objetos. Así la API y los workers pueden correr en servidores distintos sin
ningún volumen en común.

El proveedor se elige **por configuración, sin tocar código** (requisito de
F20 y F21):

``ALMACEN_TIPO=local``
    Carpeta del disco (``ALMACEN_DIR``). Para desarrollo, pruebas y una
    instalación de un solo servidor.
``ALMACEN_TIPO=s3``
    Cualquier servidor con la API de S3: SeaweedFS en servidores propios
    (ADR 0015) o Amazon S3. ``ALMACEN_S3_ENDPOINT`` (vacío en AWS),
    ``ALMACEN_S3_BUCKET``, ``ALMACEN_S3_REGION`` y las credenciales estándar
    ``AWS_ACCESS_KEY_ID`` / ``AWS_SECRET_ACCESS_KEY`` (o el rol de la instancia).
``ALMACEN_TIPO=azure``
    Azure Blob Storage, que no habla S3: ``ALMACEN_AZURE_CONEXION`` (cadena de
    conexión) o ``ALMACEN_AZURE_CUENTA`` (identidad administrada) y
    ``ALMACEN_AZURE_CONTENEDOR``.

**Inmutabilidad.** Un objeto guardado con ``inmutable=True`` (dictámenes y
reportes firmados, F27) no se puede sobrescribir ni borrar durante
``ALMACEN_RETENCION_DIAS`` (3 650 por defecto): bloqueo de objeto en modo
COMPLIANCE en S3, política de inmutabilidad bloqueada en Azure y archivo de
solo lectura que el almacén se niega a reemplazar en local.
``ALMACEN_BLOQUEO=obligatorio`` (por defecto) hace fallar el guardado si el
proveedor no aplica el bloqueo: un documento firmado nunca queda sin él en
silencio. ``desactivado`` existe solo para emuladores que no lo implementan
(Azurite).
"""

from __future__ import annotations

import os
import threading
from collections.abc import Iterator
from typing import Protocol, runtime_checkable

__all__ = [
    "AlmacenError",
    "AlmacenObjetos",
    "ObjetoInmutable",
    "ObjetoNoEncontrado",
    "almacen",
    "reiniciar",
    "validar_clave",
]


class AlmacenError(RuntimeError):
    """Error del almacén de objetos (configuración, red o proveedor)."""


class ObjetoNoEncontrado(AlmacenError):
    """La clave no existe en el almacén."""


class ObjetoInmutable(AlmacenError):
    """El objeto tiene bloqueo vigente: no se puede sobrescribir ni borrar."""


@runtime_checkable
class AlmacenObjetos(Protocol):
    """Operaciones que la plataforma necesita de cualquier proveedor.

    Las claves son rutas relativas con ``/`` (``modelos/<sha256>.inp``,
    ``auditoria/firmados/…pdf``). Guardar con el mismo contenido una clave que
    ya existe es idempotente, también si es inmutable.
    """

    tipo: str

    def guardar(self, clave: str, datos: bytes, *, inmutable: bool = False, tipo_contenido: str | None = None) -> None:
        """Escribe el objeto; con ``inmutable`` lo bloquea. Reemplazar uno bloqueado lanza `ObjetoInmutable`."""
        ...

    def leer(self, clave: str) -> bytes:
        """Contenido del objeto; `ObjetoNoEncontrado` si no existe."""
        ...

    def existe(self, clave: str) -> bool:
        """True si la clave existe."""
        ...

    def borrar(self, clave: str) -> None:
        """Borra el objeto (no falla si no existe); `ObjetoInmutable` si tiene bloqueo vigente."""
        ...

    def listar(self, prefijo: str = "") -> Iterator[str]:
        """Claves que empiezan por ``prefijo``, en orden."""
        ...

    def es_inmutable(self, clave: str) -> bool:
        """True si el objeto tiene bloqueo vigente."""
        ...

    def preparar(self) -> None:
        """Crea el bucket o contenedor si no existe (con bloqueo de objetos habilitado). Idempotente."""
        ...

    def descripcion(self) -> str:
        """Texto corto para logs y para ``/health`` (sin credenciales)."""
        ...


def validar_clave(clave: str) -> str:
    """Normaliza y valida una clave: relativa, sin ``..`` ni partes vacías."""
    c = clave.replace("\\", "/").strip()
    partes = c.split("/")
    if not c or c.startswith("/") or any(p in ("", ".", "..") for p in partes):
        raise AlmacenError(f"Clave de objeto no válida: {clave!r}")
    return c


def bloqueo_obligatorio() -> bool:
    """``ALMACEN_BLOQUEO``: ``obligatorio`` (por defecto) o ``desactivado`` (solo emuladores)."""
    valor = os.getenv("ALMACEN_BLOQUEO", "obligatorio").strip().lower()
    if valor not in ("obligatorio", "desactivado"):
        raise AlmacenError("ALMACEN_BLOQUEO debe ser 'obligatorio' o 'desactivado'")
    return valor == "obligatorio"


def retencion_dias() -> int:
    """Días de retención del bloqueo de objetos inmutables (``ALMACEN_RETENCION_DIAS``, 3 650)."""
    return int(os.getenv("ALMACEN_RETENCION_DIAS", "3650"))


_instancia: AlmacenObjetos | None = None
_firma: tuple[str, ...] | None = None
_cerrojo = threading.Lock()


def _firma_config() -> tuple[str, ...]:
    claves = (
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
    return tuple(os.getenv(k, "") for k in claves)


def construir(tipo: str | None = None) -> AlmacenObjetos:
    """Construye el almacén configurado (o el ``tipo`` pedido) a partir del entorno."""
    t = (tipo or os.getenv("ALMACEN_TIPO") or "local").strip().lower()
    if t == "local":
        from api.services.almacen.local import AlmacenLocal

        return AlmacenLocal.desde_entorno()
    if t == "s3":
        from api.services.almacen.s3 import AlmacenS3

        return AlmacenS3.desde_entorno()
    if t == "azure":
        from api.services.almacen.azure import AlmacenAzure

        return AlmacenAzure.desde_entorno()
    raise AlmacenError(f"ALMACEN_TIPO desconocido: {t!r} (use local, s3 o azure)")


def almacen() -> AlmacenObjetos:
    """El almacén del proceso, según la configuración del entorno (se reconstruye si cambia)."""
    global _instancia, _firma
    firma = _firma_config()
    with _cerrojo:
        if _instancia is None or firma != _firma:
            _instancia = construir()
            _firma = firma
        return _instancia


def reiniciar() -> None:
    """Olvida la instancia en caché (pruebas)."""
    global _instancia, _firma
    with _cerrojo:
        _instancia = None
        _firma = None
