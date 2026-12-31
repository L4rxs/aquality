# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
HTTP ingestion of SCADA/IoT sensor data (Phase 7A).

- Physical range validation per sensor type (Pydantic @field_validator)
- Storage and queries in api.services.telemetry_ingestion (F10b)
- RBAC: the roles 'admin' and 'ingeniero', or a service account with the scope
  'telemetria:escribir' (E0c), can ingest data
- Out-of-range data is marked data_quality='fuera_rango' but stored
  (a batch is never rejected; it is marked and stored for the audit)

Validated physical ranges:
- presion: 0-120 mwc (metres of water column)
- caudal:  ≥0 L/s (non-negative flow)
- cloro:   0-5 mg/L (residual concentration)

Time zone: everything in UTC. Grafana converts to America/Bogota.
"""

# =============================================================================
# 1. IMPORTS (strict order: stdlib → third-party → local)
# =============================================================================

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, field_validator, model_validator
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.core.service_accounts import WRITE_TELEMETRY, user_or_service_account
from api.schemas.tool_endpoint_contracts import TelemetryFusionOut, TelemetrySensorsSummaryOut
from api.services import telemetry_ingestion, telemetry_summary

# =============================================================================
# 2. ROUTER
# =============================================================================

router = APIRouter(prefix="/api/v1/telemetry", tags=["Telemetría IoT"])

# =============================================================================
# 3. SCHEMAS (Pydantic v2 with field_validator)
# =============================================================================

# Physical ranges per sensor type (mwc, L/s, mg/L)
PHYSICAL_RANGES = {
    "presion": (0, 120),  # 0-120 metres of water column
    "caudal": (0, 500),  # 0-500 L/s (no negativo)
    "cloro": (0, 5),  # 0-5 mg/L residual concentration
}


class ReadingSchema(BaseModel):
    """
    Schema de una lectura individual de sensor SCADA/IoT.

    La validación de rangos físicos se realiza DESPUÉS de asignar todos los campos
    mediante @model_validator(mode='after'). Si el valor está fuera de rango,
    se marca data_quality='fuera_rango' pero NO se rechaza (persistir para auditoría).
    """

    network_id: int
    node_id: str
    timestamp: datetime
    sensor_type: str
    value: float
    data_quality: str = "valido"

    @field_validator("sensor_type")
    @classmethod
    def validate_sensor_type(cls, v):
        """Checks that sensor_type is one of the allowed ones."""
        valid_types = ("presion", "caudal", "cloro")
        if v not in valid_types:
            raise ValueError(f"sensor_type '{v}' no válido. Permitidos: {valid_types}")
        return v

    @model_validator(mode="after")
    def validate_physical_range(self):
        """
        Checks the physical range of the value according to the sensor type.
        It runs AFTER all the fields, so data_quality is overwritten correctly.

        If the value is out of range, it sets data_quality='fuera_rango'.
        It NEVER rejects the reading (it is stored for the SCADA audit).
        """
        if self.sensor_type in PHYSICAL_RANGES:
            min_v, max_v = PHYSICAL_RANGES[self.sensor_type]
            if not (min_v <= self.value <= max_v):
                self.data_quality = "fuera_rango"
        return self


# =============================================================================
# 4. ENDPOINTS
# =============================================================================


@router.post("/ingestion", response_model=None, summary="Ingesta Telemetria")
def ingest_telemetry(
    readings: list[ReadingSchema],
    db: Session = Depends(get_db),
    caller: dict = Depends(user_or_service_account(["admin", "ingeniero"], WRITE_TELEMETRY)),
) -> dict[str, Any]:
    """
    Ingesta en lote de lecturas de sensores SCADA/IoT.

    - Entra un usuario ``admin`` o ``ingeniero``, u otro sistema con la clave de una cuenta de servicio
      (``Authorization: Bearer aqs_…``) con el alcance de escribir telemetría.
    - Lecturas fuera de rango se guardan con ``data_quality='fuera_rango'``.
    - Lecturas de nodos inexistentes se rechazan y se informan.
    - Un arreglo vacío responde 400.

    Returns:
        dict: {"recibidos": N, "rechazados": N, "errores": [...], "timestamp": "ISO-8601 UTC"}
    """
    return telemetry_ingestion.ingest(db, [lec.model_dump() for lec in readings])


@router.get("/fusion/{node_id}", response_model=TelemetryFusionOut, summary="Consultar Fusion")
def query_fusion(
    node_id: str,
    network_id: int = Query(..., description="ID de la red (PK compuesta)"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> dict[str, Any]:
    """Fusión gemelo-sensor de un nodo: presión medida, simulada y su diferencia (últimas 24 ventanas)."""
    return telemetry_ingestion.fusion(db, node_id, network_id)


@router.get("/sensors", response_model=TelemetrySensorsSummaryOut, summary="Resumen Sensores")
def sensors_summary(
    network_id: int = Query(..., description="ID de la red"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero", "operador"])),
) -> dict[str, Any]:
    """Tarjetas de sensor: último valor, serie horaria de 24 h, tendencia y estado frente a la banda normal.

    Solo mediciones reales; sin sensores responde ``no_data`` con el motivo, nunca series de ejemplo.
    """
    return telemetry_summary.summary(db, network_id)
