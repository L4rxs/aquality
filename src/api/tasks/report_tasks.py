"""
Fase 6C: Tarea Celery para generar PDFs SSPD.
"""
import os
import logging
from datetime import datetime, date
from sqlalchemy import text
from api.core.database import SessionLocal
import hashlib
from celery import shared_task

logger = logging.getLogger(__name__)

@shared_task(name="api.tasks.report_tasks.generar_pdf_semanal", queue="general")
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
        if not mun_id: 
            logger.error(f"[REPORTE] No se encontró el municipio {municipio_codigo}")
            return {"error": "Municipio no encontrado"}
        
        story.append(Paragraph(f"Reporte Semanal SSPD - {mun_id[1]}", styles['Title']))
        story.append(Spacer(1, 12))
        
        # Balance Hídrico
        ianc = db.execute(text("""
            SELECT AVG(ianc_pct) 
            FROM balance_hidrico 
            WHERE municipio_id=:m AND timestamp > NOW() - INTERVAL '7 days'
        """), {"m": mun_id[0]}).fetchone()
        
        ianc_val = float(ianc[0]) if ianc and ianc[0] is not None else 0.0
        story.append(Paragraph(f"<b>IANC Promedio (7 días):</b> {ianc_val:.1f}%", styles['Normal']))
        story.append(Spacer(1, 10))
        
        # Calidad de Agua
        cloro = db.execute(text("""
            SELECT AVG(cloro_residual) 
            FROM resultados_calidad 
            WHERE municipio_id=:m AND timestamp > NOW() - INTERVAL '7 days'
        """), {"m": mun_id[0]}).fetchone()
        
        cloro_val = float(cloro[0]) if cloro and cloro[0] is not None else None
        cloro_text = f"{cloro_val:.2f} mg/L" if cloro_val is not None else "Sin datos de calidad"
        story.append(Paragraph(f"<b>Cloro Residual Promedio:</b> {cloro_text}", styles['Normal']))
        
        doc.build(story)
        
        # Calcular SHA-256 del archivo
        sha256_hash = hashlib.sha256()
        with open(filepath, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                sha256_hash.update(chunk)
        file_hash = sha256_hash.hexdigest()
        
        # Guardar en reportes_generados con estado inmutable
        db.execute(text("""
            INSERT INTO reportes_generados (municipio_id, plantilla_id, periodo_inicio, periodo_fin, ruta_archivo, sha256_hash, estado)
            VALUES (:m, 1, CURRENT_DATE - 7, CURRENT_DATE, :r, :hash, 'bloqueado')
        """), {"m": mun_id[0], "r": filepath, "hash": file_hash})
        db.commit()
        
    logger.info(f"[REPORTE] Reporte PDF generado exitosamente para {municipio_codigo} en {filepath}")
    return {"estado": "exitoso", "archivo": filepath}
