# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Field measurements (Week 2 — answer to MinVivienda).

POST /api/v1/field-measurements/spot     gauge reading
POST /api/v1/field-measurements/datalogger  data-logger CSV
GET  /api/v1/field-measurements             history
GET  /api/v1/field-measurements/metrics               MAE/RMSE/bias of measured vs simulated
"""

from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.schemas.tool_endpoint_contracts import FieldMetricsOut
from api.services import field_measurements as svc

router = APIRouter(prefix="/field-measurements", tags=["Mediciones de campo"])

CAPTURE_ROLES = ["admin", "ingeniero", "operador"]
READ_ROLES = CAPTURE_ROLES + ["gerencia"]
MAX_CSV_BYTES = 10 * 1024 * 1024


class SpotMeasurementIn(BaseModel):
    network_id: int
    node_id: str | None = Field(None, max_length=50, description="Nodo; o use lat/lon")
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    pressure: float = Field(..., description="Valor leído en el manómetro")
    unit: str = Field("mca", description="mca | psi | bar | kpa (se convierte a mca)")
    measured_at: datetime = Field(..., description="ISO 8601 con zona horaria")
    instrument_code: str = Field(..., min_length=2, max_length=60)
    remarks: str | None = Field(None, max_length=1000)
    visit_plan_id: int | None = Field(None, description="F12: plan de visita contra el que se registra")

    @model_validator(mode="after")
    def _node_or_gps(self):
        if not self.node_id and (self.lat is None or self.lon is None):
            raise ValueError("Indique el nodo o la coordenada GPS (lat y lon)")
        return self


def _http(e: svc.MeasurementError) -> HTTPException:
    return HTTPException(status_code=e.http_status, detail=str(e))


@router.post("/spot", status_code=201, summary="Registrar Medicion Puntual")
def record_spot_measurement(
    body: SpotMeasurementIn,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(CAPTURE_ROLES)),
):
    """
    Registra una lectura de manómetro y la compara con la presión simulada del
    nodo en esa misma hora. Si hay comparación, el nodo pasa a N3.
    """
    try:
        return svc.record_spot(
            db,
            network_id=body.network_id,
            pressure=body.pressure,
            unit=body.unit,
            measured_at=body.measured_at,
            instrument_code=body.instrument_code,
            field_worker_id=current_user["id"],
            node_id=body.node_id,
            lat=body.lat,
            lon=body.lon,
            remarks=body.remarks,
            visit_plan_id=body.visit_plan_id,
        )
    except svc.MeasurementError as e:
        db.rollback()
        raise _http(e) from e


@router.post("/datalogger", status_code=201, summary="Registrar Datalogger")
async def record_datalogger(
    network_id: int = Form(...),
    instrument_code: str = Form(..., min_length=2, max_length=60),
    unit: str = Form("mca"),
    time_zone: str = Form("America/Bogota", description="Para fechas sin zona en el CSV"),
    node_id: str | None = Form(None),
    lat: float | None = Form(None),
    lon: float | None = Form(None),
    remarks: str | None = Form(None),
    visit_plan_id: int | None = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(CAPTURE_ROLES)),
):
    """
    CSV con columnas de fecha (fecha_hora|timestamp|fecha) y presión
    (presion_mca|presion|valor). Filas inválidas se rechazan con su número de
    línea; duplicados del mismo logger se ignoran; no se interpola nada.
    """
    if not (file.filename or "").lower().endswith((".csv", ".txt")):
        raise HTTPException(status_code=400, detail="Suba un archivo .csv")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="El archivo está vacío")
    if len(content) > MAX_CSV_BYTES:
        raise HTTPException(status_code=400, detail="El CSV supera 10 MB")
    try:
        return svc.record_datalogger(
            db,
            network_id=network_id,
            content=content,
            unit=unit,
            instrument_code=instrument_code,
            field_worker_id=current_user["id"],
            time_zone=time_zone,
            node_id=node_id or None,
            lat=lat,
            lon=lon,
            remarks=remarks,
            visit_plan_id=visit_plan_id,
        )
    except svc.MeasurementError as e:
        db.rollback()
        raise _http(e) from e


@router.get("", summary="Listar Mediciones")
def list_measurements(
    network_id: int = Query(...),
    node_id: str | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(READ_ROLES)),
):
    return svc.list_measurements(db, network_id, node_id, limit)


@router.get("/metrics", response_model=FieldMetricsOut, summary="Metricas Campo")
def field_metrics(
    network_id: int = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(READ_ROLES)),
):
    """Error real del gemelo: MAE, RMSE y sesgo de medido vs simulado (misma hora)."""
    if not svc.network_exists(db, network_id):
        raise HTTPException(status_code=404, detail="Red hidráulica no encontrada")
    return svc.metrics(db, network_id)
