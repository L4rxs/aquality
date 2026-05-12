from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from fastapi.responses import FileResponse
from sqlalchemy import text
from api.core.database import SessionLocal
from api.core.security import require_role
from api.tasks.report_tasks import generar_pdf_semanal

router = APIRouter(prefix="/api/v1/reportes", tags=["Reportes SSPD"])

@router.post("/semanal")
def trigger_reporte_semanal(
    background_tasks: BackgroundTasks,
    municipio: str = Query(...),
    current_user: dict = Depends(require_role(["admin", "gerencia"]))
):
    with SessionLocal() as db:
        mun_check = db.execute(text("SELECT id FROM municipios WHERE codigo=:c"), {"c": municipio}).fetchone()
        if not mun_check:
            raise HTTPException(404, "Municipio no encontrado")
    
    background_tasks.add_task(generar_pdf_semanal, municipio)
    return {"mensaje": f"Generando PDF para {municipio}. Consultar GET /reportes/historial en 10 segundos."}

@router.get("/descargar/{reporte_id}")
def descargar_reporte(
    reporte_id: int,
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"]))
):
    with SessionLocal() as db:
        row = db.execute(text("SELECT ruta_archivo FROM reportes_generados WHERE id=:id"), {"id": reporte_id}).fetchone()
        if not row or not row[0]: raise HTTPException(404, "Reporte no encontrado o aún procesando")
        return FileResponse(row[0], media_type="application/pdf", filename="reporte_ssp.pdf")

@router.get("/historial")
def historial_reportes(
    municipio: str = Query(None),
    current_user: dict = Depends(require_role(["admin", "gerencia"]))
):
    with SessionLocal() as db:
        q = text("SELECT rg.id, m.nombre, rg.periodo_inicio, rg.periodo_fin, rg.generado_en FROM reportes_generados rg JOIN municipios m ON rg.municipio_id=m.id WHERE m.codigo=:c ORDER BY rg.generado_en DESC LIMIT 10") if municipio else text("SELECT rg.id, m.nombre, rg.periodo_inicio, rg.periodo_fin, rg.generado_en FROM reportes_generados rg JOIN municipios m ON rg.municipio_id=m.id ORDER BY rg.generado_en DESC LIMIT 20")
        p = {"c": municipio} if municipio else {}
        res = db.execute(q, p).fetchall()
        return {"total": len(res), "datos": [{"id": r[0], "municipio": r[1], "periodo": f"{r[2]} a {r[3]}", "generado": r[4].isoformat()} for r in res]}
