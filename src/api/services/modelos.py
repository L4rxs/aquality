# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Repositorio de modelos de red (F11, ADR 0015): ``ModelStore``.

Cada versión del modelo ``.inp`` de una red es una fila de ``model_versions``
y un objeto **direccionado por contenido** en el almacén
(``modelos/<sha256>.inp``, inmutable). La versión activa es
``redes.modelo_version_id``.

- `ModelStore.activo` y `ModelStore.versiones` leen el historial.
- `ModelStore.promover` sube el contenido (idempotente: mismo contenido, misma
  clave) y, **en una transacción con la fila de la red bloqueada**
  (``SELECT … FOR UPDATE``), comprueba que la versión activa sigue siendo la
  esperada, inserta la versión nueva y mueve el puntero. Nunca hay un modelo
  a medio escribir: el archivo ya está completo en el almacén antes de que el
  puntero cambie, y el puntero cambia o no cambia. Si dos promociones parten
  de la misma base, la segunda espera el bloqueo, ve que la activa cambió y
  falla con `ConflictoPromocion` (409).
- `ruta_activa_en` (y ``api.tasks.modelo_activo.ruta_activa``) deja el modelo activo en la caché local (comprobado por
  SHA-256) para WNTR. Así un worker no necesita ningún volumen compartido:
  basta con la base y el almacén.

**Migración de F27 y redes nuevas del repositorio:** una red sin versión cuyo
``red_activa.inp`` exista en ``INP_DIR`` (el volumen anterior a F11 o
``epanet/modelos`` del repositorio) lo **adopta** como su primera versión, con
el mismo contenido y por tanto el mismo SHA-256 (`adoptar`). El archivo no se
modifica nunca.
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
from api.core.errores import ErrorDeDominio
from api.services import documentos
from api.services.almacen import almacen

logger = logging.getLogger(__name__)

ORIGENES = ("importacion", "reemplazo", "calibracion", "migracion")
_RAIZ_REPO = Path(__file__).resolve().parents[3]

Bd = Session | Connection


class ConflictoPromocion(ErrorDeDominio):
    """La versión activa cambió desde que se preparó el candidato."""

    def __init__(self, mensaje: str) -> None:
        super().__init__(409, mensaje)


class ModeloNoEncontrado(ErrorDeDominio):
    """La red no tiene modelo (ni versión registrada ni ``red_activa.inp`` que adoptar)."""

    def __init__(self, mensaje: str) -> None:
        super().__init__(404, mensaje)


@dataclass(frozen=True)
class VersionModelo:
    """Una versión del modelo de una red."""

    id: int
    red_id: int
    numero: int
    sha256: str
    padre_id: int | None
    origen: str
    aprobado_por: int | None
    calibracion_id: int | None
    clave_objeto: str
    tamano_bytes: int
    creado_en: datetime
    metricas: dict[str, Any] = field(default_factory=dict)

    def como_dict(self) -> dict[str, Any]:
        """Representación para la API."""
        return {
            "id": self.id,
            "red_id": self.red_id,
            "numero": self.numero,
            "sha256": self.sha256,
            "padre_id": self.padre_id,
            "origen": self.origen,
            "aprobado_por": self.aprobado_por,
            "calibracion_id": self.calibracion_id,
            "tamano_bytes": self.tamano_bytes,
            "creado_en": self.creado_en.isoformat(),
            "metricas": self.metricas,
        }


_COLUMNAS = (
    "id, network_id AS red_id, number AS numero, sha256, parent_id AS padre_id, origin AS origen, "
    "approved_by AS aprobado_por, calibration_id AS calibracion_id, object_key AS clave_objeto, "
    "size_bytes AS tamano_bytes, created_at AS creado_en, metrics AS metricas"
)


def _version(fila: Any) -> VersionModelo:
    m = dict(fila._mapping)
    m["metricas"] = m.get("metricas") or {}
    m["sha256"] = str(m["sha256"]).strip()
    return VersionModelo(**m)


def clave_modelo(sha256: str, organizacion_id: int | None = None) -> str:
    """Clave del objeto de un modelo, direccionado por contenido.

    F13: ``org/<id>/modelos/<sha256>.inp`` (cada organización tiene sus modelos); sin
    organización, ``modelos/<sha256>.inp`` (versiones anteriores a F13 y adopción del
    ``red_activa.inp`` en el ``init``, de la organización inicial).
    """
    base = f"modelos/{sha256}.inp"
    return documentos.clave_para_organizacion(base, organizacion_id) if organizacion_id is not None else base


def dir_inp_legado() -> Path:
    """Carpeta de los ``red_activa.inp`` anteriores a F11 (``INP_DIR`` o ``epanet/modelos`` del repositorio)."""
    configurada = os.getenv("INP_DIR")
    if configurada and Path(configurada).is_dir():
        return Path(configurada)
    return _RAIZ_REPO / "epanet" / "modelos"


def ruta_legada(codigo: str) -> Path:
    """``<INP_DIR>/<código>/red_activa.inp`` (puede no existir)."""
    return dir_inp_legado() / codigo / "red_activa.inp"


class ModelStore:
    """Versiones del modelo de cada red sobre la base (``model_versions``) y el almacén de objetos."""

    def __init__(self, db: Bd) -> None:
        self.db = db

    # ── lectura ───────────────────────────────────────────────────────────
    def _red(self, red: int | str, bloquear: bool = False) -> tuple[int, str, int | None]:
        red_id, codigo, vid, _org = self._red_y_organizacion(red, bloquear)
        return red_id, codigo, vid

    def _red_y_organizacion(self, red: int | str, bloquear: bool = False) -> tuple[int, str, int | None, int]:
        campo = "id" if isinstance(red, int) else "code"
        sql = (
            "SELECT id, code AS codigo, model_version_id AS modelo_version_id, organization_id AS organizacion_id "  # noqa: S608
            f"FROM networks WHERE {campo} = :r"
        )
        if bloquear:
            sql += " FOR UPDATE"
        fila = self.db.execute(text(sql), {"r": red}).first()
        if fila is None:
            raise ModeloNoEncontrado(f"La red {red!r} no existe")
        return int(fila[0]), str(fila[1]), (int(fila[2]) if fila[2] is not None else None), int(fila[3])

    def version(self, version_id: int) -> VersionModelo | None:
        """Versión por id."""
        fila = self.db.execute(
            text(f"SELECT {_COLUMNAS} FROM model_versions WHERE id = :i"),  # noqa: S608 (columnas fijas)
            {"i": version_id},
        ).first()
        return _version(fila) if fila else None

    def activo(self, red: int | str) -> VersionModelo | None:
        """Versión activa de la red (None si todavía no tiene)."""
        _, _, vid = self._red(red)
        return self.version(vid) if vid is not None else None

    def versiones(self, red: int | str) -> list[VersionModelo]:
        """Historial de versiones de la red, la más reciente primero."""
        red_id, _, _ = self._red(red)
        filas = self.db.execute(
            text(f"SELECT {_COLUMNAS} FROM model_versions WHERE network_id = :r ORDER BY id DESC"),  # noqa: S608
            {"r": red_id},
        ).all()
        return [_version(f) for f in filas]

    def leer(self, sha256: str, organizacion_id: int | None = None) -> bytes:
        """Contenido de un modelo por su SHA-256 (comprobado), de la organización o anterior a F13.

        Sin organización en el contexto (modo sistema: tareas programadas, ``init``),
        usa la clave que registraron sus versiones visibles, que ya dice la organización.
        """
        org = organizacion_id if organizacion_id is not None else rls.organizacion_actual()
        claves = [clave_modelo(sha256, org)] if org is not None else []
        if org is None and self.db is not None:  # sin sesión: solo el almacén
            registradas = self.db.execute(
                text(
                    "SELECT DISTINCT object_key AS clave_objeto FROM model_versions WHERE sha256 = :s ORDER BY object_key"
                ),
                {"s": sha256},
            ).scalars()
            claves.extend(str(c).removeprefix("obj:") for c in registradas if c)
        claves.append(clave_modelo(sha256))
        claves = list(dict.fromkeys(claves))
        datos: bytes | None = None
        for clave in claves:
            try:
                datos = documentos.leer(documentos.ref(clave))
                break
            except documentos.DocumentoNoEncontrado:
                continue
        if datos is None:
            raise documentos.DocumentoNoEncontrado(f"No existe el modelo {sha256[:12]}… en el almacén")
        if documentos.sha256_bytes(datos) != sha256:
            raise ValueError(f"El modelo {sha256[:12]}… del almacén no coincide con su SHA-256")
        return datos

    @staticmethod
    def ruta_local(version: VersionModelo) -> Path:
        """Copia local de solo lectura del modelo de la versión, comprobada por SHA-256."""
        return documentos.ruta_local(documentos.ref(version.clave_objeto), version.sha256, ".inp")

    # ── escritura ─────────────────────────────────────────────────────────
    @staticmethod
    def subir(contenido: bytes, organizacion_id: int | None = None) -> str:
        """Sube el contenido a ``[org/<id>/]modelos/<sha256>.inp`` (inmutable, idempotente) y devuelve el SHA-256."""
        sha = documentos.sha256_bytes(contenido)
        clave = clave_modelo(sha, organizacion_id)
        documentos.comprobar_acceso(clave)
        almacen().guardar(clave, contenido, inmutable=True, tipo_contenido="text/plain")
        return sha

    def promover(
        self,
        red: int | str,
        contenido: bytes,
        *,
        origen: str,
        padre_esperado: str | None | bool = True,
        aprobado_por: int | None = None,
        calibracion_id: int | None = None,
        metricas: dict[str, Any] | None = None,
    ) -> VersionModelo:
        """Registra ``contenido`` como versión nueva y la deja activa, de forma atómica.

        ``padre_esperado``: SHA-256 que debe tener la versión activa (``None`` = la
        red no debe tener versión todavía); ``True`` (por defecto) no comprueba.
        Bloquea la fila de la red hasta el final de la transacción de quien llama,
        que es quien confirma (así la promoción y, por ejemplo, el cambio de estado
        de la calibración se confirman juntos).
        """
        if origen not in ORIGENES:
            raise ValueError(f"Origen de versión desconocido: {origen}")
        _, _, _, organizacion = self._red_y_organizacion(red)
        sha = self.subir(contenido, organizacion)
        red_id, codigo, vid = self._red(red, bloquear=True)
        actual = self.version(vid) if vid is not None else None
        if padre_esperado is not True:
            actual_sha = actual.sha256 if actual else None
            if actual_sha != padre_esperado:
                raise ConflictoPromocion(
                    f"El modelo activo de la red {codigo} cambió mientras se preparaba el candidato; vuelva a generarlo"
                )
        fila = self.db.execute(
            text(f"""
            INSERT INTO model_versions (network_id, number, sha256, parent_id, origin, approved_by, calibration_id,
                                         metrics, object_key, size_bytes)
            SELECT :r, COALESCE(MAX(number), 0) + 1, :s, :p, :o, :a, :c, CAST(:m AS jsonb), :k, :t
            FROM model_versions WHERE network_id = :r
            RETURNING {_COLUMNAS}
        """),  # noqa: S608 (columnas fijas)
            {
                "r": red_id,
                "s": sha,
                "p": actual.id if actual else None,
                "o": origen,
                "a": aprobado_por,
                "c": calibracion_id,
                "m": json.dumps(metricas or {}, default=str),
                "k": clave_modelo(sha, organizacion),
                "t": len(contenido),
            },
        ).one()
        nueva = _version(fila)
        self.db.execute(text("UPDATE networks SET model_version_id = :v WHERE id = :r"), {"v": nueva.id, "r": red_id})
        logger.info(
            "Modelo de la red %s: versión %s (%s, %s…) activa; antes %s",
            codigo,
            nueva.numero,
            origen,
            sha[:12],
            actual.numero if actual else "ninguna",
        )
        return nueva

    def adoptar(self, red: int | str) -> VersionModelo | None:
        """Registra el ``red_activa.inp`` anterior a F11 como primera versión (mismo contenido y SHA-256).

        Si la última calibración aprobada produjo exactamente ese archivo, la versión
        queda con origen ``calibracion`` y ligada a ella (su N2 se conserva). No
        confirma; devuelve None si la red ya tiene versión o no hay archivo.
        """
        red_id, codigo, vid = self._red(red, bloquear=True)
        if vid is not None:
            return self.version(vid)
        ruta = ruta_legada(codigo)
        if not ruta.is_file():
            return None
        contenido = ruta.read_bytes()
        sha = documentos.sha256_bytes(contenido)
        cal = self.db.execute(
            text("""
            SELECT id, approved_by AS aprobado_por FROM calibrations
             WHERE network_id = :r AND status = 'aprobado' AND approved_model_sha256 = :s
             ORDER BY approved_at DESC NULLS LAST, id DESC LIMIT 1
        """),
            {"r": red_id, "s": sha},
        ).first()
        version = self.promover(
            red_id,
            contenido,
            origen="calibracion" if cal else "migracion",
            padre_esperado=None,
            aprobado_por=int(cal[1]) if cal and cal[1] is not None else None,
            calibracion_id=int(cal[0]) if cal else None,
            metricas={"adoptado_de": f"{codigo}/red_activa.inp"},
        )
        if cal:
            self.db.execute(
                text("UPDATE calibrations SET model_version_id = :v WHERE id = :c"), {"v": version.id, "c": cal[0]}
            )
        # Mediciones y confianza anteriores se comparaban contra este mismo modelo
        self.db.execute(
            text(
                "UPDATE field_measurements SET model_version_id = :v WHERE network_id = :r AND model_version_id IS NULL"
            ),
            {"v": version.id, "r": red_id},
        )
        return version


def ruta_activa_en(db: Bd, codigo: str) -> Path:
    """Ruta local del modelo activo de la red, con la sesión de quien llama (WNTR).

    No adopta: si la red no tiene versión devuelve la ruta anterior a F11 (que
    puede no existir), para que quien llama informe "modelo no encontrado" como
    antes. La adopción perezosa, con sesión propia, está en
    ``api.tasks.modelo_activo.ruta_activa``; en una instalación la hace el
    ``init`` (``migracion_almacen``).
    """
    try:
        version = ModelStore(db).activo(codigo)
    except ModeloNoEncontrado:
        version = None
    if version is None:
        return ruta_legada(codigo)
    return ModelStore.ruta_local(version)


def version_activa_id(db: Bd, red_id: int) -> int | None:
    """Id de la versión activa del modelo de la red (None si no tiene)."""
    v = db.execute(
        text("SELECT model_version_id AS modelo_version_id FROM networks WHERE id = :r"), {"r": red_id}
    ).scalar()
    return int(v) if v is not None else None
