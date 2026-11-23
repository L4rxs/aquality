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
try:
    from sklearn.preprocessing import MinMaxScaler
    import joblib
    import stumpy
    from neuralforecast import NeuralForecast
    from neuralforecast.models import NHITS
except ImportError:
    MinMaxScaler = None
    joblib = None
    stumpy = None
    NeuralForecast = None
    NHITS = None

from sqlalchemy import text
from api.core.database import SessionLocal

from celery import shared_task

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


@shared_task(name="api.tasks.ai_tasks.entrenar_nhits")
def entrenar_nhits() -> str:
    """
    Entrena un modelo N-HiTS global para toda la red.
    
    Returns:
        str con resumen del entrenamiento
    """
    logger.info("🧠 Iniciando entrenamiento N-HiTS global...")
    
    # 1. Preparar dataset (ETL)
    info_etl = _preparar_dataset_global()
    
    # 2. Cargar dataset
    df = pd.read_parquet(info_etl["ruta_dataset"])
    logger.info(f"   Dataset cargado: {df.shape}")
    
    # 3. Configurar modelo N-HiTS
    modelo = NHITS(
        h=24,
        input_size=48,
        max_steps=1000,
        learning_rate=1e-3,
        scaler_type='standard',
    )
    
    # 4. Envolver en NeuralForecast
    nf = NeuralForecast(
        models=[modelo],
        freq='H',
    )
    
    # 5. Entrenar (UN SOLO fit para TODA la red)
    logger.info(f"   Entrenando {info_etl['nodos_entrenados']} nodos en paralelo...")
    nf.fit(df=df)
    logger.info("   ✅ Entrenamiento completado")
    
    # 6. Guardar modelo
    ruta_modelo = "/app/ia/modelos/global_nhits"
    import shutil
    if os.path.exists(ruta_modelo):
        shutil.rmtree(ruta_modelo)
    
    nf.save(ruta_modelo)
    logger.info(f"   Modelo guardado: {ruta_modelo}")
    
    # 7. Guardar metadatos del entrenamiento
    metadatos = {
        "fecha_entrenamiento": datetime.now(timezone.utc).isoformat(),
        "nodos_entrenados": info_etl["nodos_entrenados"],
        "nodos_descartados": info_etl["nodos_descartados"],
        "total_registros": info_etl["total_registros"],
        "h": 24,
        "input_size": 48,
        "max_steps": 1000,
        "ruta_dataset": info_etl["ruta_dataset"],
    }
    ruta_metadatos = "/app/ia/modelos/global_nhits/metadatos.json"
    import json
    with open(ruta_metadatos, "w") as f:
        json.dump(metadatos, f, indent=2)
    
    return (
        f"N-HiTS entrenado: {info_etl['nodos_entrenados']} nodos, "
        f"{info_etl['total_registros']:,} registros, "
        f"{info_etl['nodos_descartados']} descartados"
    )

def _clasificar_anomalia_stumpy(presion_actual: float, demanda_actual: float, delta_presion: float) -> dict:
    """
    Clasifica el tipo de anomalía basado en las señales.
    
    Returns:
        dict con tipo, severidad, descripcion, accion_sugerida
    """
    if presion_actual < 10:
        return {
            "tipo": "presion_baja",
            "severidad": "critical",
            "descripcion": f"Presión {presion_actual:.1f} mca — por debajo del mínimo normativo (10 mca). Posible fuga o bloqueo.",
            "accion_sugerida": "Verificar campo. Enviar cuadrilla si persiste más de 1 hora.",
        }
    elif delta_presion < -5:
        return {
            "tipo": "rotura_probable",
            "severidad": "critical",
            "descripcion": f"Caída de presión de {abs(delta_presion):.1f} mca en las últimas 24h. Patrón atípico vs historial.",
            "accion_sugerida": "Revisar operacion de valvulas cercanas. Verificar SCADA si disponible.",
        }
    elif demanda_actual == 0 and presion_actual > 20:
        return {
            "tipo": "demanda_anomala",
            "severidad": "warning",
            "descripcion": "Demanda cero con presión alta. Posible medidor dañado o cierre no registrado.",
            "accion_sugerida": "Verificar estado de conexion en campo.",
        }
    else:
        return {
            "tipo": "demanda_anomala",
            "severidad": "warning",
            "descripcion": f"Patrón de presión/demanda atípico vs los últimos 7 días (discordancia STUMPY alta).",
            "accion_sugerida": "Monitorear. Si persiste 3+ horas, escalar a ingeniero.",
        }

@shared_task(name="api.tasks.ai_tasks.detectar_anomalias_stumpy")
def detectar_anomalias_stumpy() -> str:
    """
    Detecta anomalías en presión usando Matrix Profile (STUMPY).
    Genera alertas en la tabla 'alertas' si encuentra discordancias.
    
    Returns:
        str con resumen de la detección
    """
    logger.info("🔍 Iniciando detección de anomalías STUMPY...")
    
    # 1. Extraer datos de los últimos 7 días
    with SessionLocal() as db:
        rows = db.execute(text("""
            SELECT 
                nodo_id,
                timestamp,
                presion,
                demanda
            FROM resultados_simulacion
            WHERE timestamp > NOW() - INTERVAL '7 days'
              AND presion IS NOT NULL
            ORDER BY nodo_id, timestamp
        """)).fetchall()
    
    if not rows:
        return "Sin datos para analizar (últimos 7 días vacíos)"
    
    df = pd.DataFrame(rows, columns=["nodo_id", "timestamp", "presion", "demanda"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    
    # 2. Obtener municipios para las alertas
    with SessionLocal() as db:
        nodo_municipio = {}
        mun_rows = db.execute(text("""
            SELECT n.id, n.municipio_id FROM nodos n
        """)).fetchall()
        for nodo_id, mun_id in mun_rows:
            nodo_municipio[nodo_id] = mun_id
    
    # 3. Analizar cada nodo
    nodos_analizados = 0
    anomalias_detectadas = 0
    m = 24  # Ventana de 24 horas
    
    for nodo_id, grupo in df.groupby("nodo_id"):
        if len(grupo) < m * 2:  # Necesita al menos 48 horas
            continue
        
        nodos_analizados += 1
        presion_serie = grupo["presion"].values.astype(float)
        
        # 4. Calcular Matrix Profile
        mp = stumpy.stump(presion_serie, m=m)
        
        # 5. El valor más alto es la discordancia (anomalía más grande)
        discord_idx = int(np.argmax(mp[:, 0]))
        anomaly_score = float(mp[discord_idx, 0])
        
        # 6. Umbral dinámico: percentil 95 del Matrix Profile
        umbral = float(np.percentile(mp[:, 0], 95))
        
        if anomaly_score > umbral:
            # 7. Obtener datos del punto anómalo
            idx_real = discord_idx + m - 1  # Ajustar índice al punto central de la ventana
            if idx_real >= len(grupo):
                idx_real = len(grupo) - 1
            
            presion_actual = float(grupo.iloc[idx_real]["presion"])
            demanda_actual = float(grupo.iloc[idx_real]["demanda"])
            timestamp_anomalia = grupo.iloc[idx_real]["timestamp"]
            
            # Calcular delta de presión (vs promedio del nodo)
            presion_promedio = float(grupo["presion"].mean())
            delta_presion = presion_actual - presion_promedio
            
            # 8. Clasificar anomalía
            info_anomalia = _clasificar_anomalia_stumpy(presion_actual, demanda_actual, delta_presion)
            
            # 9. Insertar alerta (solo si no existe una reciente para el mismo nodo)
            municipio_id = nodo_municipio.get(nodo_id)
            if not municipio_id:
                continue
            
            with SessionLocal() as db:
                # Verificar si ya hay una alerta reciente (última hora) para este nodo
                existente = db.execute(text("""
                    SELECT id FROM alertas 
                    WHERE nodo_id = :nodo 
                      AND tipo = :tipo 
                      AND atendida_en IS NULL
                      AND created_at > NOW() - INTERVAL '1 hour'
                """), {
                    "nodo": nodo_id,
                    "tipo": info_anomalia["tipo"],
                }).fetchone()
                
                if not existente:
                    db.execute(text("""
                        INSERT INTO alertas 
                        (municipio_id, nodo_id, tipo, severidad, descripcion, accion_sugerida)
                        VALUES (:mun, :nodo, :tipo, :sev, :desc, :accion)
                    """), {
                        "mun": municipio_id,
                        "nodo": nodo_id,
                        "tipo": info_anomalia["tipo"],
                        "sev": info_anomalia["severidad"],
                        "desc": info_anomalia["descripcion"],
                        "accion": info_anomalia["accion_sugerida"],
                    })
                    db.commit()
                    anomalias_detectadas += 1
                    logger.warning(
                        f"   ⚠️ Anomalía [{info_anomalia['tipo']}] en {nodo_id}: "
                        f"score={anomaly_score:.2f}, umbral={umbral:.2f}"
                    )
    
    resultado = f"STUMPY: {nodos_analizados} nodos analizados, {anomalias_detectadas} anomalías nuevas"
    logger.info(f"   {resultado}")
    return resultado
