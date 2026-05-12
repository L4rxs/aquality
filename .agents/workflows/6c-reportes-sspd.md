# Workflow: Fase 6C - Reportes Regulatorios (PDF)

## Trigger
`/run-6c`

## Contexto
Ejecuta DESPUÉS de validar 6B. Usa ReportLab para generar PDFs simples con datos de IANC y Calidad.

## Tareas de Código a Generar (OBLIGATORIO)

### 1. Crear `src/api/tasks/report_tasks.py`
```python
"""
Fase 6C: Tarea Celery para generar PDFs SSPD.
"""
import os
from datetime import datetime, date
from sqlalchemy import text
from api.core.database import SessionLocal
from core.celery_app import celery

@celery.task(name="api.tasks.report_tasks.generar_pdf_semanal", queue="general")
def generar_pdf_semanal(municipio_codigo: str):
    os.makedirs("/app/reportes", exist_ok=True)
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    
    filename = f"reporte_{municipio_codigo}_{date.today().isoformat()}.pdf"
    filepath = f"/app/reportes/{filename}"
    doc = SimpleDocTemplate(filepath, pagesize=letter)
    styles = getSampleStyleSheet()
    story = []
    
    with SessionLocal() as db:
        mun_id = db.execute(text("SELECT id, nombre FROM municipios WHERE codigo=:c"), {"c": municipio_codigo}).fetchone()
        if not mun_id: return {"error": "Municipio no encontrado"}
        
        story.append(Paragraph(f"Reporte Semanal - {mun_id[1]}", styles['Title']))
        story.append(Spacer(1, 12))
        
        ianc = db.execute(text("SELECT AVG(ianc_pct) FROM balance_hidrico WHERE municipio_id=:m AND timestamp > NOW() - INTERVAL '7 days'"), {"m": mun_id[0]}).fetchone()
        story.append(Paragraph(f"<b>IANC Promedio (7 días):</b> {float(ianc[0]):.2f}%", styles['Normal']))
        
        cloro = db.execute(text("SELECT AVG(cloro_residual) FROM resultados_calidad WHERE municipio_id=:m AND timestamp > NOW() - INTERVAL '7 days'"), {"m": mun_id[0]}).fetchone()
        story.append(Paragraph(f"<b>Cloro Residual Promedio:</b> {float(cloro[0]):.2f} mg/L" if cloro[0] else "Sin datos de calidad", styles['Normal']))
        
        doc.build(story)
        
        db.execute(text("""
            INSERT INTO reportes_generados (municipio_id, plantilla_id, periodo_inicio, periodo_fin, ruta_archivo)
            VALUES (:m, 1, CURRENT_DATE - 7, CURRENT_DATE, :r)
        """), {"m": mun_id[0], "r": filepath})
        db.commit()
        
    return {"estado": "exitoso", "archivo": filepath}
```

### 2. Crear `src/api/routers/reportes.py`
```python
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
```

### 3. Modificaciones existentes
* **`src/api/main.py`:** Importar y registrar `reportes.router`.
* **`docker-compose.yml` (Servicio `api`):** Añadir volumen `- ./reportes:/app/reportes` para persistir los PDFs. Reiniciar `docker compose up -d api`.

### 4. Validación
Hacer un POST al endpoint de generación, esperar 10s, hacer GET al historial. Verificar que el registro aparece en BD.