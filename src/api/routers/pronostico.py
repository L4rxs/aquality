"""
BlueMetrics — Estado de la red en una fecha/hora (calendario del mapa).

Pasado  -> resultados_simulacion (histórico).
Futuro  -> pronosticos_red (EPANET + demanda N-HiTS, ver forecast_tasks).
"""
import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.security import require_role

router = APIRouter(prefix="/api/v1/pronostico", tags=["Pronóstico"])

PRESION_MINIMA_MCA = 10


class EstadoNodo(BaseModel):
    nodo_id: str
    presion: Optional[float]
    demanda: Optional[float]


class ResumenEstado(BaseModel):
    presion_media: float
    presion_min: float
    nodos_presion_baja: int
    demanda_total_lps: float
    nodos_con_nhits: int


class EstadoRed(BaseModel):
    modo: Literal["historico", "pronostico"]
    solicitado: datetime.datetime
    timestamp: Optional[datetime.datetime]
    generado_en: Optional[datetime.datetime]
    pronostico_hasta: Optional[datetime.datetime]
    sin_datos: bool
    resumen: Optional[ResumenEstado]
    nodos: list[EstadoNodo]


def _resumen(filas, nodos_nhits: int) -> ResumenEstado:
    presiones = [float(f.presion) for f in filas if f.presion is not None]
    return ResumenEstado(
        presion_media=round(sum(presiones) / len(presiones), 2) if presiones else 0.0,
        presion_min=round(min(presiones), 2) if presiones else 0.0,
        nodos_presion_baja=sum(1 for p in presiones if p < PRESION_MINIMA_MCA),
        demanda_total_lps=round(sum(float(f.demanda or 0.0) for f in filas if f.tipo == "junction"), 2),
        nodos_con_nhits=nodos_nhits,
    )


@router.get("/estado-red", response_model=EstadoRed)
def get_estado_red(
    municipio_id: int = Query(..., ge=1),
    fecha_hora: datetime.datetime = Query(..., description="ISO 8601 con zona horaria"),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> EstadoRed:
    """Presión y demanda de cada nodo en la hora solicitada (pasada o futura)."""
    if fecha_hora.tzinfo is None:
        fecha_hora = fecha_hora.replace(tzinfo=datetime.timezone.utc)
    hora = fecha_hora.replace(minute=0, second=0, microsecond=0)
    es_futuro = hora > datetime.datetime.now(datetime.timezone.utc)

    with SessionLocal() as db:
        if es_futuro:
            pronostico_hasta = db.execute(text(
                "SELECT MAX(timestamp) FROM pronosticos_red WHERE municipio_id = :m"
            ), {"m": municipio_id}).scalar()
            filas = db.execute(text("""
                SELECT p.nodo_id, p.presion, p.demanda, p.fuente_demanda, p.generado_en, p.timestamp, n.tipo
                FROM pronosticos_red p
                LEFT JOIN nodos n ON n.municipio_id = p.municipio_id AND n.id = p.nodo_id
                WHERE p.municipio_id = :m AND p.timestamp = :t
            """), {"m": municipio_id, "t": hora}).fetchall()
        else:
            pronostico_hasta = None
            # Hora exacta, o la última simulada dentro de las 2h previas
            filas = db.execute(text("""
                SELECT r.nodo_id, r.presion, r.demanda, NULL AS fuente_demanda,
                       NULL::timestamptz AS generado_en, r.timestamp, n.tipo
                FROM resultados_simulacion r
                LEFT JOIN nodos n ON n.municipio_id = r.municipio_id AND n.id = r.nodo_id
                WHERE r.municipio_id = :m
                  AND r.timestamp = (
                      SELECT MAX(timestamp) FROM resultados_simulacion
                      WHERE municipio_id = :m
                        AND timestamp <= :t AND timestamp > :t - INTERVAL '2 hours'
                  )
            """), {"m": municipio_id, "t": hora}).fetchall()

    nodos_nhits = sum(1 for f in filas if f.fuente_demanda == "nhits")
    return EstadoRed(
        modo="pronostico" if es_futuro else "historico",
        solicitado=hora,
        timestamp=filas[0].timestamp if filas else None,
        generado_en=filas[0].generado_en if filas else None,
        pronostico_hasta=pronostico_hasta,
        sin_datos=not filas,
        resumen=_resumen(filas, nodos_nhits) if filas else None,
        nodos=[
            EstadoNodo(
                nodo_id=f.nodo_id,
                presion=float(f.presion) if f.presion is not None else None,
                demanda=float(f.demanda) if f.demanda is not None else None,
            )
            for f in filas
        ],
    )


@router.post("/generar", status_code=202)
def generar_pronostico(
    municipio_id: int = Query(..., ge=1),
    _user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> dict:
    """Encola un pronóstico nuevo (7 días) para el municipio."""
    from core.celery_app import celery_app

    task = celery_app.send_task(
        "api.tasks.forecast_tasks.generar_pronostico_red",
        kwargs={"municipio_id": municipio_id},
        queue="simulacion",
    )
    return {"task_id": task.id, "municipio_id": municipio_id}
