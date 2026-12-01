# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Aquality — Tareas de inteligencia artificial (perfil `ml`).

F5 (honestidad de la IA): N-HiTS y STUMPY trabajan SOLO sobre telemetría real
(`telemetria_promedios`, ver `api.services.telemetria_ia`). Antes se entrenaban
y detectaban sobre `resultados_simulacion`, es decir, sobre las salidas del
propio modelo. Una red sin telemetría suficiente no produce alertas ni
pronósticos: se informa `MENSAJE_SIN_SENSORES`.

STUMPY ya no marca como anómalo lo que supera el percentil 95 de la misma
serie (eso siempre da "anomalías"): compara las últimas 24 h con el patrón de
los días anteriores (`evaluar_discordia`). Los umbrales de presión del
clasificador salen de `audit_rules` (ServicioNormativo).
"""

import json
import logging
import os
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd

# Librerías del perfil `ml`, por separado: STUMPY no necesita PyTorch.
try:
    import stumpy
except ImportError:
    stumpy = None
try:
    import joblib
    from neuralforecast import NeuralForecast
    from neuralforecast.models import NHITS
    from sklearn.preprocessing import MinMaxScaler
except ImportError:
    MinMaxScaler = None
    joblib = None
    NeuralForecast = None
    NHITS = None

from celery import shared_task
from sqlalchemy import text

from api.core.database import sesion_de_tarea
from api.services import telemetria_ia
from api.services.normativo import ServicioNormativo

logger = logging.getLogger(__name__)

# Constantes
MIN_REGISTROS_POR_NODO = telemetria_ia.MIN_HORAS_PRONOSTICO  # 14 días × 24 horas
RUTA_DATASET = "/app/ia/datasets/dataset_global.parquet"
RUTA_SCALER = "/app/ia/modelos/scaler_global.pkl"
DIRECTORIO_IA = "/app/ia"

# STUMPY: ventana de 24 h. Una ventana reciente es discordante si su vecino más
# cercano en el patrón histórico está más lejos que FACTOR_DISCORDIA veces la
# mayor distancia que se ve DENTRO del propio histórico. Son constantes
# adimensionales (distancias z-normalizadas), no umbrales de presión.
VENTANA_HORAS = 24
FACTOR_DISCORDIA = 1.5
# Una caída de más de SIGMAS_CAIDA desviaciones estándar del patrón se rotula
# como posible rotura (estadística de la serie, no un valor en mca).
SIGMAS_CAIDA = 3.0


def _preparar_dataset_global() -> dict:
    """
    ETL: Extrae datos de BD, formatea para NeuralForecast, normaliza, guarda.

    Returns:
        dict con claves: nodos_entrenados, nodos_descartados, total_registros
    """
    logger.info("🔄 Iniciando ETL de datos para IA...")

    # 1. Extraer series horarias de caudal medido (F5: nunca resultados_simulacion)
    with sesion_de_tarea() as db:
        redes = [r[0] for r in db.execute(text("SELECT id FROM municipios WHERE activo"))]
        rows: list[Any] = []
        for red_id in redes:
            for nodo_id, serie in telemetria_ia.series_horarias(
                db, red_id, "caudal", telemetria_ia.DIAS_PRONOSTICO
            ).items():
                rows.extend((f"{red_id}:{nodo_id}", ts, v) for ts, v in serie if v >= 0)

    if not rows:
        raise ValueError(telemetria_ia.MENSAJE_SIN_SENSORES_PRONOSTICO)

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
    Entrena un modelo N-HiTS global con el caudal medido de todas las redes.
    Sin telemetría suficiente no entrena (no se usa resultados_simulacion).
    La serie de cada sensor se identifica como "red_id:nodo_id".

    Returns:
        str con resumen del entrenamiento
    """
    logger.info("🧠 Iniciando entrenamiento N-HiTS global...")

    # 1. Preparar dataset (ETL) — solo telemetría de caudal (F5)
    try:
        info_etl = _preparar_dataset_global()
    except ValueError as exc:
        logger.info("N-HiTS no se entrena: %s", exc)
        return f"N-HiTS sin entrenar: {exc}"

    # 2. Cargar dataset
    df = pd.read_parquet(info_etl["ruta_dataset"])
    logger.info(f"   Dataset cargado: {df.shape}")

    # 3. Configurar modelo N-HiTS
    modelo = NHITS(
        h=24,
        input_size=48,
        max_steps=1000,
        learning_rate=1e-3,
        scaler_type="standard",
    )

    # 4. Envolver en NeuralForecast
    nf = NeuralForecast(
        models=[modelo],
        freq="H",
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
        "fecha_entrenamiento": datetime.now(UTC).isoformat(),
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


def evaluar_discordia(serie, m: int = VENTANA_HORAS) -> dict[str, Any] | None:
    """
    ¿Las últimas ``m`` horas se salen del patrón de los días anteriores?

    - histórico = la serie sin sus últimas ``m`` horas; su Matrix Profile
      (auto-unión) da la referencia: la mayor distancia entre una ventana del
      histórico y su vecina más parecida;
    - reciente = las ventanas que terminan en las últimas ``m`` horas, unidas
      contra el histórico (AB-join).

    Es anomalía solo si la peor ventana reciente supera ``FACTOR_DISCORDIA``
    veces esa referencia. Una serie que repite su patrón no da anomalía (con el
    percentil 95 anterior siempre la daba). Devuelve None si no hay anomalía o
    no hay datos suficientes (``telemetria_ia.MIN_HORAS_DETECCION``).
    """
    x = np.asarray(serie, dtype=float)
    if len(x) < telemetria_ia.MIN_HORAS_DETECCION or len(x) < 3 * m:
        return None
    hist = x[:-m]
    reciente = x[-(2 * m - 1) :]
    if np.isnan(hist).all() or np.isnan(reciente).all():
        return None
    mp_hist = stumpy.stump(hist, m)[:, 0].astype(float)
    mp_hist = mp_hist[np.isfinite(mp_hist)]
    if mp_hist.size == 0:
        return None
    referencia = float(mp_hist.max())
    mp_ab = stumpy.stump(reciente, m, T_B=hist, ignore_trivial=False)[:, 0].astype(float)
    finitos = np.where(np.isfinite(mp_ab), mp_ab, -np.inf)
    idx = int(np.argmax(finitos))
    puntaje = float(finitos[idx])
    if not np.isfinite(puntaje) or referencia <= 0 or puntaje <= FACTOR_DISCORDIA * referencia:
        return None
    validos = hist[np.isfinite(hist)]
    return {
        "puntaje": round(puntaje, 4),
        "referencia": round(referencia, 4),
        "factor": FACTOR_DISCORDIA,
        # índice (en la serie completa) de la ventana reciente más discordante
        "inicio_ventana": len(x) - (2 * m - 1) + idx,
        "media_patron": float(validos.mean()) if validos.size else None,
        "desviacion_patron": float(validos.std()) if validos.size > 1 else None,
    }


def _clasificar_anomalia_stumpy(
    presion_actual: float,
    minimo: dict[str, Any],
    media_patron: float | None = None,
    desviacion_patron: float | None = None,
) -> dict:
    """
    Clasifica una discordancia de un sensor de presión.

    ``minimo`` es la presión mínima de `audit_rules` para la red
    (`ServicioNormativo.presion_minima`): ningún valor en mca está fijo aquí.
    """
    if minimo.get("valor") is not None and presion_actual < minimo["valor"]:
        return {
            "tipo": "presion_baja",
            "severidad": "critical",
            "descripcion": (
                f"Presión medida {presion_actual:.1f} mca, por debajo del mínimo de "
                f"{minimo['valor']:g} mca ({minimo['regla']}, {minimo['nota']}). "
                "Patrón distinto al de los días anteriores."
            ),
            "accion_sugerida": "Verificar en campo. Enviar cuadrilla si persiste más de 1 hora.",
        }
    if (
        media_patron is not None
        and desviacion_patron
        and presion_actual - media_patron < -SIGMAS_CAIDA * desviacion_patron
    ):
        return {
            "tipo": "rotura_probable",
            "severidad": "warning",
            "descripcion": (
                f"Caída de {media_patron - presion_actual:.1f} mca frente al patrón del sensor "
                f"(más de {SIGMAS_CAIDA:g} desviaciones). Posible rotura o maniobra no registrada."
            ),
            "accion_sugerida": "Revisar la operación de válvulas cercanas y confirmar en campo.",
        }
    return {
        "tipo": "patron_atipico",
        "severidad": "warning",
        "descripcion": "Patrón de presión medido distinto al de los días anteriores (Matrix Profile).",
        "accion_sugerida": "Monitorear. Si persiste 3 horas o más, escalar al ingeniero.",
    }


def _detectar_en_red(db, red_id: int) -> dict[str, Any]:
    """Detección sobre los sensores de presión de una red. Sin telemetría: nada."""
    estado = telemetria_ia.estado_telemetria(db, red_id)["deteccion"]
    if not estado["disponible"]:
        return {"red_id": red_id, "estado": "sin_datos", "mensaje": estado["mensaje"], "sensores": 0, "alertas": 0}
    aptos = set(estado["presion"]["nodos_suficientes"])
    minimo = ServicioNormativo(db).umbrales_presion_red(red_id)["minima"]
    series = telemetria_ia.series_horarias(db, red_id, "presion", telemetria_ia.DIAS_DETECCION)
    alertas = 0
    for nodo_id, puntos in series.items():
        if nodo_id not in aptos:
            continue
        idx = pd.DatetimeIndex([ts for ts, _ in puntos])
        serie = pd.Series([v for _, v in puntos], index=idx)
        serie = serie.reindex(pd.date_range(idx.min(), idx.max(), freq="h"))
        res = evaluar_discordia(serie.to_numpy())
        if not res:
            continue
        ventana = serie.iloc[res["inicio_ventana"] : res["inicio_ventana"] + VENTANA_HORAS].dropna()
        if ventana.empty:
            continue
        presion_actual = float(ventana.min())
        info = _clasificar_anomalia_stumpy(presion_actual, minimo, res["media_patron"], res["desviacion_patron"])
        existente = db.execute(
            text("""
            SELECT id FROM alertas
             WHERE municipio_id = :red AND nodo_id = :nodo AND tipo = :tipo AND origen = 'ia_telemetria'
               AND atendida_en IS NULL AND created_at > NOW() - INTERVAL '1 hour'
        """),
            {"red": red_id, "nodo": nodo_id, "tipo": info["tipo"]},
        ).first()
        if existente:
            continue
        detalle = {
            "evidencia": "telemetria",
            "sensor": nodo_id,
            "metodo": "matrix_profile",
            "puntaje": res["puntaje"],
            "referencia": res["referencia"],
            "factor": res["factor"],
            "ventana": {"inicio": ventana.index[0].isoformat(), "fin": ventana.index[-1].isoformat()},
            "regla_presion_minima": minimo,
        }
        db.execute(
            text("""
            INSERT INTO alertas (municipio_id, nodo_id, tipo, severidad, umbral_utilizado, valor_actual,
                                 descripcion, accion_sugerida, origen, detalle)
            VALUES (:red, :nodo, :tipo, :sev, :umbral, :valor, :desc, :accion, 'ia_telemetria',
                    CAST(:detalle AS jsonb))
        """),
            {
                "red": red_id,
                "nodo": nodo_id,
                "tipo": info["tipo"],
                "sev": info["severidad"],
                "umbral": minimo.get("valor"),
                "valor": presion_actual,
                "desc": info["descripcion"],
                "accion": info["accion_sugerida"],
                "detalle": json.dumps(detalle, default=str),
            },
        )
        db.commit()
        alertas += 1
        logger.warning(
            "Anomalía [%s] en %s (red %s): puntaje=%.2f ref=%.2f",
            info["tipo"],
            nodo_id,
            red_id,
            res["puntaje"],
            res["referencia"],
        )
    return {"red_id": red_id, "estado": "evaluada", "sensores": len(aptos), "alertas": alertas}


@shared_task(name="api.tasks.ai_tasks.detectar_anomalias_stumpy")
def detectar_anomalias_stumpy() -> dict[str, Any]:
    """
    Detecta anomalías de presión con Matrix Profile (STUMPY) sobre telemetría
    real, red por red. Una red sin telemetría suficiente no genera alertas.
    """
    if stumpy is None:
        return {"estado": "sin_libreria", "mensaje": "STUMPY no está instalado (requiere el perfil ml)."}
    with sesion_de_tarea() as db:
        redes = [r[0] for r in db.execute(text("SELECT id FROM municipios WHERE activo ORDER BY id"))]
        resultados = [_detectar_en_red(db, red_id) for red_id in redes]
    total = sum(r["alertas"] for r in resultados)
    logger.info("STUMPY: %d redes, %d alertas nuevas", len(resultados), total)
    return {"estado": "completado", "alertas": total, "redes": resultados}
