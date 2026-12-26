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

import hashlib

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.services import documentos

router = APIRouter(prefix="/api/v1/reportes", tags=["Reportes regulatorios"])

# El ingeniero prepara el reporte del piloto; gerencia lo revisa.
ROLES_REPORTES = ["admin", "gerencia", "ingeniero"]


@router.post("/semanal")
def trigger_reporte_semanal(
    red_codigo: str = Query(..., description="Código de la red hidráulica"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_REPORTES)),
):
    mun = db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": red_codigo}).fetchone()
    if not mun:
        raise HTTPException(404, "Red hidráulica no encontrada")

    from core.tracked_task import enqueue

    task_id = enqueue(
        db,
        "api.tasks.report_tasks.generar_pdf_semanal",
        kind="reporte_pdf",
        reference_id=mun[0],
        network_id=mun[0],
        args=[red_codigo],
    )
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
    row = db.execute(
        text("""
        SELECT rg.file_path AS ruta_archivo, rg.network_id AS red_id, rg.sha256 AS sha256_hash, m.code AS codigo,
               rg.period_end AS periodo_fin, rg.public_id AS id_visible
        FROM generated_reports rg JOIN networks m ON m.id = rg.network_id WHERE rg.id = :id
    """),
        {"id": reporte_id},
    ).fetchone()
    if not row or not row[0]:
        raise HTTPException(404, "Reporte no encontrado o aún procesando")

    # F11: referencia al almacén de objetos; una fila anterior a F11 solo vale si su ruta
    # está dentro de la carpeta de reportes (se traduce a una clave ``reportes/…``)
    ref = str(row[0])
    if not documentos.es_ref(ref) and not (documentos.clave_de(ref) or "").startswith("reportes/"):
        raise HTTPException(403, "Ruta de archivo inválida")
    # F13: la fila ya pasó por la RLS (solo reportes de redes visibles para el usuario)
    try:
        contenido = documentos.leer(ref)
    except documentos.DocumentoNoEncontrado:
        raise HTTPException(404, "El archivo del reporte no está disponible") from None
    sha = hashlib.sha256(contenido).hexdigest()
    if row[2] and sha != row[2]:
        raise HTTPException(409, "El archivo no coincide con la huella SHA-256 registrada; no se entrega")
    nombre = f"reporte_regulatorio_{row[3]}_{row[5]}.pdf"
    return Response(
        contenido,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"', "X-Content-SHA256": sha},
    )


@router.get("/historial")
def historial_reportes(
    red_codigo: str = Query(None, description="Código de la red hidráulica"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_REPORTES)),
):
    filtro = "WHERE m.code = :c" if red_codigo else ""
    res = db.execute(
        text(f"""
        SELECT rg.id, m.name AS nombre, m.code AS codigo, rg.period_start AS periodo_inicio, rg.period_end AS periodo_fin, rg.generated_at AS generado_en,
               rg.status AS estado, rg.sha256 AS sha256_hash, rg.indicators_snapshot AS indicadores_snapshot, df.id, df.status AS estado, df.signature_hash AS huella_firma
        FROM generated_reports rg JOIN networks m ON rg.network_id = m.id
        LEFT JOIN LATERAL (
            SELECT id, status, signature_hash FROM signed_documents
            WHERE type = 'reporte_regulatorio' AND reference_id = rg.id AND status <> 'anulado'
            ORDER BY id DESC LIMIT 1
        ) df ON TRUE
        {filtro}
        ORDER BY rg.generated_at DESC LIMIT {10 if red_codigo else 20}
    """),
        {"c": red_codigo} if red_codigo else {},
    ).fetchall()
    return {
        "total": len(res),
        "datos": [
            {
                "id": r[0],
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
