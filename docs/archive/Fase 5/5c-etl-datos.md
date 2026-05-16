# 📊 STEP 5C — ETL de Datos para NeuralForecast

## Objetivo
Crear la función que extrae datos de `resultados_simulacion`, los formatea al formato estricto de NeuralForecast (`unique_id | ds | y`), los normaliza y guarda como Parquet.

## Contexto Crítico
- NeuralForecast es INFLEXIBLE con los nombres de columna. `unique_id`, `ds`, `y`. punto.
- `ds` DEBE ser datetime SIN timezone. Si tiene `tzinfo`, falla silenciosamente.
- Se debe normalizar con MinMaxScaler por nodo para que las recalibraciones de demanda (Fase 3) no destruyan el modelo.
- Nodos con menos de 336 registros (14 días) se descartan. N-HiTS falla con pocos datos.
- El scaler se guarda junto con el modelo para usarlo en inferencia.

## Archivo a Crear/Modificar
`src/api/tasks/ai_tasks.py` — Crear el archivo con esta función como primera pieza.

## Código a Generar

```python
"""
BlueMetrics — Tareas de Inteligencia Artificial
Fase 5: N-HiTS (Predicción) + STUMPY (Anomalías)
"""
import os
import logging
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import numpy as np
from sklearn.preprocessing import MinMaxScaler
import joblib

from sqlalchemy import text
from src.core.database import SessionLocal
from src.core.config import settings

logger = logging.getLogger(__name__)

# Constantes
MIN_REGISTROS_POR_NODO = 336  # 14 días × 24 horas
RUTA_DATASET = "/app/ia/datasets/dataset_global.parquet"
RUTA_SCALER = "/app/ia/modelos/scaler_global.pkl"
DIRECTORIO_IA = "/app/ia"


def _preparar_dataset_global() -> dict:
    """
    ETL: Extrae datos de BD, formatea para NeuralForecast, normaliza, guarda.
    
    Returns:
        dict con claves: nodos_entrenados, nodos_descartados, total_registros
    """
    logger.info("🔄 Iniciando ETL de datos para IA...")
    
    # 1. Extraer datos de BD
    with SessionLocal() as db:
        rows = db.execute(text("""
            SELECT 
                nodo_id,
                timestamp,
                demanda
            FROM resultados_simulacion
            WHERE demanda IS NOT NULL AND demanda >= 0
            ORDER BY nodo_id, timestamp
        """)).fetchall()
    
    if not rows:
        raise ValueError("No hay datos en resultados_simulacion. Ejecutar siembra primero.")
    
    df_raw = pd.DataFrame(rows, columns=["nodo_id", "timestamp", "demanda"])
    logger.info(f"   Datos crudos: {len(df_raw):,} registros, {df_raw['nodo_id'].nunique()} nodos")
    
    # 2. Convertir timestamp y eliminar timezone (NeuralForecast lo requiere así)
    df_raw["timestamp"] = pd.to_datetime(df_raw["timestamp"], utc=True)
    df_raw["ds"] = df_raw["timestamp"].dt.tz_localize(None)
    
    # 3. Filtrar nodos con suficientes datos
    conteo_por_nodo = df_raw["nodo_id"].value_counts()
    nodos_validos = conteo_por_nodo[conteo_por_nodo >= MIN_REGISTROS_POR_NODO].index.tolist()
    nodos_descartados = conteo_por_nodo[conteo_por_nodo < MIN_REGISTROS_POR_NODO].index.tolist()
    
    df = df_raw[df_raw["nodo_id"].isin(nodos_validos)].copy()
    logger.info(f"   Nodos válidos (≥{MIN_REGISTROS_POR_NODO} reg): {len(nodos_validos)}")
    logger.info(f"   Nodos descartados: {len(nodos_descartados)}")
    
    # 4. Renombrar columnas al formato NeuralForecast
    df = df.rename(columns={"nodo_id": "unique_id", "demanda": "y"})
    
    # 5. Ordenar correctamente (NeuralForecast requiere esto)
    df = df.sort_values(["unique_id", "ds"]).reset_index(drop=True)
    
    # 6. Llenar huecos menores con forward fill
    df["y"] = df.groupby("unique_id")["y"].ffill()
    df["y"] = df.groupby("unique_id")["y"].bfill()
    
    # Eliminar nodos que aún tengan nulos después del fill
    df = df.dropna(subset=["y"])
    
    # 7. Normalizar con MinMaxScaler POR NODO
    # Esto es CRÍTICO para que las recalibraciones no destruyan el modelo
    scalers = {}
    dfs_normalizados = []
    
    for nodo_id, grupo in df.groupby("unique_id"):
        scaler = MinMaxScaler(feature_range=(0, 1))
        valores = grupo["y"].values.reshape(-1, 1)
        normalizados = scaler.fit_transform(valores).flatten()
        
        scalers[nodo_id] = scaler
        grupo_normalizado = grupo.copy()
        grupo_normalizado["y"] = normalizados
        dfs_normalizados.append(grupo_normalizado)
    
    df_final = pd.concat(dfs_normalizados, ignore_index=True)
    
    # 8. Asegurar formato final correcto
    df_final = df_final[["unique_id", "ds", "y"]].copy()
    df_final["ds"] = pd.to_datetime(df_final["ds"])
    df_final["y"] = df_final["y"].astype(float)
    
    # 9. Guardar dataset
    os.makedirs(os.path.dirname(RUTA_DATASET), exist_ok=True)
    df_final.to_parquet(RUTA_DATASET, index=False)
    logger.info(f"   Dataset guardado: {RUTA_DATASET}")
    logger.info(f"   Shape final: {df_final.shape}")
    
    # 10. Guardar scalers
    os.makedirs(os.path.dirname(RUTA_SCALER), exist_ok=True)
    joblib.dump(scalers, RUTA_SCALER)
    logger.info(f"   Scalers guardados: {RUTA_SCALER}")
    
    return {
        "nodos_entrenados": len(nodos_validos),
        "nodos_descartados": len(nodos_descartados),
        "total_registros": len(df_final),
        "ruta_dataset": RUTA_DATASET,
        "ruta_scaler": RUTA_SCALER,
    }
```

## Verificación

```bash
docker exec bm_app python -c "
import sys
sys.path.insert(0, '/app/src')
from src.api.tasks.ai_tasks import _preparar_dataset_global
resultado = _preparar_dataset_global()
print(resultado)
"
```

```bash
# Verificar el Parquet generado:
docker exec bm_app python -c "
import pandas as pd
df = pd.read_parquet('/app/ia/datasets/dataset_global.parquet')
print('Columnas:', df.columns.tolist())
print('Tipos:')
print(df.dtypes)
print('Shape:', df.shape)
print('Nodos únicos:', df['unique_id'].nunique())
print('Rango temporal:', df['ds'].min(), 'a', df['ds'].max())
print('Rango y:', df['y'].min(), 'a', df['y'].max())
print('Primeras 5 filas:')
print(df.head())
"
```

### Resultado Esperado
```
Columnas: ['unique_id', 'ds', 'y']
Tipos:
unique_id     object
ds           datetime64[ns]
y             float64
Shape: (XXX, 3)
Nodos únicos: YYY
Rango temporal: 2025-XX-XX a 2025-XX-XX
Rango y: 0.0 a 1.0
```

## ⚠️ Errores Comunes

| Error | Causa | Fix |
|-------|-------|-----|
| `ValueError: No hay datos` | results_simulacion vacía | Ejecutar paso 5A (siembra) primero |
| Columnas diferentes a 3 | No se renombraron correctamente | Verificar `rename(columns={...})` |
| `y` tiene valores > 1 | No se aplicó MinMaxScaler | Verificar que el scaler se aplicó |
| `ds` tiene timezone | No se hizo `tz_localize(None)` | Agregar la línea de eliminación de tz |
| Nodos válidos = 0 | Ninguno tiene 336 registros | Aumentar días de siembra o bajar MIN_REGISTROS |