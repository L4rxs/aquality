"""
Pipeline de Calibración Automática - Fase 3B
5 Etapas: Ingesta → Asignación Espacial → Agregación → WNTR → Validación MAE

Correcciones v1.0.1 aplicadas:
- WNTR 1.x: demand_timeseries_list[0].base_value (público, NO _base_value)
- WNTR 1.x guardar: wn.write_inpfile(ruta) (NO wn.network.write_inpfile)
- Factor limitado: max(0.3, min(factor, 3.0))
- Backup SIEMPRE antes de modificar: shutil.copy2()
- SQL: INTERVAL '7 days' (comilla simple, NO doble)
- SQLAlchemy: text() + dict de parámetros siempre
"""

import calendar
import logging
import os
import shutil
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import pandas as pd
from celery import shared_task
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.database import SessionLocal

logger = logging.getLogger(__name__)

# ─── Rutas de modelos desde entorno ──────────────────────────────────────────
INP_DIR = os.getenv("INP_DIR_DOCKER", os.getenv("INP_DIR", "/app/epanet/modelos"))
INP_BACKUP_DIR = os.getenv("INP_BACKUP_DIR_DOCKER", os.getenv("INP_BACKUP_DIR", "/app/epanet/calibrados"))
# Si la ruta configurada es Windows (contiene ':'), usar la ruta Docker interna
if ":" in INP_DIR:
    INP_DIR = "/app/epanet/modelos"
if ":" in INP_BACKUP_DIR:
    INP_BACKUP_DIR = "/app/epanet/calibrados"


# ─── Punto de entrada Celery ──────────────────────────────────────────────────

@shared_task(name="api.tasks.calibration.run_calibration_pipeline", queue="simulacion")
def run_calibration_pipeline(
    temp_path: str,
    municipio_id: int,
    municipio_codigo: str,
    usuario_id: int,
) -> Dict:
    """
    Pipeline completo de calibración automática.

    Args:
        temp_path: Ruta al CSV temporal guardado por el router.
        municipio_id: ID del municipio en BD.
        municipio_codigo: Código del municipio (ej: 'cerete').
        usuario_id: ID del usuario que disparó la calibración.

    Returns:
        dict con estado, calibracion_id, nodos_ajustados, mae_antes, mae_despues.
    """
    db: Session = SessionLocal()

    try:
        # ══════════════════════════════════════════════════════════════════════
        # ETAPA 1 — Ingesta y validación del CSV
        # ══════════════════════════════════════════════════════════════════════
        logger.info("[CAL] Etapa 1: Leyendo CSV %s", temp_path)

        df = pd.read_csv(temp_path, encoding="utf-8", sep=",", decimal=".")

        required = ["conexion_id", "periodo_mes", "periodo_ano", "consumo_m3"]
        for col in required:
            if col not in df.columns:
                raise ValueError(f"Falta columna obligatoria: {col}")

        df = df.dropna(subset=["consumo_m3"])
        df = df[df["consumo_m3"] >= 0].copy()

        if df.empty:
            return {"estado": "error", "mensaje": "CSV sin filas válidas (consumo_m3 nulo o negativo)"}

        periodo_mes = int(df["periodo_mes"].iloc[0])
        periodo_ano = int(df["periodo_ano"].iloc[0])
        logger.info("[CAL] %d registros válidos — periodo %d/%d", len(df), periodo_mes, periodo_ano)

        # ══════════════════════════════════════════════════════════════════════
        # ETAPA 2 — Asignación espacial (ST_DWithin 100 m)
        # ══════════════════════════════════════════════════════════════════════
        logger.info("[CAL] Etapa 2: Asignación espacial")

        if "latitud" in df.columns and "longitud" in df.columns:
            df = _asignar_nodos_espacialmente(db, df, municipio_id)
        else:
            logger.warning("[CAL] CSV sin coordenadas — asignación espacial omitida")
            df["nodo_epanet_id"] = None

        asignadas = df["nodo_epanet_id"].notna().sum()
        total = len(df)
        logger.info("[CAL] Conexiones asignadas: %d/%d", asignadas, total)

        if asignadas == 0:
            return {
                "estado": "error",
                "mensaje": "Ninguna conexión pudo asignarse a un nodo. "
                           "Incluye columnas latitud/longitud en el CSV.",
            }

        # ══════════════════════════════════════════════════════════════════════
        # ETAPA 3 — Agregación de demandas por nodo
        # ══════════════════════════════════════════════════════════════════════
        logger.info("[CAL] Etapa 3: Agregando consumos por nodo")

        demandas_nodo = _agregar_demandas_por_nodo(db, df, municipio_id, periodo_mes, periodo_ano)

        if not demandas_nodo:
            return {"estado": "error", "mensaje": "No se pudieron calcular demandas por nodo"}

        logger.info("[CAL] Demandas calculadas para %d nodos", len(demandas_nodo))

        # ══════════════════════════════════════════════════════════════════════
        # ETAPA 4 — Ajuste del modelo WNTR
        # ══════════════════════════════════════════════════════════════════════
        logger.info("[CAL] Etapa 4: Ajustando modelo WNTR")

        ruta_inp = _obtener_ruta_inp(municipio_codigo)
        if not ruta_inp or not os.path.exists(ruta_inp):
            return {
                "estado": "error",
                "mensaje": f"Archivo .inp no encontrado para municipio '{municipio_codigo}'. "
                           f"Buscado en: {INP_DIR}/{municipio_codigo}/",
            }

        # BACKUP OBLIGATORIO antes de modificar
        # 7.5-hardening: lock transaccional del .inp usando la transaccion implicita de la Session.
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :mun))"),
            {"mun": municipio_codigo},
        )
        backup_path = _hacer_backup_inp(ruta_inp, municipio_codigo)
        wn, ajustes = _ajustar_modelo_wntr(ruta_inp, demandas_nodo)
        db.commit()

        if wn is None:
            return {"estado": "error", "mensaje": "Error ajustando modelo WNTR. Ver logs."}

        logger.info("[CAL] %d nodos modificados en el modelo", len(ajustes))

        # ══════════════════════════════════════════════════════════════════════
        # ETAPA 5 — Validación MAE y guardado en BD
        # ══════════════════════════════════════════════════════════════════════
        logger.info("[CAL] Etapa 5: Validando MAE y guardando")

        resultado = _validar_y_guardar(
            db=db,
            wn=wn,
            ajustes=ajustes,
            ruta_inp=ruta_inp,
            backup_path=backup_path,
            municipio_id=municipio_id,
            periodo_mes=periodo_mes,
            periodo_ano=periodo_ano,
            usuario_id=usuario_id,
        )

        # Limpiar CSV temporal
        if os.path.exists(temp_path):
            os.remove(temp_path)
            logger.info("[CAL] CSV temporal eliminado: %s", temp_path)

        return resultado

    except Exception as exc:
        db.rollback()
        logger.error("[CAL ERROR] %s", exc, exc_info=True)
        return {"estado": "error", "mensaje": str(exc)}
    finally:
        db.close()


# ─── Funciones auxiliares ─────────────────────────────────────────────────────


def _asignar_nodos_espacialmente(
    db: Session, df: pd.DataFrame, municipio_id: int
) -> pd.DataFrame:
    """
    Etapa 2: Asigna nodo_epanet_id al nodo más cercano (≤100 m) vía ST_DWithin.
    """
    df = df.copy()
    df["nodo_epanet_id"] = None

    query = text(
        """
        SELECT id,
               ST_Distance(
                   geom::geography,
                   ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
               ) AS distancia_m
        FROM nodos
        WHERE municipio_id = :mun_id
          AND geom IS NOT NULL
          AND ST_DWithin(
              geom::geography,
              ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
              100
          )
        ORDER BY distancia_m
        LIMIT 1
        """
    )

    for idx, row in df.iterrows():
        if pd.isna(row.get("latitud")) or pd.isna(row.get("longitud")):
            continue
        result = db.execute(
            query,
            {
                "lon": float(row["longitud"]),
                "lat": float(row["latitud"]),
                "mun_id": municipio_id,
            },
        ).fetchone()
        if result:
            df.at[idx, "nodo_epanet_id"] = result[0]

    return df


def _agregar_demandas_por_nodo(
    db: Session,
    df: pd.DataFrame,
    municipio_id: int,
    mes: int,
    ano: int,
) -> Dict[str, float]:
    """
    Etapa 3: Agrupa consumos por nodo y convierte a L/s.
    Fórmula: SUM(consumo_m3) * 1000 / segundos_en_mes
    También persiste los datos en datos_facturacion para trazabilidad.
    """
    _, dias_mes = calendar.monthrange(ano, mes)
    segundos_mes = dias_mes * 24 * 3600

    df_con_nodo = df[df["nodo_epanet_id"].notna()].copy()
    grouped = df_con_nodo.groupby("nodo_epanet_id")["consumo_m3"].sum()

    demandas: Dict[str, float] = {}

    for nodo_id, suma_m3 in grouped.items():
        if suma_m3 <= 0:
            continue
        demanda_lps = (float(suma_m3) * 1000.0) / segundos_mes
        demandas[str(nodo_id)] = demanda_lps

        # Persistir en BD para trazabilidad (upsert)
        try:
            db.execute(
                text(
                    """
                    INSERT INTO datos_facturacion
                        (municipio_id, conexion_id, periodo_mes, periodo_ano,
                         consumo_m3, nodo_epanet_id, fuente)
                    VALUES (:mun_id, :conn_id, :mes, :ano, :m3, :nodo_id, 'pipeline_calibracion')
                    ON CONFLICT (municipio_id, conexion_id, periodo_ano, periodo_mes)
                    DO UPDATE SET
                        consumo_m3     = EXCLUDED.consumo_m3,
                        nodo_epanet_id = EXCLUDED.nodo_epanet_id
                    """
                ),
                {
                    "mun_id": municipio_id,
                    "conn_id": f"AGR_{nodo_id}_{mes}_{ano}",
                    "mes": mes,
                    "ano": ano,
                    "m3": float(suma_m3),
                    "nodo_id": str(nodo_id),
                },
            )
        except Exception as exc:
            logger.warning("[CAL] No se pudo insertar datos_facturacion para nodo %s: %s", nodo_id, exc)
            db.rollback()

    db.commit()
    return demandas


def _obtener_ruta_inp(municipio_codigo: str) -> Optional[str]:
    """
    Etapa 4a: Retorna la ruta al .inp activo del municipio o None si no existe.
    Busca en INP_DIR/<municipio_codigo>/*.inp
    """
    carpeta = os.path.join(INP_DIR, municipio_codigo)
    if not os.path.isdir(carpeta):
        logger.warning("[CAL] Carpeta INP no encontrada: %s", carpeta)
        return None
    for nombre in os.listdir(carpeta):
        if nombre.endswith(".inp"):
            return os.path.join(carpeta, nombre)
    return None


def _hacer_backup_inp(ruta_inp: str, municipio_codigo: str) -> str:
    """
    Etapa 4b: Copia el .inp actual a la carpeta de backups con timestamp.
    SIEMPRE debe llamarse ANTES de _ajustar_modelo_wntr.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    nombre_base = os.path.basename(ruta_inp)
    backup_nombre = f"{nombre_base}.backup_{timestamp}"
    backup_dir = os.path.join(INP_BACKUP_DIR, municipio_codigo)

    os.makedirs(backup_dir, exist_ok=True)
    backup_path = os.path.join(backup_dir, backup_nombre)

    shutil.copy2(ruta_inp, backup_path)
    logger.info("[CAL] Backup creado: %s", backup_path)
    return backup_path


def _ajustar_modelo_wntr(
    ruta_inp: str,
    demandas_nodo: Dict[str, float],
) -> Tuple[Optional[object], List[Dict]]:
    """
    Etapa 4c: Carga el modelo WNTR, aplica factores de demanda y guarda.

    REGLAS CRÍTICAS (WNTR 1.x):
    - Leer:   nodo.demand_timeseries_list[0].base_value  (público)
    - Setear: nodo.demand_timeseries_list[0].base_value = valor
    - Guardar: wn.write_inpfile(ruta)  → NO wn.network.write_inpfile
    - Factor: max(0.3, min(demanda_nueva / demanda_base, 3.0))
    """
    try:
        import wntr  # noqa: PLC0415
    except ImportError:
        logger.error("[CAL] WNTR no instalado. Ejecutar: pip install wntr==1.2.0")
        return None, []

    try:
        wn = wntr.network.WaterNetworkModel(ruta_inp)
        ajustes: List[Dict] = []

        for nodo_id_str, demanda_nueva_lps in demandas_nodo.items():
            # El modelo EPANET puede tener IDs con o sin tipo de prefijo
            if nodo_id_str not in wn.node_name_list:
                logger.debug("[CAL] Nodo '%s' no en modelo WNTR. Saltando.", nodo_id_str)
                continue

            nodo = wn.get_node(nodo_id_str)

            # Solo ajustar junctions (nodos con demanda), no tanks ni reservoirs
            if nodo.node_type != "Junction":
                continue

            # Leer demanda base actual — WNTR 1.x usa demand_timeseries_list
            tsl = getattr(nodo, "demand_timeseries_list", None)
            if not tsl or len(tsl) == 0:
                logger.debug("[CAL] Nodo '%s' sin demand_timeseries_list. Saltando.", nodo_id_str)
                continue

            # CORRECCIÓN v1.0.1: .base_value (PÚBLICO), NO ._base_value (privado)
            demanda_base_lps = float(tsl[0].base_value)

            if demanda_base_lps == 0.0:
                logger.debug("[CAL] Nodo '%s' demanda_base=0. Saltando.", nodo_id_str)
                continue

            # Factor limitado al rango seguro [0.3, 3.0]
            factor_raw = demanda_nueva_lps / demanda_base_lps
            factor = max(0.3, min(factor_raw, 3.0))
            demanda_ajustada_lps = demanda_base_lps * factor

            # CORRECCIÓN v1.0.1: setter público (no atributo privado)
            tsl[0].base_value = demanda_ajustada_lps

            ajustes.append(
                {
                    "nodo_id": nodo_id_str,
                    "demanda_antes_lps": demanda_base_lps,
                    "demanda_despues_lps": demanda_ajustada_lps,
                    "factor_calculado": round(factor_raw, 4),
                    "factor_aplicado": round(factor, 4),
                    "fue_limitado": abs(factor_raw - factor) > 1e-6,
                }
            )

        # CORRECCIÓN: WNTR 1.2.0 instalado usa wntr.epanet.InpFile().write()
        # (wn.write_inpfile() no disponible en esta build)
        wntr.epanet.InpFile().write(ruta_inp, wn)
        logger.info("[CAL] Modelo WNTR guardado con %d nodos ajustados", len(ajustes))
        return wn, ajustes

    except Exception as exc:
        logger.error("[CAL] Error ajustando WNTR: %s", exc, exc_info=True)
        return None, []


def _validar_y_guardar(
    db: Session,
    wn: object,
    ajustes: List[Dict],
    ruta_inp: str,
    backup_path: str,
    municipio_id: int,
    periodo_mes: int,
    periodo_ano: int,
    usuario_id: int,
) -> Dict:
    """
    Etapa 5: Simula con EPANET, calcula MAE vs histórico y persiste resultado.

    Criterio de aceptación: MAE < 5 mca → estado 'exitoso'
    Si MAE >= 5 mca → restaurar backup, estado 'pechoso'
    """
    mae_antes: Optional[float] = None
    mae_despues: Optional[float] = None
    estado = "exitoso"

    try:
        from wntr.sim import EpanetSimulator  # noqa: PLC0415

        sim = EpanetSimulator(wn)
        results = sim.run_sim()
        presiones_sim = results.node["pressure"]

        # Obtener presiones históricas (últimos 7 días)
        presiones_hist = _obtener_presiones_historicas(db, municipio_id, dias=7)

        if presiones_hist:
            errores = []
            for nodo_id, pres_real in presiones_hist.items():
                if nodo_id in presiones_sim.index and pres_real > 0:
                    pres_nueva = float(presiones_sim.loc[nodo_id].mean())
                    errores.append(abs(pres_nueva - pres_real))

            if errores:
                mae_despues = sum(errores) / len(errores)
                logger.info("[CAL] MAE calculado: %.4f mca (%d nodos)", mae_despues, len(errores))

        # Evaluar umbral MAE
        if mae_despues is not None and mae_despues >= 5.0:
            estado = "pechoso"
            logger.warning("[CAL] MAE=%.2f >= 5mca. Restaurando backup...", mae_despues)
            shutil.copy2(backup_path, ruta_inp)
            logger.warning("[CAL] Backup restaurado: %s", backup_path)

    except Exception as exc:
        # Error en simulación → revertir por seguridad
        logger.error("[CAL] Error en simulación EPANET: %s", exc, exc_info=True)
        if os.path.exists(backup_path):
            shutil.copy2(backup_path, ruta_inp)
        estado = "error"

    # ── Insertar cabecera en calibraciones ──────────────────────────────────
    factor_prom = None
    if ajustes:
        factor_prom = round(sum(a["factor_aplicado"] for a in ajustes) / len(ajustes), 4)

    cal_row = db.execute(
        text(
            """
            INSERT INTO calibraciones (
                municipio_id, periodo_mes, periodo_ano,
                nodos_ajustados, mae_antes, mae_despues, factor_promedio,
                estado, archivo_inp_anterior, ejecutado_por, completado_en
            ) VALUES (
                :mun_id, :mes, :ano,
                :nodos, :mae_ant, :mae_desp, :factor_prom,
                :estado, :backup, :usuario, NOW()
            )
            RETURNING id
            """
        ),
        {
            "mun_id": municipio_id,
            "mes": periodo_mes,
            "ano": periodo_ano,
            "nodos": len(ajustes),
            "mae_ant": mae_antes,
            "mae_desp": round(mae_despues, 4) if mae_despues is not None else None,
            "factor_prom": factor_prom,
            "estado": estado,
            "backup": backup_path,
            "usuario": usuario_id,
        },
    ).fetchone()

    calibracion_id = cal_row[0]

    # ── Insertar detalle nodos ajustados ─────────────────────────────────────
    for aj in ajustes:
        db.execute(
            text(
                """
                INSERT INTO nodos_ajustados (
                    calibracion_id, nodo_id,
                    demanda_antes, demanda_despues, factor_aplicado
                ) VALUES (
                    :cal_id, :nodo_id, :ant, :desp, :factor
                )
                """
            ),
            {
                "cal_id": calibracion_id,
                "nodo_id": aj["nodo_id"],
                "ant": aj["demanda_antes_lps"],
                "desp": aj["demanda_despues_lps"],
                "factor": aj["factor_aplicado"],
            },
        )

    db.commit()
    logger.info("[CAL COMPLETA] id=%d estado=%s MAE=%.4f", calibracion_id, estado, mae_despues or 0)

    return {
        "estado": estado,
        "calibracion_id": calibracion_id,
        "nodos_ajustados": len(ajustes),
        "mae_antes": mae_antes,
        "mae_despues": mae_despues,
        "backup_guardado": backup_path,
        "mensaje": "Calibración aceptada" if estado == "exitoso" else
                   "MAE >= 5mca — modelo revertido al backup" if estado == "pechoso" else
                   "Error en simulación — modelo revertido",
    }


def _obtener_presiones_historicas(
    db: Session, municipio_id: int, dias: int = 7
) -> Dict[str, float]:
    """
    Consulta presiones promedio de los últimos N días desde resultados_simulacion.
    Retorna {} si la tabla no existe o no hay datos.

    CORRECCIÓN v1.0.1: INTERVAL '7 days' (comilla simple SQL estándar)
    """
    try:
        # Verificar que la tabla existe antes de consultar
        tabla_ok = db.execute(
            text(
                """
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_schema='public' AND table_name='resultados_simulacion'
                )
                """
            )
        ).scalar()

        if not tabla_ok:
            logger.debug("[CAL] Tabla resultados_simulacion no existe. MAE histórico omitido.")
            return {}

        # CORRECCIÓN v1.0.1: usar formato seguro para INTERVAL (no parametrizado)
        intervalo = f"'{dias} days'"
        rows = db.execute(
            text(
                f"""
                SELECT nodo_id, AVG(presion) AS presion_prom
                FROM resultados_simulacion
                WHERE municipio_id = :mun_id
                  AND timestamp > NOW() - INTERVAL {intervalo}
                GROUP BY nodo_id
                """
            ),
            {"mun_id": municipio_id},
        ).fetchall()

        return {str(row[0]): float(row[1]) for row in rows if row[1] is not None}

    except Exception as exc:
        logger.warning("[CAL] Error obteniendo presiones históricas: %s", exc)
        return {}
