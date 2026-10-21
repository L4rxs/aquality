"""
Pronóstico hidraulico de la red (días futuros del calendario del mapa).

Corre EPANET hacia el futuro con la demanda prevista por N-HiTS
(predicciones_demanda) y guarda el estado por nodo y hora en pronosticos_red.
Donde no hay predicción (horizonte > 24h o nodo sin modelo) usa el patrón
de demanda del .inp.

Cola: simulacion (WNTR, concurrency=1).
"""
import logging
from datetime import timedelta
from typing import Dict, List, Optional

from celery import shared_task
from sqlalchemy import text

from api.core.database import SessionLocal
from src.epanet.simulator import proxima_hora, simulate_forecast

logger = logging.getLogger(__name__)

HORAS_PRONOSTICO = 168  # 7 días


def _demanda_nhits(municipio_id: int, inicio, horas: int) -> Dict[str, List[float]]:
    """Serie horaria continua de demanda N-HiTS (L/s) por nodo desde `inicio`."""
    with SessionLocal() as db:
        rows = db.execute(text("""
            SELECT nodo_id, timestamp, demanda_predicha
            FROM predicciones_demanda
            WHERE municipio_id = :m AND modelo = 'nhits'
              AND timestamp >= :ini AND timestamp < :fin
            ORDER BY nodo_id, timestamp
        """), {"m": municipio_id, "ini": inicio, "fin": inicio + timedelta(hours=horas)}).fetchall()

    por_nodo: Dict[str, Dict] = {}
    for nodo_id, ts, valor in rows:
        por_nodo.setdefault(nodo_id, {})[ts] = float(valor)

    series = {}
    for nodo_id, valores in por_nodo.items():
        serie = []
        # Solo el tramo continuo desde `inicio`: un hueco desalinearía las horas
        while inicio + timedelta(hours=len(serie)) in valores:
            serie.append(valores[inicio + timedelta(hours=len(serie))])
        if serie:
            series[nodo_id] = serie
    return series


@shared_task(
    name="api.tasks.forecast_tasks.generar_pronostico_red",
    queue="simulacion",
    soft_time_limit=1500,
    time_limit=1800,
)
def generar_pronostico_red(municipio_id: Optional[int] = None, horas: int = HORAS_PRONOSTICO) -> Dict:
    """Genera el pronóstico de un municipio, o de todos los activos si es None."""
    with SessionLocal() as db:
        if municipio_id is None:
            ids = [r[0] for r in db.execute(text(
                "SELECT id FROM municipios WHERE activo = TRUE ORDER BY id"
            )).fetchall()]
        else:
            ids = [municipio_id]

    resultados = []
    for mid in ids:
        inicio = proxima_hora()
        overrides = _demanda_nhits(mid, inicio, horas)
        resultados.append(simulate_forecast(mid, horas=horas, demand_overrides=overrides, inicio=inicio))

    exitosos = sum(1 for r in resultados if r.get("success"))
    logger.info("[PRONOSTICO] %d/%d municipios pronosticados", exitosos, len(resultados))
    return {"municipios": len(resultados), "exitosos": exitosos, "detalle": resultados}
