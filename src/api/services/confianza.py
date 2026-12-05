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


def recalcular_niveles(db: Session, municipio_id: int) -> dict[str, int]:
    """
    Recalcula el nivel N0–N3 de todos los nodos activos del municipio (solo SQL,
    barato: se llama tras cada simulación, aprobación o medición). No toca la
    banda Monte Carlo ya calculada.

    F11: N2 y N3 cuentan solo para la versión activa del modelo
    (``municipios.modelo_version_id``): la calibración aprobada debe haber
    producido esa versión y la medición debe haberse comparado contra ella.
    Reemplazar o recargar la red los invalida hasta calibrar o medir de nuevo.
    """
    db.execute(
        text("""
            WITH red AS (
                SELECT modelo_version_id AS mv FROM municipios WHERE id = :m
            ),
            evidencia AS (
                SELECT
                    n.municipio_id,
                    n.id AS nodo_id,
                    red.mv,
                    sim.ult_sim,
                    cal.cal_id,
                    med.med_id,
                    med.fecha_hora AS ult_val,
                    med.delta_mca
                FROM nodos n
                CROSS JOIN red
                LEFT JOIN LATERAL (
                    SELECT MAX(r.timestamp) AS ult_sim
                    FROM resultados_simulacion r
                    WHERE r.municipio_id = n.municipio_id AND r.nodo_id = n.id
                ) sim ON true
                LEFT JOIN LATERAL (
                    SELECT c.id AS cal_id
                    FROM nodos_ajustados na
                    JOIN calibraciones c ON c.id = na.calibracion_id
                    WHERE c.municipio_id = n.municipio_id AND na.nodo_id = n.id
                      AND c.estado = 'aprobado'
                      -- F11: N2 solo si la calibración produjo la versión activa del modelo
                      AND (red.mv IS NULL OR c.modelo_version_id = red.mv)
                    ORDER BY c.aprobado_en DESC NULLS LAST
                    LIMIT 1
                ) cal ON true
                LEFT JOIN LATERAL (
                    SELECT m.id AS med_id, m.fecha_hora, m.delta_mca
                    FROM mediciones_campo m
                    WHERE m.municipio_id = n.municipio_id AND m.nodo_id = n.id
                      AND m.presion_simulada_mca IS NOT NULL
                      AND m.fecha_hora > NOW() - make_interval(days => :dias_val)
                      -- F11: N3 solo con mediciones comparadas contra la versión activa
                      AND (red.mv IS NULL OR m.modelo_version_id = red.mv)
                    ORDER BY m.fecha_hora DESC
                    LIMIT 1
                ) med ON true
                WHERE n.municipio_id = :m AND n.activo = TRUE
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
            INSERT INTO confianza_nodo (
                municipio_id, nodo_id, nivel, nivel_confianza, ultima_simulacion,
                calibracion_id, medicion_id, ultima_validacion, delta_mca, modelo_version_id, actualizado_en
            )
            SELECT municipio_id, nodo_id, nivel,
                   CASE nivel WHEN 3 THEN 'validado_campo' WHEN 2 THEN 'calibrado_facturacion'
                              WHEN 1 THEN 'simulado' ELSE 'topologia' END,
                   ult_sim, cal_id, med_id, ult_val, delta_mca, mv, NOW()
            FROM clasif
            ON CONFLICT (municipio_id, nodo_id) DO UPDATE SET
                nivel = EXCLUDED.nivel,
                nivel_confianza = EXCLUDED.nivel_confianza,
                ultima_simulacion = EXCLUDED.ultima_simulacion,
                calibracion_id = EXCLUDED.calibracion_id,
                medicion_id = EXCLUDED.medicion_id,
                ultima_validacion = EXCLUDED.ultima_validacion,
                delta_mca = EXCLUDED.delta_mca,
                modelo_version_id = EXCLUDED.modelo_version_id,
                actualizado_en = NOW()
        """),
        {"m": municipio_id, "dias_val": VENTANA_VALIDACION_DIAS, "horas_sim": VENTANA_SIMULACION_HORAS},
    )
    # Nodos que dejaron de existir/activos no deben conservar un nivel
    db.execute(
        text("""
            DELETE FROM confianza_nodo c
            WHERE c.municipio_id = :m
              AND NOT EXISTS (SELECT 1 FROM nodos n WHERE n.municipio_id = c.municipio_id
                              AND n.id = c.nodo_id AND n.activo = TRUE)
        """),
        {"m": municipio_id},
    )
    db.commit()
    return resumen_niveles(db, municipio_id)["conteo"]


def resumen_niveles(db: Session, municipio_id: int) -> dict:
    rows = db.execute(
        text("""
            SELECT nivel, COUNT(*) FROM confianza_nodo
            WHERE municipio_id = :m GROUP BY nivel
        """),
        {"m": municipio_id},
    ).fetchall()
    conteo = {NIVELES[i]: 0 for i in range(4)}
    for nivel, n in rows:
        conteo[NIVELES[int(nivel)]] = int(n)
    total = sum(conteo.values())
    meta = db.execute(
        text("""
            SELECT MAX(actualizado_en),
                   (ARRAY_AGG(supuestos_banda) FILTER (WHERE supuestos_banda IS NOT NULL))[1]
            FROM confianza_nodo WHERE municipio_id = :m
        """),
        {"m": municipio_id},
    ).fetchone()
    return {
        "municipio_id": municipio_id,
        "total_nodos": total,
        "conteo": conteo,
        "porcentaje": {k: (round(100.0 * v / total, 1) if total else 0.0) for k, v in conteo.items()},
        "porcentaje_validado_campo": round(100.0 * conteo["validado_campo"] / total, 1) if total else 0.0,
        "calculado_en": meta[0].isoformat() if meta and meta[0] else None,
        "supuestos_banda": meta[1] if meta else None,
    }


def calcular_banda_montecarlo(
    ruta_inp: str,
    niveles: dict[str, int],
    muestras: int = MC_MUESTRAS,
    semilla: int = MC_SEMILLA,
    hora_objetivo: int | None = None,
) -> dict:
    """
    Banda p05–p95 de presión por nodo en la hora pico del modelo.

    - Hora pico: la de menor presión media de los nudos en la corrida base.
      Con ``hora_objetivo`` (0–23, F12: hora prevista de una visita de campo)
      se usa esa hora del patrón en lugar de la pico.
    - Cada muestra: C de cada tubería × U(1−vC, 1+vC); demanda base de cada
      nudo × N(1, vD(nivel)) truncada en 0. Simula hasta la hora pico.
    Devuelve {nodo: (p05, p95, referencia)} y los supuestos usados.
    """
    import wntr

    from epanet.simulator import ajustar_tiempos

    wn = wntr.network.WaterNetworkModel(ruta_inp)
    ajustar_tiempos(wn, 24)  # F25: pasos del modelo, resultados horarios

    def correr(duracion_h: int):
        wn.options.time.duration = duracion_h * 3600
        with tempfile.TemporaryDirectory(prefix="aq_mc_") as d:
            return wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=os.path.join(d, "mc"))

    juntas = list(wn.junction_name_list)
    base = correr(24).node["pressure"]
    if hora_objetivo is not None:
        if not 0 <= int(hora_objetivo) <= 23:
            raise ValueError("hora_objetivo debe estar entre 0 y 23")
        t_pico = int(hora_objetivo) * 3600
        if t_pico not in base.index:
            raise ValueError(f"La simulación base no tiene la hora {hora_objetivo}")
    else:
        media_hora = base[juntas].mean(axis=1)
        t_pico = int(media_hora.idxmin())
    hora_pico = t_pico // 3600
    referencia = base.loc[t_pico]

    tuberias = list(wn.pipe_name_list)
    c_orig = {p: wn.get_link(p).roughness for p in tuberias}
    d_orig = {}
    for j in juntas:
        tsl = wn.get_node(j).demand_timeseries_list
        if tsl and len(tsl) > 0:
            d_orig[j] = tsl[0].base_value

    rng = np.random.default_rng(semilla)
    duracion = max(hora_pico, 1)
    valores: dict[str, list[float]] = {n: [] for n in referencia.index}
    fallidas = 0
    logger.info(
        "[CONFIANZA] Monte Carlo de %s: %s muestras hasta la hora %s (%s nudos)",
        ruta_inp,
        muestras,
        hora_pico,
        len(juntas),
    )
    for i in range(muestras):
        if i and i % 5 == 0:
            logger.info("[CONFIANZA] Monte Carlo: %s/%s muestras", i, muestras)
        for p in tuberias:
            wn.get_link(p).roughness = c_orig[p] * rng.uniform(1 - MC_VARIACION_C, 1 + MC_VARIACION_C)
        for j, d0 in d_orig.items():
            sd = MC_VARIACION_DEMANDA.get(niveles.get(j, 1), 0.20)
            wn.get_node(j).demand_timeseries_list[0].base_value = max(0.0, d0 * rng.normal(1.0, sd))
        try:
            pres = correr(duracion).node["pressure"]
            fila = pres.loc[t_pico] if t_pico in pres.index else pres.iloc[-1]
            for n, v in fila.items():
                valores[n].append(float(v))
        except Exception as exc:  # una muestra que EPANET no resuelve no se inventa
            fallidas += 1
            logger.warning("[CONFIANZA] Muestra Monte Carlo fallida: %s", exc, exc_info=True)

    banda = {}
    for n, vs in valores.items():
        if len(vs) >= 2:
            banda[n] = (float(np.percentile(vs, 5)), float(np.percentile(vs, 95)), float(referencia[n]))

    supuestos = {
        "metodo": "montecarlo",
        "muestras": muestras,
        "muestras_fallidas": fallidas,
        "semilla": semilla,
        "percentiles": [5, 95],
        "variacion_rugosidad_c": MC_VARIACION_C,
        "variacion_demanda_por_nivel": {NIVELES[k]: v for k, v in MC_VARIACION_DEMANDA.items()},
        "hora_referencia": hora_pico,
        "criterio_hora": "hora_objetivo" if hora_objetivo is not None else "hora_pico",
        "nota": "Banda de sensibilidad del modelo bajo los supuestos indicados; no es una medición.",
    }
    return {"banda": banda, "hora_referencia": hora_pico, "supuestos": supuestos}


_COLUMNAS_BANDA = (("n", "text"), ("pmin", "float8"), ("pmax", "float8"), ("ref", "float8"))


def guardar_banda(db: Session, municipio_id: int, resultado: dict) -> int:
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
            UPDATE confianza_nodo c SET
                presion_min_estimada = b.pmin, presion_max_estimada = b.pmax,
                presion_referencia = b.ref, hora_referencia = :h,
                supuestos_banda = CAST(:sup AS JSONB)
              FROM _carga_banda b
             WHERE c.municipio_id = :m AND c.nodo_id = b.n
        """),
        {"m": municipio_id, "h": resultado["hora_referencia"], "sup": json.dumps(resultado["supuestos"])},
    )
    db.commit()
    return len(banda)


def recalcular_confianza(
    db: Session,
    municipio_id: int,
    ruta_inp: str | None = None,
    con_banda: bool = True,
    muestras: int = MC_MUESTRAS,
) -> dict:
    """Niveles + (opcional) banda Monte Carlo del modelo activo."""
    conteo = recalcular_niveles(db, municipio_id)
    bandas = 0
    if con_banda and ruta_inp and os.path.exists(ruta_inp):
        niveles: dict[Any, Any] = {
            fila[0]: fila[1]
            for fila in db.execute(
                text("SELECT nodo_id, nivel FROM confianza_nodo WHERE municipio_id = :m"),
                {"m": municipio_id},
            ).fetchall()
        }
        resultado = calcular_banda_montecarlo(ruta_inp, niveles, muestras=muestras)
        bandas = guardar_banda(db, municipio_id, resultado)
    return {
        "municipio_id": municipio_id,
        "conteo": conteo,
        "nodos_con_banda": bandas,
        "calculado_en": datetime.now(UTC).isoformat(),
    }
