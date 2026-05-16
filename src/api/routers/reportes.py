from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text
from api.core.database import SessionLocal
from api.core.security import require_role
from api.tasks.report_tasks import generar_pdf_semanal

router = APIRouter(prefix="/api/v1/reportes", tags=["Reportes SSPD"])

@router.post("/semanal")
def trigger_reporte_semanal(
    municipio: str = Query(...),
    current_user: dict = Depends(require_role(["admin", "gerencia"]))
):
    with SessionLocal() as db:
        mun_check = db.execute(text("SELECT id FROM municipios WHERE codigo=:c"), {"c": municipio}).fetchone()
        if not mun_check:
            raise HTTPException(404, "Municipio no encontrado")
        
        mun_id = mun_check[0]
        
        from core.celery_app import celery_app
        
        # 7.5-hardening: Migración a Celery y tabla tareas_async
        task = celery_app.send_task(
            "api.tasks.report_tasks.generar_pdf_semanal",
            args=[municipio],
            queue="general"
        )
        
        db.execute(text("""
            INSERT INTO tareas_async (id, tipo_tarea, referencia_id, municipio_id, estado)
            VALUES (:id, 'reporte_pdf', :ref, :mun, 'PENDIENTE')
        """), {"id": task.id, "ref": mun_id, "mun": mun_id})
        db.commit()
    
    return JSONResponse(
        status_code=202,
        headers={"X-Async-Migration": "7.5"},
        content={
            "mensaje": f"Generando PDF para {municipio} en background.",
            "task_id": task.id,
            "status_url": f"/api/v1/tareas/{task.id}",
            "estimated_seconds": 300
        }
    )

@router.get("/descargar/{reporte_id}")
def descargar_reporte(
    reporte_id: int,
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"]))
):
    with SessionLocal() as db:
        row = db.execute(text("SELECT ruta_archivo, municipio_id FROM reportes_generados WHERE id=:id"), {"id": reporte_id}).fetchone()
        if not row or not row[0]: raise HTTPException(404, "Reporte no encontrado o aún procesando")
        
        # 7.5-hardening: Validar ruta
        import os
        ruta = str(row[0])
        municipio_id = row[1]
        
        # Validar que no haya directory traversal y pertenezca a la carpeta esperada
        if not os.path.abspath(ruta).startswith(os.path.abspath("/app/reportes")):
            raise HTTPException(403, "Ruta de archivo inválida")
            
        # Verificación de municipio
        user_municipio = current_user.get("municipio_id")
        if user_municipio and municipio_id != user_municipio:
            raise HTTPException(403, "No tiene permisos para descargar reportes de este municipio")
            
        return FileResponse(ruta, media_type="application/pdf", filename="reporte_ssp.pdf")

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
