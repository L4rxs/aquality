"""Spike ANA: esquemas Pydantic propuestos para los endpoints de E1 (se importan e instancian).

Solo prueba que los modelos son válidos en pydantic 2.14.4 (la versión de requirements-api.lock)
y que rechazan lo que deben rechazar. Valores de ejemplo SINTÉTICOS.
"""

import sys
from datetime import date, datetime
from importlib.metadata import version
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, model_validator


class MetricasPronostico(BaseModel):
    mae: float = Field(ge=0)
    smape: float = Field(ge=0, le=1, description="utilsforecast.losses.smape: escala 0–1")
    mase: float | None = Field(default=None, ge=0)


class PuntoPronostico(BaseModel):
    ds: datetime
    valor_ls: float


class PronosticoSerie(BaseModel):
    serie_id: str
    tipo_serie: Literal["sensor_caudal", "sector"]
    modelo: str
    modelo_base: str
    horizonte_horas: int = Field(gt=0)
    ventanas_validacion: int = Field(gt=0)
    metricas_modelo: MetricasPronostico
    metricas_base: MetricasPronostico
    supera_base: bool
    datos_desde: datetime
    datos_hasta: datetime
    entrenado_en: datetime
    puntos: list[PuntoPronostico]


class RespuestaPronostico(BaseModel):
    red_id: int
    fuente: Literal["telemetria"] = "telemetria"
    sin_telemetria: bool
    mensaje: str | None = None
    series: list[PronosticoSerie] = []


class DeteccionResiduo(BaseModel):
    serie_id: str
    metodo: Literal["cusum_residuo", "cusum_mnf"]
    estadistico: float
    umbral_h: float
    k: float
    media_base: float
    sigma_base: float
    ventana_base: tuple[datetime, datetime]
    primera_alarma: datetime | None
    regla_parametros: str | None = Field(default=None, description="código en auditoria_reglas")


class GrupoRugosidad(BaseModel):
    grupo: str
    criterio: dict
    n_tuberias: int = Field(ge=0)
    factor: float = Field(gt=0)
    c_min_aplicado: float | None = None
    c_max_aplicado: float | None = None
    sensibilidad_m: float | None = None


class ResultadoRugosidad(BaseModel):
    calibracion_id: int
    calibracion_base_id: int | None
    mae_antes: float | None
    mae_despues: float | None
    mae_reservados: float | None
    mejora: bool | None
    grupos: list[GrupoRugosidad]


class EntradaBalanceIpuf(BaseModel):
    red_id: int
    sector_id: int | None = None
    periodo_inicio: date
    periodo_fin: date
    volumen_entrada_m3: float = Field(ge=0)
    fuente_entrada: Literal["macromedicion"]
    volumen_facturado_m3: float = Field(ge=0)
    suscriptores_facturados: int = Field(gt=0)

    @model_validator(mode="after")
    def _periodo(self):
        if self.periodo_fin <= self.periodo_inicio:
            raise ValueError("periodo_fin debe ser posterior a periodo_inicio")
        return self


class ResultadoBalanceIpuf(EntradaBalanceIpuf):
    id: int
    ipuf: float | None = Field(description="None mientras la fórmula no esté confirmada contra el texto oficial")
    ipuf_referencia: float | None
    regla_referencia: str | None
    formula_version: str | None
    nota: str | None = None


if __name__ == "__main__":
    print("fecha: 2026-12-12")
    print("comando: python 11_esquemas_e1.py")
    print("python:", sys.version.split()[0], "| pydantic", version("pydantic"), "| pydantic-core", version("pydantic-core"))
    m = MetricasPronostico(mae=1.6254, smape=0.0229, mase=0.7077)
    s = PronosticoSerie(serie_id="1:Q-entrada", tipo_serie="sensor_caudal", modelo="MSTL", modelo_base="SeasonalNaive168",
                        horizonte_horas=24, ventanas_validacion=7, metricas_modelo=m,
                        metricas_base=MetricasPronostico(mae=2.0928, smape=0.03, mase=0.9112), supera_base=True,
                        datos_desde="2026-01-05T00:00:00Z", datos_hasta="2026-05-04T23:00:00Z",
                        entrenado_en="2026-05-05T02:00:00Z", puntos=[PuntoPronostico(ds="2026-05-05T00:00:00Z", valor_ls=21.3)])
    print("RespuestaPronostico OK:", RespuestaPronostico(red_id=1, sin_telemetria=False, series=[s]).model_dump()["series"][0]["supera_base"])
    print("RespuestaPronostico sin telemetría OK:", RespuestaPronostico(red_id=1, sin_telemetria=True, mensaje="Sin datos de sensores").sin_telemetria)
    print("DeteccionResiduo OK:", DeteccionResiduo(serie_id="1:Q-entrada", metodo="cusum_mnf", estadistico=5.3, umbral_h=5, k=0.5,
          media_base=23.28, sigma_base=1.49, ventana_base=("2026-01-05T00:00:00Z", "2026-02-01T23:00:00Z"),
          primera_alarma="2026-04-02T02:00:00Z").metodo)
    print("ResultadoRugosidad OK:", len(ResultadoRugosidad(calibracion_id=10, calibracion_base_id=9, mae_antes=0.212, mae_despues=0.157,
          mae_reservados=0.171, mejora=True, grupos=[GrupoRugosidad(grupo="G1_pequenas", criterio={"diametro_max_mm": 216},
          n_tuberias=25, factor=0.731)]).grupos))
    e = EntradaBalanceIpuf(red_id=1, periodo_inicio="2026-01-01", periodo_fin="2027-01-01", volumen_entrada_m3=1e6,
                           fuente_entrada="macromedicion", volumen_facturado_m3=7e5, suscriptores_facturados=5000)
    print("EntradaBalanceIpuf OK:", e.suscriptores_facturados)
    for malo in ({"suscriptores_facturados": 0}, {"fuente_entrada": "simulacion"}, {"periodo_fin": "2025-01-01"}):
        try:
            EntradaBalanceIpuf(**{**e.model_dump(), **malo})
            print("NO rechazó", malo)
        except ValidationError as exc:
            print("rechaza", list(malo), "->", exc.errors()[0]["type"])
    print("ResultadoBalanceIpuf con ipuf=None OK:", ResultadoBalanceIpuf(**e.model_dump(), id=1, ipuf=None, ipuf_referencia=None,
          regla_referencia=None, formula_version=None, nota="Fórmula pendiente de confirmar").ipuf)
