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
# Imports independientes: si neuralforecast no carga (p.ej. choque pyarrow/numpy)
# STUMPY debe seguir funcionando, y viceversa.
try:
    from sklearn.preprocessing import MinMaxScaler
    import joblib
except ImportError:
    MinMaxScaler = None
    joblib = None
try:
    import stumpy
except ImportError:
    stumpy = None
try:
    from neuralforecast import NeuralForecast
    from neuralforecast.models import NHITS
except ImportError as exc:
    logging.getLogger(__name__).warning(f"neuralforecast no disponible: {exc}")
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
RUTA_MODELO = "/app/ia/modelos/global_nhits"
DIRECTORIO_IA = "/app/ia"
HORIZONTE_H = 24
INPUT_SIZE = 48


def _serie_id(municipio_id, nodo_id):
    """unique_id de NeuralForecast / llave de scaler: '<municipio_id>:<nodo_id>'."""
    if isinstance(nodo_id, pd.Series):
        return municipio_id.astype(str) + ":" + nodo_id.astype(str)
    return f"{municipio_id}:{nodo_id}"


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
                municipio_id,
                nodo_id,
                timestamp,
                demanda
            FROM resultados_simulacion
            WHERE demanda IS NOT NULL AND demanda >= 0
            ORDER BY municipio_id, nodo_id, timestamp
        """)).fetchall()
    
    if not rows:
        raise ValueError("No hay datos en resultados_simulacion. Ejecutar siembra primero.")
    
    df_raw = pd.DataFrame(rows, columns=["municipio_id", "nodo_id", "timestamp", "demanda"])
    # Serie por (municipio, nodo): redes distintas pueden repetir IDs EPANET
    df_raw["nodo_id"] = _serie_id(df_raw["municipio_id"], df_raw["nodo_id"])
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


@shared_task(queue='general')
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
        h=HORIZONTE_H,
        input_size=INPUT_SIZE,
        max_steps=1000,
        learning_rate=1e-3,
        scaler_type='standard',
    )
    
    # 4. Envolver en NeuralForecast
    nf = NeuralForecast(
        models=[modelo],
        freq='H',
    )
    
    # 5. Entrenar (UN SOLO fit para TODA la red) reservando las últimas
    #    HORIZONTE_H horas de cada serie para medir el error real (MAPE).
    df = df.sort_values(["unique_id", "ds"]).reset_index(drop=True)
    es_validacion = df.groupby("unique_id").cumcount(ascending=False) < HORIZONTE_H
    df_train, df_val = df[~es_validacion], df[es_validacion]

    logger.info(f"   Entrenando {info_etl['nodos_entrenados']} nodos en paralelo...")
    nf.fit(df=df_train)
    logger.info("   ✅ Entrenamiento completado")

    mape_val = _calcular_mape_validacion(nf, df_train, df_val)
    logger.info(f"   MAPE validación ({HORIZONTE_H}h): {mape_val}")

    # 6. Guardar modelo
    import shutil
    if os.path.exists(RUTA_MODELO):
        shutil.rmtree(RUTA_MODELO)

    nf.save(RUTA_MODELO)
    logger.info(f"   Modelo guardado: {RUTA_MODELO}")

    # 7. Guardar metadatos del entrenamiento (overview lee mape_val/version)
    fecha = datetime.now(timezone.utc)
    metadatos = {
        "fecha_entrenamiento": fecha.isoformat(),
        "version": f"N-HiTS {fecha:%Y-%m-%d %H:%M} UTC",
        "nodos_entrenados": info_etl["nodos_entrenados"],
        "nodos_descartados": info_etl["nodos_descartados"],
        "total_registros": info_etl["total_registros"],
        "h": HORIZONTE_H,
        "input_size": INPUT_SIZE,
        "max_steps": 1000,
        "ruta_dataset": info_etl["ruta_dataset"],
    }
    if mape_val is not None:
        metadatos["mape_val"] = mape_val
    import json
    with open(os.path.join(RUTA_MODELO, "metadatos.json"), "w") as f:
        json.dump(metadatos, f, indent=2)

    # 8. Predicción inmediata con el modelo nuevo (alimenta el pronóstico)
    resumen_pred = predecir_demanda_nhits()

    return (
        f"N-HiTS entrenado: {info_etl['nodos_entrenados']} nodos, "
        f"{info_etl['total_registros']:,} registros, "
        f"{info_etl['nodos_descartados']} descartados, MAPE={mape_val}. {resumen_pred}"
    )


def _columna_prediccion(pred_df: pd.DataFrame) -> str:
    """NeuralForecast nombra la columna como el modelo ('NHITS' según versión)."""
    for col in ("NHITS", "NHiTS"):
        if col in pred_df.columns:
            return col
    return [c for c in pred_df.columns if c not in ("unique_id", "ds")][0]


def _calcular_mape_validacion(nf, df_train: pd.DataFrame, df_val: pd.DataFrame):
    """MAPE (%) en unidades reales sobre la ventana reservada; None si no aplica."""
    if df_val.empty:
        return None
    pred = nf.predict(df=df_train)
    if "unique_id" not in pred.columns:
        pred = pred.reset_index()
    col = _columna_prediccion(pred)

    scalers = joblib.load(RUTA_SCALER)
    unido = df_val.merge(pred[["unique_id", "ds", col]], on=["unique_id", "ds"], how="inner")
    errores = []
    for uid, grupo in unido.groupby("unique_id"):
        scaler = scalers.get(uid)
        if scaler is None:
            continue
        real = scaler.inverse_transform(grupo[["y"]].values).flatten()
        prev = scaler.inverse_transform(grupo[[col]].values).flatten()
        mascara = np.abs(real) > 1e-6  # MAPE indefinido con demanda 0
        if mascara.any():
            errores.append(np.abs((real[mascara] - prev[mascara]) / real[mascara]))
    if not errores:
        return None
    return round(float(np.mean(np.concatenate(errores)) * 100), 2)


@shared_task(queue='general')
def predecir_demanda_nhits() -> str:
    """
    Predice las próximas HORIZONTE_H horas de demanda para todas las series
    entrenadas y las guarda en predicciones_demanda (upsert por municipio,
    nodo y timestamp). El pronóstico hidráulico de la red las consume.
    """
    if NeuralForecast is None or not os.path.exists(RUTA_MODELO) or not os.path.exists(RUTA_SCALER):
        return "N-HiTS sin modelo entrenado: no se generan predicciones"

    scalers = joblib.load(RUTA_SCALER)
    with SessionLocal() as db:
        rows = db.execute(text("""
            SELECT municipio_id, nodo_id, timestamp, demanda
            FROM resultados_simulacion
            WHERE timestamp > NOW() - make_interval(hours => :h)
              AND demanda IS NOT NULL
            ORDER BY municipio_id, nodo_id, timestamp
        """), {"h": INPUT_SIZE + 6}).fetchall()
    if not rows:
        return f"Sin datos de las últimas {INPUT_SIZE}h para predecir"

    df = pd.DataFrame(rows, columns=["municipio_id", "nodo_id", "ds", "y"])
    df["unique_id"] = _serie_id(df["municipio_id"], df["nodo_id"])
    df = df[df["unique_id"].isin(scalers.keys())]
    df = df[df.groupby("unique_id")["ds"].transform("count") >= INPUT_SIZE]
    if df.empty:
        return "Ninguna serie con scaler e historia suficiente para predecir"

    df["ds"] = pd.to_datetime(df["ds"], utc=True).dt.tz_localize(None)
    df["y"] = df["y"].astype(float)
    for uid, idx in df.groupby("unique_id").groups.items():
        df.loc[idx, "y"] = scalers[uid].transform(df.loc[idx, ["y"]].values).flatten()

    nf = NeuralForecast.load(RUTA_MODELO)
    pred = nf.predict(df=df[["unique_id", "ds", "y"]])
    if "unique_id" not in pred.columns:
        pred = pred.reset_index()
    col = _columna_prediccion(pred)

    filas = []
    for uid, grupo in pred.groupby("unique_id"):
        municipio_id, nodo_id = uid.split(":", 1)
        reales = scalers[uid].inverse_transform(grupo[[col]].values).flatten()
        for h, (ds, valor) in enumerate(zip(grupo["ds"], reales), start=1):
            filas.append({
                "m": int(municipio_id), "n": nodo_id,
                "t": pd.Timestamp(ds).tz_localize("UTC").to_pydatetime(),
                "v": round(max(0.0, float(valor)), 4), "h": h,
            })

    with SessionLocal() as db:
        db.execute(text("""
            INSERT INTO predicciones_demanda
                (municipio_id, nodo_id, timestamp, demanda_predicha, horizonte_horas, modelo)
            VALUES (:m, :n, :t, :v, :h, 'nhits')
            ON CONFLICT (municipio_id, nodo_id, timestamp, modelo) DO UPDATE SET
                demanda_predicha = EXCLUDED.demanda_predicha,
                horizonte_horas = EXCLUDED.horizonte_horas,
                creado_en = NOW()
        """), filas)
        db.commit()

    resultado = f"N-HiTS: {len(filas)} predicciones para {pred['unique_id'].nunique()} nodos"
    logger.info(f"   {resultado}")
    return resultado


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

@shared_task(queue='general')
def detectar_anomalias_stumpy() -> str:
    """
    Detecta anomalías en presión usando Matrix Profile (STUMPY).
    Registra cada discordancia en detecciones_anomalias (lo que leen overview,
    timeline y mapa) y genera alertas operativas en 'alertas'.
    
    Returns:
        str con resumen de la detección
    """
    logger.info("🔍 Iniciando detección de anomalías STUMPY...")
    
    # 1. Extraer datos de los últimos 7 días, por (municipio, nodo): redes
    #    distintas pueden repetir IDs EPANET y no deben mezclarse.
    with SessionLocal() as db:
        rows = db.execute(text("""
            SELECT 
                municipio_id,
                nodo_id,
                timestamp,
                presion,
                demanda
            FROM resultados_simulacion
            WHERE timestamp > NOW() - INTERVAL '7 days'
              AND presion IS NOT NULL
            ORDER BY municipio_id, nodo_id, timestamp
        """)).fetchall()
    
    if not rows:
        return "Sin datos para analizar (últimos 7 días vacíos)"
    
    df = pd.DataFrame(rows, columns=["municipio_id", "nodo_id", "timestamp", "presion", "demanda"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    
    # 2. Analizar cada serie
    nodos_analizados = 0
    anomalias_detectadas = 0
    m = 24  # Ventana de 24 horas
    
    for (municipio_id, nodo_id), grupo in df.groupby(["municipio_id", "nodo_id"]):
        if len(grupo) < m * 2:  # Necesita al menos 48 horas
            continue
        
        nodos_analizados += 1
        presion_serie = grupo["presion"].values.astype(float)
        
        # 3. Calcular Matrix Profile
        mp = stumpy.stump(presion_serie, m=m)
        
        # 4. El valor más alto es la discordancia (anomalía más grande)
        discord_idx = int(np.argmax(mp[:, 0]))
        anomaly_score = float(mp[discord_idx, 0])
        
        # 5. Umbral dinámico: percentil 95 del Matrix Profile
        umbral = float(np.percentile(mp[:, 0], 95))
        
        if not np.isfinite(anomaly_score) or anomaly_score <= umbral:
            continue

        # 6. Obtener datos del punto anómalo
        idx_real = min(discord_idx + m - 1, len(grupo) - 1)  # Punto final de la ventana
        presion_actual = float(grupo.iloc[idx_real]["presion"])
        demanda_actual = float(grupo.iloc[idx_real]["demanda"] or 0.0)
        timestamp_anomalia = grupo.iloc[idx_real]["timestamp"].to_pydatetime()
        
        # Calcular delta de presión (vs promedio del nodo)
        delta_presion = presion_actual - float(grupo["presion"].mean())
        
        # 7. Clasificar anomalía
        info_anomalia = _clasificar_anomalia_stumpy(presion_actual, demanda_actual, delta_presion)
        
        with SessionLocal() as db:
            # 8. Registro de la detección (idempotente: STUMPY corre cada 5 min
            #    sobre la misma ventana y reencuentra la misma discordancia)
            nueva = db.execute(text("""
                INSERT INTO detecciones_anomalias
                    (municipio_id, nodo_id, timestamp, anomaly_score, is_anomaly,
                     umbral, metrica, severidad)
                VALUES (:mun, :nodo, :ts, :score, TRUE, :umbral, 'presion', :sev)
                ON CONFLICT (municipio_id, nodo_id, timestamp, metrica) DO NOTHING
                RETURNING id
            """), {
                "mun": int(municipio_id),
                "nodo": nodo_id,
                "ts": timestamp_anomalia,
                "score": round(anomaly_score, 6),
                "umbral": round(umbral, 6),
                "sev": info_anomalia["severidad"],
            }).fetchone()

            # 9. Alerta operativa solo para detecciones nuevas
            if nueva:
                db.execute(text("""
                    INSERT INTO alertas 
                    (municipio_id, nodo_id, tipo, severidad, descripcion, accion_sugerida)
                    VALUES (:mun, :nodo, :tipo, :sev, :desc, :accion)
                """), {
                    "mun": int(municipio_id),
                    "nodo": nodo_id,
                    "tipo": info_anomalia["tipo"],
                    "sev": info_anomalia["severidad"],
                    "desc": info_anomalia["descripcion"],
                    "accion": info_anomalia["accion_sugerida"],
                })
                anomalias_detectadas += 1
                logger.warning(
                    f"   ⚠️ Anomalía [{info_anomalia['tipo']}] en {municipio_id}:{nodo_id}: "
                    f"score={anomaly_score:.2f}, umbral={umbral:.2f}"
                )
            db.commit()
    
    resultado = f"STUMPY: {nodos_analizados} nodos analizados, {anomalias_detectadas} anomalías nuevas"
    logger.info(f"   {resultado}")
    return resultado
