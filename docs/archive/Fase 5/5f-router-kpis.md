# 📈 STEP 5F — Router de KPIs (Inferencia)

## Objetivo
Crear el endpoint REST que expone las predicciones de demanda de N-HiTS para que Grafana las consuma.

## Contexto Crítico
- El endpoint recibe una lista de nodos y retorna las predicciones de 24 horas para cada uno.
- Se carga el modelo GLOBAL una sola vez y se predice para todos los nodos solicitados.
- Los valores predichos vienen normalizados (0-1). Hay que des-normalizarlos usando el scaler guardado.
- El endpoint usa `require_role` como todos los demás routers (Fase 2).
- Se debe manejar el caso donde el modelo aún no ha sido entrenado.

## Archivo a Crear
`src/api/routers/kpis.py`

## Código a Generar

```python
"""
BlueMetrics — Router de KPIs e IA
Fase 5: Predicción de demanda con N-HiTS
"""
import os
import logging
from typing import Optional

import pandas as pd
import numpy as np
import joblib
from fastapi import APIRouter, Query, HTTPException, Depends
from pydantic import BaseModel

from sqlalchemy import text
from src.core.database import SessionLocal
from src.core.security import require_role

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/kpis", tags=["KPIs"])

# Rutas de modelos
RUTA_MODELO = "/app/ia/modelos/global_nhits"
RUTA_SCALER = "/app/ia/modelos/scaler_global.pkl"


class PrediccionHora(BaseModel):
    hora: int
    demanda_ls: float
    demanda_normalizada: float


class PrediccionNodo(BaseModel):
    nodo_id: str
    predicciones: list[PrediccionHora]


class RespuestaPrediccion(BaseModel):
    modelo_entrenado: bool
    fecha_entrenamiento: Optional[str] = None
    nodos_solicitados: int
    nodos_encontrados: int
    predicciones: list[PrediccionNodo]


@router.get("/prediccion_demanda", response_model=RespuestaPrediccion)
async def predecir_demanda(
    nodos: str = Query(..., description="Lista de nodos separados por coma, ej: J-105,J-110"),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
):
    """
    Predicción de demanda para los próximos 24 horas usando N-HiTS.
    
    Retorna las predicciones des-normalizadas (L/s reales) para cada nodo solicitado.
    """
    lista_nodos = [n.strip() for n in nodos.split(",") if n.strip()]
    
    # 1. Verificar que el modelo existe
    if not os.path.exists(RUTA_MODELO):
        return RespuestaPrediccion(
            modelo_entrenado=False,
            nodos_solicitados=len(lista_nodos),
            nodos_encontrados=0,
            predicciones=[],
        )
    
    # 2. Cargar scaler
    if not os.path.exists(RUTA_SCALER):
        raise HTTPException(
            status_code=500, 
            detail="Scaler no encontrado. Ejecutar entrenamiento primero."
        )
    
    scalers = joblib.load(RUTA_SCALER)
    
    # 3. Obtener últimas 48 horas de datos reales para los nodos solicitados
    with SessionLocal() as db:
        placeholders = ",".join([f":n{i}" for i in range(len(lista_nodos))])
        params = {f"n{i}": nodo for i, nodo in enumerate(lista_nodos)}
        
        rows = db.execute(text(f"""
            SELECT nodo_id, timestamp, demanda
            FROM resultados_simulacion
            WHERE nodo_id IN ({placeholders})
              AND timestamp > NOW() - INTERVAL '48 hours'
            ORDER BY nodo_id, timestamp
        """), params).fetchall()
    
    if not rows:
        raise HTTPException(
            status_code=404,
            detail=f"No hay datos recientes (48h) para los nodos: {nodos}"
        )
    
    df_recientes = pd.DataFrame(rows, columns=["unique_id", "ds", "y"])
    df_recientes["ds"] = pd.to_datetime(df_recientes["ds"], utc=True).dt.tz_localize(None)
    
    # 4. Normalizar datos recientes con el MISMO scaler
    dfs_norm = []
    for nodo_id, grupo in df_recientes.groupby("unique_id"):
        scaler = scalers.get(nodo_id)
        if scaler is None:
            continue
        valores_norm = scaler.transform(grupo["y"].values.reshape(-1, 1)).flatten()
        grupo_norm = grupo.copy()
        grupo_norm["y"] = valores_norm
        dfs_norm.append(grupo_norm)
    
    if not dfs_norm:
        raise HTTPException(
            status_code=404,
            detail="Ningún nodo solicitado tiene scaler entrenado."
        )
    
    df_input = pd.concat(dfs_norm, ignore_index=True)
    
    # 5. Cargar modelo y predecir
    from neuralforecast import NeuralForecast
    nf = NeuralForecast.load(RUTA_MODELO)
    
    prediccion_df = nf.predict(df=df_input)
    
    # 6. Des-normalizar predicciones y formatear respuesta
    predicciones_respuesta = []
    nodos_encontrados = set()
    
    for nodo_id in lista_nodos:
        scaler = scalers.get(nodo_id)
        if scaler is None:
            continue
        
        # Filtrar predicciones de este nodo
        preds_nodo = prediccion_df[prediccion_df["unique_id"] == nodo_id]
        if preds_nodo.empty:
            continue
        
        nodos_encontrados.add(nodo_id)
        
        horas_prediccion = []
        for idx, row in preds_nodo.iterrows():
            valor_norm = float(row["NHiTS"])
            # Des-normalizar
            valor_real = float(scaler.inverse_transform([[valor_norm]])[0][0])
            
            # Obtener la hora de la predicción
            hora = int(idx % 24) if hasattr(idx, '__mod__') else len(horas_prediccion)
            
            horas_prediccion.append(PrediccionHora(
                hora=hora,
                demanda_ls=round(max(0, valor_real), 4),
                demanda_normalizada=round(valor_norm, 6),
            ))
        
        predicciones_respuesta.append(PrediccionNodo(
            nodo_id=nodo_id,
            predicciones=horas_prediccion,
        ))
    
    # 7. Obtener fecha de entrenamiento
    fecha_ent = None
    ruta_meta = os.path.join(RUTA_MODELO, "metadatos.json")
    if os.path.exists(ruta_meta):
        import json
        with open(ruta_meta) as f:
            meta = json.load(f)
            fecha_ent = meta.get("fecha_entrenamiento")
    
    return RespuestaPrediccion(
        modelo_entrenado=True,
        fecha_entrenamiento=fecha_ent,
        nodos_solicitados=len(lista_nodos),
        nodos_encontrados=len(nodos_encontrados),
        predicciones=predicciones_respuesta,
    )
```

## Registro en Main

Modificar `src/api/main.py`:

```python
# Agregar import:
from src.api.routers import kpis

# Agregar al include_router (junto con los demás):
app.include_router(kpis.router, tags=["KPIs"])
```

## Ejecución y Verificación

```bash
# Obtener token primero:
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -d "username=admin&password=tu_password" | python -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# Probar endpoint (antes de entrenar — debe retornar modelo_entrenado: false):
curl -s "http://localhost:8000/api/v1/kpis/prediccion_demanda?nodos=J-105,J-110" \
  -H "Authorization: Bearer $TOKEN" | python -m json.tool

# Probar endpoint (después de entrenar — debe retornar predicciones):
curl -s "http://localhost:8000/api/v1/kpis/prediccion_demanda?nodos=J-105" \
  -H "Authorization: Bearer $TOKEN" | python -m json.tool
```

### Respuesta Esperada (con modelo entrenado)
```json
{
  "modelo_entrenado": true,
  "fecha_entrenamiento": "2025-06-15T14:30:00+00:00",
  "nodos_solicitados": 2,
  "nodos_encontrados": 1,
  "predicciones": [
    {
      "nodo_id": "J-105",
      "predicciones": [
        {"hora": 0, "demanda_ls": 8.2341, "demanda_normalizada": 0.4521},
        {"hora": 1, "demanda_ls": 7.8912, "demanda_normalizada": 0.4332},
        ...
        {"hora": 23, "demanda_ls": 9.1023, "demanda_normalizada": 0.4998}
      ]
    }
  ]
}
```

## ⚠️ Errores Comunes

| Error | Causa | Fix |
|-------|-------|-----|
| `modelo_entrenado: false` | No se ha ejecutado entrenamiento | Ejecutar paso 5D primero |
| `404: No hay datos recientes` | El nodo no tiene datos en últimas 48h | Verificar simulación horaria activa |
| `Ningún nodo tiene scaler` | Scalers no se guardaron en entrenamiento | Volver a ejecutar paso 5D |
| Valores negativos en `demanda_ls` | Scaler inverse transform da negativos | El `max(0, valor_real)` ya maneja esto |
| `500: Scaler no encontrado` | Ruta incorrecta o archivo eliminado | Verificar `/app/ia/modelos/scaler_global.pkl` |