# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Almacén de objetos en una carpeta del disco (``ALMACEN_TIPO=local``).

Para desarrollo, pruebas y una instalación de un solo servidor. La escritura
es atómica (archivo temporal en la misma carpeta y ``os.replace``): nunca
queda un objeto a medio escribir. Un objeto inmutable queda de solo lectura
(``0o444``) y el almacén se niega a reemplazarlo o borrarlo. No hay
retención con fecha: en disco local el bloqueo dura hasta que un
administrador del servidor cambie los permisos, y por eso un despliegue con
varios servidores o con exigencia legal de inmutabilidad usa S3 o Azure.
"""

from __future__ import annotations

import logging
import os
import stat
import tempfile
from collections.abc import Iterator
from pathlib import Path

from api.services.almacen import ObjetoInmutable, ObjetoNoEncontrado, validar_clave

logger = logging.getLogger(__name__)

_RAIZ_REPO = Path(__file__).resolve().parents[4]


class AlmacenLocal:
    """Objetos como archivos bajo ``raiz`` (la clave es la ruta relativa)."""

    tipo = "local"

    def __init__(self, raiz: str | Path) -> None:
        self.raiz = Path(raiz).resolve()

    @classmethod
    def desde_entorno(cls) -> AlmacenLocal:
        """``ALMACEN_DIR`` o, por defecto, ``epanet/almacen`` del repositorio."""
        return cls(os.getenv("ALMACEN_DIR") or (_RAIZ_REPO / "epanet" / "almacen"))

    def _ruta(self, clave: str) -> Path:
        return self.raiz / validar_clave(clave)

    def ruta_de(self, clave: str) -> Path:
        """Ruta del archivo de una clave (solo lectura; la usa la caché local para no copiar)."""
        return self._ruta(clave)

    def guardar(self, clave: str, datos: bytes, *, inmutable: bool = False, tipo_contenido: str | None = None) -> None:
        """Escribe atómicamente; un objeto inmutable existente solo acepta el mismo contenido."""
        ruta = self._ruta(clave)
        if ruta.exists():
            if ruta.read_bytes() == datos:
                if inmutable and not self.es_inmutable(clave):
                    ruta.chmod(0o444)
                return
            if self.es_inmutable(clave):
                raise ObjetoInmutable(f"El objeto {clave} es inmutable y no se puede reemplazar")
        ruta.parent.mkdir(parents=True, exist_ok=True)
        fd, temporal = tempfile.mkstemp(prefix=".tmp_", dir=ruta.parent)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(datos)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(temporal, 0o444 if inmutable else 0o644)
            os.replace(temporal, ruta)
        except BaseException:
            Path(temporal).unlink(missing_ok=True)
            raise

    def leer(self, clave: str) -> bytes:
        """Contenido del archivo."""
        try:
            return self._ruta(clave).read_bytes()
        except FileNotFoundError as exc:
            raise ObjetoNoEncontrado(f"No existe el objeto {clave}") from exc

    def existe(self, clave: str) -> bool:
        """True si el archivo existe."""
        return self._ruta(clave).is_file()

    def borrar(self, clave: str) -> None:
        """Borra el archivo si no es inmutable."""
        ruta = self._ruta(clave)
        if not ruta.exists():
            return
        if self.es_inmutable(clave):
            raise ObjetoInmutable(f"El objeto {clave} es inmutable y no se puede borrar")
        ruta.unlink()

    def listar(self, prefijo: str = "") -> Iterator[str]:
        """Claves bajo la raíz que empiezan por ``prefijo`` (sin temporales)."""
        if not self.raiz.is_dir():
            return
        claves = []
        for r in self.raiz.rglob("*"):
            if r.is_file() and not r.name.startswith(".tmp_"):
                c = r.relative_to(self.raiz).as_posix()
                if c.startswith(prefijo):
                    claves.append(c)
        yield from sorted(claves)

    def es_inmutable(self, clave: str) -> bool:
        """Un objeto inmutable no tiene permiso de escritura del dueño."""
        ruta = self._ruta(clave)
        return ruta.is_file() and not (ruta.stat().st_mode & stat.S_IWUSR)

    def preparar(self) -> None:
        """Crea la carpeta raíz."""
        self.raiz.mkdir(parents=True, exist_ok=True)

    def descripcion(self) -> str:
        """``local:<carpeta>``."""
        return f"local:{self.raiz}"
