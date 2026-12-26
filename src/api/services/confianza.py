# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Confianza hidráulica por nodo (Semana 2 — respuesta a MinVivienda).

Niveles (evidencia verificable, recalculada por evento):
  N3 validado_campo        medición física comparada con la simulación de su
                           misma hora en los últimos VENTANA_VALIDACION_DIAS
  N2 calibrado_facturacion nodo ajustado en una calibración APROBADA
  N1 simulado              tiene resultados de simulación en las últimas
                           VENTANA_SIMULACION_HORAS
  N0 topologia             importado, sin simulación reciente

Banda de incertidumbre (presion_min/max_estimada): intervalo p05–p95 de un
Monte Carlo reproducible (semilla fija) que perturba la rugosidad C de todas
las tuberías y la demanda base de cada nodo. Los supuestos se guardan junto a
la banda (`supuestos_banda`) y se exponen por la API: la banda es una
estimación de sensibilidad del modelo, NO una medición.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from datetime import UTC, datetime
from typing import Any

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

NIVELES = {
    0: "topologia",
    1: "simulado",
    2: "calibrado_facturacion",
    3: "validado_campo",
}

VENTANA_SIMULACION_HORAS = 48
VENTANA_VALIDACION_DIAS = 90

# Supuestos del Monte Carlo (documentados; ajustables por el ingeniero)
MC_MUESTRAS = 30
MC_SEMILLA = 20260
MC_VARIACION_C = 0.15  # C Hazen-Williams uniforme ±15 %
MC_VARIACION_DEMANDA = {  # desviación relativa de la demanda base por nivel
    0: 0.20,
    1: 0.20,
    2: 0.08,
    3: 0.08,
}


def recalcular_niveles(db: Session, red_id: int) -> dict[str, int]:
    """
    Recalcula el nivel N0–N3 de todos los nodos activos de la red (solo SQL,
    barato: se llama tras cada simulación, aprobación o medición). No toca la
    banda Monte Carlo ya calculada.

    F11: N2 y N3 cuentan solo para la versión activa del modelo
    (``redes.modelo_version_id``): la calibración aprobada debe haber
    producido esa versión y la medición debe haberse comparado contra ella.
    Reemplazar o recargar la red los invalida hasta calibrar o medir de nuevo.
    """
    db.execute(
        text("""
            WITH red AS (
                SELECT model_version_id AS mv FROM networks WHERE id = :m
            ),
            evidencia AS (
                SELECT
                    n.network_id,
                    n.id AS nodo_id,
                    red.mv,
                    sim.ult_sim,
                    cal.cal_id,
                    med.med_id,
                    med.measured_at AS ult_val,
                    med.delta_mwc
                FROM nodes n
                CROSS JOIN red
                LEFT JOIN LATERAL (
                    SELECT MAX(r.timestamp) AS ult_sim
                    FROM simulation_results r
                    WHERE r.network_id = n.network_id AND r.node_id = n.id
                ) sim ON true
                LEFT JOIN LATERAL (
                    SELECT c.id AS cal_id
                    FROM adjusted_nodes na
                    JOIN calibrations c ON c.id = na.calibration_id
                    WHERE c.network_id = n.network_id AND na.node_id = n.id
                      AND c.status = 'aprobado'
                      -- F11: N2 solo si la calibración produjo la versión activa del modelo
                      AND (red.mv IS NULL OR c.model_version_id = red.mv)
                    ORDER BY c.approved_at DESC NULLS LAST
                    LIMIT 1
                ) cal ON true
                LEFT JOIN LATERAL (
                    SELECT m.id AS med_id, m.measured_at, m.delta_mwc
                    FROM field_measurements m
                    WHERE m.network_id = n.network_id AND m.node_id = n.id
                      AND m.simulated_pressure_mwc IS NOT NULL
                      AND m.measured_at > NOW() - make_interval(days => :dias_val)
                      -- F11: N3 solo con mediciones comparadas contra la versión activa
                      AND (red.mv IS NULL OR m.model_version_id = red.mv)
                    ORDER BY m.measured_at DESC
                    LIMIT 1
                ) med ON true
                WHERE n.network_id = :m AND n.is_active = TRUE
            ),
            clasif AS (
                SELECT *,
                    CASE
                        WHEN med_id IS NOT NULL THEN 3
                        WHEN cal_id IS NOT NULL THEN 2
                        WHEN ult_sim IS NOT NULL
                             AND ult_sim > NOW() - make_interval(hours => :horas_sim) THEN 1
                        ELSE 0
                    END AS nivel
                FROM evidencia
            )
            INSERT INTO node_confidence (
                network_id, node_id, level, confidence_level, last_simulation,
                calibration_id, measurement_id, last_validation, delta_mwc, model_version_id, updated_at
            )
            SELECT network_id, nodo_id, nivel,
                   CASE nivel WHEN 3 THEN 'validado_campo' WHEN 2 THEN 'calibrado_facturacion'
                              WHEN 1 THEN 'simulado' ELSE 'topologia' END,
                   ult_sim, cal_id, med_id, ult_val, delta_mwc, mv, NOW()
            FROM clasif
            ON CONFLICT (network_id, node_id) DO UPDATE SET
                level = EXCLUDED.level,
                confidence_level = EXCLUDED.confidence_level,
                last_simulation = EXCLUDED.last_simulation,
                calibration_id = EXCLUDED.calibration_id,
                measurement_id = EXCLUDED.measurement_id,
                last_validation = EXCLUDED.last_validation,
                delta_mwc = EXCLUDED.delta_mwc,
                model_version_id = EXCLUDED.model_version_id,
                updated_at = NOW()
        """),
        {"m": red_id, "dias_val": VENTANA_VALIDACION_DIAS, "horas_sim": VENTANA_SIMULACION_HORAS},
    )
    # Nodos que dejaron de existir/activos no deben conservar un nivel
    db.execute(
        text("""
            DELETE FROM node_confidence c
            WHERE c.network_id = :m
              AND NOT EXISTS (SELECT 1 FROM nodes n WHERE n.network_id = c.network_id
                              AND n.id = c.node_id AND n.is_active = TRUE)
        """),
        {"m": red_id},
    )
    db.commit()
    return resumen_niveles(db, red_id)["conteo"]


def resumen_niveles(db: Session, red_id: int) -> dict:
    rows = db.execute(
        text("""
            SELECT level AS nivel, COUNT(*) FROM node_confidence
            WHERE network_id = :m GROUP BY level
        """),
        {"m": red_id},
    ).fetchall()
    conteo = {NIVELES[i]: 0 for i in range(4)}
    for nivel, n in rows:
        conteo[NIVELES[int(nivel)]] = int(n)
    total = sum(conteo.values())
    meta = db.execute(
        text("""
            SELECT MAX(updated_at),
                   (ARRAY_AGG(band_assumptions) FILTER (WHERE band_assumptions IS NOT NULL))[1]
            FROM node_confidence WHERE network_id = :m
        """),
        {"m": red_id},
    ).fetchone()
    return {
        "red_id": red_id,
        "total_nodos": total,
        "conteo": conteo,
        "porcentaje": {k: (round(100.0 * v / total, 1) if total else 0.0) for k, v in conteo.items()},
        "porcentaje_validado_campo": round(100.0 * conteo["validado_campo"] / total, 1) if total else 0.0,
        "calculado_en": meta[0].isoformat() if meta and meta[0] else None,
        "supuestos_banda": meta[1] if meta else None,
    }


# F24d (D-M2b-4): presupuesto de tiempo del Monte Carlo. El límite blando de la tarea es de
# 270 s; pasado el presupuesto se cierran las muestras ya hechas (si son al menos
# MC_MUESTRAS_MIN) y los supuestos lo declaran. Nunca se inventa una muestra.
MC_PRESUPUESTO_S = float(os.getenv("CONFIANZA_PRESUPUESTO_S", "200"))
MC_MUESTRAS_MIN = 10
# Versión del método: forma parte de la huella; si cambia, la banda se recalcula.
MC_VERSION = "f24d-toolkit-1"
PSI_A_MCA = 0.703070


def huella_banda(ruta_inp: str, niveles: dict[str, int], muestras: int, semilla: int, hora_objetivo: int | None) -> str:
    """Huella de todo lo que determina la banda (F24d, D-M2b-4).

    El Monte Carlo es reproducible (semilla fija): con el mismo modelo, la misma variación de
    demanda por nudo y los mismos parámetros da la misma banda. La simulación periódica lo
    encolaba cada hora para cada red; con la huella, si nada cambió no se repite.
    """
    import hashlib

    h = hashlib.sha256()
    with open(ruta_inp, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    variacion = sorted((str(n), MC_VARIACION_DEMANDA.get(int(v), 0.20)) for n, v in niveles.items())
    h.update(
        json.dumps(
            [MC_VERSION, muestras, semilla, hora_objetivo, MC_VARIACION_C, variacion], separators=(",", ":")
        ).encode()
    )
    return h.hexdigest()


class _RedToolkit:
    """La red abierta una sola vez en el toolkit de EPANET 2.2 (F24d, D-M2b-4).

    Antes, cada muestra escribía el .inp, corría EPANET como un proceso de simulación entero
    y leía el binario completo con pandas (un 40 % del tiempo era escribir y leer). Aquí cada
    muestra cambia la rugosidad y la demanda en memoria y avanza la hidráulica solo hasta la
    hora de referencia.
    """

    def __init__(self, ruta_inp: str, directorio: str) -> None:
        from wntr.epanet import toolkit
        from wntr.epanet.util import EN

        self.EN = EN
        self.en = toolkit.ENepanet(version=2.2)
        self.en.ENopen(ruta_inp, os.path.join(directorio, "mc.rpt"), os.path.join(directorio, "mc.bin"))
        # Unidades del archivo: con caudales en unidades de EE. UU. la presión sale en psi
        self.factor_presion = PSI_A_MCA if self.en.ENgetflowunits() <= 4 else 1.0
        self.en.ENopenH()

    def indices_nudos(self, nombres: list[str]) -> list[int]:
        return [self.en.ENgetnodeindex(n) for n in nombres]

    def indices_tuberias(self, nombres: list[str]) -> list[int]:
        return [self.en.ENgetlinkindex(n) for n in nombres]

    def rugosidad(self, i: int) -> float:
        return float(self.en.ENgetlinkvalue(i, self.EN.ROUGHNESS))

    def poner_rugosidad(self, i: int, v: float) -> None:
        self.en.ENsetlinkvalue(i, self.EN.ROUGHNESS, v)

    def demanda(self, i: int) -> float:
        return float(self.en.ENgetnodevalue(i, self.EN.BASEDEMAND))

    def poner_demanda(self, i: int, v: float) -> None:
        self.en.ENsetnodevalue(i, self.EN.BASEDEMAND, v)

    def correr(self, nudos: list[int], hasta_s: int, cada_hora: bool = False) -> dict[int, np.ndarray]:
        """Hidráulica desde 0 hasta ``hasta_s``; presiones (mca) a esa hora o a cada hora entera."""
        en, EN = self.en, self.EN
        en.ENinitH(0)
        en.errcodelist = []
        salida: dict[int, np.ndarray] = {}
        while True:
            t = en.ENrunH()
            if t > hasta_s:
                break
            if (cada_hora and t % 3600 == 0) or t == hasta_s:
                salida[t] = (
                    np.fromiter((en.ENgetnodevalue(i, EN.PRESSURE) for i in nudos), dtype=float, count=len(nudos))
                    * self.factor_presion
                )
            if t >= hasta_s or en.ENnextH() <= 0:
                break
        return salida

    def cerrar(self) -> None:
        try:
            self.en.ENcloseH()
        finally:
            self.en.ENclose()


def calcular_banda_montecarlo(
    ruta_inp: str,
    niveles: dict[str, int],
    muestras: int = MC_MUESTRAS,
    semilla: int = MC_SEMILLA,
    hora_objetivo: int | None = None,
    presupuesto_s: float | None = None,
) -> dict:
    """
    Banda p05–p95 de presión por nodo en la hora pico del modelo.

    - Hora pico: la de menor presión media de los nudos en la corrida base.
      Con ``hora_objetivo`` (0–23, F12: hora prevista de una visita de campo)
      se usa esa hora del patrón en lugar de la pico.
    - Cada muestra: C de cada tubería × U(1−vC, 1+vC); demanda base de cada
      nudo × N(1, vD(nivel)) truncada en 0. Simula hasta la hora pico.
    - F24d: con el toolkit de EPANET sobre la red abierta una vez, con un
      presupuesto de tiempo (``presupuesto_s``) y el tiempo de cada etapa en
      ``etapas_s``.
    Devuelve {nodo: (p05, p95, referencia)} y los supuestos usados.
    """
    import time

    import wntr

    from epanet.simulator import ajustar_tiempos

    t0 = time.perf_counter()
    etapas: dict[str, float] = {}
    presupuesto = MC_PRESUPUESTO_S if presupuesto_s is None else presupuesto_s
    wn = wntr.network.WaterNetworkModel(ruta_inp)
    ajustar_tiempos(wn, 24)  # F25: pasos del modelo, resultados horarios
    wn.options.time.duration = 24 * 3600
    juntas = list(wn.junction_name_list)
    tuberias = list(wn.pipe_name_list)
    nodos = list(wn.node_name_list)
    toolkit_log = logging.getLogger("wntr.epanet.toolkit")
    nivel_log = toolkit_log.level
    with tempfile.TemporaryDirectory(prefix="aq_mc_") as d:
        ruta = os.path.join(d, "mc.inp")
        wntr.network.write_inpfile(wn, ruta, version=2.2)
        del wn
        etapas["lectura"] = round(time.perf_counter() - t0, 3)
        # Las advertencias de EPANET (presiones negativas) salen en cada paso: no se repiten aquí
        toolkit_log.setLevel(logging.ERROR)
        red = _RedToolkit(ruta, d)
        try:
            t = time.perf_counter()
            ix_nodos = red.indices_nudos(nodos)
            pos = {n: k for k, n in enumerate(nodos)}
            pos_juntas = np.array([pos[j] for j in juntas], dtype=int)
            base = red.correr(ix_nodos, 24 * 3600, cada_hora=True)
            if hora_objetivo is not None:
                if not 0 <= int(hora_objetivo) <= 23:
                    raise ValueError("hora_objetivo debe estar entre 0 y 23")
                t_pico = int(hora_objetivo) * 3600
                if t_pico not in base:
                    raise ValueError(f"La simulación base no tiene la hora {hora_objetivo}")
            else:
                t_pico = min(base, key=lambda k: (float(base[k][pos_juntas].mean()) if len(pos_juntas) else 0.0, k))
            hora_pico = t_pico // 3600
            referencia = base[t_pico]
            etapas["base"] = round(time.perf_counter() - t, 3)

            ix_tub = red.indices_tuberias(tuberias)
            c_orig = [red.rugosidad(i) for i in ix_tub]
            ix_jun = red.indices_nudos(juntas)
            d_orig = [
                (i, red.demanda(i), MC_VARIACION_DEMANDA.get(niveles.get(j, 1), 0.20))
                for i, j in zip(ix_jun, juntas, strict=True)
            ]

            rng = np.random.default_rng(semilla)
            valores: list[np.ndarray] = []
            fallidas = 0
            corte_por_tiempo = False
            logger.info(
                "[CONFIANZA] Monte Carlo de %s: %s muestras hasta la hora %s (%s nudos, presupuesto %.0f s)",
                ruta_inp,
                muestras,
                hora_pico,
                len(juntas),
                presupuesto,
            )
            t = time.perf_counter()
            for k in range(muestras):
                if k >= MC_MUESTRAS_MIN and time.perf_counter() - t0 > presupuesto:
                    corte_por_tiempo = True
                    logger.warning(
                        "[CONFIANZA] Presupuesto de %.0f s agotado: banda con %s de %s muestras",
                        presupuesto,
                        k,
                        muestras,
                    )
                    break
                if k and k % 5 == 0:
                    logger.info("[CONFIANZA] Monte Carlo: %s/%s muestras", k, muestras)
                # Mismo orden de números aleatorios que antes de F24d: tuberías y luego nudos
                for i, c0 in zip(ix_tub, c_orig, strict=True):
                    red.poner_rugosidad(i, c0 * rng.uniform(1 - MC_VARIACION_C, 1 + MC_VARIACION_C))
                for i, d0, sd in d_orig:
                    red.poner_demanda(i, max(0.0, d0 * rng.normal(1.0, sd)))
                try:
                    r = red.correr(ix_nodos, t_pico)
                    if t_pico in r:
                        valores.append(r[t_pico])
                    else:
                        fallidas += 1
                except Exception as exc:  # una muestra que EPANET no resuelve no se inventa
                    fallidas += 1
                    logger.warning("[CONFIANZA] Muestra Monte Carlo fallida: %s", exc, exc_info=True)
            etapas["muestras"] = round(time.perf_counter() - t, 3)
        finally:
            red.cerrar()
            toolkit_log.setLevel(nivel_log)

    banda = {}
    if len(valores) >= 2:
        matriz = np.vstack(valores)
        p05 = np.percentile(matriz, 5, axis=0)
        p95 = np.percentile(matriz, 95, axis=0)
        banda = {n: (float(p05[k]), float(p95[k]), float(referencia[k])) for k, n in enumerate(nodos)}
    etapas["total"] = round(time.perf_counter() - t0, 3)

    supuestos = {
        "metodo": "montecarlo",
        "muestras": len(valores) + fallidas,
        "muestras_pedidas": muestras,
        "muestras_fallidas": fallidas,
        "semilla": semilla,
        "percentiles": [5, 95],
        "variacion_rugosidad_c": MC_VARIACION_C,
        "variacion_demanda_por_nivel": {NIVELES[k]: v for k, v in MC_VARIACION_DEMANDA.items()},
        "hora_referencia": hora_pico,
        "criterio_hora": "hora_objetivo" if hora_objetivo is not None else "hora_pico",
        "nota": "Banda de sensibilidad del modelo bajo los supuestos indicados; no es una medición.",
    }
    if corte_por_tiempo:
        supuestos["corte_por_tiempo"] = (
            f"Se cerró con {len(valores) + fallidas} de {muestras} muestras al agotar el presupuesto de "
            f"{presupuesto:.0f} s."
        )
    logger.info("[CONFIANZA] Monte Carlo terminado: etapas (s) %s", etapas)
    return {"banda": banda, "hora_referencia": hora_pico, "supuestos": supuestos, "etapas_s": etapas}


_COLUMNAS_BANDA = (("n", "text"), ("pmin", "float8"), ("pmax", "float8"), ("ref", "float8"))


def guardar_banda(db: Session, red_id: int, resultado: dict) -> int:
    """Guarda la banda p05–p95 de cada nodo con COPY + un solo UPDATE (paso 0A de F27).

    Con 4.800 nodos, un UPDATE por fila tardaba 2,7 s; así, décimas.
    """
    from api.core.copia import copiar_filas, crear_tabla_temporal

    banda = resultado["banda"]
    if not banda:
        return 0
    crear_tabla_temporal(db, "_carga_banda", _COLUMNAS_BANDA)
    copiar_filas(
        db,
        "_carga_banda",
        _COLUMNAS_BANDA,
        ((n, round(v[0], 4), round(v[1], 4), round(v[2], 4)) for n, v in banda.items()),
    )
    db.execute(
        text("""
            UPDATE node_confidence c SET
                estimated_min_pressure = b.pmin, estimated_max_pressure = b.pmax,
                reference_pressure = b.ref, reference_hour = :h,
                band_assumptions = CAST(:sup AS JSONB)
              FROM _carga_banda b
             WHERE c.network_id = :m AND c.node_id = b.n
        """),
        {"m": red_id, "h": resultado["hora_referencia"], "sup": json.dumps(resultado["supuestos"])},
    )
    db.commit()
    return len(banda)


def _huella_guardada(db: Session, red_id: int) -> str | None:
    """Huella de la banda guardada si TODOS los nodos con nivel la tienen; si no, ``None``."""
    fila = db.execute(
        text("""
            SELECT COUNT(*) FILTER (WHERE estimated_min_pressure IS NULL) AS sin_banda,
                   MIN(band_assumptions->>'huella') AS h1, MAX(band_assumptions->>'huella') AS h2
              FROM node_confidence WHERE network_id = :m
        """),
        {"m": red_id},
    ).fetchone()
    if not fila or fila[0] or fila[1] is None or fila[1] != fila[2]:
        return None
    return str(fila[1])


def recalcular_confianza(
    db: Session,
    red_id: int,
    ruta_inp: str | None = None,
    con_banda: bool = True,
    muestras: int = MC_MUESTRAS,
) -> dict:
    """Niveles + (opcional) banda Monte Carlo del modelo activo.

    F24d (D-M2b-4): mide cada etapa (``etapas_s``), no repite el Monte Carlo si la huella
    del modelo y de los supuestos no cambió (es reproducible: daría la misma banda) y no
    deja una transacción abierta mientras simula (antes quedaba "idle in transaction"
    varios minutos con la tabla tomada).
    """
    import time

    t0 = time.perf_counter()
    conteo = recalcular_niveles(db, red_id)
    etapas: dict[str, Any] = {"niveles": round(time.perf_counter() - t0, 3)}
    bandas = 0
    banda_vigente = False
    if con_banda and ruta_inp and os.path.exists(ruta_inp):
        niveles: dict[Any, Any] = {
            fila[0]: fila[1]
            for fila in db.execute(
                text("SELECT node_id AS nodo_id, level AS nivel FROM node_confidence WHERE network_id = :m"),
                {"m": red_id},
            ).fetchall()
        }
        huella = huella_banda(ruta_inp, niveles, muestras, MC_SEMILLA, None)
        guardada = _huella_guardada(db, red_id)
        # Cierra la transacción de lectura antes de los minutos de simulación
        db.commit()
        if guardada == huella:
            banda_vigente = True
            logger.info("[CONFIANZA] red=%s: banda vigente (mismo modelo y supuestos), no se repite", red_id)
        else:
            resultado = calcular_banda_montecarlo(ruta_inp, niveles, muestras=muestras)
            resultado["supuestos"]["huella"] = huella
            etapas["montecarlo"] = resultado.get("etapas_s")
            t = time.perf_counter()
            bandas = guardar_banda(db, red_id, resultado)
            etapas["guardar"] = round(time.perf_counter() - t, 3)
    etapas["total"] = round(time.perf_counter() - t0, 3)
    return {
        "red_id": red_id,
        "conteo": conteo,
        "nodos_con_banda": bandas,
        "banda_vigente": banda_vigente,
        "etapas_s": etapas,
        "calculado_en": datetime.now(UTC).isoformat(),
    }
