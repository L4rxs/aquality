# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Mediciones de campo (manómetro puntual y data-logger) — Semana 2.

- La presión se normaliza a mca en el servidor (mca, psi, bar, kPa).
- Cada medición se compara con la presión SIMULADA del nodo en la hora que
  contiene su fecha (date_bin 1 h, igual que la fusión de telemetría). Si no
  hay simulación de esa hora, la medición se guarda sin comparación (no se
  interpola ni se toma "la última").
- delta_mca = medido − simulado; error_porcentual = delta / simulado × 100.
- Cada carga recalcula los niveles de confianza: un nodo con medición
  comparada pasa a N3 (validado_campo).
"""

from __future__ import annotations

import io
import logging
import math
import uuid
from datetime import UTC, datetime, timedelta

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

FACTORES_A_MCA = {
    "mca": 1.0,
    "psi": 0.703070,  # 1 psi = 0.70307 m.c.a.
    "bar": 10.197162,  # 1 bar = 10.197 m.c.a.
    "kpa": 0.1019716,  # 1 kPa = 0.10197 m.c.a.
}
RANGO_MCA = (0.0, 150.0)  # rango físico aceptado para un manómetro de red
RADIO_GPS_M = 50.0  # distancia máxima captura GPS → nodo
TOLERANCIA_FUTURO = timedelta(minutes=5)
ANTIGUEDAD_MAXIMA = timedelta(days=365)

ALIAS_FECHA = ("fecha_hora", "timestamp", "fecha", "datetime", "time")
ALIAS_PRESION = ("presion_mca", "presion", "valor", "pressure", "value")


class MedicionError(ValueError):
    """Dato de campo inválido (se responde 400/404/422 sin guardar nada)."""

    def __init__(self, mensaje: str, http_status: int = 422):
        super().__init__(mensaje)
        self.http_status = http_status


def a_mca(valor: float, unidad: str) -> float:
    unidad = (unidad or "mca").strip().lower()
    if unidad not in FACTORES_A_MCA:
        raise MedicionError(f"Unidad '{unidad}' no soportada. Use: {', '.join(FACTORES_A_MCA)}")
    return float(valor) * FACTORES_A_MCA[unidad]


def validar_presion(p_mca: float) -> None:
    if p_mca is None or (isinstance(p_mca, float) and math.isnan(p_mca)):
        raise MedicionError("Presión vacía")
    if not (RANGO_MCA[0] <= p_mca <= RANGO_MCA[1]):
        raise MedicionError(
            f"Presión {p_mca:.2f} mca fuera del rango físico aceptado [{RANGO_MCA[0]:.0f}, {RANGO_MCA[1]:.0f}] mca"
        )


def validar_fecha(fh: datetime, ahora: datetime | None = None) -> datetime:
    if fh.tzinfo is None:
        raise MedicionError("fecha_hora debe incluir zona horaria (p. ej. -05:00)")
    ahora = ahora or datetime.now(UTC)
    if fh > ahora + TOLERANCIA_FUTURO:
        raise MedicionError("fecha_hora está en el futuro")
    if fh < ahora - ANTIGUEDAD_MAXIMA:
        raise MedicionError("fecha_hora tiene más de 365 días")
    return fh.astimezone(UTC)


def municipio_existe(db: Session, municipio_id: int) -> bool:
    return db.execute(text("SELECT 1 FROM municipios WHERE id = :m"), {"m": municipio_id}).fetchone() is not None


def resolver_nodo(
    db: Session,
    municipio_id: int,
    nodo_id: str | None,
    lat: float | None,
    lon: float | None,
) -> tuple[str, float | None]:
    """Nodo explícito o el nudo (junction) más cercano a la coordenada GPS."""
    if nodo_id:
        ok = db.execute(
            text("SELECT 1 FROM nodos WHERE municipio_id = :m AND id = :n AND activo"),
            {"m": municipio_id, "n": nodo_id},
        ).fetchone()
        if not ok:
            raise MedicionError(f"El nodo '{nodo_id}' no existe en la red", 404)
        if lat is None or lon is None:
            return nodo_id, None
        dist = db.execute(
            text("""
                SELECT ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography)
                FROM nodos WHERE municipio_id = :m AND id = :n
            """),
            {"m": municipio_id, "n": nodo_id, "lat": lat, "lon": lon},
        ).scalar()
        return nodo_id, float(dist) if dist is not None else None

    if lat is None or lon is None:
        raise MedicionError("Indique nodo_id o la coordenada GPS (lat, lon)", 422)
    row = db.execute(
        text("""
            SELECT id, ST_Distance(geom::geography,
                                   ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography) AS d
            FROM nodos
            WHERE municipio_id = :m AND activo AND tipo = 'junction' AND geom IS NOT NULL
              AND ST_DWithin(geom::geography,
                             ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :radio)
            ORDER BY d LIMIT 1
        """),
        {"m": municipio_id, "lat": lat, "lon": lon, "radio": RADIO_GPS_M},
    ).fetchone()
    if not row:
        raise MedicionError(
            f"No hay ningún nudo de la red a menos de {RADIO_GPS_M:.0f} m de la coordenada; "
            "seleccione el nodo manualmente",
            404,
        )
    return row[0], float(row[1])


def presion_simulada(
    db: Session, municipio_id: int, nodo_id: str, fh_utc: datetime
) -> tuple[float | None, datetime | None]:
    row = db.execute(
        text("""
            SELECT presion, timestamp FROM resultados_simulacion
            WHERE municipio_id = :m AND nodo_id = :n
              AND timestamp = date_bin('1 hour', CAST(:t AS timestamptz), TIMESTAMPTZ '2000-01-01 00:00:00+00')
        """),
        {"m": municipio_id, "n": nodo_id, "t": fh_utc},
    ).fetchone()
    if not row or row[0] is None:
        return None, None
    return float(row[0]), row[1]


def comparar(medido: float, simulado: float | None) -> dict:
    if simulado is None:
        return {"presion_simulada_mca": None, "delta_mca": None, "error_porcentual": None}
    delta = medido - simulado
    pct = (delta / simulado * 100.0) if abs(simulado) > 1e-9 else None
    return {
        "presion_simulada_mca": round(simulado, 4),
        "delta_mca": round(delta, 4),
        "error_porcentual": round(pct, 4) if pct is not None else None,
    }


def nivel_nodo(db: Session, municipio_id: int, nodo_id: str) -> dict | None:
    row = db.execute(
        text("SELECT nivel, nivel_confianza FROM confianza_nodo WHERE municipio_id = :m AND nodo_id = :n"),
        {"m": municipio_id, "n": nodo_id},
    ).fetchone()
    return {"nivel": int(row[0]), "nivel_confianza": row[1]} if row else None


def _insertar(db: Session, fila: dict) -> int | None:
    fila.setdefault("plan_visita_id", None)
    return db.execute(
        text("""
            INSERT INTO mediciones_campo (
                municipio_id, nodo_id, fecha_hora, presion_mca, tipo_captura,
                instrumento_codigo, observaciones, operario_id, geom_captura,
                distancia_nodo_m, lote_id, presion_simulada_mca, delta_mca,
                error_porcentual, simulacion_timestamp, plan_visita_id, modelo_version_id
            ) VALUES (
                :municipio_id, :nodo_id, :fecha_hora, :presion_mca, :tipo_captura,
                :instrumento_codigo, :observaciones, :operario_id,
                CASE WHEN :lat IS NULL OR :lon IS NULL THEN NULL
                     ELSE ST_SetSRID(ST_MakePoint(CAST(:lon AS float8), CAST(:lat AS float8)), 4326) END,
                :distancia_nodo_m, CAST(:lote_id AS uuid), :presion_simulada_mca, :delta_mca,
                :error_porcentual, :simulacion_timestamp, :plan_visita_id,
                -- F11: versión del modelo activa al comparar (N3 solo cuenta para esa versión)
                (SELECT modelo_version_id FROM municipios WHERE id = :municipio_id)
            )
            ON CONFLICT DO NOTHING
            RETURNING id
        """),
        fila,
    ).scalar()


def _validar_plan(db: Session, plan_visita_id: int | None, municipio_id: int, nodo: str) -> None:
    """F12: una lectura contra un plan debe ser de un punto de ese plan, abierto y de la misma red."""
    if plan_visita_id is None:
        return
    from api.services.visitas import PlanError, validar_lectura

    try:
        validar_lectura(db, plan_visita_id, municipio_id, nodo)
    except PlanError as e:
        raise MedicionError(str(e), e.http_status) from e


def registrar_puntual(
    db: Session,
    *,
    municipio_id: int,
    presion: float,
    unidad: str,
    fecha_hora: datetime,
    instrumento_codigo: str,
    operario_id: int | None,
    nodo_id: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    observaciones: str | None = None,
    plan_visita_id: int | None = None,
) -> dict:
    from api.services.confianza import recalcular_niveles

    if not municipio_existe(db, municipio_id):
        raise MedicionError("Red hidráulica no encontrada", 404)
    p_mca = a_mca(presion, unidad)
    validar_presion(p_mca)
    fh = validar_fecha(fecha_hora)
    nodo, distancia = resolver_nodo(db, municipio_id, nodo_id, lat, lon)
    _validar_plan(db, plan_visita_id, municipio_id, nodo)
    antes = nivel_nodo(db, municipio_id, nodo)

    sim, sim_ts = presion_simulada(db, municipio_id, nodo, fh)
    cmp = comparar(p_mca, sim)
    med_id = _insertar(
        db,
        {
            "municipio_id": municipio_id,
            "nodo_id": nodo,
            "fecha_hora": fh,
            "presion_mca": round(p_mca, 4),
            "tipo_captura": "manometro_puntual",
            "instrumento_codigo": instrumento_codigo.strip(),
            "observaciones": observaciones,
            "operario_id": operario_id,
            "lat": lat,
            "lon": lon,
            "distancia_nodo_m": round(distancia, 2) if distancia is not None else None,
            "lote_id": None,
            "simulacion_timestamp": sim_ts,
            "plan_visita_id": plan_visita_id,
            **cmp,
        },
    )
    db.commit()
    recalcular_niveles(db, municipio_id)
    despues = nivel_nodo(db, municipio_id, nodo)
    return {
        "id": med_id,
        "municipio_id": municipio_id,
        "nodo_id": nodo,
        "fecha_hora": fh.isoformat(),
        "presion_mca": round(p_mca, 4),
        "unidad_original": unidad,
        "distancia_nodo_m": round(distancia, 2) if distancia is not None else None,
        **cmp,
        "comparada": sim is not None,
        "motivo_sin_comparacion": None if sim is not None else "No hay simulación guardada para la hora de la medición",
        "confianza_antes": antes,
        "confianza_despues": despues,
        "plan_visita_id": plan_visita_id,
    }


def leer_csv_datalogger(contenido: bytes) -> pd.DataFrame:
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise MedicionError("El CSV debe estar en UTF-8", 400) from exc
    sep = ";" if texto.count(";") > texto.count(",") else ","
    try:
        df = pd.read_csv(io.StringIO(texto), sep=sep, dtype=str)
    except Exception as exc:
        raise MedicionError(f"CSV ilegible: {exc}", 400) from exc
    cols = {c.strip().lower(): c for c in df.columns}
    c_fecha = next((cols[a] for a in ALIAS_FECHA if a in cols), None)
    c_pres = next((cols[a] for a in ALIAS_PRESION if a in cols), None)
    if not c_fecha or not c_pres:
        raise MedicionError(
            "El CSV debe tener una columna de fecha ("
            + ", ".join(ALIAS_FECHA)
            + ") y una de presión ("
            + ", ".join(ALIAS_PRESION)
            + ")",
            400,
        )
    return df[[c_fecha, c_pres]].rename(columns={c_fecha: "fecha", c_pres: "presion"})


def registrar_datalogger(
    db: Session,
    *,
    municipio_id: int,
    contenido: bytes,
    unidad: str,
    instrumento_codigo: str,
    operario_id: int | None,
    zona_horaria: str = "America/Bogota",
    nodo_id: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    observaciones: str | None = None,
    plan_visita_id: int | None = None,
) -> dict:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    from api.services.confianza import recalcular_niveles

    if not municipio_existe(db, municipio_id):
        raise MedicionError("Red hidráulica no encontrada", 404)
    try:
        tz = ZoneInfo(zona_horaria)
    except ZoneInfoNotFoundError as exc:
        raise MedicionError(f"Zona horaria desconocida: {zona_horaria}", 400) from exc
    if (unidad or "mca").strip().lower() not in FACTORES_A_MCA:
        raise MedicionError(f"Unidad '{unidad}' no soportada. Use: {', '.join(FACTORES_A_MCA)}", 400)

    df = leer_csv_datalogger(contenido)
    if df.empty:
        raise MedicionError("El CSV no tiene filas", 400)
    nodo, distancia = resolver_nodo(db, municipio_id, nodo_id, lat, lon)
    _validar_plan(db, plan_visita_id, municipio_id, nodo)
    antes = nivel_nodo(db, municipio_id, nodo)
    lote = str(uuid.uuid4())

    rechazadas: list[dict] = []
    filas: list[dict] = []
    for i, r in df.iterrows():
        linea = int(i) + 2  # encabezado = línea 1
        try:
            ts = pd.to_datetime(str(r["fecha"]).strip(), errors="raise")
            fh = ts.to_pydatetime()
            if fh.tzinfo is None:
                fh = fh.replace(tzinfo=tz)
            fh = validar_fecha(fh)
            p_mca = a_mca(float(str(r["presion"]).strip().replace(",", ".")), unidad)
            validar_presion(p_mca)
        except MedicionError as e:
            rechazadas.append({"linea": linea, "error": str(e)})
            continue
        except Exception:
            logger.warning("Campo: fila del CSV con fecha o presión no interpretable; se rechaza", exc_info=True)
            rechazadas.append({"linea": linea, "error": "fecha o presión no interpretable"})
            continue
        sim, sim_ts = presion_simulada(db, municipio_id, nodo, fh)
        filas.append(
            {
                "municipio_id": municipio_id,
                "nodo_id": nodo,
                "fecha_hora": fh,
                "presion_mca": round(p_mca, 4),
                "tipo_captura": "datalogger_csv",
                "instrumento_codigo": instrumento_codigo.strip(),
                "observaciones": observaciones,
                "operario_id": operario_id,
                "lat": lat,
                "lon": lon,
                "distancia_nodo_m": round(distancia, 2) if distancia is not None else None,
                "lote_id": lote,
                "simulacion_timestamp": sim_ts,
                "plan_visita_id": plan_visita_id,
                **comparar(p_mca, sim),
            }
        )

    insertadas = [f for f in filas if _insertar(db, f) is not None]
    db.commit()
    recalcular_niveles(db, municipio_id)

    comparadas = [f for f in insertadas if f["delta_mca"] is not None]
    deltas = [f["delta_mca"] for f in comparadas]
    return {
        "lote_id": lote,
        "municipio_id": municipio_id,
        "nodo_id": nodo,
        "distancia_nodo_m": round(distancia, 2) if distancia is not None else None,
        "filas_csv": int(len(df)),
        "insertadas": len(insertadas),
        "duplicadas": len(filas) - len(insertadas),
        "rechazadas": rechazadas,
        "comparadas": len(comparadas),
        "sin_simulacion": len(insertadas) - len(comparadas),
        "mae_mca": round(sum(abs(d) for d in deltas) / len(deltas), 4) if deltas else None,
        "sesgo_mca": round(sum(deltas) / len(deltas), 4) if deltas else None,
        "desde": min((f["fecha_hora"] for f in insertadas), default=None),
        "hasta": max((f["fecha_hora"] for f in insertadas), default=None),
        "confianza_antes": antes,
        "confianza_despues": nivel_nodo(db, municipio_id, nodo),
        "plan_visita_id": plan_visita_id,
    }


def metricas(db: Session, municipio_id: int) -> dict:
    # F6: los umbrales |medido − simulado| salen de audit_rules (antes 2 y 5
    # mca fijos). Sin valor de la regla, el porcentaje es "Sin datos" (None).
    from api.services.normativo import ServicioNormativo

    validacion = ServicioNormativo(db).umbrales_validacion()
    adv, ala = validacion["advertencia"]["valor"], validacion["alarma"]["valor"]
    r = db.execute(
        text("""
            SELECT COUNT(*),
                   COUNT(delta_mca),
                   AVG(ABS(delta_mca)),
                   SQRT(AVG(delta_mca * delta_mca)),
                   AVG(delta_mca),
                   COUNT(DISTINCT nodo_id) FILTER (WHERE delta_mca IS NOT NULL),
                   COUNT(*) FILTER (WHERE tipo_captura = 'manometro_puntual'),
                   COUNT(*) FILTER (WHERE tipo_captura = 'datalogger_csv'),
                   COUNT(*) FILTER (WHERE ABS(delta_mca) <= CAST(:adv AS NUMERIC)),
                   COUNT(*) FILTER (WHERE ABS(delta_mca) <= CAST(:ala AS NUMERIC)),
                   MIN(fecha_hora), MAX(fecha_hora)
            FROM mediciones_campo WHERE municipio_id = :m
        """),
        {"m": municipio_id, "adv": adv, "ala": ala},
    ).one()
    total_nodos = (
        db.execute(text("SELECT COUNT(*) FROM nodos WHERE municipio_id = :m AND activo"), {"m": municipio_id}).scalar()
        or 0
    )
    n_cmp = int(r[1] or 0)
    f = lambda v: round(float(v), 4) if v is not None else None  # noqa: E731
    return {
        "municipio_id": municipio_id,
        "mediciones": int(r[0] or 0),
        "comparadas": n_cmp,
        "mae_mca": f(r[2]),
        "rmse_mca": f(r[3]),
        "sesgo_mca": f(r[4]),
        "nodos_medidos": int(r[5] or 0),
        "total_nodos": int(total_nodos),
        "porcentaje_nodos_medidos": round(100.0 * int(r[5] or 0) / total_nodos, 1) if total_nodos else 0.0,
        "por_tipo": {"manometro_puntual": int(r[6] or 0), "datalogger_csv": int(r[7] or 0)},
        # % de comparaciones con |Δ| dentro del umbral de advertencia y del de alarma
        "pct_dentro_advertencia": round(100.0 * int(r[8] or 0) / n_cmp, 1) if n_cmp and adv is not None else None,
        "pct_dentro_alarma": round(100.0 * int(r[9] or 0) / n_cmp, 1) if n_cmp and ala is not None else None,
        "umbrales_validacion": validacion,
        "desde": r[10].isoformat() if r[10] else None,
        "hasta": r[11].isoformat() if r[11] else None,
        "nota": "delta = medido − simulado de la misma hora; solo mediciones con simulación de esa hora.",
    }
