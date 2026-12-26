# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Estado de presión de una red según la última simulación (paso 0 de F9).

Una sola fuente para `/mapa`: las alertas agrupadas de presión que deja
`check_alertas` (F5) y los umbrales de `ServicioNormativo`. Antes la pantalla
se contradecía (verificación de F12 en el PC del usuario): el conteo "bajo
15 mca" leía una presión que las teselas de Martin no publican (siempre 0) y
"Sin alarmas" solo miraba las alertas de IA sobre telemetría, mientras había
una alerta vigente de la simulación con nodos entre 3 y 5 mca.

Ahora el panel, el contador de la barra superior y los ■/▲ del mapa salen de
aquí:
- cada alerta agrupada vigente (`origen = 'simulacion'`, `activa`) da su
  periodo, su umbral y su conteo de nodos (`detalle`);
- los nodos de cada alerta se obtienen con la misma consulta y el mismo umbral
  que usó `check_alertas` sobre ese periodo, así el mapa marca exactamente los
  nodos que cuenta la alerta;
- sin alerta vigente de un tipo, el conteo es 0 si la regla existe, o "sin
  regla" si no (p. ej. red sin población para el Art. 61).
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.local_time import iso_utc
from api.services.normativo import ServicioNormativo

logger = logging.getLogger(__name__)


def _nodos_fuera(db: Session, red_id: int, tipo: str, umbral: float, inicio: str, fin: str) -> list[dict[str, Any]]:
    """Nodos fuera del umbral en el periodo, con la consulta de `check_alertas`."""
    agregado = "MIN(r.pressure)" if tipo == "presion_baja" else "MAX(r.pressure)"
    comparacion = "<" if tipo == "presion_baja" else ">"
    orden = "ASC" if tipo == "presion_baja" else "DESC"
    filas = db.execute(
        text(f"""
        SELECT r.node_id AS nodo_id, {agregado} AS presion
          FROM simulation_results r
          JOIN nodes n ON n.network_id = r.network_id AND n.id = r.node_id
         WHERE r.network_id = :red AND r.timestamp >= :ini AND r.timestamp < :fin
           AND r.pressure IS NOT NULL AND n.type = 'junction'
         GROUP BY r.node_id
        HAVING {agregado} {comparacion} :umbral
         ORDER BY 2 {orden}, 1
    """),
        {"red": red_id, "ini": datetime.fromisoformat(inicio), "fin": datetime.fromisoformat(fin), "umbral": umbral},
    ).fetchall()
    return [{"nodo_id": f[0], "presion_mca": round(float(f[1]), 3)} for f in filas]


def estado_presion_red(db: Session, red_id: int) -> dict[str, Any]:
    """Conteos, nodos y alertas de presión vigentes de la red (ver el módulo)."""
    umbrales = ServicioNormativo(db).umbrales_presion_red(red_id)
    alertas = (
        db.execute(
            text("""
        SELECT id, type AS tipo, severity AS severidad, description AS descripcion,
               suggested_action AS accion_sugerida, created_at, detail AS detalle
          FROM alerts
         WHERE network_id = :red AND is_active AND origin = 'simulacion' AND type IN ('presion_baja', 'presion_alta')
         ORDER BY created_at DESC, id DESC
    """),
            {"red": red_id},
        )
        .mappings()
        .all()
    )

    por_tipo: dict[str, dict[str, Any]] = {}
    for a in alertas:
        if a["tipo"] in por_tipo:
            continue  # la más reciente de cada tipo (check_alertas desactiva las anteriores)
        detalle = a["detalle"] or {}
        periodo = detalle.get("periodo") or {}
        umbral = detalle.get("umbral_mca")
        nodos: list[dict[str, Any]] = []
        if umbral is not None and periodo.get("inicio") and periodo.get("fin"):
            nodos = _nodos_fuera(db, red_id, a["tipo"], float(umbral), periodo["inicio"], periodo["fin"])
        conteo = detalle.get("nodos_afectados")
        if conteo is not None and len(nodos) != int(conteo):
            # Los resultados de ese periodo cambiaron después de la alerta: se dice, no se maquilla.
            logger.warning(
                "Red %s: la alerta %s cuenta %s nodos y los resultados actuales dan %s",
                red_id,
                a["id"],
                conteo,
                len(nodos),
            )
        por_tipo[a["tipo"]] = {
            "alerta_id": a["id"],
            "conteo": int(conteo) if conteo is not None else len(nodos),
            "evaluados": detalle.get("nodos_evaluados"),
            "umbral_mca": umbral,
            "regla": detalle.get("regla"),
            "periodo": periodo or None,
            "nodos": nodos,
            "nodos_coinciden": conteo is None or len(nodos) == int(conteo),
        }

    def resumen(tipo: str, clave: str) -> dict[str, Any]:
        regla = umbrales[clave]
        if tipo in por_tipo:
            return {**por_tipo[tipo], "sin_regla": False}
        if regla.get("valor") is None:
            return {
                "conteo": None,
                "sin_regla": True,
                "nota": regla.get("nota"),
                "nodos": [],
                "umbral_mca": None,
                "evaluados": None,
                "periodo": None,
            }
        return {
            "conteo": 0,
            "sin_regla": False,
            "nodos": [],
            "umbral_mca": regla.get("valor"),
            "evaluados": None,
            "periodo": None,
        }

    return {
        "red_id": red_id,
        "fuente": "Alertas agrupadas de la última simulación (F5) con los umbrales de auditoria_reglas",
        "umbrales": {"minima": umbrales["minima"].get("valor"), "maxima": umbrales["maxima"].get("valor")},
        "bajo_minimo": resumen("presion_baja", "minima"),
        "sobre_maximo": resumen("presion_alta", "maxima"),
        "alertas": [
            {
                "id": a["id"],
                "tipo": a["tipo"],
                "severidad": a["severidad"],
                "descripcion": a["descripcion"],
                "accion_sugerida": a["accion_sugerida"],
                "creada_en": iso_utc(a["created_at"]),
                "periodo": (a["detalle"] or {}).get("periodo"),
                "nodos_afectados": (a["detalle"] or {}).get("nodos_afectados"),
                "peores": (a["detalle"] or {}).get("peores", []),
            }
            for a in alertas
            if por_tipo.get(a["tipo"], {}).get("alerta_id") == a["id"]
        ],
    }
