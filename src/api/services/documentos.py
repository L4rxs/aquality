# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Referencias a archivos en el almacén de objetos (F11).

Las columnas que antes guardaban una ruta absoluta de un volumen
(``auditoria_corridas.pdf_ruta``, ``reportes_generados.ruta_archivo``,
``documentos_firmados.pdf_*_ruta``, ``auditoria_proyectos.archivo_ruta``,
``perfiles_profesionales.*_ruta``, ``calibraciones.archivo_inp_*``) guardan
ahora una **referencia** ``obj:<clave>``.

Las filas anteriores a F11 conservan su ruta: un documento firmado es
inmutable también en la base (disparador de F27) y su fila no se puede
reescribir. Esas rutas se traducen a una clave con la misma ruta relativa
dentro de su volumen (`clave_de`): ``/app/epanet/auditoria/firmados/x.pdf`` →
``auditoria/firmados/x.pdf``. La migración (``migracion_almacen``) sube los
archivos de los volúmenes a esas claves, y la lectura busca primero en el
almacén y solo después en el disco local.

`ruta_local` deja una copia en una caché local de solo lectura para el código
que necesita una ruta (WNTR, ReportLab), comprobando el SHA-256 si se conoce.
"""

from __future__ import annotations

import hashlib
import logging
import os
import tempfile
from pathlib import Path

from api.core import rls
from api.services.almacen import ObjetoNoEncontrado, almacen

logger = logging.getLogger(__name__)

PREFIJO = "obj:"
_RAIZ_REPO = Path(__file__).resolve().parents[3]

# Volúmenes anteriores a F11: prefijo de clave → rutas posibles (variable, valor por
# defecto en el repositorio y valor por defecto en la imagen).
_VOLUMENES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("auditoria", "AUDIT_DIR", (str(_RAIZ_REPO / "epanet" / "auditoria"), "/app/epanet/auditoria")),
    ("reportes", "REPORTES_DIR", (str(_RAIZ_REPO / "reportes"), "/app/reportes")),
    (
        "calibrados",
        "INP_BACKUP_DIR",
        (str(_RAIZ_REPO / "epanet" / "calibrados"), "/app/epanet/calibrados"),
    ),
    ("legado/modelos", "INP_DIR", (str(_RAIZ_REPO / "epanet" / "modelos"), "/app/epanet/modelos")),
)


class DocumentoNoEncontrado(FileNotFoundError):
    """La referencia no está en el almacén ni en el disco (o es de otra organización)."""


# ─── Separación por organización (F13, ADR 0016) ────────────────────────────
# Los objetos nuevos van bajo ``org/<id>/…``. Las claves sin ese prefijo son de
# antes de F13 (no se mueven: las filas firmadas que las nombran no se pueden
# reescribir) y pertenecen a la organización inicial.

PREFIJO_ORG = "org/"


def clave_para_organizacion(clave: str, organizacion_id: int | None = None) -> str:
    """``org/<id>/<clave>`` con la organización indicada o la del contexto (sin ella, la clave tal cual)."""
    if clave.startswith(PREFIJO_ORG):
        return clave
    org = organizacion_id if organizacion_id is not None else rls.organizacion_actual()
    return f"{PREFIJO_ORG}{org}/{clave}" if org is not None else clave


def organizacion_de_clave(clave: str) -> int | None:
    """Organización de una clave ``org/<id>/…``; None si es anterior a F13."""
    if not clave.startswith(PREFIJO_ORG):
        return None
    parte = clave[len(PREFIJO_ORG) :].split("/", 1)[0]
    return int(parte) if parte.isdigit() else -1


def sin_prefijo_organizacion(clave: str) -> str:
    """La clave sin ``org/<id>/`` (para reconocer su tipo: ``reportes/…``, ``auditoria/…``)."""
    if organizacion_de_clave(clave) is None:
        return clave
    return clave[len(PREFIJO_ORG) :].split("/", 1)[1] if "/" in clave[len(PREFIJO_ORG) :] else ""


def comprobar_acceso(clave: str) -> None:
    """DocumentoNoEncontrado si el contexto no puede leer o escribir ``clave`` (no se dice que existe)."""
    c = rls.actual()
    if c.modo == "sistema":
        return
    org = organizacion_de_clave(clave)
    if c.modo == "organizacion" and (
        org == c.organizacion_id or (org is None and c.organizacion_id == rls.organizacion_inicial())
    ):
        return
    raise DocumentoNoEncontrado(f"No existe en el almacén: {clave}")


def sha256_bytes(datos: bytes) -> str:
    """SHA-256 en hexadecimal."""
    return hashlib.sha256(datos).hexdigest()


def ref(clave: str) -> str:
    """Referencia ``obj:<clave>`` para guardar en la base."""
    return PREFIJO + clave


def es_ref(valor: str | None) -> bool:
    """True si el valor es una referencia al almacén (no una ruta anterior a F11)."""
    return bool(valor) and str(valor).startswith(PREFIJO)


def raices_volumen(prefijo: str) -> list[Path]:
    """Carpetas donde pudo estar el volumen ``prefijo`` antes de F11 (la variable de entorno primero)."""
    for p, variable, defectos in _VOLUMENES:
        if p == prefijo:
            vistos: list[Path] = []
            for r in (os.getenv(variable), *defectos):
                if r and Path(r) not in vistos:
                    vistos.append(Path(r))
            return vistos
    raise KeyError(prefijo)


def prefijos_volumen() -> list[str]:
    """Prefijos de clave de los volúmenes anteriores a F11."""
    return [p for p, _, _ in _VOLUMENES]


def clave_de(valor: str | None) -> str | None:
    """Clave del almacén para una referencia o una ruta anterior a F11 (None si no corresponde a ninguno)."""
    if not valor:
        return None
    v = str(valor)
    if v.startswith(PREFIJO):
        return v[len(PREFIJO) :]
    ruta = Path(v)
    for prefijo, _, _ in _VOLUMENES:
        for raiz in raices_volumen(prefijo):
            try:
                rel = ruta.relative_to(raiz)
            except ValueError:
                continue
            if str(rel) not in ("", "."):
                return f"{prefijo}/{rel.as_posix()}"
    return None


def guardar_bytes(clave: str, datos: bytes, *, inmutable: bool = False, tipo_contenido: str | None = None) -> str:
    """Sube ``datos`` a ``clave`` (bajo ``org/<id>/`` de la organización del contexto) y devuelve la referencia."""
    clave = clave_para_organizacion(clave)
    comprobar_acceso(clave)
    almacen().guardar(clave, datos, inmutable=inmutable, tipo_contenido=tipo_contenido)
    return ref(clave)


def guardar_archivo(ruta: str | Path, clave: str, *, inmutable: bool = False, tipo_contenido: str | None = None) -> str:
    """Sube el archivo local ``ruta`` a ``clave`` y devuelve la referencia."""
    return guardar_bytes(clave, Path(ruta).read_bytes(), inmutable=inmutable, tipo_contenido=tipo_contenido)


def leer(valor: str) -> bytes:
    """Contenido de una referencia o ruta: primero el almacén, después el disco (filas anteriores a F11)."""
    clave = clave_de(valor)
    if clave is not None:
        comprobar_acceso(clave)
        try:
            return almacen().leer(clave)
        except ObjetoNoEncontrado:
            if es_ref(valor):
                raise DocumentoNoEncontrado(f"No existe en el almacén: {clave}") from None
    try:
        return Path(valor).read_bytes()
    except FileNotFoundError, IsADirectoryError, NotADirectoryError:
        raise DocumentoNoEncontrado(f"No existe: {valor}") from None


def existe(valor: str | None) -> bool:
    """True si la referencia o ruta se puede leer."""
    if not valor:
        return False
    clave = clave_de(valor)
    if clave is not None:
        try:
            comprobar_acceso(clave)
        except DocumentoNoEncontrado:
            return False
        if almacen().existe(clave):
            return True
    return not es_ref(valor) and Path(valor).is_file()


def sha256(valor: str | None) -> str | None:
    """SHA-256 del contenido o None si no existe."""
    if not valor:
        return None
    try:
        return sha256_bytes(leer(valor))
    except DocumentoNoEncontrado:
        return None


def es_inmutable(valor: str) -> bool:
    """True si el objeto tiene bloqueo vigente en el almacén."""
    clave = clave_de(valor)
    if clave is None:
        return False
    comprobar_acceso(clave)
    return almacen().existe(clave) and almacen().es_inmutable(clave)


def dir_cache() -> Path:
    """Caché local de objetos (``ALMACEN_CACHE_DIR``; por defecto en el temporal del sistema)."""
    d = Path(os.getenv("ALMACEN_CACHE_DIR") or (Path(tempfile.gettempdir()) / "aquality_objetos"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def ruta_local(valor: str, sha256_esperado: str | None = None, sufijo: str = "") -> Path:
    """Ruta local de solo lectura con el contenido (copia en la caché si hace falta).

    Con ``sha256_esperado`` se comprueba el contenido y una copia en caché que no
    coincide se descarta. No hay que escribir en la ruta devuelta.
    """
    a = almacen()
    clave = clave_de(valor)
    if clave is not None:
        comprobar_acceso(clave)
    ruta_directa = getattr(a, "ruta_de", None)
    if clave is not None and ruta_directa is not None and a.existe(clave):
        directa = Path(ruta_directa(clave))
        if sha256_esperado is None or sha256_bytes(directa.read_bytes()) == sha256_esperado:
            return directa
    nombre = sha256_esperado or sha256_bytes((clave or str(valor)).encode())
    destino = dir_cache() / f"{nombre}{sufijo or Path(clave or valor).suffix}"
    if destino.is_file():
        if sha256_esperado is None or sha256_bytes(destino.read_bytes()) == sha256_esperado:
            if sha256_esperado is not None:
                return destino
        else:
            destino.unlink(missing_ok=True)
    datos = leer(valor)
    if sha256_esperado is not None and sha256_bytes(datos) != sha256_esperado:
        raise ValueError(f"El contenido de {clave or valor} no coincide con su SHA-256 registrado")
    fd, temporal = tempfile.mkstemp(prefix=".tmp_", dir=destino.parent)
    with os.fdopen(fd, "wb") as f:
        f.write(datos)
    os.replace(temporal, destino)
    return destino


def nombre_de(valor: str) -> str:
    """Nombre de archivo de una referencia o ruta (última parte)."""
    return Path(clave_de(valor) or valor).name
