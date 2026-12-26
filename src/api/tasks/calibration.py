# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Pipeline de Calibración Automática - Fase 3B
5 Etapas: Ingesta → Asignación Espacial → Agregación → WNTR → Validación MAE

Semana 2: el pipeline NUNCA modifica el modelo activo. Genera un candidato que
F11 sube al almacén de objetos (``calibrados/{codigo}/calibrado_{id}.inp``) y
que solo se promueve con aprobar_calibracion() (POST
/api/v1/calibracion/{id}/aprobar), como versión nueva del ``ModelStore``.

Correcciones v1.0.1 aplicadas:
- WNTR 1.x: demand_timeseries_list[0].base_value (público, NO _base_value)
- WNTR 1.x guardar: wn.write_inpfile(ruta) (NO wn.network.write_inpfile)
- Factor limitado: max(0.3, min(factor, 3.0))
- F11: el modelo anterior queda en el historial del ModelStore (no hay copia aparte)
- SQL: INTERVAL '7 days' (comilla simple, NO doble)
- SQLAlchemy: text() + dict de parámetros siempre
"""

import calendar
import io
import logging
import os
import tempfile

import pandas as pd
from celery import shared_task
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.database import sesion_de_tarea
from api.services import documentos
from api.services.almacen import almacen
from api.services.modelos import ConflictoPromocion, ModelStore, clave_modelo
from api.tasks.modelo_activo import ruta_activa
from api.tasks.progreso import informar

logger = logging.getLogger(__name__)

# F11: el candidato se escribe en una carpeta de trabajo local del worker y se sube
# al almacén de objetos; la API lo lee de ahí al aprobar (sin volumen compartido).
DIR_TRABAJO_CALIBRACION = os.getenv(
    "CALIBRACION_TRABAJO_DIR", os.path.join(tempfile.gettempdir(), "aquality_calibracion")
)


# ─── Punto de entrada Celery ──────────────────────────────────────────────────


@shared_task(name="api.tasks.calibration.run_calibration_pipeline", bind=True)
def run_calibration_pipeline(
    self,
    temp_path: str,
    red_id: int,
    red_codigo: str,
    usuario_id: int,
) -> dict:
    """
    Pipeline completo de calibración automática.

    Args:
        temp_path: Ruta al CSV temporal guardado por el router.
        red_id: ID de la red en BD.
        red_codigo: Código de la red (ej: 'cerete').
        usuario_id: ID del usuario que disparó la calibración.

    Returns:
        dict con estado, calibracion_id, adjusted_nodes, mae_antes, mae_despues.
    """
    with sesion_de_tarea() as db:
        calibracion_id: int | None = None
        # F3: con task_acks_late, Celery reentrega la tarea si el worker muere. El
        # task_id liga la tarea a UNA calibración: una reentrega reutiliza su fila
        # (no duplica) y, si ya había terminado, no se repite.
        task_id: str | None = getattr(self.request, "id", None)

        try:
            if task_id:
                previa = db.execute(
                    text("SELECT id, status AS estado FROM calibrations WHERE task_id = :t"), {"t": task_id}
                ).fetchone()
                if previa and previa[1] not in ("ejecutando", "error"):
                    logger.info("[CAL] La tarea %s ya terminó (calibración %s, %s)", task_id, previa[0], previa[1])
                    return {
                        "estado": previa[1],
                        "calibracion_id": previa[0],
                        "requiere_aprobacion": previa[1] in ESTADOS_APROBABLES,
                        "mensaje": "Esta calibración ya había terminado; no se repite.",
                    }

            # ══════════════════════════════════════════════════════════════════════
            # ETAPA 1 — Ingesta y validación del CSV
            # ══════════════════════════════════════════════════════════════════════
            logger.info("[CAL] Etapa 1: Leyendo CSV %s", temp_path)

            informar(self, 10, "archivo", "Leyendo el archivo de consumos")
            df = pd.read_csv(io.BytesIO(documentos.leer(temp_path)), encoding="utf-8", sep=",", decimal=".")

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
                informar(self, 30, "asignacion", "Asignando los consumos a los nudos")
                df = _asignar_nodos_espacialmente(db, df, red_id)
            else:
                logger.warning("[CAL] CSV sin coordenadas — asignación espacial omitida")
                df["nodo_epanet_id"] = None

            asignadas = df["nodo_epanet_id"].notna().sum()
            total = len(df)
            logger.info("[CAL] Conexiones asignadas: %d/%d", asignadas, total)

            if asignadas == 0:
                return {
                    "estado": "error",
                    "mensaje": "Ninguna conexión pudo asignarse a un nodo. Incluye columnas latitud/longitud en el CSV.",
                }

            # ══════════════════════════════════════════════════════════════════════
            # ETAPA 3 — Agregación de demandas por nodo
            # ══════════════════════════════════════════════════════════════════════
            logger.info("[CAL] Etapa 3: Agregando consumos por nodo")

            informar(self, 45, "demanda", "Agregando la demanda por nudo")
            demandas_nodo = _agregar_demandas_por_nodo(db, df, red_id, periodo_mes, periodo_ano)

            if not demandas_nodo:
                return {"estado": "error", "mensaje": "No se pudieron calcular demandas por nodo"}

            logger.info("[CAL] Demandas calculadas para %d nodos", len(demandas_nodo))

            # ══════════════════════════════════════════════════════════════════════
            # ETAPA 4 — Ajuste del modelo WNTR
            # ══════════════════════════════════════════════════════════════════════
            logger.info("[CAL] Etapa 4: Ajustando modelo WNTR")

            ruta_inp = _obtener_ruta_inp(red_codigo)
            if not ruta_inp or not os.path.exists(ruta_inp):
                return {
                    "estado": "error",
                    "mensaje": f"La red '{red_codigo}' no tiene modelo activo en el repositorio de modelos",
                }

            # 7.5-hardening: lock transaccional por red (un candidato a la vez).
            db.execute(
                text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :mun))"),
                {"mun": red_codigo},
            )
            base_sha = sha256_archivo(ruta_inp)
            # F13: la clave del modelo activo depende de la organización (org/<id>/modelos/…)
            version_base = ModelStore(db).activo(red_codigo)
            clave_base = (
                version_base.clave_objeto
                if version_base is not None and version_base.sha256 == base_sha
                else clave_modelo(base_sha)
            )

            # Semana 2: la calibración NUNCA modifica red_activa.inp. Se registra la
            # calibración y se escribe un CANDIDATO que solo un humano promueve con
            # POST /api/v1/calibracion/{id}/aprobar.
            calibracion_id = db.execute(
                text("""
                    INSERT INTO calibrations (
                        network_id, period_month, period_year, status,
                        previous_inp_file, inp_base_sha256, executed_by, task_id
                    ) VALUES (:mun, :mes, :ano, 'ejecutando', :activo, :sha, :usr, :tid)
                    ON CONFLICT (task_id) WHERE task_id IS NOT NULL DO UPDATE SET
                        status = 'ejecutando', completed_at = NULL,
                        previous_inp_file = EXCLUDED.previous_inp_file,
                        inp_base_sha256 = EXCLUDED.inp_base_sha256
                    RETURNING id
                """),
                {
                    "mun": red_id,
                    "mes": periodo_mes,
                    "ano": periodo_ano,
                    "activo": documentos.ref(clave_base),
                    "sha": base_sha,
                    "usr": usuario_id,
                    "tid": task_id,
                },
            ).scalar_one()
            db.commit()

            ruta_candidato = ruta_candidato_calibracion(red_codigo, calibracion_id)
            informar(self, 60, "ajuste", "Ajustando el modelo y simulando 24 h")
            wn, ajustes = _ajustar_modelo_wntr(ruta_inp, demandas_nodo, ruta_candidato)

            if wn is None:
                db.execute(
                    text("UPDATE calibrations SET status='error', completed_at=NOW() WHERE id=:id"),
                    {"id": calibracion_id},
                )
                db.commit()
                return {
                    "estado": "error",
                    "calibracion_id": calibracion_id,
                    "mensaje": "Error ajustando modelo WNTR. Ver logs.",
                }

            logger.info("[CAL] %d nodos ajustados en el candidato %s", len(ajustes), ruta_candidato)

            # ══════════════════════════════════════════════════════════════════════
            # ETAPA 5 — Validación contra mediciones y registro (sin promover)
            # ══════════════════════════════════════════════════════════════════════
            informar(self, 85, "validacion", "Validando y guardando el candidato")
            resultado = _validar_y_guardar(
                db=db,
                calibracion_id=calibracion_id,
                wn=wn,
                ajustes=ajustes,
                ruta_activa=ruta_inp,
                ruta_candidato=ruta_candidato,
                red_id=red_id,
            )

            _borrar_csv(temp_path)

            return resultado

        except Exception as exc:
            db.rollback()
            logger.error("[CAL ERROR] %s", exc, exc_info=True)
            if calibracion_id is not None:
                db.execute(
                    text("UPDATE calibrations SET status='error', completed_at=NOW() WHERE id=:id"),
                    {"id": calibracion_id},
                )
                db.commit()
            return {"estado": "error", "calibracion_id": calibracion_id, "mensaje": str(exc)}


# ─── Funciones auxiliares ─────────────────────────────────────────────────────


def _asignar_nodos_espacialmente(db: Session, df: pd.DataFrame, red_id: int) -> pd.DataFrame:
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
        FROM nodes
        WHERE network_id = :mun_id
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
                "mun_id": red_id,
            },
        ).fetchone()
        if result:
            df.at[idx, "nodo_epanet_id"] = result[0]

    return df


def _agregar_demandas_por_nodo(
    db: Session,
    df: pd.DataFrame,
    red_id: int,
    mes: int,
    ano: int,
) -> dict[str, float]:
    """
    Etapa 3: Agrupa consumos por nodo y convierte a L/s.
    Fórmula: SUM(consumo_m3) * 1000 / segundos_en_mes
    También persiste los datos en billing_data para trazabilidad.
    """
    _, dias_mes = calendar.monthrange(ano, mes)
    segundos_mes = dias_mes * 24 * 3600

    df_con_nodo = df[df["nodo_epanet_id"].notna()].copy()
    grouped = df_con_nodo.groupby("nodo_epanet_id")["consumo_m3"].sum()

    demandas: dict[str, float] = {}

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
                    INSERT INTO billing_data
                        (network_id, connection_id, period_month, period_year,
                         consumption_m3, epanet_node_id, source)
                    VALUES (:mun_id, :conn_id, :mes, :ano, :m3, :nodo_id, 'pipeline_calibracion')
                    ON CONFLICT (network_id, connection_id, period_year, period_month)
                    DO UPDATE SET
                        consumption_m3     = EXCLUDED.consumption_m3,
                        epanet_node_id = EXCLUDED.epanet_node_id
                    """
                ),
                {
                    "mun_id": red_id,
                    "conn_id": f"AGR_{nodo_id}_{mes}_{ano}",
                    "mes": mes,
                    "ano": ano,
                    "m3": float(suma_m3),
                    "nodo_id": str(nodo_id),
                },
            )
        except Exception as exc:
            logger.warning("[CAL] No se pudo insertar datos_facturacion para nodo %s: %s", nodo_id, exc, exc_info=True)
            db.rollback()

    db.commit()
    return demandas


def _borrar_csv(temp_path: str) -> None:
    """Borra el CSV de facturación ya leído (objeto temporal del almacén o archivo anterior a F11)."""
    clave = documentos.clave_de(temp_path) if documentos.es_ref(temp_path) else None
    if clave:
        almacen().borrar(clave)
    elif os.path.exists(temp_path):
        os.remove(temp_path)
    logger.info("[CAL] CSV temporal eliminado: %s", temp_path)


def _obtener_ruta_inp(red_codigo: str) -> str | None:
    """Etapa 4a: ruta local del modelo activo de la red (F11: ``ModelStore``) o None si no tiene."""
    ruta = ruta_activa(red_codigo)
    return str(ruta) if ruta.is_file() else None


def sha256_archivo(ruta: str) -> str:
    """SHA-256 de un archivo local o de una referencia del almacén (``obj:…``)."""
    import hashlib

    if documentos.es_ref(ruta):
        return documentos.sha256_bytes(documentos.leer(ruta))
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(65536), b""):
            h.update(bloque)
    return h.hexdigest()


def ruta_candidato_calibracion(red_codigo: str, calibracion_id: int) -> str:
    """Ruta de trabajo local del candidato (se sube al almacén con `clave_candidato`)."""
    carpeta = os.path.join(DIR_TRABAJO_CALIBRACION, red_codigo)
    os.makedirs(carpeta, exist_ok=True)
    return os.path.join(carpeta, f"calibrado_{calibracion_id}.inp")


def clave_candidato(red_codigo: str, calibracion_id: int) -> str:
    """Clave del candidato en el almacén: ``calibrados/<código>/calibrado_<id>.inp``."""
    return f"calibrados/{red_codigo}/calibrado_{calibracion_id}.inp"


# WNTR trabaja internamente en SI: las demandas base estan en m3/s aunque el
# .inp declare UNITS LPS. La facturacion se agrega en L/s.
M3S_A_LPS = 1000.0

# Criterio de aceptacion contra mediciones reales (mca)
MAE_UMBRAL_MCA = 5.0

ESTADO_SOLO_FACTURACION = "calibrado_solo_facturacion"

# Frase que hay que escribir para aprobar un candidato sin validación de campo
# (F6). La pantalla /calibracion la pide tal cual; la API la verifica si llega
# y la guarda en calibraciones.confirmacion_texto y en access_logs.
FRASE_SIN_VALIDACION = "Apruebo sin validación de campo"

# Límites del factor de demanda (no son umbrales de presión)
FACTOR_MIN, FACTOR_MAX = 0.3, 3.0


def m3s_a_lps(valor_m3s: float) -> float:
    return float(valor_m3s) * M3S_A_LPS


def lps_a_m3s(valor_lps: float) -> float:
    return float(valor_lps) / M3S_A_LPS


def _ajustar_modelo_wntr(
    ruta_inp: str,
    demandas_nodo: dict[str, float],
    ruta_salida: str,
) -> tuple[object | None, list[dict]]:
    """
    Etapa 4c: Lee el modelo activo, aplica factores de demanda y escribe el
    resultado en `ruta_salida` (el candidato). `ruta_inp` solo se LEE.

    REGLAS CRÍTICAS (WNTR 1.x):
    - demand_timeseries_list[0].base_value esta en m3/s (SI), NO en L/s.
      Antes se comparaba directamente con L/s de facturacion: el factor salia
      ~1000x y siempre quedaba recortado a 3.0 (auditoria R2).
    - Factor: max(0.3, min(demanda_nueva / demanda_base, 3.0)), ambas en L/s.
    """
    try:
        import wntr  # noqa: PLC0415
    except ImportError:
        logger.error("[CAL] WNTR no instalado. Ejecutar: pip install -r requirements.txt")
        return None, []

    try:
        wn = wntr.network.WaterNetworkModel(ruta_inp)
        ajustes: list[dict] = []
        nombres_nodos = set(wn.node_name_list)  # la lista se arma en cada acceso (O(n²) en redes grandes)

        for nodo_id_str, demanda_nueva_lps in demandas_nodo.items():
            if nodo_id_str not in nombres_nodos:
                logger.debug("[CAL] Nodo '%s' no en modelo WNTR. Saltando.", nodo_id_str)
                continue

            nodo = wn.get_node(nodo_id_str)
            if nodo.node_type != "Junction":
                continue

            tsl = getattr(nodo, "demand_timeseries_list", None)
            if not tsl or len(tsl) == 0:
                continue

            demanda_base_lps = m3s_a_lps(tsl[0].base_value)
            if demanda_base_lps == 0.0:
                logger.debug("[CAL] Nodo '%s' demanda_base=0. Saltando.", nodo_id_str)
                continue

            factor_raw = demanda_nueva_lps / demanda_base_lps
            factor = max(FACTOR_MIN, min(factor_raw, FACTOR_MAX))
            demanda_ajustada_lps = demanda_base_lps * factor

            tsl[0].base_value = lps_a_m3s(demanda_ajustada_lps)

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

        if os.path.abspath(ruta_salida) == os.path.abspath(ruta_inp):
            raise ValueError("La calibración no puede sobrescribir el modelo activo")
        wntr.network.write_inpfile(wn, ruta_salida)
        logger.info("[CAL] Candidato guardado (%d nodos ajustados): %s", len(ajustes), ruta_salida)
        return wn, ajustes

    except Exception as exc:
        logger.error("[CAL] Error ajustando WNTR: %s", exc, exc_info=True)
        return None, []


def _simular_presiones(wn) -> pd.DataFrame:
    """Simula 24 h (resultados horarios, pasos del modelo; F25) en un directorio temporal. Columnas = nodos."""
    import tempfile

    from wntr.sim import EpanetSimulator  # noqa: PLC0415

    from epanet.simulator import ajustar_tiempos

    ajustar_tiempos(wn, 24)
    with tempfile.TemporaryDirectory(prefix="aq_cal_") as tmpdir:
        results = EpanetSimulator(wn).run_sim(file_prefix=os.path.join(tmpdir, "cal"))
    return results.node["pressure"]


def calcular_mae_vs_mediciones(
    presiones_sim: pd.DataFrame,
    mediciones: dict[tuple[str, int], float],
) -> tuple[float | None, int]:
    """
    MAE (mca) entre presion simulada y medida, emparejando por (nodo, hora del dia).

    Args:
        presiones_sim: DataFrame de WNTR: index = segundos desde t=0,
            columnas = nodos. (Antes se buscaba el nodo en el index -> nunca
            coincidia y el MAE quedaba en None, auditoria R2.)
        mediciones: {(nodo_id, hora_0_23): presion_medida_mca}

    Returns:
        (mae, n_pares). mae=None si no hay pares comparables.
    """
    if not mediciones:
        return None, 0
    horas = (presiones_sim.index.to_numpy() // 3600) % 24
    errores = []
    for (nodo_id, hora), medida in mediciones.items():
        if nodo_id not in presiones_sim.columns:
            continue
        mask = horas == hora
        if not mask.any():
            continue
        simulada = float(presiones_sim.loc[mask, nodo_id].mean())
        errores.append(abs(simulada - float(medida)))
    if not errores:
        return None, 0
    return sum(errores) / len(errores), len(errores)


ESTADO_PENDIENTE = "pendiente_aprobacion"
ESTADO_APROBADO = "aprobado"
ESTADOS_APROBABLES = (ESTADO_PENDIENTE, ESTADO_SOLO_FACTURACION)


def _validar_y_guardar(
    db: Session,
    calibracion_id: int,
    wn: object,
    ajustes: list[dict],
    ruta_activa: str,
    ruta_candidato: str,
    red_id: int,
) -> dict:
    """
    Etapa 5: compara candidato vs modelo activo contra MEDICIONES REALES y
    registra el resultado. NUNCA toca el modelo activo.

    - Sin mediciones: 'calibrado_solo_facturacion' (aprobable solo con
      confirmación explícita de que no hay validación hidráulica).
    - Con mediciones: 'pendiente_aprobacion' si MAE < 5 mca y no empeora el
      modelo activo; si no, 'pechoso' (no aprobable). El candidato se conserva
      para auditoría en ambos casos.
    """
    mae_antes: float | None = None
    mae_despues: float | None = None
    n_pares = 0
    advertencia: str | None = None
    estado = ESTADO_PENDIENTE

    try:
        import wntr  # noqa: PLC0415

        mediciones = _obtener_mediciones_presion(db, red_id)

        if not mediciones:
            estado = ESTADO_SOLO_FACTURACION
            advertencia = (
                "Sin mediciones de presión de campo/telemetría: las demandas se "
                "ajustaron con facturación, pero el modelo NO está validado "
                "hidráulicamente. Cargue mediciones para validar."
            )
        else:
            mae_despues, n_pares = calcular_mae_vs_mediciones(_simular_presiones(wn), mediciones)
            wn_activo = wntr.network.WaterNetworkModel(ruta_activa)
            mae_antes, _ = calcular_mae_vs_mediciones(_simular_presiones(wn_activo), mediciones)

            if mae_despues is None:
                estado = ESTADO_SOLO_FACTURACION
                advertencia = (
                    "Las mediciones disponibles no corresponden a nodos del modelo; "
                    "no fue posible validar hidráulicamente."
                )
            else:
                empeora = mae_antes is not None and mae_despues > mae_antes
                if mae_despues >= MAE_UMBRAL_MCA or empeora:
                    estado = "pechoso"
                    advertencia = "El candidato empeora el ajuste o supera 5 mca de MAE: no aprobable."
    except Exception as exc:
        logger.error("[CAL] Error en simulación EPANET: %s", exc, exc_info=True)
        estado = "error"
        advertencia = str(exc)[:500]

    factor_prom = None
    if ajustes:
        factor_prom = round(sum(a["factor_aplicado"] for a in ajustes) / len(ajustes), 4)

    candidato_sha = sha256_archivo(ruta_candidato) if os.path.exists(ruta_candidato) else None
    candidato_ref = None
    if candidato_sha:
        codigo = db.execute(text("SELECT code AS codigo FROM networks WHERE id = :m"), {"m": red_id}).scalar_one()
        candidato_ref = documentos.guardar_archivo(
            ruta_candidato, clave_candidato(codigo, calibracion_id), tipo_contenido="text/plain"
        )
    db.execute(
        text("""
            UPDATE calibrations SET
                adjusted_nodes = :nodos, mae_before = :mae_ant, mae_after = :mae_desp,
                mean_factor = :factor, status = :estado,
                candidate_inp_file = :cand, validated_pairs = :pares,
                warning = :adv, candidate_sha256 = :cand_sha,
                completed_at = NOW()
            WHERE id = :id
        """),
        {
            "adv": advertencia,
            "cand_sha": candidato_sha,
            "id": calibracion_id,
            "nodos": len(ajustes),
            "mae_ant": round(mae_antes, 4) if mae_antes is not None else None,
            "mae_desp": round(mae_despues, 4) if mae_despues is not None else None,
            "factor": factor_prom,
            "estado": estado,
            "cand": candidato_ref,
            "pares": n_pares,
        },
    )
    # Una reentrega (F3) reutiliza la fila de la calibración: no duplicar nodos
    db.execute(text("DELETE FROM adjusted_nodes WHERE calibration_id = :id"), {"id": calibracion_id})
    for aj in ajustes:
        db.execute(
            text("""
                INSERT INTO adjusted_nodes (calibration_id, node_id, demand_before,
                                             demand_after, applied_factor,
                                             computed_factor, was_clamped)
                VALUES (:cal_id, :nodo_id, :ant, :desp, :factor, :calc, :lim)
            """),
            {
                "cal_id": calibracion_id,
                "nodo_id": aj["nodo_id"],
                "ant": aj["demanda_antes_lps"],
                "desp": aj["demanda_despues_lps"],
                "factor": aj["factor_aplicado"],
                "calc": aj.get("factor_calculado"),
                "lim": aj.get("fue_limitado"),
            },
        )
    db.commit()
    logger.info("[CAL COMPLETA] id=%d estado=%s candidato=%s", calibracion_id, estado, ruta_candidato)

    return {
        "estado": estado,
        "calibracion_id": calibracion_id,
        "nodos_ajustados": len(ajustes),
        "mae_antes": mae_antes,
        "mae_despues": mae_despues,
        "pares_validados": n_pares,
        "archivo_candidato": ruta_candidato,
        "advertencia": advertencia,
        "requiere_aprobacion": estado in ESTADOS_APROBABLES,
        "mensaje": {
            ESTADO_PENDIENTE: "Candidato validado contra mediciones de campo; pendiente de aprobación",
            ESTADO_SOLO_FACTURACION: "Candidato ajustado con facturación, SIN validación hidráulica; pendiente de aprobación",
            "pechoso": "Candidato rechazado: empeora el ajuste o MAE >= 5 mca. El modelo activo no cambió",
        }.get(estado, "Error en la simulación del candidato. El modelo activo no cambió"),
    }


class AprobacionError(Exception):
    """Error de negocio al aprobar (http_status sugerido para el router)."""

    def __init__(self, mensaje: str, http_status: int = 400):
        super().__init__(mensaje)
        self.http_status = http_status


def aprobar_calibracion(
    db: Session,
    calibracion_id: int,
    usuario_id: int | None,
    confirmar_sin_validacion: bool = False,
    confirmacion_texto: str | None = None,
) -> dict:
    """
    Promueve el candidato como versión nueva del modelo (F11: ``ModelStore.promover``).

    Reglas:
    - Solo 'pendiente_aprobacion' o 'calibrado_solo_facturacion' (este último
      exige confirmar_sin_validacion=True).
    - El modelo activo debe seguir siendo el mismo sobre el que se construyó el
      candidato (SHA-256); si cambió, el candidato está obsoleto (409). La
      comprobación y el cambio de versión ocurren con la fila de la red
      bloqueada, en la misma transacción que marca la calibración aprobada:
      dos aprobaciones concurrentes desde la misma base no pueden ganar las dos.
    - F6: si llega `confirmacion_texto` (la pantalla siempre la envía para un
      candidato sin validación), debe ser `FRASE_SIN_VALIDACION`; se guarda.
    - El modelo anterior no se copia: sigue en el historial de versiones.
    """
    row = db.execute(
        text("""
            SELECT c.id, c.status AS estado, c.candidate_inp_file AS archivo_inp_candidato, c.inp_base_sha256,
                   m.code AS codigo, m.id,
                   c.mae_before AS mae_antes, c.mae_after AS mae_despues, c.validated_pairs AS pares_validados,
                   c.candidate_sha256 AS candidato_sha256
            FROM calibrations c JOIN networks m ON m.id = c.network_id
            WHERE c.id = :id
        """),
        {"id": calibracion_id},
    ).fetchone()
    if not row:
        raise AprobacionError(f"Calibración {calibracion_id} no encontrada", 404)
    _, estado, candidato, base_sha, codigo, red_id, mae_antes, mae_despues, pares, cand_sha = row

    if estado not in ESTADOS_APROBABLES:
        raise AprobacionError(f"La calibración está en estado '{estado}' y no se puede aprobar", 409)
    if estado == ESTADO_SOLO_FACTURACION and not confirmar_sin_validacion:
        raise AprobacionError(
            "Calibración SIN validación de campo: para aprobarla envíe "
            "confirmar_sin_validacion=true asumiendo esa limitación",
            422,
        )
    texto = (confirmacion_texto or "").strip() or None
    if estado == ESTADO_SOLO_FACTURACION and texto is not None and texto != FRASE_SIN_VALIDACION:
        raise AprobacionError(f"Para aprobar sin validación de campo escriba exactamente: {FRASE_SIN_VALIDACION}", 422)
    if not candidato or not documentos.existe(candidato):
        raise AprobacionError("El archivo candidato ya no existe", 409)
    contenido = documentos.leer(candidato)
    if cand_sha and documentos.sha256_bytes(contenido) != cand_sha:
        raise AprobacionError("El candidato no coincide con su SHA-256 registrado", 409)

    # Compatibilidad con los escenarios y cierres que toman este bloqueo antes de leer el modelo
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :mun))"), {"mun": codigo})
    store = ModelStore(db)
    anterior = store.activo(red_id)
    if anterior is None:
        anterior = store.adoptar(red_id)  # red sin versión: su red_activa.inp anterior a F11
    if anterior is None:
        raise AprobacionError(f"No existe modelo activo para '{codigo}'", 409)
    try:
        nueva = store.promover(
            red_id,
            contenido,
            origen="calibracion",
            padre_esperado=base_sha if base_sha else True,
            aprobado_por=usuario_id,
            calibracion_id=calibracion_id,
            metricas={
                "mae_antes": float(mae_antes) if mae_antes is not None else None,
                "mae_despues": float(mae_despues) if mae_despues is not None else None,
                "pares_validados": pares,
                "validado_en_campo": estado == ESTADO_PENDIENTE,
            },
        )
    except ConflictoPromocion as exc:
        raise AprobacionError("El modelo activo cambió después de generar este candidato; recalibre", 409) from exc
    respaldo = documentos.ref(anterior.clave_objeto)

    db.execute(
        text("""
            UPDATE calibrations SET status = 'aprobado', approved_by = :usr,
                   approved_at = NOW(), approval_backup_inp_file = :resp,
                   approved_model_sha256 = :sha, confirmation_text = :txt, model_version_id = :ver
            WHERE id = :id
        """),
        {
            "usr": usuario_id,
            "resp": respaldo,
            "id": calibracion_id,
            "sha": nueva.sha256,
            "ver": nueva.id,
            "txt": texto if estado == ESTADO_SOLO_FACTURACION else None,
        },
    )
    db.commit()
    logger.info(
        "[CAL] Calibración %d aprobada por %s: versión %d del modelo (antes %d)",
        calibracion_id,
        usuario_id,
        nueva.id,
        anterior.id,
    )
    return {
        "calibracion_id": calibracion_id,
        "estado": ESTADO_APROBADO,
        "estado_previo": estado,
        "modelo_activo": documentos.ref(nueva.clave_objeto),
        "modelo_version_id": nueva.id,
        "modelo_version_anterior_id": anterior.id,
        "respaldo": respaldo,
        "modelo_sha256": nueva.sha256,
        "validado_en_campo": estado == ESTADO_PENDIENTE,
    }


def _obtener_mediciones_presion(db: Session, red_id: int, dias: int = 30) -> dict[tuple[str, int], float]:
    """
    Presiones MEDIDAS (telemetria/campo) promediadas por (nodo, hora del dia local).

    Fuentes: telemetry_averages (lecturas 'valido' agregadas) y
    field_measurements (manómetro puntual y data-logger, Semana 2).
    Antes se usaba simulation_results, es decir, el modelo se validaba
    contra su propia salida (auditoria R2).

    Returns:
        {(nodo_id, hora_0_23): presion_mca}. {} si no hay mediciones.
    """
    rows = db.execute(
        text(
            """
            SELECT node_id AS nodo_id, hora, AVG(presion) AS presion
            FROM (
                SELECT node_id,
                       EXTRACT(HOUR FROM window_start AT TIME ZONE 'America/Bogota')::int AS hora,
                       mean_value AS presion
                FROM telemetry_averages
                WHERE network_id = :mun_id
                  AND sensor_type = 'presion'
                  AND window_start > NOW() - make_interval(days => :dias)
                UNION ALL
                -- Semana 2: lecturas de manómetro y data-logger
                SELECT node_id,
                       EXTRACT(HOUR FROM measured_at AT TIME ZONE 'America/Bogota')::int AS hora,
                       pressure_mwc AS presion
                FROM field_measurements
                WHERE network_id = :mun_id
                  AND measured_at > NOW() - make_interval(days => :dias)
            ) med
            GROUP BY node_id, hora
            """
        ),
        {"mun_id": red_id, "dias": dias},
    ).fetchall()
    return {(str(r[0]), int(r[1])): float(r[2]) for r in rows if r[2] is not None}
