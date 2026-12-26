# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Modo contingencia (E0m): falla de una bomba, una captación, un tanque o una tubería.

Responde, con el modelo de la red y sin tocar ``red_activa.inp``, quién se queda
sin agua y desde qué hora, cuánto duran los tanques y en qué orden conviene
restablecer el servicio.

Cómo se simula la falla: el elemento se corta con un tramo auxiliar en serie que
se cierra a la hora de la falla. Cerrar el propio elemento no basta: un control
del modelo ("si el tanque baja, encienda la bomba") lo volvería a abrir. Ningún
control conoce el tramo auxiliar, así que el corte se mantiene hasta el final.

Sin presión no hay consumo: con la demanda fija de muchos modelos (DDA), EPANET no
puede resolver una red aislada y se detiene (error 110, visto con 4.806 nudos). Las
dos simulaciones usan demanda según la presión (PDD): completa desde
`FULL_DEMAND_PRESSURE_M`, parcial por debajo y nula sin presión. Ese valor es un
supuesto de cálculo, va en el resultado y lo debe confirmar un ingeniero; con 0,1 mca
la red grande no converge, y con 5 los niveles del tanque son los mismos que con DDA.
Un modelo que ya trae PDD conserva sus propios valores.

Un nudo está sin servicio en una hora si no tiene camino por enlaces abiertos a
un embalse o a un tanque con agua, o si su presión no llega a `SERVICE_PRESSURE_M`.
Solo cuenta lo que causa la falla: lo que ya estaba sin servicio se informa aparte.

No se simula la recuperación posterior a la reparación. El orden de
restablecimiento es un criterio fijo (volumen no entregado), propuesto y sin aval
de un ingeniero; no lo decide una IA.
"""

from __future__ import annotations

import math
import os
import time
from typing import Any

from api.services.cierre import AFECTADOS, TOLERANCIA_MCA, _r, buscar_aislamiento, clasificar_nodo

ELEMENT_TYPES = ("pump", "reservoir", "tank", "pipe")
MAX_ELEMENTS = 20
MAX_DURATION_H = 72
# Nivel sobre el mínimo por debajo del cual el tanque se da por vacío (ruido numérico, no un umbral normativo)
LEVEL_TOLERANCE_M = 0.01
# Por debajo se considera sin presión (ruido numérico alrededor de 0, no un umbral normativo)
SERVICE_PRESSURE_M = 0.1
FULL_DEMAND_PRESSURE_M = 5.0

TYPE_LABELS = {"pump": "la bomba", "reservoir": "la captación", "tank": "el tanque", "pipe": "la tubería"}
RESTORE_CRITERION = (
    "Primero el sector con más volumen de agua no entregado durante la falla (m³); "
    "si empatan, el que se quedó antes sin servicio."
)


def clock_label(start_clock_h: float, hour: float) -> str:
    """Hora del día de una hora de simulación: ``05:30`` o ``05:30 (día 2)``."""
    minutes = round((start_clock_h + hour) * 60)
    day, minutes = divmod(minutes, 24 * 60)
    label = f"{minutes // 60:02d}:{minutes % 60:02d}"
    return label if day == 0 else f"{label} (día {day + 1})"


def _free_name(existing: set[str], index: int) -> str:
    name = f"AQ_CUT_{index}"
    while name in existing:
        name += "_"
    existing.add(name)
    return name


def _cut(wn: Any, cuts: list[tuple[str, str]], start_s: int) -> None:
    """Corta cada ``(enlace, nudo)`` con un tramo en serie que se cierra en ``start_s``."""
    from wntr.network import LinkStatus
    from wntr.network.controls import Control, ControlAction, SimTimeCondition

    # Rugosidad de un tubo liso en la unidad de cada fórmula (H-W, D-W en m, C-M)
    roughness = {"H-W": 150.0, "D-W": 1.5e-6, "C-M": 0.009}[str(wn.options.hydraulic.headloss).upper()]
    names = {*wn.node_name_list, *wn.link_name_list, *wn.control_name_list}
    for i, (link_id, node_id) in enumerate(cuts):
        link, node = wn.get_link(link_id), wn.get_node(node_id)
        name = _free_name(names, i)
        elevation = node.base_head if node.node_type == "Reservoir" else node.elevation
        wn.add_junction(name, base_demand=0.0, elevation=elevation, coordinates=node.coordinates)
        if link.start_node_name == node_id:
            link.start_node = wn.get_node(name)
        else:
            link.end_node = wn.get_node(name)
        wn.add_pipe(name, node_id, name, length=1.0, diameter=1.0, roughness=roughness)
        pipe = wn.get_link(name)
        if start_s == 0:
            pipe.initial_status = LinkStatus.Closed
        else:
            action = ControlAction(pipe, "status", LinkStatus.Closed)
            wn.add_control(name, Control(SimTimeCondition(wn, "=", start_s), action))


def _plan_cuts(wn: Any, element_type: str, element_ids: list[str]) -> tuple[list[tuple[str, str]], list[str], set[str]]:
    """``(cortes, mensajes, nudos que son la falla)``; valida que cada elemento exista y sea del tipo pedido."""
    cuts: dict[tuple[str, str], None] = {}
    messages: list[str] = []
    failed_nodes: set[str] = set()
    names = {
        "pump": wn.pump_name_list,
        "reservoir": wn.reservoir_name_list,
        "tank": wn.tank_name_list,
        "pipe": wn.pipe_name_list,
    }[element_type]
    for element_id in element_ids:
        if element_id not in names:
            raise ValueError(f"El modelo activo de la red no tiene {TYPE_LABELS[element_type]} '{element_id}'")
        if element_type in ("reservoir", "tank"):
            failed_nodes.add(element_id)
            for link_id in wn.get_links_for_node(element_id):
                cuts[link_id, element_id] = None
        elif element_type == "pump":
            cuts[element_id, wn.get_link(element_id).start_node_name] = None
        else:
            isolation = buscar_aislamiento(wn, element_id)
            messages.append(isolation["mensaje"])
            for closed in isolation["elementos_cerrados"]:
                cuts[closed["id"], closed["nodo_inicio"]] = None
                if closed["tipo"] == "tuberia":  # rota: tampoco la alimenta su otro extremo
                    cuts[closed["id"], closed["nodo_fin"]] = None
    return list(cuts), messages, failed_nodes


def _prepare(wn: Any, hours: int) -> None:
    from epanet.simulator import ajustar_tiempos

    wn.options.quality.parameter = "NONE"
    hydraulic = wn.options.hydraulic
    if str(hydraulic.demand_model).upper() not in ("PDD", "PDA"):
        hydraulic.demand_model = "PDD"
        hydraulic.minimum_pressure = 0.0
        hydraulic.required_pressure = FULL_DEMAND_PRESSURE_M
        hydraulic.pressure_exponent = 0.5
    ajustar_tiempos(wn, hours)
    # Paso de 1 h (EPANET lo acorta solo al vaciarse un tanque o actuar un control). En 4.806 nudos,
    # frente al paso de 5 min del modelo: la reserva cambia 1 min y el volumen 0,2 %, 7 veces más rápido.
    wn.options.time.hydraulic_timestep = 3600


def _unserved(wn: Any, results: Any, nodes: list[str], hours: list[int], failed_nodes: set[str]) -> Any:
    """Matriz hora × nudo: True si no hay camino a una fuente con agua o la presión no da servicio."""
    import numpy as np
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    all_nodes = wn.node_name_list
    index = {n: i for i, n in enumerate(all_nodes)}
    links = wn.link_name_list
    starts = np.array([index[wn.get_link(x).start_node_name] for x in links])
    ends = np.array([index[wn.get_link(x).end_node_name] for x in links])
    times = [h * 3600 for h in hours]
    is_open = results.link["status"].loc[times, links].to_numpy() != 0
    pressure = results.node["pressure"].loc[times, all_nodes].to_numpy()
    reservoirs = [index[r] for r in wn.reservoir_name_list if r not in failed_nodes]
    tanks = [(index[t], wn.get_node(t).min_level) for t in wn.tank_name_list if t not in failed_nodes]
    out = np.zeros((len(hours), len(all_nodes)), dtype=bool)
    for k in range(len(hours)):
        mask = is_open[k]
        ones = np.ones(int(mask.sum()))
        graph = coo_matrix((ones, (starts[mask], ends[mask])), shape=(len(all_nodes), len(all_nodes)))
        _, label = connected_components(graph, directed=False)
        sources = reservoirs + [i for i, low in tanks if pressure[k, i] > low + LEVEL_TOLERANCE_M]
        reached = np.isin(label, label[sources]) if sources else np.zeros(len(all_nodes), dtype=bool)
        out[k] = ~reached | ~(pressure[k] >= SERVICE_PRESSURE_M)
    return out[:, [index[n] for n in nodes]]


def tank_reserve(tank: Any, levels: list[float], net_inflow: list[float], start_h: int) -> dict[str, Any]:
    """
    Reserva de un tanque desde la hora de la falla (función pura salvo la curva de volumen).

    ``levels`` (m) y ``net_inflow`` (m³/s, negativo si entrega agua) son horarios y
    empiezan en la falla. Si el tanque se vacía entre dos horas, el instante sale
    del volumen que quedaba y del caudal que entregaba.
    """
    has_volume = tank.vol_curve is not None or (tank.diameter or 0) > 0
    if not has_volume or any(math.isnan(v) for v in levels):
        return {"usable_volume_m3": None, "level_at_failure_m": None, "reserve_h": None, "outcome": "no_data"}

    def usable(level: float) -> float:
        return max(0.0, float(tank.get_volume(level)) - float(tank.get_volume(tank.min_level)))

    out: dict[str, Any] = {
        "usable_volume_m3": _r(usable(levels[0]), 1),
        "level_at_failure_m": _r(levels[0]),
        "reserve_h": None,
        "outcome": "lasts",
    }
    empty = next((i for i, v in enumerate(levels) if v <= tank.min_level + LEVEL_TOLERANCE_M), None)
    if empty is None:
        return out
    reserve = float(empty)
    if empty > 0 and net_inflow[empty - 1] < 0:
        partial = usable(levels[empty - 1]) / (-net_inflow[empty - 1] * 3600)
        reserve = empty - 1 + min(1.0, partial)
    return {**out, "reserve_h": _r(reserve), "outcome": "empties", "empty_at_h": _r(start_h + reserve)}


def outage_start(first_hour: int, emptied: list[float]) -> float:
    """
    Cuándo empezó de verdad la falta de agua que se ve en la lectura horaria ``first_hour``.

    Los resultados son horarios: si un tanque se vació a las 06:16, la lectura que lo
    muestra es la de las 07:00 y el aviso saldría tarde. Se toma el vaciado de esa hora.
    """
    return min((t for t in emptied if first_hour - 1 < t <= first_hour), default=float(first_hour))


def restoration_order(sectors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sectores sin servicio, en el orden de `RESTORE_CRITERION` (función pura)."""
    out = [s for s in sectors if s["nodes_without_service"]]
    out.sort(key=lambda s: (-(s["undelivered_m3"] or 0.0), s["first_out_h"], s["name"] or "~"))
    return [
        {
            "position": i + 1,
            "name": s["name"],
            "undelivered_m3": s["undelivered_m3"],
            "first_out_h": s["first_out_h"],
            "first_out_clock": s["first_out_clock"],
        }
        for i, s in enumerate(out)
    ]


def public_notice(result: dict[str, Any]) -> str | None:
    """Borrador del aviso a usuarios. ``None`` si nadie se queda sin servicio."""
    affected = sorted((s for s in result["sectors"] if s["nodes_without_service"]), key=lambda s: s["first_out_h"])
    if not affected:
        return None
    failure = result["failure"]
    cause = {
        "pump": "una falla en el sistema de bombeo",
        "reservoir": "una falla en la captación",
        "tank": "una falla en un tanque de almacenamiento",
        "pipe": "la reparación de una tubería",
    }[failure["element_type"]]
    lines = [
        "AVISO DE INTERRUPCIÓN DEL SERVICIO DE ACUEDUCTO",
        "Fecha: [escriba la fecha]",
        "",
        f"Por {cause} desde las {failure['start_clock']}, el servicio de agua se suspenderá en:",
    ]
    for s in affected:
        part = "" if s["nodes_without_service"] == s["nodes"] else " (parte del sector)"
        lines.append(
            f"- {s['name'] or 'Zona sin sector asignado'}{part}: desde las {s['first_out_clock']}, aproximadamente"
        )
    lines += [
        "",
        f"Duración estimada de la reparación: {failure['duration_h']} horas. El servicio volverá de forma gradual "
        "después de terminarla.",
        "Las horas son estimadas y pueden cambiar.",
        "Informes: [escriba el teléfono de atención]",
    ]
    return "\n".join(lines)


def analyze_contingency(
    inp_path: str,
    element_type: str,
    element_ids: list[str],
    start_clock_hour: int,
    duration_h: int,
    work_dir: str,
    *,
    min_pressure: float | None = None,
    drop_threshold: float | None = None,
    sector_of: dict[str, str] | None = None,
) -> dict[str, Any]:
    """
    Simula la red con y sin la falla y resume nudos, sectores, tanques, orden y aviso.

    ``inp_path`` es una copia del modelo activo. ``start_clock_hour`` es la hora del
    día (0–23): se traduce a la hora de simulación con el ``START CLOCKTIME`` del
    modelo. ``min_pressure`` y ``drop_threshold`` vienen de `audit_rules`.
    """
    import wntr
    from wntr.network import WaterNetworkModel

    from epanet.simulator import correr_epanet

    t0 = time.perf_counter()
    sector_of = sector_of or {}
    wn_base, wn = WaterNetworkModel(inp_path), WaterNetworkModel(inp_path)
    model_clock_h = float(wn.options.time.start_clocktime or 0) / 3600
    start_h = math.ceil((start_clock_hour - model_clock_h) % 24)
    end_h = start_h + duration_h
    cuts, messages, failed_nodes = _plan_cuts(wn, element_type, element_ids)
    _prepare(wn_base, end_h)
    _prepare(wn, end_h)
    _cut(wn, cuts, start_h * 3600)

    dirs = [os.path.join(work_dir, d) for d in ("base", "failure")]
    for d in dirs:
        os.makedirs(d, exist_ok=True)
    base, base_warnings = correr_epanet(wn_base, dirs[0])
    failure, failure_warnings = correr_epanet(wn, dirs[1])

    # La hora final queda fuera: en ese instante termina la reparación
    hours = list(range(start_h, end_h))
    times = [h * 3600 for h in hours]
    nodes = wn_base.junction_name_list
    out_base = _unserved(wn_base, base, nodes, hours, set())
    out = _unserved(wn, failure, nodes, hours, failed_nodes)
    p_base = base.node["pressure"].loc[times, nodes].to_numpy()
    p_fail = failure.node["pressure"].loc[times, nodes].to_numpy()
    demand = base.node["demand"].loc[times, nodes].to_numpy()  # m³/s que consumirían sin la falla
    new_out = out & ~out_base

    def clock(hour: float) -> str:
        return clock_label(model_clock_h, hour)

    span = [h * 3600 for h in range(start_h, end_h + 1)]
    tanks = []
    for tank_id in wn.tank_name_list:
        if tank_id in failed_nodes:
            tanks.append({"id": tank_id, "reserve_h": None, "outcome": "failed"})
            continue
        levels = failure.node["pressure"].loc[span, tank_id].astype(float).tolist()
        flows = failure.node["demand"].loc[span, tank_id].astype(float).tolist()
        reserve = tank_reserve(wn.get_node(tank_id), levels, flows, start_h)
        if (empty_at := reserve.get("empty_at_h")) is not None:
            reserve["empty_at_clock"] = clock(empty_at)
        tanks.append({"id": tank_id, **reserve})
    emptied = [float(t["empty_at_h"]) for t in tanks if t.get("empty_at_h") is not None]

    rows: list[dict[str, Any]] = []
    groups: dict[str | None, dict[str, Any]] = {}
    for j, node_id in enumerate(nodes):
        lost = [k for k in range(len(hours)) if new_out[k, j]]
        before = _r(p_base[:, j].min())
        served = [k for k in range(len(hours)) if not out[k, j]]
        after = _r(min(p_fail[k, j] for k in served)) if served else None
        if lost:
            state = "sin_servicio"
        elif out_base[:, j].any():
            state = "ya_sin_servicio"
        else:
            worst = _r(float((p_fail[:, j] - p_base[:, j]).min()))
            state, _ = clasificar_nodo(before, after, worst, min_pressure, drop_threshold)
        volume = sum(max(0.0, float(demand[k, j])) for k in lost) * 3600
        first = outage_start(hours[lost[0]], emptied) if lost else None
        early = hours[lost[0]] - first if first is not None else 0.0  # de vaciarse el tanque a la lectura siguiente
        if early > 0:
            volume += max(0.0, float(demand[lost[0] - 1, j])) * early * 3600
        sector = sector_of.get(node_id)
        rows.append(
            {
                "id": node_id,
                "sector": sector,
                "state": state,
                "first_out_h": first,
                "first_out_clock": clock(first) if first is not None else None,
                "hours_out": _r(len(lost) + early, 1),
                "undelivered_m3": _r(volume, 2),
                "base_min_pressure_mwc": before,
                "failure_min_pressure_mwc": after,
            }
        )
        g = groups.setdefault(
            sector, {"nodes": 0, "nodes_without_service": 0, "low": 0, "first": None, "hours": 0, "m3": 0.0}
        )
        g["nodes"] += 1
        g["low"] += state in AFECTADOS and state != "sin_servicio"
        if first is not None:
            g["nodes_without_service"] += 1
            g["first"] = first if g["first"] is None else min(g["first"], first)
            g["hours"] = max(g["hours"], _r(len(lost) + early, 1))
            g["m3"] += volume

    sectors = [
        {
            "name": name,
            "nodes": g["nodes"],
            "nodes_without_service": g["nodes_without_service"],
            "nodes_low_pressure": g["low"],
            "first_out_h": g["first"],
            "first_out_clock": clock(g["first"]) if g["first"] is not None else None,
            "max_hours_out": g["hours"],
            "undelivered_m3": _r(g["m3"], 1),
        }
        for name, g in sorted(groups.items(), key=lambda kv: (kv[0] is None, kv[0] or ""))
    ]

    states = [r["state"] for r in rows]
    result: dict[str, Any] = {
        "failure": {
            "element_type": element_type,
            "element_ids": element_ids,
            "start_clock": clock(start_h),
            "start_h": start_h,
            "duration_h": duration_h,
            "end_clock": clock(end_h),
            "isolation_messages": messages,
        },
        "summary": {
            "nodes": len(rows),
            "without_service": states.count("sin_servicio"),
            "low_pressure": sum(s in AFECTADOS and s != "sin_servicio" for s in states),
            "already_without_service": states.count("ya_sin_servicio"),
            "undelivered_m3": _r(sum(g["m3"] for g in groups.values()), 1),
            "first_out_clock": clock(min(g["first"] for g in groups.values() if g["first"] is not None))
            if "sin_servicio" in states
            else None,
        },
        "sectors": sectors,
        "tanks": tanks,
        "restoration": {"criterion": RESTORE_CRITERION, "endorsed": False, "order": restoration_order(sectors)},
        "nodes": rows,
        "min_pressure_mwc": min_pressure,
        "simulation": {
            "engine": f"EPANET 2.2 (WNTR {wntr.__version__})",
            "demand_model": "PDD",
            "full_demand_pressure_mwc": _r(float(wn_base.options.hydraulic.required_pressure), 1),
            "hours": end_h,
            "pressure_tolerance_mwc": TOLERANCIA_MCA,
            "unconverged_hours": sorted({*base_warnings, *failure_warnings}),
            "seconds": round(time.perf_counter() - t0, 2),
        },
    }
    result["notice"] = public_notice(result)
    return result


# ─── Lectura y encolado ─────────────────────────────────────────────────────


def list_elements(db: Any, network_id: int) -> dict[str, Any]:
    """Bombas, captaciones y tanques activos de la red (las tuberías se eligen en el mapa o por id)."""
    from sqlalchemy import text

    from api.core.errores import ErrorDeDominio

    if not db.execute(text("SELECT 1 FROM networks WHERE id = :id"), {"id": network_id}).first():
        raise ErrorDeDominio(404, f"La red {network_id} no existe")
    rows = db.execute(
        text("""
        SELECT 'pump' AS type, id FROM pipes WHERE network_id = :id AND is_active AND type = 'pump'
        UNION ALL
        SELECT type, id FROM nodes WHERE network_id = :id AND is_active AND type IN ('reservoir', 'tank')
        ORDER BY 1, 2
    """),
        {"id": network_id},
    ).all()
    return {"network_id": network_id, "elements": [{"type": t, "id": i} for t, i in rows]}


def enqueue(db: Any, data: Any, user: dict[str, Any]) -> dict[str, Any]:
    """Comprueba que los elementos existen en la red y encola el análisis en ``simulacion_interactiva``."""
    from sqlalchemy import text

    from api.core.errores import ErrorDeDominio
    from core.tareas import encolar

    ids = list(dict.fromkeys(data.element_ids))
    if not db.execute(text("SELECT 1 FROM networks WHERE id = :id"), {"id": data.network_id}).first():
        raise ErrorDeDominio(404, f"La red {data.network_id} no existe")
    table = "pipes" if data.element_type in ("pump", "pipe") else "nodes"
    found = set(
        db.execute(
            text(f"SELECT id FROM {table} WHERE network_id = :red AND is_active AND type = :type AND id = ANY(:ids)"),  # noqa: S608
            {"red": data.network_id, "type": data.element_type, "ids": ids},
        ).scalars()
    )
    if missing := [i for i in ids if i not in found]:
        raise ErrorDeDominio(404, f"La red no tiene {TYPE_LABELS[data.element_type]} '{missing[0]}'")
    try:
        task_id = encolar(
            db,
            "api.tasks.contingency_tasks.analyze_contingency",
            tipo="contingencia",
            referencia_id=data.network_id,
            red_id=data.network_id,
            kwargs={
                "network_id": data.network_id,
                "element_type": data.element_type,
                "element_ids": ids,
                "start_hour": data.start_hour,
                "duration_h": data.duration_h,
            },
        )
    except Exception as exc:
        raise ErrorDeDominio(503, "No se pudo encolar el análisis (cola no disponible)") from exc
    return {"task_id": task_id, "status": "encolado", "network_id": data.network_id}
