# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Regulatory reports (NRW + water quality) — Week 4.

- Asynchronous generation in Celery (queue `default`), tracked in async_tasks.
- History with status, SHA-256 and real indicators of the period
  (indicators_snapshot): an indicator with no records is null, never 0.
- Downloads only of references of the object storage (or, in rows from before F11, of
  paths of the reports volume) and with an integrity check: if the file no longer
  matches the recorded SHA-256, it is not delivered.
"""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.services import reports

router = APIRouter(prefix="/api/v1/reports", tags=["Reportes regulatorios"])

# The ingeniero prepares the pilot's report; gerencia reviews it.
REPORT_ROLES = ["admin", "gerencia", "ingeniero"]


@router.post("/weekly", summary="Trigger Reporte Semanal")
def trigger_weekly_report(
    network_code: str = Query(..., description="Código de la red hidráulica"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(REPORT_ROLES)),
):
    task_id = reports.enqueue_weekly(db, network_code)
    return JSONResponse(
        status_code=202,
        content={
            "message": f"Generando el reporte de {network_code}.",
            "task_id": task_id,
            "status_url": f"/api/v1/tasks/{task_id}",
        },
    )


@router.get("/download/{report_id}", summary="Descargar Reporte")
def download_report(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(REPORT_ROLES)),
):
    pdf = reports.read_file(db, report_id)
    return Response(
        pdf.content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{pdf.filename}"', "X-Content-SHA256": pdf.sha256},
    )


@router.get("/history", summary="Historial Reportes")
def report_history(
    network_code: str = Query(None, description="Código de la red hidráulica"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(REPORT_ROLES)),
):
    return reports.history(db, network_code)
