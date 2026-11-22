import os
import shutil
import logging
import uuid
import re
from datetime import datetime
from typing import Optional
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, File, UploadFile, Form
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.deps import get_db
from api.core.security import get_current_user, require_role
from src.core.config import ROOT_DIR

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/redes", tags=["Redes"])

@router.post("/upload-inp", response_class=JSONResponse, status_code=202, summary="Sube un archivo .inp para añadir una red")
async def upload_inp(
    nombre_red: str = Form(...),
    codigo_red: Optional[str] = Form(None),
    departamento: Optional[str] = Form(None),
    poblacion: Optional[int] = Form(None),
    activar_ia: bool = Form(False),
    reemplazar: bool = Form(False),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
):
    """
    Sube un archivo .inp, crea o actualiza el municipio, y lanza el pipeline de importación en Celery.
    """
    # 1. Validar extensión .inp
    if not (file.filename or "").lower().endswith(".inp"):
        raise HTTPException(status_code=400, detail="Solo se aceptan archivos con extensión .inp")

    # 2. Leer contenido en memoria y validar que no esté vacío
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="El archivo .inp está vacío")

    # Limit file size (50 MB)
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="El archivo .inp supera el límite de 50 MB")

    content_str = content.decode('utf-8', errors='ignore').upper()
    
    # Validar secciones mínimas EPANET
    if "[JUNCTIONS]" not in content_str or "[PIPES]" not in content_str:
        raise HTTPException(status_code=400, detail="El archivo .inp no tiene las secciones mínimas ([JUNCTIONS] y [PIPES])")

    # Normalizar codigo_red
    if not codigo_red:
        codigo_red = re.sub(r'[^a-zA-Z0-9_]', '_', nombre_red.lower())
    else:
        codigo_red = codigo_red.lower().strip()

    # Rechazar path traversal
    if any(c in codigo_red for c in ['/', '\\', '..']):
        raise HTTPException(status_code=400, detail="El código de la red contiene caracteres inválidos para rutas")

    if not re.match(r"^[a-z0-9_]+$", codigo_red):
        raise HTTPException(status_code=400, detail="El código de la red solo puede contener letras minúsculas, números y guiones bajos")
        
    if len(codigo_red) < 2 or len(codigo_red) > 50:
        raise HTTPException(status_code=400, detail="La longitud del código de la red debe estar entre 2 y 50 caracteres")

    # Verificar si ya existe
    mun_row = db.execute(
        text("SELECT id FROM municipios WHERE codigo = :cod"),
        {"cod": codigo_red},
    ).fetchone()

    municipio_id = mun_row[0] if mun_row else None

    if municipio_id and not reemplazar:
        raise HTTPException(status_code=409, detail=f"Ya existe una red con el código '{codigo_red}'. Confirme el reemplazo para sobrescribir.")

    # Crear carpeta epanet/modelos/<codigo_red>/
    target_dir = ROOT_DIR / 'epanet' / 'modelos' / codigo_red
    os.makedirs(target_dir, exist_ok=True)
    target_path = target_dir / 'red_activa.inp'

    # Backup si existe y se reemplaza
    if municipio_id and reemplazar and target_path.exists():
        backup_dir = target_dir / 'backups'
        os.makedirs(backup_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = backup_dir / f'red_activa_{timestamp}.inp'
        shutil.copy2(target_path, backup_path)
        logger.info(f"Backup creado: {backup_path}")

    # Guardar archivo red_activa.inp
    with open(target_path, "wb") as f:
        f.write(content)

    # Actualizar o Crear registro en municipios
    if municipio_id:
        db.execute(
            text("""
                UPDATE municipios 
                SET nombre = :nombre, departamento = :depto, poblacion = :pob, activo = TRUE
                WHERE id = :id
            """),
            {"nombre": nombre_red, "depto": departamento, "pob": poblacion, "id": municipio_id}
        )
        db.commit()
    else:
        result = db.execute(
            text("""
                INSERT INTO municipios (codigo, nombre, departamento, poblacion, activo)
                VALUES (:codigo, :nombre, :depto, :pob, TRUE)
                RETURNING id
            """),
            {"codigo": codigo_red, "nombre": nombre_red, "depto": departamento, "pob": poblacion}
        )
        municipio_id = result.scalar()
        db.commit()

    # Lanzar pipeline en Celery
    from core.celery_app import celery_app
    
    task = celery_app.send_task(
        "api.tasks.redes_tasks.run_red_upload_pipeline",
        kwargs={
            "inp_path": str(target_path),
            "municipio_id": municipio_id,
            "municipio_codigo": codigo_red,
            "activar_ia": activar_ia,
            "usuario_id": current_user["id"],
        },
        queue="simulacion_interactiva"
    )
    
    db.execute(text("""
        INSERT INTO tareas_async (id, tipo_tarea, referencia_id, municipio_id, estado)
        VALUES (:id, 'upload_red', :ref, :mun, 'PENDING')
    """), {"id": task.id, "ref": municipio_id, "mun": municipio_id})
    db.commit()

    logger.info(f"Pipeline upload_red encolado: task_id={task.id} municipio={codigo_red}")

    return JSONResponse(
        status_code=202,
        content={
            "mensaje": "Archivo recibido. Pipeline de carga y simulación iniciado.",
            "archivo": file.filename,
            "codigo_red": codigo_red,
            "task_id": task.id,
            "status_url": f"/api/v1/tareas/{task.id}"
        },
    )
