"""Spike HER: contrato de una herramienta de Aquality (diseño para src/api/services/herramientas/base.py).

Probado con Python 3.14 + pydantic 2.14.4 (versión fijada en requirements-api.lock).
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SEMVER = r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$"
# Espacio de nombres fijo para derivar task_id de la clave de idempotencia (uuid5).
NS_TAREAS_HERRAMIENTAS = uuid.UUID("5b1f3c1e-6d0a-4e8e-9a59-0d8f1f0a2b77")


class Clasificacion(StrEnum):
    """De dónde sale el dato de la salida (R-AUT-03)."""

    MEDIDO = "medido"
    IMPORTADO = "importado"
    SIMULADO = "simulado"
    ESTIMADO = "estimado"


class NivelAutonomia(StrEnum):
    A0 = "A0"  # consulta
    A1 = "A1"  # análisis (lectura y cálculo)
    A2 = "A2"  # propuesta (requiere aprobación con reautenticación)
    A3 = "A3"  # vigilancia programada


class Alcance(StrEnum):
    """Alcances del contrato de cuenta de servicio (brief común, contrato 1)."""

    LEER = "herramientas:leer"
    CALCULAR = "herramientas:calcular"


def _canon(datos: Any) -> str:
    # Mismo canon que api/services/firma.py:_canon (L89-L90)
    return json.dumps(datos, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def sha256_canon(datos: Any) -> str:
    return hashlib.sha256(_canon(datos).encode()).hexdigest()


class Procedencia(BaseModel):
    """Procedencia obligatoria en TODA salida (R-AUT-03)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    herramienta: str
    version_herramienta: str = Field(pattern=SEMVER)
    modelo_version_id: int | None = Field(None, description="modelos_version.id de la red usada; None si no aplica")
    huella_modelo_sha256: str | None = Field(None, pattern=r"^[0-9a-f]{64}$")
    version_motor: str | None = Field(None, description="p. ej. 'wntr 1.5.0 / EPANET 2.2'")
    reglas_version: str | None = Field(None, pattern=r"^R-[0-9a-f]{12}$")
    datos_hasta: datetime | None = Field(None, description="Fecha del dato más reciente usado")
    calculado_en: datetime
    clasificacion: Clasificacion
    nota: str | None = Field(None, max_length=300)


class SalidaHerramienta(BaseModel):
    """Base de toda salida: sin campos extra (lista blanca) y con procedencia."""

    model_config = ConfigDict(extra="forbid")
    procedencia: Procedencia


class TareaLanzada(SalidaHerramienta):
    """Salida de una herramienta de larga duración: id de tarea y cómo sondear."""

    task_id: str
    estado: Literal["PENDIENTE", "IN_PROGRESS", "COMPLETED", "FAILED"]
    sondear_con: Literal["estado_tarea"] = "estado_tarea"
    reutilizada: bool = Field(description="True si la clave de idempotencia ya tenía tarea")


class DefinicionHerramienta(BaseModel):
    """Contrato de una herramienta (R-ARQ-02, componente HER)."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True, extra="forbid")

    nombre: str = Field(pattern=r"^[a-z][a-z0-9_]{2,63}$", description="En español, snake_case")
    titulo: str = Field(max_length=80)
    descripcion: str = Field(min_length=20, max_length=1024)
    version: str = Field(pattern=SEMVER)
    entrada: type[BaseModel]
    salida: type[SalidaHerramienta]
    alcance: Alcance
    nivel: NivelAutonomia
    modo: Literal["sincrona", "tarea"]
    solo_lectura: bool = True
    requiere_aprobacion: bool = False
    tarea_celery: str | None = None
    ejecutar: Callable[..., SalidaHerramienta] = Field(exclude=True)
    max_bytes_salida: int = Field(64_000, ge=1_000, le=1_000_000)

    @model_validator(mode="after")
    def _coherencia(self) -> DefinicionHerramienta:
        if self.modo == "tarea" and not self.tarea_celery:
            raise ValueError("una herramienta 'tarea' debe nombrar su tarea Celery")
        if self.modo == "tarea" and not issubclass(self.salida, TareaLanzada):
            raise ValueError("una herramienta 'tarea' devuelve TareaLanzada")
        if self.nivel == NivelAutonomia.A2 and not self.requiere_aprobacion:
            raise ValueError("A2 exige requiere_aprobacion=True (R-AUT-02)")
        if not self.solo_lectura and not self.requiere_aprobacion:
            raise ValueError("toda herramienta que cambia algo requiere aprobación (R-AUT-02)")
        if self.alcance == Alcance.LEER and self.nivel not in (NivelAutonomia.A0, NivelAutonomia.A1):
            raise ValueError("herramientas:leer solo para A0/A1")
        if "procedencia" not in self.salida.model_fields:
            raise ValueError("la salida debe llevar procedencia")
        return self

    def clave_idempotencia(self, organizacion_id: int, entrada: BaseModel) -> str:
        """SHA-256 de (herramienta, versión, organización, entrada canónica)."""
        return sha256_canon(
            {
                "h": self.nombre,
                "v": self.version,
                "o": organizacion_id,
                "e": entrada.model_dump(mode="json"),
            }
        )

    def task_id_para(self, clave: str, intento: int = 0) -> str:
        """task_id determinista: dos llamadas iguales caen en el mismo registro de tareas_async."""
        return str(uuid.uuid5(NS_TAREAS_HERRAMIENTAS, f"{clave}:{intento}"))


class RegistroHerramientas:
    """Registro único: el servidor MCP y el endpoint de listado leen de aquí."""

    def __init__(self) -> None:
        self._h: dict[str, DefinicionHerramienta] = {}

    def registrar(self, d: DefinicionHerramienta) -> DefinicionHerramienta:
        if d.nombre in self._h:
            raise ValueError(f"herramienta duplicada: {d.nombre}")
        self._h[d.nombre] = d
        return d

    def todas(self) -> list[DefinicionHerramienta]:
        return [self._h[k] for k in sorted(self._h)]

    def obtener(self, nombre: str) -> DefinicionHerramienta:
        return self._h[nombre]

    def catalogo(self) -> list[dict[str, Any]]:
        return [
            {
                "nombre": d.nombre,
                "version": d.version,
                "alcance": d.alcance.value,
                "nivel": d.nivel.value,
                "modo": d.modo,
                "solo_lectura": d.solo_lectura,
                "requiere_aprobacion": d.requiere_aprobacion,
                "esquema_entrada": d.entrada.model_json_schema(),
                "esquema_salida": d.salida.model_json_schema(),
            }
            for d in self.todas()
        ]


# ── Regla "solo agregados, nunca datos de suscriptores" ─────────────────────
# 1) Lista blanca: extra="forbid" en todas las salidas.
# 2) Lista negra de nombres de campo en los esquemas publicados.
# 3) Inspección de valores en las salidas reales (pruebas de contrato).
CAMPOS_PROHIBIDOS = re.compile(
    r"(^|_)(nombre|apellido|cedula|documento|nit|direccion|telefono|celular|correo|email|"
    r"conexion_id|suscriptor|cliente|cuenta|matricula|latitud|longitud|lat|lon|consumo_m3)($|_)",
    re.IGNORECASE,
)
PATRONES_VALOR = {
    "correo": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
    "telefono_co": re.compile(r"(?<!\d)(\+?57)?3\d{9}(?!\d)"),
}


def campos_prohibidos_en_esquema(esquema: dict[str, Any], ruta: str = "") -> list[str]:
    hallados: list[str] = []
    for k, v in (esquema.get("properties") or {}).items():
        if CAMPOS_PROHIBIDOS.search(k):
            hallados.append(f"{ruta}{k}")
        if isinstance(v, dict):
            hallados += campos_prohibidos_en_esquema(v, f"{ruta}{k}.")
    for nombre, sub in (esquema.get("$defs") or {}).items():
        hallados += campos_prohibidos_en_esquema(sub, f"$defs.{nombre}.")
    return hallados


def valores_sospechosos(datos: Any, ruta: str = "") -> list[str]:
    hallados: list[str] = []
    if isinstance(datos, dict):
        for k, v in datos.items():
            if CAMPOS_PROHIBIDOS.search(str(k)):
                hallados.append(f"{ruta}{k}")
            hallados += valores_sospechosos(v, f"{ruta}{k}.")
    elif isinstance(datos, list):
        for i, v in enumerate(datos):
            hallados += valores_sospechosos(v, f"{ruta}[{i}].")
    elif isinstance(datos, str):
        for tipo, rx in PATRONES_VALOR.items():
            if rx.search(datos):
                hallados.append(f"{ruta}<{tipo}>")
    return hallados
