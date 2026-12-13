"""Spike HER: tres herramientas de ejemplo registradas en un RegistroHerramientas.

- simular_red: cálculo real con WNTR 1.5.0 / EPANET 2.2 sobre Net3 (red de ejemplo de EPANET,
  licencia MIT del repositorio OpenWaterAnalytics/EPANET; copia incluida en el paquete wntr,
  Revised BSD). Síncrona en el spike; en el producto es 'tarea' (ver guía).
- consultar_norma: lectura de reglas SINTÉTICAS (no son la Res. 0330 real).
- analizar_cierre: herramienta 'tarea' con idempotencia; el encolado es un SIMULACRO en memoria
  de core.tareas.encolar/registrar (ON CONFLICT DO NOTHING), no Celery.
"""

from __future__ import annotations

import os
import tempfile
import threading
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .base import (
    Alcance,
    Clasificacion,
    DefinicionHerramienta,
    NivelAutonomia,
    Procedencia,
    RegistroHerramientas,
    SalidaHerramienta,
    TareaLanzada,
    sha256_canon,
)

registro = RegistroHerramientas()


def _ruta_net3() -> str:
    import wntr

    return os.path.join(os.path.dirname(wntr.__file__), "library", "networks", "Net3.inp")


def _sha256_archivo(ruta: str) -> str:
    import hashlib

    with open(ruta, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


# ── simular_red ─────────────────────────────────────────────────────────────
class EntradaSimularRed(BaseModel):
    model_config = ConfigDict(extra="forbid")
    red: Literal["Net3"] = Field(description="En el producto: red_id (int) visible para la organización")
    duracion_horas: Annotated[int, Field(ge=1, le=72)] = 24
    hora: Annotated[int, Field(ge=0, le=72, description="Hora del patrón a resumir")] = 0
    presion_minima_mca: Annotated[float | None, Field(ge=0, le=100)] = None

    @model_validator(mode="after")
    def _hora_en_rango(self) -> EntradaSimularRed:
        if self.hora > self.duracion_horas:
            raise ValueError("hora no puede ser mayor que duracion_horas")
        return self


class NudoPresion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nodo_id: str
    presion_mca: float


class SalidaSimularRed(SalidaHerramienta):
    hora: int
    total_nudos: int
    presion_min_mca: float
    presion_media_mca: float
    presion_max_mca: float
    nudos_bajo_minimo: int | None = Field(description="None si no se dio presion_minima_mca")
    peores_nudos: list[NudoPresion] = Field(max_length=10)
    avisos_sin_convergencia: int


def ejecutar_simular_red(entrada: EntradaSimularRed, organizacion_id: int) -> SalidaSimularRed:
    import warnings

    import wntr

    ruta = _ruta_net3()
    wn = wntr.network.WaterNetworkModel(ruta)
    wn.options.time.duration = entrada.duracion_horas * 3600
    wn.options.time.hydraulic_timestep = 3600
    wn.options.time.report_timestep = 3600
    with tempfile.TemporaryDirectory(prefix="aq_her_") as tmp, warnings.catch_warnings(record=True) as avisos:
        warnings.simplefilter("always")
        res = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=os.path.join(tmp, "sim"))
    sin_conv = sum(1 for a in avisos if "did not converge" in str(a.message))
    p = res.node["pressure"]
    t = entrada.hora * 3600
    juntas = wn.junction_name_list
    fila = p.loc[t, juntas]
    peores = fila.nsmallest(10)
    return SalidaSimularRed(
        hora=entrada.hora,
        total_nudos=len(juntas),
        presion_min_mca=round(float(fila.min()), 3),
        presion_media_mca=round(float(fila.mean()), 3),
        presion_max_mca=round(float(fila.max()), 3),
        nudos_bajo_minimo=(
            int((fila < entrada.presion_minima_mca).sum()) if entrada.presion_minima_mca is not None else None
        ),
        peores_nudos=[NudoPresion(nodo_id=str(k), presion_mca=round(float(v), 3)) for k, v in peores.items()],
        avisos_sin_convergencia=sin_conv,
        procedencia=Procedencia(
            herramienta="simular_red",
            version_herramienta="1.0.0",
            modelo_version_id=None,
            huella_modelo_sha256=_sha256_archivo(ruta),
            version_motor=f"wntr {wntr.__version__} / EpanetSimulator (EPANET 2.2)",
            reglas_version=None,
            datos_hasta=None,
            calculado_en=datetime.now(UTC),
            clasificacion=Clasificacion.SIMULADO,
            nota="Red de ejemplo Net3 (EPANET, MIT). Presiones de demanda fija (DD).",
        ),
    )


registro.registrar(
    DefinicionHerramienta(
        nombre="simular_red",
        titulo="Simular red (periodo extendido)",
        descripcion=(
            "Simula la red con EPANET 2.2 vía WNTR y devuelve un resumen agregado de presiones "
            "en la hora pedida. No guarda resultados oficiales."
        ),
        version="1.0.0",
        entrada=EntradaSimularRed,
        salida=SalidaSimularRed,
        alcance=Alcance.CALCULAR,
        nivel=NivelAutonomia.A1,
        modo="sincrona",
        ejecutar=ejecutar_simular_red,
    )
)


# ── consultar_norma (reglas sintéticas) ─────────────────────────────────────
_REGLAS_SINTETICAS = {
    "P_MIN_DIN_SINTETICA": {"articulo": "art. X (sintético)", "valor_min": 15.0, "unidad": "mca"},
    "P_MAX_EST_SINTETICA": {"articulo": "art. Y (sintético)", "valor_max": 60.0, "unidad": "mca"},
}


class EntradaConsultarNorma(BaseModel):
    model_config = ConfigDict(extra="forbid")
    codigo: Annotated[str, Field(pattern=r"^[A-Z0-9_]{3,40}$")]


class SalidaConsultarNorma(SalidaHerramienta):
    codigo: str
    encontrada: bool
    articulo: str | None
    valor_min: float | None
    valor_max: float | None
    unidad: str | None


def ejecutar_consultar_norma(entrada: EntradaConsultarNorma, organizacion_id: int) -> SalidaConsultarNorma:
    r = _REGLAS_SINTETICAS.get(entrada.codigo)
    return SalidaConsultarNorma(
        codigo=entrada.codigo,
        encontrada=r is not None,
        articulo=(r or {}).get("articulo"),
        valor_min=(r or {}).get("valor_min"),
        valor_max=(r or {}).get("valor_max"),
        unidad=(r or {}).get("unidad"),
        procedencia=Procedencia(
            herramienta="consultar_norma",
            version_herramienta="1.0.0",
            reglas_version="R-" + sha256_canon(_REGLAS_SINTETICAS)[:12],
            calculado_en=datetime.now(UTC),
            clasificacion=Clasificacion.IMPORTADO,
            nota="Reglas sintéticas del spike",
        ),
    )


registro.registrar(
    DefinicionHerramienta(
        nombre="consultar_norma",
        titulo="Consultar una regla normativa",
        descripcion="Devuelve la regla vigente por código, o 'no encontrada'. Nunca inventa un umbral.",
        version="1.0.0",
        entrada=EntradaConsultarNorma,
        salida=SalidaConsultarNorma,
        alcance=Alcance.LEER,
        nivel=NivelAutonomia.A0,
        modo="sincrona",
        ejecutar=ejecutar_consultar_norma,
    )
)


# ── analizar_cierre (tarea) con simulacro de tareas_async ───────────────────
_TAREAS: dict[str, dict] = {}  # simulacro de tareas_async (id -> fila)
_CANDADO = threading.Lock()
_ENVIOS: list[str] = []  # simulacro de celery_app.send_task


def _simulacro_encolar(task_id: str, nombre: str) -> tuple[str, bool]:
    """Como core.tareas.registrar (INSERT ... ON CONFLICT (id) DO NOTHING) + send_task solo si es nuevo."""
    with _CANDADO:
        if task_id in _TAREAS:
            return _TAREAS[task_id]["estado"], True
        _TAREAS[task_id] = {"estado": "PENDIENTE", "nombre": nombre}
        _ENVIOS.append(task_id)
        return "PENDIENTE", False


class EntradaAnalizarCierre(BaseModel):
    model_config = ConfigDict(extra="forbid")
    red_id: Annotated[int, Field(ge=1)]
    tuberia_id: Annotated[str, Field(min_length=1, max_length=64)]


def ejecutar_analizar_cierre(entrada: EntradaAnalizarCierre, organizacion_id: int) -> TareaLanzada:
    d = registro.obtener("analizar_cierre")
    clave = d.clave_idempotencia(organizacion_id, entrada)
    tid = d.task_id_para(clave)
    estado, reutilizada = _simulacro_encolar(tid, d.tarea_celery or "")
    return TareaLanzada(
        task_id=tid,
        estado=estado,
        reutilizada=reutilizada,
        procedencia=Procedencia(
            herramienta="analizar_cierre",
            version_herramienta=d.version,
            calculado_en=datetime.now(UTC),
            clasificacion=Clasificacion.SIMULADO,
            nota="Tarea encolada (simulacro en el spike)",
        ),
    )


registro.registrar(
    DefinicionHerramienta(
        nombre="analizar_cierre",
        titulo="Analizar el cierre de una tubería",
        descripcion=(
            "Encola el análisis de cierre (aislamiento y caída de presión) y devuelve el id de la tarea; "
            "sondear con estado_tarea."
        ),
        version="1.0.0",
        entrada=EntradaAnalizarCierre,
        salida=TareaLanzada,
        alcance=Alcance.CALCULAR,
        nivel=NivelAutonomia.A1,
        modo="tarea",
        tarea_celery="api.tasks.scenarios.analizar_cierre",
        ejecutar=ejecutar_analizar_cierre,
    )
)


def envios_simulados() -> list[str]:
    return list(_ENVIOS)
