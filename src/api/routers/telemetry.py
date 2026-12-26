# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Módulo: Telemetría IoT/SCADA Router
Fecha: 2026-05-14
Versión: 7.0.0
Dependencias: fastapi, pydantic, sqlalchemy, api.core.database, api.core.security

Descripción:
  Endpoint de ingesta HTTP para datos de sensores SCADA/IoT.

  Implementa:
  - Validación de rangos físicos por tipo de sensor (Pydantic @field_validator)
  - Guardado y consultas en api.services.telemetry_ingestion (F10b)
  - RBAC: solo roles 'admin' e 'ingeniero' pueden ingestar datos
  - Datos fuera de rango se marcan como calidad_dato='fuera_rango' pero se persisten
    (nunca rechazar batch; marcar y persistir para auditoría)

  Rangos físicos validados:
  - presion: 0-120 mca (metros columna de agua)
  - caudal:  ≥0 L/s (flujo no negativo)
  - cloro:   0-5 mg/L (concentración residual)

  Timezone: Todo en UTC. Grafana convierte a America/Bogota.
"""

# =============================================================================
# 1. IMPORTS (Orden estricto: stdlib → third-party → locales)
# =============================================================================

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, field_validator, model_validator
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.services import telemetry_ingestion, telemetry_summary

# =============================================================================
# 2. ROUTER
# =============================================================================

router = APIRouter(prefix="/api/v1/telemetria", tags=["Telemetría IoT"])

# =============================================================================
# 3. SCHEMAS (Pydantic v2 con field_validator)
# =============================================================================

# Rangos físicos por tipo de sensor (mca, L/s, mg/L)
RANGOS_FISICOS = {
    "presion": (0, 120),  # 0-120 metros columna de agua
    "caudal": (0, 500),  # 0-500 L/s (no negativo)
    "cloro": (0, 5),  # 0-5 mg/L concentración residual
}


class LecturaSchema(BaseModel):
    """
    Schema de una lectura individual de sensor SCADA/IoT.

    La validación de rangos físicos se realiza DESPUÉS de asignar todos los campos
    mediante @model_validator(mode='after'). Si el valor está fuera de rango,
    se marca calidad_dato='fuera_rango' pero NO se rechaza (persistir para auditoría).
    """

    red_id: int
    nodo_id: str
    timestamp: datetime
    tipo_sensor: str
    valor: float
    calidad_dato: str = "valido"

    @field_validator("tipo_sensor")
    @classmethod
    def validar_tipo_sensor(cls, v):
        """Valida que tipo_sensor sea uno de los permitidos."""
        tipos_validos = ("presion", "caudal", "cloro")
        if v not in tipos_validos:
            raise ValueError(f"tipo_sensor '{v}' no válido. Permitidos: {tipos_validos}")
        return v

    @model_validator(mode="after")
    def validar_rango_fisico(self):
        """
        Valida rango físico del valor según tipo de sensor.
        Ejecuta DESPUÉS de todos los campos, garantizando que calidad_dato
        se sobreescribe correctamente.

        Si el valor está fuera de rango, marca calidad_dato='fuera_rango'.
        NUNCA rechaza la lectura (persiste para auditoría SCADA).
        """
        if self.tipo_sensor in RANGOS_FISICOS:
            min_v, max_v = RANGOS_FISICOS[self.tipo_sensor]
            if not (min_v <= self.valor <= max_v):
                self.calidad_dato = "fuera_rango"
        return self


# =============================================================================
# 4. ENDPOINTS
# =============================================================================


@router.post("/ingesta", response_model=None)
def ingesta_telemetria(
    lecturas: list[LecturaSchema],
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> dict[str, Any]:
    """
    Ingesta en lote de lecturas de sensores SCADA/IoT.

    - Lecturas fuera de rango se guardan con ``calidad_dato='fuera_rango'``.
    - Lecturas de nodos inexistentes se rechazan y se informan.
    - Un arreglo vacío responde 400.

    Returns:
        dict: {"recibidos": N, "rechazados": N, "errores": [...], "timestamp": "ISO-8601 UTC"}
    """
    return telemetry_ingestion.ingest(db, [lec.model_dump() for lec in lecturas])


@router.get("/fusion/{nodo_id}", response_model=None)
def consultar_fusion(
    nodo_id: str,
    red_id: int = Query(..., description="ID de la red (PK compuesta)"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> dict[str, Any]:
    """Fusión gemelo-sensor de un nodo: presión medida, simulada y su diferencia (últimas 24 ventanas)."""
    return telemetry_ingestion.fusion(db, nodo_id, red_id)


@router.get("/sensores", response_model=None)
def resumen_sensores(
    red_id: int = Query(..., description="ID de la red"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero", "operador"])),
) -> dict[str, Any]:
    """Tarjetas de sensor: último valor, serie horaria de 24 h, tendencia y estado frente a la banda normal.

    Solo mediciones reales; sin sensores responde ``sin_datos`` con el motivo, nunca series de ejemplo.
    """
    return telemetry_summary.summary(db, red_id)
