# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Reportes regulatorios (IANC + calidad del agua) — Semana 4.

- Generación asíncrona en Celery (cola general) y seguimiento en async_tasks.
- Historial con estado, SHA-256 e indicadores reales del periodo
  (indicadores_snapshot): un indicador sin registros es null, nunca 0.
- Descarga solo de referencias del almacén de objetos (o, en filas anteriores a
  F11, de rutas del volumen de reportes) y con verificación de integridad: si
  el archivo ya no coincide con el SHA-256 registrado, no se entrega.
"""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.services import reports

router = APIRouter(prefix="/api/v1/reportes", tags=["Reportes regulatorios"])

# El ingeniero prepara el reporte del piloto; gerencia lo revisa.
ROLES_REPORTES = ["admin", "gerencia", "ingeniero"]


@router.post("/semanal")
def trigger_reporte_semanal(
    red_codigo: str = Query(..., description="Código de la red hidráulica"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_REPORTES)),
):
    task_id = reports.enqueue_weekly(db, red_codigo)
    return JSONResponse(
        status_code=202,
        content={
            "mensaje": f"Generando el reporte de {red_codigo}.",
            "task_id": task_id,
            "status_url": f"/api/v1/tareas/{task_id}",
        },
    )


@router.get("/descargar/{reporte_id}")
def descargar_reporte(
    reporte_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_REPORTES)),
):
    pdf = reports.read_file(db, reporte_id)
    return Response(
        pdf.content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{pdf.filename}"', "X-Content-SHA256": pdf.sha256},
    )


@router.get("/historial")
def historial_reportes(
    red_codigo: str = Query(None, description="Código de la red hidráulica"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_REPORTES)),
):
    return reports.history(db, red_codigo)
