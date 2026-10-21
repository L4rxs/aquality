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
from api.core.database import SessionLocal
from api.core.security import require_role

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/kpis", tags=["KPIs"])

# Rutas de modelos
RUTA_MODELO = "/app/ia/modelos/global_nhits"
RUTA_SCALER = "/app/ia/modelos/scaler_global.pkl"


class ResumenKpis(BaseModel):
    presion_promedio_48h: list[dict]
    ianc_por_sector: list[dict]
    alertas_severidad: list[dict]
    cloro_fuera_rango: list[dict]

@router.get("/resumen", response_model=ResumenKpis)
async def get_kpis_resumen(
    municipio_id: int = Query(1),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"]))
):
    """
    Stub para KPIs del Dashboard de Gerencia.
    Devuelve datos mock para la Fase 8C.
    """
    return ResumenKpis(
        presion_promedio_48h=[
            {"hora": "00:00", "presion": 38.5},
            {"hora": "04:00", "presion": 42.1},
            {"hora": "08:00", "presion": 25.4},
            {"hora": "12:00", "presion": 30.2},
            {"hora": "16:00", "presion": 35.8},
            {"hora": "20:00", "presion": 40.5},
        ],
        ianc_por_sector=[
            {"sector": "Centro", "ianc": 0.15},
            {"sector": "Norte", "ianc": 0.42},
            {"sector": "Sur", "ianc": 0.08},
            {"sector": "Oriente", "ianc": 0.25},
        ],
        alertas_severidad=[
            {"name": "Crítica", "value": 3, "fill": "#ef4444"},
            {"name": "Advertencia", "value": 12, "fill": "#f59e0b"},
            {"name": "Info", "value": 45, "fill": "#3b82f6"},
        ],
        cloro_fuera_rango=[
            {"dia": "Lun", "eventos": 2},
            {"dia": "Mar", "eventos": 5},
            {"dia": "Mie", "eventos": 0},
            {"dia": "Jue", "eventos": 1},
            {"dia": "Vie", "eventos": 8},
        ]
    )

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
    municipio_id: int = Query(1, ge=1),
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

    def llave_scaler(nodo_id: str) -> str:
        # Modelos nuevos: '<municipio>:<nodo>'; modelos previos: solo el nodo
        llave = f"{municipio_id}:{nodo_id}"
        return llave if llave in scalers else nodo_id
    
    # 3. Obtener últimas 48 horas de datos reales para los nodos solicitados
    with SessionLocal() as db:
        placeholders = ",".join([f":n{i}" for i in range(len(lista_nodos))])
        params = {f"n{i}": nodo for i, nodo in enumerate(lista_nodos)}
        params["m"] = municipio_id
        
        rows = db.execute(text(f"""
            SELECT nodo_id, timestamp, demanda
            FROM resultados_simulacion
            WHERE nodo_id IN ({placeholders})
              AND municipio_id = :m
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
    df_recientes["unique_id"] = df_recientes["unique_id"].map(llave_scaler)
    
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
    
    if "unique_id" not in prediccion_df.columns:
        prediccion_df = prediccion_df.reset_index()

    for nodo_id in lista_nodos:
        llave = llave_scaler(nodo_id)
        scaler = scalers.get(llave)
        if scaler is None:
            continue
        
        # Filtrar predicciones de este nodo
        preds_nodo = prediccion_df[prediccion_df["unique_id"] == llave].reset_index(drop=True)
        if preds_nodo.empty:
            continue
        
        nodos_encontrados.add(nodo_id)
        
        horas_prediccion = []
        for idx, row in preds_nodo.iterrows():
            # NeuralForecast sometimes outputs model names as column names, like 'NHITS'
            col_name = "NHITS" if "NHITS" in row else "NHiTS"
            valor_norm = float(row.get(col_name, 0.0))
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
