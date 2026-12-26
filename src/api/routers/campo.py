# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Mediciones de campo (Semana 2 — respuesta a MinVivienda).

POST /api/v1/campo/mediciones/puntual     lectura de manómetro
POST /api/v1/campo/mediciones/datalogger  CSV de data-logger
GET  /api/v1/campo/mediciones             historial
GET  /api/v1/campo/metricas               MAE/RMSE/sesgo medido vs simulado
"""

from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.services import field_measurements as svc

router = APIRouter(prefix="/campo", tags=["Mediciones de campo"])

ROLES_CAPTURA = ["admin", "ingeniero", "operador"]
ROLES_LECTURA = ROLES_CAPTURA + ["gerencia"]
MAX_CSV_BYTES = 10 * 1024 * 1024


class MedicionPuntualIn(BaseModel):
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
    def _nodo_o_gps(self):
        if not self.nodo_id and (self.lat is None or self.lon is None):
            raise ValueError("Indique nodo_id o la coordenada GPS (lat y lon)")
        return self


def _http(e: svc.MeasurementError) -> HTTPException:
    return HTTPException(status_code=e.http_status, detail=str(e))


@router.post("/mediciones/puntual", status_code=201)
def registrar_medicion_puntual(
    body: MedicionPuntualIn,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_CAPTURA)),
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


@router.post("/mediciones/datalogger", status_code=201)
async def registrar_datalogger(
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
    current_user: dict = Depends(require_role(ROLES_CAPTURA)),
):
    """
    CSV con columnas de fecha (fecha_hora|timestamp|fecha) y presión
    (presion_mca|presion|valor). Filas inválidas se rechazan con su número de
    línea; duplicados del mismo logger se ignoran; no se interpola nada.
    """
    if not (file.filename or "").lower().endswith((".csv", ".txt")):
        raise HTTPException(status_code=400, detail="Suba un archivo .csv")
    contenido = await file.read()
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo está vacío")
    if len(contenido) > MAX_CSV_BYTES:
        raise HTTPException(status_code=400, detail="El CSV supera 10 MB")
    try:
        return svc.record_datalogger(
            db,
            network_id=red_id,
            content=contenido,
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


@router.get("/mediciones")
def listar_mediciones(
    red_id: int = Query(...),
    nodo_id: str | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
):
    filtro = " AND m.node_id = :n" if nodo_id else ""
    rows = db.execute(
        text(f"""
            SELECT m.id, m.node_id AS nodo_id, m.measured_at AS fecha_hora, m.pressure_mwc AS presion_mca, m.capture_type AS tipo_captura,
                   m.instrument_code AS instrumento_codigo, m.remarks AS observaciones, m.node_distance_m AS distancia_nodo_m,
                   m.simulated_pressure_mwc AS presion_simulada_mca, m.delta_mwc AS delta_mca, m.error_pct AS error_porcentual,
                   m.batch_id AS lote_id, u.username, m.created_at AS creado_en, m.visit_plan_id AS plan_visita_id
            FROM field_measurements m
            LEFT JOIN users u ON u.id = m.field_worker_id
            WHERE m.network_id = :m {filtro}
            ORDER BY m.measured_at DESC
            LIMIT :lim
        """),
        {"m": red_id, "n": nodo_id, "lim": limit},
    ).fetchall()
    f = lambda v: float(v) if v is not None else None  # noqa: E731
    return {
        "red_id": red_id,
        "total": len(rows),
        "mediciones": [
            {
                "id": r[0],
                "nodo_id": r[1],
                "fecha_hora": r[2].isoformat(),
                "presion_mca": f(r[3]),
                "tipo_captura": r[4],
                "instrumento_codigo": r[5],
                "observaciones": r[6],
                "distancia_nodo_m": f(r[7]),
                "presion_simulada_mca": f(r[8]),
                "delta_mca": f(r[9]),
                "error_porcentual": f(r[10]),
                "lote_id": str(r[11]) if r[11] else None,
                "operario": r[12],
                "registrada_en": r[13].isoformat(),
                "plan_visita_id": r[14],
            }
            for r in rows
        ],
    }


@router.get("/metricas")
def metricas_campo(
    red_id: int = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
):
    """Error real del gemelo: MAE, RMSE y sesgo de medido vs simulado (misma hora)."""
    if not svc.network_exists(db, red_id):
        raise HTTPException(status_code=404, detail="Red hidráulica no encontrada")
    return svc.metrics(db, red_id)
