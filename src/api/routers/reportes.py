# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Reportes regulatorios (IANC + calidad del agua) — Semana 4.

- Generación asíncrona en Celery (cola general) y seguimiento en tareas_async.
- Historial con estado, SHA-256 e indicadores reales del periodo
  (indicadores_snapshot): un indicador sin registros es null, nunca 0.
- Descarga solo dentro de REPORTES_DIR y con verificación de integridad: si el
  archivo ya no coincide con el SHA-256 registrado, no se entrega.
"""

import hashlib
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.tasks.report_tasks import reportes_dir

router = APIRouter(prefix="/api/v1/reportes", tags=["Reportes regulatorios"])

# El ingeniero prepara el reporte del piloto; gerencia lo revisa.
ROLES_REPORTES = ["admin", "gerencia", "ingeniero"]


@router.post("/semanal")
def trigger_reporte_semanal(
    municipio: str = Query(..., description="Código de la red hidráulica"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_REPORTES)),
):
    mun = db.execute(text("SELECT id FROM municipios WHERE codigo = :c"), {"c": municipio}).fetchone()
    if not mun:
        raise HTTPException(404, "Red hidráulica no encontrada")

    from core.tareas import encolar

    task_id = encolar(
        db,
        "api.tasks.report_tasks.generar_pdf_semanal",
        tipo="reporte_pdf",
        referencia_id=mun[0],
        municipio_id=mun[0],
        args=[municipio],
    )
    return JSONResponse(
        status_code=202,
        content={
            "mensaje": f"Generando el reporte de {municipio}.",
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
    row = db.execute(
        text("""
        SELECT rg.ruta_archivo, rg.municipio_id, rg.sha256_hash, m.codigo, rg.periodo_fin
        FROM reportes_generados rg JOIN municipios m ON m.id = rg.municipio_id WHERE rg.id = :id
    """),
        {"id": reporte_id},
    ).fetchone()
    if not row or not row[0]:
        raise HTTPException(404, "Reporte no encontrado o aún procesando")

    ruta = Path(str(row[0])).resolve()
    if not ruta.is_relative_to(reportes_dir()):
        raise HTTPException(403, "Ruta de archivo inválida")
    user_municipio = current_user.get("municipio_id")
    if user_municipio and row[1] != user_municipio:
        raise HTTPException(403, "No tiene permisos para descargar reportes de esta red")
    if not ruta.is_file():
        raise HTTPException(404, "El archivo del reporte no está disponible en el servidor")
    sha = hashlib.sha256(ruta.read_bytes()).hexdigest()
    if row[2] and sha != row[2]:
        raise HTTPException(409, "El archivo no coincide con la huella SHA-256 registrada; no se entrega")
    return FileResponse(
        str(ruta),
        media_type="application/pdf",
        filename=f"reporte_regulatorio_{row[3]}_{row[4]}.pdf",
        headers={"X-Content-SHA256": sha},
    )


@router.get("/historial")
def historial_reportes(
    municipio: str = Query(None, description="Código de la red hidráulica"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_REPORTES)),
):
    filtro = "WHERE m.codigo = :c" if municipio else ""
    res = db.execute(
        text(f"""
        SELECT rg.id, m.nombre, m.codigo, rg.periodo_inicio, rg.periodo_fin, rg.generado_en,
               rg.estado, rg.sha256_hash, rg.indicadores_snapshot, df.id, df.estado, df.huella_firma
        FROM reportes_generados rg JOIN municipios m ON rg.municipio_id = m.id
        LEFT JOIN LATERAL (
            SELECT id, estado, huella_firma FROM documentos_firmados
            WHERE tipo = 'reporte_regulatorio' AND referencia_id = rg.id AND estado <> 'anulado'
            ORDER BY id DESC LIMIT 1
        ) df ON TRUE
        {filtro}
        ORDER BY rg.generado_en DESC LIMIT {10 if municipio else 20}
    """),
        {"c": municipio} if municipio else {},
    ).fetchall()
    return {
        "total": len(res),
        "datos": [
            {
                "id": r[0],
                "municipio": r[1],
                "red": r[1],
                "red_codigo": r[2],
                "periodo": f"{r[3]} a {r[4]}",
                "periodo_inicio": str(r[3]),
                "periodo_fin": str(r[4]),
                "generado": r[5].isoformat(),
                "estado": r[6],
                "sha256": r[7],
                "indicadores": r[8],
                # F27: documento firmable del reporte (None en reportes anteriores a F27)
                "firma": {"documento_id": r[9], "estado": r[10], "huella_firma": r[11]} if r[9] else None,
            }
            for r in res
        ],
    }
