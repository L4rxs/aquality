# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Aquality — Router de KPIs e IA
Fase 5: Predicción de demanda con N-HiTS
"""
import os
import logging
from typing import Optional

import pandas as pd
import numpy as np
from fastapi import APIRouter, Query, HTTPException, Depends
from pydantic import BaseModel

from sqlalchemy import text
from api.core.database import SessionLocal
from api.core.security import require_role
from api.services import telemetria_ia

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/kpis", tags=["KPIs"])

# Rutas de modelos
RUTA_MODELO = "/app/ia/modelos/global_nhits"
RUTA_SCALER = "/app/ia/modelos/scaler_global.pkl"


# F5: se retiró GET /kpis/resumen, que devolvía cifras de ejemplo fijas
# (presión, IANC, alertas, cloro) y no lo usaba nadie.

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
    # F5: el pronóstico solo usa telemetría real de caudal
    sin_telemetria: bool = False
    mensaje: Optional[str] = None


@router.get("/prediccion_demanda", response_model=RespuestaPrediccion)
async def predecir_demanda(
    nodos: str = Query(..., description="Lista de nodos separados por coma, ej: J-105,J-110"),
    red_id: Optional[int] = Query(None, description="Red de los sensores de caudal"),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
):
    """
    Predicción de demanda para los próximos 24 horas usando N-HiTS.
    
    Retorna las predicciones des-normalizadas (L/s reales) para cada nodo solicitado.
    """
    lista_nodos = [n.strip() for n in nodos.split(",") if n.strip()]

    # F5: sin telemetría de caudal suficiente no hay pronóstico (antes se
    # "pronosticaba" la demanda simulada por el propio modelo).
    with SessionLocal() as db:
        estado = telemetria_ia.estado_telemetria(db, red_id)["pronostico"] if red_id is not None else None
    if estado is None or not estado["disponible"]:
        return RespuestaPrediccion(
            modelo_entrenado=os.path.exists(RUTA_MODELO),
            nodos_solicitados=len(lista_nodos),
            nodos_encontrados=0,
            predicciones=[],
            sin_telemetria=True,
            mensaje=(estado or {}).get("mensaje") or telemetria_ia.MENSAJE_SIN_SENSORES_PRONOSTICO,
        )
    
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
    
    # La imagen `api` no trae las librerías de IA (van en el worker del perfil
    # `ml`, F1). Sin ellas no se puede servir la predicción: se dice tal cual.
    try:
        import joblib
        from neuralforecast import NeuralForecast
    except ImportError:
        raise HTTPException(
            status_code=503,
            detail="La predicción N-HiTS no está instalada en este despliegue (requiere el perfil ml).",
        )

    scalers = joblib.load(RUTA_SCALER)
    
    # 3. Últimas 48 horas de caudal MEDIDO de los sensores solicitados. La
    # serie de cada sensor se identifica como "red_id:nodo_id", igual que en
    # el entrenamiento (api.tasks.ai_tasks).
    with SessionLocal() as db:
        series = telemetria_ia.series_horarias(db, red_id, "caudal", 2)
    rows = [(f"{red_id}:{n}", ts, v) for n in lista_nodos for ts, v in series.get(n, [])]

    if not rows:
        raise HTTPException(
            status_code=404,
            detail=f"No hay caudal medido en las últimas 48 h para los nodos: {nodos}"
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
    nf = NeuralForecast.load(RUTA_MODELO)
    
    prediccion_df = nf.predict(df=df_input)
    
    # 6. Des-normalizar predicciones y formatear respuesta
    predicciones_respuesta = []
    nodos_encontrados = set()
    
    for nodo_id in lista_nodos:
        clave = f"{red_id}:{nodo_id}"
        scaler = scalers.get(clave)
        if scaler is None:
            continue

        # Filtrar predicciones de este sensor
        preds_nodo = prediccion_df[prediccion_df["unique_id"] == clave]
        if preds_nodo.empty:
            continue
        
        nodos_encontrados.add(nodo_id)
        
        horas_prediccion = []
        for idx, row in preds_nodo.iterrows():
            # NeuralForecast sometimes outputs model names as column names, like 'NHITS'
            col_name = "NHITS" if "NHITS" in row else "NHiTS"
            if row.get(col_name) is None:
                continue  # sin valor del modelo: no se rellena con 0
            valor_norm = float(row[col_name])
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
