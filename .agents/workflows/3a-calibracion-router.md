# Workflow: Fase 3A - Router de Calibración (Endpoints Upload + Historial)

## Trigger
`/run-3a`

## Contexto
Este workflow se ejecuta DESPUÉS del análisis previo (STEP 1 del orquestador).
Se asume que `00-analisis-fase3.md` existe.

Este workflow crea el endpoint de upload de CSV y el historial de calibraciones.

## Tareas de Código a Generar (OBLIGATORIO)

### 1. Crear `src/api/routers/calibration.py`
Generar archivo Python completo con:

```python
"""
Fase 3: Módulo de Calibración Automática
Endpoint para upload de CSV de facturación e inicio del pipeline.

Autor: BlueMetrics Team
Fecha: 2025-01-16
Versión: 1.0.0
"""

from fastapi import APIRouter, UploadFile, File, HTTPException, Depends, BackgroundTasks
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import text
import pandas as pd
import io
import os
from datetime import datetime

from api.core.database import get_db
from api.core.security import get_current_user, require_role
from api.core.config import MUNICIPIOS, INP_BACKUP_DIR, INP_ACTIVA_DIR

router = APIRouter(
    prefix="/api/v1/calibracion",
    tags=["Calibración"]
)


@router.post("/upload")
async def upload_csv_facturacion(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    municipio_codigo: str = "cerete",  # Default Cerete
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"]))
):
    """
    Upload CSV de facturación y disparar pipeline de calibración.
    
    Formato CSV requerido (UTF-8, separador coma):
    - conexion_id: Identificador único de conexión (ej: CRT-0001-A.3)
    - periodo_mes: Mes de facturación (1-12)
    - periodo_ano: Año de facturación (ej: 2025)
    - consumo_m3: Consumo en metros cúbicos (decimal, punto decimal)
    - latitud: Coordenada Y WGS84 (opcional, para asignación espacial)
    - longitud: Coordenada X WGS84 (opcional)
    
    Returns:
    - 201: Upload aceptado, tarea Celery iniciada
    - 400: Formato inválido o faltan columnas obligatorias
    - 401/403: Sin autorización
    """
    
    # 1. Validar archivo
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="Solo se aceptan archivos .csv")
    
    # 2. Leer contenido
    content = await file.read()
    
    try:
        df = pd.read_csv(io.BytesIO(content), encoding='utf-8')
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error leyendo CSV: {str(e)}")
    
    # 3. Validar columnas obligatorias
    required_cols = ['conexion_id', 'periodo_mes', 'periodo_ano', 'consumo_m3']
    missing_cols = [col for col in required_cols if col not in df.columns]
    
    if missing_cols:
        raise HTTPException(
            status_code=400, 
            detail=f"Faltan columnas obligatorias: {missing_cols}. "
                   f"Formato requerido: conexion_id, periodo_mes, periodo_ano, consumo_m3"
        )
    
    # 4. Validar municipio existe
    mun_row = db.execute(
        text("SELECT id, codigo FROM municipios WHERE codigo = :cod"),
        {"cod": municipio_codigo}
    ).fetchone()
    
    if not mun_row:
        raise HTTPException(status_code=404, detail=f"Municipio '{municipio_codigo}' no encontrado")
    
    municipio_id = mun_row[0]
    
    # 5. Guardar CSV temporalmente (para procesamiento asíncrono)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    temp_filename = f"facturacion_{municipio_codigo}_{timestamp}.csv"
    temp_path = f"/tmp/{temp_filename}"
    
    with open(temp_path, 'wb') as f:
        f.write(content)
    
    # 6. Disparar tarea Celery de calibración (background)
    from api.tasks.calibration import run_calibration_pipeline
    
    background_tasks.add_task(
        run_calibration_pipeline,
        temp_path=temp_path,
        municipio_id=municipio_id,
        municipio_codigo=municipio_codigo,
        usuario_id=current_user["id"]
    )
    
    return JSONResponse(
        status_code=201,
        content={
            "mensaje": "CSV recibido. Pipeline de calibración iniciado en background.",
            "archivo": file.filename,
            "registros": len(df),
            "municipio": municipio_codigo,
            "proximo_paso": "Monitorear con GET /calibracion/historial",
            "nota": "La calibración tarda ~5-10 minutos dependiendo del tamaño del CSV"
        }
    )


@router.get("/historial")
async def obtener_historial_calibraciones(
    municipio_codigo: str = "cerete",
    limite: int = 10,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Obtener historial de calibraciones realizadas.
    
    Args:
    - municipio_codigo: Código del municipio (default: cerete)
    - límite: Máximo registros a retornar (default: 10)
    
    Returns:
    - Lista de calibraciones con MAE y estado
    """
    
    query = text("""
        SELECT 
            c.id,
            c.municipio_id,
            c.periodo_mes,
            c.periodo_ano,
            c.nodos_ajustados,
            c.mae_antes,
            c.mae_despues,
            c.estado,
            c.ejecutado_por,
            c.creado_en
        FROM calibraciones c
        JOIN municipios m ON c.municipio_id = m.id
        WHERE m.codigo = :codigo
        ORDER BY c.creado_en DESC
        LIMIT :limite
    """)
    
    resultados = db.execute(query, {
        "codigo": municipio_codigo,
        "limite": limite
    }).fetchall()
    
    calibraciones = []
    for row in resultados:
        calibraciones.append({
            "id": row[0],
            "municipio_id": row[1],
            "periodo": f"{row[2]}/{row[3]}",
            "nodos_ajustados": row[4],
            "mae_antes": float(row[5]) if row[5] else None,
            "mae_despues": float(row[6]) if row[6] else None,
            "mejora_maes": f"{((row[5]-row[6])/row[5]*100):.1f}%" if row[5] and row[6] else None,
            "estado": row[7],
            "ejecutado_por": row[8],
            "fecha": row[9].isoformat() if row[9] else None
        })
    
    return {
        "municipio": municipio_codigo,
        "total": len(calibraciones),
        "calibraciones": calibraciones
    }


@router.get("/historial/{calibracion_id}")
async def detalle_calibracion(
    calibracion_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Obtener detalle completo de una calibración específica.
    Incluye MAE antes/despues y lista de nodos ajustados.
    """
    
    # Obtener calibración
    cal = db.execute(text("""
        SELECT * FROM calibraciones WHERE id = :id
    """), {"id": calibracion_id}).fetchone()
    
    if not cal:
        raise HTTPException(status_code=404, detail="Calibración no encontrada")
    
    # Obtener nodos ajustados en esta calibración
    nodos = db.execute(text("""
        SELECT 
            na.nodo_id,
            n.tipo,
            na.demanda_antes,
            na.demanda_despues,
            na.factor_aplicado,
            na.presion_media_antes,
            na.presion_media_despues
        FROM nodos_ajustados na
        JOIN nodos n ON na.nodo_id = n.id
        WHERE na.calibracion_id = :cal_id
        ORDER BY abs(na.demanda_despues - na.demanda_antes) DESC
        LIMIT 20
    """), {"cal_id": calibracion_id}).fetchall()
    
    return {
        "id": cal.id,
        "periodo": f"{cal.periodo_mes}/{cal.periodo_ano}",
        "estado": cal.estado,
        "metricas": {
            "mae_antes": float(cal.mae_antes) if cal.mae_antes else None,
            "mae_despues": float(cal.mae_despues) if cal.mae_despues else None,
            "nodos_ajustados": cal.nodos_ajustados,
            "factor_promedio": float(cal.factor_promedio) if cal.factor_promedio else None
        },
        "top_nodos_cambiados": [
            {
                "nodo_id": row[0],
                "tipo": row[1],
                "demanda_antes_lps": float(row[2]),
                "demanda_despues_lps": float(row[3]),
                "cambio_percentual": f"{((row[3]-row[2])/row[2]*100):+.1f}%",
                "presion_antes_mca": float(row[5]) if row[5] else None,
                "presion_despues_mca": float(row[6]) if row[6] else None
            }
            for row in nodos
        ],
        "archivo_inp_backup": cal.archivo_inp_anterior,
        "ejecutado_en": cal.creado_en.isoformat() if cal.creado_en else None
    }
```

### 2. Registrar en `main.py`
Agregar al inicio del archivo (con los otros imports):

```python
# Importar nuevo router (al inicio del archivo, con los otros imports)
from api.routers import calibration  # <-- AGREGAR ESTO
```

Dentro de la función que crea la app (antes de `return app`):

```python
app.include_router(calibration.router, tags=["Calibración"])  # <-- AGREGAR ESTO
```

### 3. Validar
Ejecutar los siguientes comandos para confirmar que los routers están levantados y respondiendo:

```bash
# Reconstruir contenedor API
docker compose build api && docker compose up -d app
docker compose logs -f app --tail 30  # Verificar que arranca sin errores

# Test endpoint upload (sin archivo aún, solo ver que existe)
curl -s http://localhost:8000/docs | grep -i "calibracion"
# Debe aparecer tag "Calibración" en Swagger

# Test historial (vacío inicialmente)
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -d "username=admin&password=CambiaEstaContrasena2025!" | jq -r '.access_token')

curl -s http://localhost:8000/api/v1/calibracion/historial \
  -H "Authorization: Bearer $TOKEN" | jq
# Debe retornar: {"municipio":"cerete", "total":0, "calibraciones":[]}
```

## Output Esperado
* **Archivos creados:** `src/api/routers/calibration.py`, `src/api/routers/alertas.py`
* **Archivos modificados:** `src/api/main.py`
* **Error esperado si:** Falla la compilación o los imports no resuelven.
```