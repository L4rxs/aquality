# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Field measurements (Week 2 — answer to MinVivienda).

POST /api/v1/campo/mediciones/puntual     gauge reading
POST /api/v1/campo/mediciones/datalogger  data-logger CSV
GET  /api/v1/campo/mediciones             history
GET  /api/v1/campo/metricas               MAE/RMSE/bias of measured vs simulated
"""

from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.services import field_measurements as svc

router = APIRouter(prefix="/campo", tags=["Mediciones de campo"])

CAPTURE_ROLES = ["admin", "ingeniero", "operador"]
READ_ROLES = CAPTURE_ROLES + ["gerencia"]
MAX_CSV_BYTES = 10 * 1024 * 1024


class SpotMeasurementIn(BaseModel):
    red_id: int
    nodo_id: str | None = Field(None, max_length=50, description="Nodo; o use lat/lon")
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    presion: float = Field(..., description="Valor leído en el manómetro")
    unidad: str = Field("mca", description="mca | psi | bar | kpa (se convierte a mca)")
    fecha_hora: datetime = Field(..., description="ISO 8601 con zona horaria")
    instrumento_codigo: str = Field(..., min_length=2, max_length=60)
    observaciones: str | None = Field(None, max_length=1000)
    plan_visita_id: int | None = Field(None, description="F12: plan de visita contra el que se registra")

    @model_validator(mode="after")
    def _node_or_gps(self):
        if not self.nodo_id and (self.lat is None or self.lon is None):
            raise ValueError("Indique nodo_id o la coordenada GPS (lat y lon)")
        return self


def _http(e: svc.MeasurementError) -> HTTPException:
    return HTTPException(status_code=e.http_status, detail=str(e))


@router.post("/mediciones/puntual", status_code=201, summary="Registrar Medicion Puntual")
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
            network_id=body.red_id,
            pressure=body.presion,
            unit=body.unidad,
            measured_at=body.fecha_hora,
            instrument_code=body.instrumento_codigo,
            field_worker_id=current_user["id"],
            node_id=body.nodo_id,
            lat=body.lat,
            lon=body.lon,
            remarks=body.observaciones,
            visit_plan_id=body.plan_visita_id,
        )
    except svc.MeasurementError as e:
        db.rollback()
        raise _http(e) from e


@router.post("/mediciones/datalogger", status_code=201, summary="Registrar Datalogger")
async def record_datalogger(
    red_id: int = Form(...),
    instrumento_codigo: str = Form(..., min_length=2, max_length=60),
    unidad: str = Form("mca"),
    zona_horaria: str = Form("America/Bogota", description="Para fechas sin zona en el CSV"),
    nodo_id: str | None = Form(None),
    lat: float | None = Form(None),
    lon: float | None = Form(None),
    observaciones: str | None = Form(None),
    plan_visita_id: int | None = Form(None),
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
            network_id=red_id,
            content=content,
            unit=unidad,
            instrument_code=instrumento_codigo,
            field_worker_id=current_user["id"],
            time_zone=zona_horaria,
            node_id=nodo_id or None,
            lat=lat,
            lon=lon,
            remarks=observaciones,
            visit_plan_id=plan_visita_id,
        )
    except svc.MeasurementError as e:
        db.rollback()
        raise _http(e) from e


@router.get("/mediciones", summary="Listar Mediciones")
def list_measurements(
    red_id: int = Query(...),
    nodo_id: str | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(READ_ROLES)),
):
    return svc.list_measurements(db, red_id, nodo_id, limit)


@router.get("/metricas", summary="Metricas Campo")
def field_metrics(
    red_id: int = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(READ_ROLES)),
):
    """Error real del gemelo: MAE, RMSE y sesgo de medido vs simulado (misma hora)."""
    if not svc.network_exists(db, red_id):
        raise HTTPException(status_code=404, detail="Red hidráulica no encontrada")
    return svc.metrics(db, red_id)
