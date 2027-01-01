# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Shutdown analysis of a pipe in the backend (F4).

It replaces the analysis that ran in the browser with epanet-js (WASM), which cut the network
at 1000 nodes and pipes and, on v9 (1592 nodes), returned an incomplete result without
warning. Here:

1. **Isolation valves** (`find_isolation`, a port of `findIsolationValves` of
   `src/lib/watermain/shutdownAnalysis.ts`, now on the real topology with networkx): from both
   ends of the pipe the network is walked through open pipes; each valve or pump found is a
   boundary of the segment. The stretch is isolated with valves of the model only if there is
   a boundary and the segment contains no source (reservoir or tank). The previous TS **made
   up** two "virtual valves" at the ends; here, if the model has no valves that isolate the
   stretch, it says so and only the pipe is closed, labelled as such.
2. **Simulation** with WNTR (EpanetSimulator, EPANET 2.2) of the base model and of the model
   with the closures, applied with `_apply_change` of `api.tasks.scenarios`
   (LinkStatus.Closed, the same logic as the what-if scenarios).
3. **Result per node, for ALL nodes** of the model: base minimum pressure and with the
   shutdown, worst Δ and its hour. A node left with no path to any source is declared "sin
   servicio" by topology: its pressure with the shutdown is `None` (with fixed demand EPANET
   returns meaningless values at those nodes, around -10⁶ mwc, which are not shown). The same
   holds for a node that loses its source during the day, when the tank that was left empties
   (reason `suministro_agotado`, with the hour it happens): see `api.services.supply`.

The regulatory minimum pressure comes from `audit_rules` (art. 61, for the network's
population), read by `RegulatoryService` (F5); this module has no fixed pressure thresholds.
The only constant is the numerical tolerance to say that the pressure "changed".

Classification (corrected in F6 step 0, F4 check on the user's PC: closing `P_MATRIZ_02` in
Cereté took 17 nodes down to −18 mwc and the result said "0 sin servicio, 0 bajo el mínimo"
because they were already below 15 mwc before the shutdown):

- `sin_servicio`: the node has no path to a source (reason `sin_suministro`) or its pressure
  with the shutdown is ≤ 0 mwc at some hour (reason `presion_nula`), **whatever its base
  pressure**. Only a node that was already at ≤ 0 mwc without the shutdown and does not get
  worse is left out (it cannot be attributed).
- `bajo_minimo`: it met the minimum and with the shutdown falls below it.
- `empeora_bajo_minimo`: it was already below the minimum before the shutdown and gets worse
  by more than the drop threshold of `audit_rules` (`CAIDA_CRITICA_OPERACION`). It is shown as
  affected ("ya bajo la mínima antes del cierre; empeora X mca"). Without that rule, any drop
  above the numerical tolerance counts as worsening (a threshold is not assumed) and the
  result says so.
- `con_caida`, `ya_bajo_minimo` (below the minimum and not worse than the threshold),
  `sin_cambio` and `fuente`.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import tempfile
from collections import deque
from collections.abc import Iterable
from typing import Any

from api.services.supply import emptied_tanks, service_loss, simulate_pressures

logger = logging.getLogger(__name__)

# F27 step 0A: the analysis only needs pressures of the peak consumption day. With quality (AGE) and 72 h, a 5,000-node
# network took 84–131 s on the user's PC; without quality, over 24 h and with the base simulation reused per model
# version, it takes a few seconds (measurement in the plan).
ANALYSIS_HOURS = 24
# Cache of the base simulation: one .npz per model fingerprint (no pickle). F27b (D-F11-3): by default next to the
# storage's object cache (ALMACEN_CACHE_DIR), the same folder where the worker already keeps the local copy of the
# active model.
BASE_CACHE_DIR = os.getenv("AQ_CACHE_CIERRE") or os.path.join(
    os.getenv("ALMACEN_CACHE_DIR") or os.path.join(tempfile.gettempdir(), "aquality_objetos"), "cierre_base"
)
CACHE_VERSION = "2"  # 2: NaN at the hours a node has no source

# Difference considered numerical noise between two simulations (mwc). It is not a regulatory threshold: it only
# separates "sin cambio" from "con caída".
TOLERANCE_MWC = 0.1

STATUSES = ("sin_servicio", "bajo_minimo", "empeora_bajo_minimo", "con_caida", "ya_bajo_minimo", "sin_cambio", "fuente")
# Statuses affected by the shutdown (listed and drawn with their ■/▲ shape)
AFFECTED = ("sin_servicio", "bajo_minimo", "empeora_bajo_minimo")


def _r(value: float | None, nd: int = 2) -> float | None:
    if value is None:
        return None
    v = float(value)
    return None if math.isnan(v) or math.isinf(v) else round(v, nd)


def _link_type(link) -> str:
    return {"Pipe": "tuberia", "Valve": "valvula", "Pump": "bomba"}.get(link.link_type, link.link_type.lower())


def _closed_in_model(link) -> bool:
    from wntr.network import LinkStatus

    return link.initial_status == LinkStatus.Closed


def find_isolation(wn, pipe_id: str) -> dict[str, Any]:
    """
    Finds, in the model's real topology, the valves that isolate the pipe.

    Returns the mode (`valvulas_del_modelo` or `solo_tuberia`), the elements that are really
    closed, the segment that is isolated and a message for the user. It never adds valves that
    are not in the model.
    """
    if pipe_id not in wn.link_name_list:
        raise ValueError(f"La tubería '{pipe_id}' no existe en el modelo de la red")
    pipe = wn.get_link(pipe_id)
    if pipe.link_type != "Pipe":
        raise ValueError(f"'{pipe_id}' es una {_link_type(pipe)}, no una tubería")

    graph = wn.to_graph().to_undirected()
    segment_nodes: set[str] = {pipe.start_node_name, pipe.end_node_name}
    segment_pipes: set[str] = {pipe_id}
    boundary: dict[str, Any] = {}
    pending = deque(segment_nodes)
    while pending:
        node = pending.popleft()
        for _, neighbor, name in graph.edges(node, keys=True):
            if name in segment_pipes or name in boundary:
                continue
            link = wn.get_link(name)
            if link.link_type in ("Valve", "Pump"):
                boundary[name] = link
                continue
            if _closed_in_model(link):
                continue  # already closed in the model: it carries no water
            segment_pipes.add(name)
            if neighbor not in segment_nodes:
                segment_nodes.add(neighbor)
                pending.append(neighbor)

    # Sources reached from the pipe without going through a valve or pump. If the model has no valves that isolate the
    # stretch, that walk covers the whole network: these sources are NOT "of the stretch" (F6 step 0: TORRE_DIST was
    # named as a source of the P_MATRIZ_02 stretch).
    sources = sorted(n for n in segment_nodes if wn.get_node(n).node_type in ("Reservoir", "Tank"))
    valves = [
        {"id": n, "tipo": _link_type(e), "nodo_inicio": e.start_node_name, "nodo_fin": e.end_node_name}
        for n, e in sorted(boundary.items())
    ]

    if boundary and not sources:
        closed_links = [
            dict(
                v,
                motivo=(
                    "válvula de aislamiento del modelo"
                    if v["tipo"] == "valvula"
                    else "bomba del modelo en el límite del segmento (se apaga)"
                ),
            )
            for v in valves
        ]
        message = (
            f"Se cierran {len(closed_links)} elementos del modelo que aíslan la tubería {pipe_id}: "
            + ", ".join(f"{'válvula' if v['tipo'] == 'valvula' else v['tipo']} {v['id']}" for v in closed_links)
            + f". Queda aislado un segmento de {len(segment_nodes)} nodos y {len(segment_pipes)} tuberías."
        )
        return {
            "modo": "valvulas_del_modelo",
            "frontera": valves,
            "elementos_cerrados": closed_links,
            "segmento": {"nodos": sorted(segment_nodes), "tuberias": sorted(segment_pipes)},
            "fuentes_en_segmento": [],
            "fuentes_alcanzables_sin_valvula": [],
            "mensaje": message,
        }

    if wn.num_valves == 0:
        cause = "El modelo de la red no tiene válvulas"
    elif not boundary:
        cause = "Ninguna válvula del modelo rodea la tubería"
    else:
        cause = (
            "Las válvulas del modelo no aíslan la tubería: desde ella se llega a "
            + ", ".join(sources[:5])
            + (" …" if len(sources) > 5 else "")
            + " sin pasar por una válvula"
        )
    closed_links = [
        {
            "id": pipe_id,
            "tipo": "tuberia",
            "nodo_inicio": pipe.start_node_name,
            "nodo_fin": pipe.end_node_name,
            "motivo": "cierre de la tubería sola (no hay válvulas del modelo que la aíslen)",
        }
    ]
    message = (
        f"{cause}. Se simuló cerrando solo la tubería {pipe_id}, como si hubiera válvulas en sus "
        f"dos extremos ({pipe.start_node_name} y {pipe.end_node_name}); esas válvulas no están en el "
        "modelo y hay que ubicar en campo las que existan."
    )
    return {
        "modo": "solo_tuberia",
        "frontera": valves,
        "elementos_cerrados": closed_links,
        "segmento": {"nodos": sorted({pipe.start_node_name, pipe.end_node_name}), "tuberias": [pipe_id]},
        # The stretch that is closed is only the pipe: its segment is its two ends, and a source is "of the stretch"
        # only if it is one of them.
        "fuentes_en_segmento": sorted(
            n for n in (pipe.start_node_name, pipe.end_node_name) if wn.get_node(n).node_type in ("Reservoir", "Tank")
        ),
        "fuentes_alcanzables_sin_valvula": sources,
        "mensaje": message,
    }


def nodes_without_supply(wn, closed_links: Iterable[str]) -> set[str]:
    """Nodes with no path to a reservoir or tank through open links."""
    import networkx as nx

    closed_links = set(closed_links)
    g = nx.Graph()
    g.add_nodes_from(wn.node_name_list)
    for name, link in wn.links():
        if name in closed_links or _closed_in_model(link):
            continue
        g.add_edge(link.start_node_name, link.end_node_name)
    with_supply: set[str] = set()
    for source in list(wn.reservoir_name_list) + list(wn.tank_name_list):
        if source not in with_supply:
            with_supply |= nx.node_connected_component(g, source)
    return set(wn.node_name_list) - with_supply


def _base_demand_ls(node) -> float | None:
    items = getattr(node, "demand_timeseries_list", None)
    if items is None:
        return None
    return sum(float(d.base_value) for d in items) * 1000.0  # m3/s → L/s


def classify_node(
    pb: float | None, pc: float | None, d: float | None, min_pressure: float | None, threshold_drop: float | None
) -> tuple:
    """
    Status of a consumption node with service by topology (pure function).

    ``pb``/``pc``: minimum base pressure and with the shutdown (mwc); ``d``: worst Δ (negative if
    it drops); ``threshold_drop``: positive drop from `audit_rules` (`CAIDA_CRITICA_OPERACION`) or
    None. Returns ``(status, reason)``.
    """
    worsens = d is not None and d <= -TOLERANCE_MWC
    if pc is not None and pc <= 0 and (pb is None or pb > 0 or worsens):
        return "sin_servicio", "presion_nula"
    if min_pressure is not None and pb is not None and pb < min_pressure:
        threshold = threshold_drop if threshold_drop is not None else TOLERANCE_MWC
        if d is not None and -d > threshold:
            return "empeora_bajo_minimo", None
        return "ya_bajo_minimo", None
    if min_pressure is not None and pc is not None and pc < min_pressure:
        return "bajo_minimo", None
    if worsens:
        return "con_caida", None
    return "sin_cambio", None


def prepare_for_pressures(wn: Any) -> dict[str, Any]:
    """Prepares the model for a pressure analysis: no quality and at most 24 h.

    Returns what changed (it goes in the result: the user sees that neither the quality nor
    anything beyond the first day was simulated).
    """
    changes: dict[str, Any] = {}
    quality = str(wn.options.quality.parameter or "NONE").upper()
    if quality != "NONE":
        changes["calidad_omitida"] = quality
        wn.options.quality.parameter = "NONE"
    duration = float(wn.options.time.duration or 0)
    if duration > ANALYSIS_HOURS * 3600:
        changes["duracion_modelo_h"] = round(duration / 3600, 2)
        wn.options.time.duration = ANALYSIS_HOURS * 3600
    return changes


# F24d (D-M2b-6): the cache lives in a volume (AQ_CACHE_CIERRE) and survives the updates; that is why the fingerprint
# includes the version of WNTR (and of its EPANET): with another engine it is simulated again. The most recent ones are
# kept.
MAX_CACHE_BASE = int(os.getenv("AQ_CACHE_CIERRE_MAX", "24"))


def _engine_version() -> str:
    import wntr

    return f"wntr-{wntr.__version__}"


def _prune_cache(directory: str, preserve: int = MAX_CACHE_BASE) -> None:
    """Keeps only the most recent ``preserve`` base simulations (previous models)."""
    try:
        files = sorted(
            (os.path.join(directory, f) for f in os.listdir(directory) if f.endswith(".npz") and ".tmp." not in f),
            key=os.path.getmtime,
            reverse=True,
        )
        for old_value in files[preserve:]:
            os.remove(old_value)
    except OSError:
        logger.warning("No se pudo podar la caché de la simulación base en %s", directory, exc_info=True)


def _model_fingerprint(inp_path: str) -> str:
    h = hashlib.sha256(f"{CACHE_VERSION}|{_engine_version()}".encode())
    with open(inp_path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def base_pressures(wn_base: Any, inp_path: str, work_dir: str) -> tuple[Any, bool]:
    """Pressures of the network without the shutdown; reused while the model does not change.

    The key is the SHA-256 fingerprint of the ``.inp`` (the copy of ``red_activa.inp`` made by the
    task): a newly promoted model has another fingerprint and is simulated again. An ``.npz``
    without Python objects is stored (``allow_pickle`` disabled). Returns (DataFrame time × node,
    whether it came from the cache).
    """
    import numpy as np
    import pandas as pd

    path = os.path.join(BASE_CACHE_DIR, f"{_model_fingerprint(inp_path)}.npz")
    if os.path.exists(path):
        try:
            os.utime(path)  # the most used one is not pruned
            with np.load(path, allow_pickle=False) as z:
                return pd.DataFrame(z["valores"], index=z["tiempos"], columns=z["nodos"].astype(str)), True
        except Exception:
            logger.warning("Caché de la simulación base ilegible (%s); se vuelve a simular", path, exc_info=True)
    p = simulate_pressures(wn_base, os.path.join(work_dir, "base"))
    try:
        os.makedirs(BASE_CACHE_DIR, exist_ok=True)
        temporary = f"{path}.{os.getpid()}.tmp.npz"
        np.savez(
            temporary,
            valores=p.to_numpy(dtype=float),
            tiempos=np.asarray(p.index, dtype=float),
            nodos=np.asarray([str(c) for c in p.columns]),
        )
        os.replace(temporary, path)
        _prune_cache(BASE_CACHE_DIR)
    except OSError:
        logger.warning("No se pudo guardar la caché de la simulación base en %s", BASE_CACHE_DIR, exc_info=True)
    return p, False


def analyze_shutdown(
    inp_path: str, pipe_id: str, min_pressure: float | None, work_dir: str, threshold_drop: float | None = None
) -> dict[str, Any]:
    """
    Simulates the base network and the network with the shutdown, and classifies each node.

    ``inp_path`` is a copy of the active model (never ``red_activa.inp``: it is not written to).
    ``min_pressure`` is the one from `audit_rules`, or None if the network has no population to
    choose the rule. ``threshold_drop`` is the drop of `CAIDA_CRITICA_OPERACION` (mwc, positive) or
    None if the rule has no value.
    """
    import time

    import numpy as np
    import wntr
    from wntr.network import WaterNetworkModel

    from api.tasks.scenarios import _apply_change

    # F27b (D-F11-3): breakdown of times in the result and the log, to know where the time goes
    timings: dict[str, float] = {}
    t_start = time.perf_counter()
    wn_base = WaterNetworkModel(inp_path)
    isolation = find_isolation(wn_base, pipe_id)
    adjustments = prepare_for_pressures(wn_base)

    wn_shutdown = WaterNetworkModel(inp_path)
    prepare_for_pressures(wn_shutdown)
    for elem in isolation["elementos_cerrados"]:
        kind = {"tuberia": "cerrar_tuberia", "valvula": "cerrar_valvula", "bomba": "cerrar_bomba"}[elem["tipo"]]
        _apply_change(wn_shutdown, kind, elem["id"], {})
    closed_ids = [e["id"] for e in isolation["elementos_cerrados"]]
    without_supply = nodes_without_supply(wn_shutdown, closed_ids)
    timings["lectura_y_aislamiento"] = round(time.perf_counter() - t_start, 2)

    t0 = time.perf_counter()
    p_base, reused_base = base_pressures(wn_base, inp_path, work_dir)
    t_base = time.perf_counter() - t0
    p_shutdown = simulate_pressures(wn_shutdown, os.path.join(work_dir, "cierre"))
    t_shutdown = time.perf_counter() - t0 - t_base
    p_shutdown = p_shutdown.reindex(index=p_base.index, columns=p_base.columns)

    lost_service = service_loss(p_base, p_shutdown)
    emptied = emptied_tanks(wn_shutdown, p_base, p_shutdown)

    delta = p_shutdown - p_base
    base_min = p_base.min()
    shutdown_min = p_shutdown.min()
    delta_min = delta.min()
    # Simulation seconds of the worst Δ (a node without a source all day has none)
    worst_idx = delta.dropna(axis="columns", how="all").idxmin()
    hours = np.asarray(p_base.index, dtype=float) / 3600.0

    nodes: list[dict[str, Any]] = []
    count_value = {e: 0 for e in STATUSES}
    unserved_demand = 0.0
    drops: list[float] = []
    loss_hour: float | None
    for name in wn_base.node_name_list:
        node = wn_base.get_node(name)
        is_supply = node.node_type in ("Reservoir", "Tank")
        pb = _r(base_min.get(name))
        reason = None
        if name in without_supply:
            status, reason = "sin_servicio", "sin_fuente"
            pc = d = hour = None
            loss_hour = 0.0
        elif not is_supply and name in lost_service:
            # It has service until the tank empties; from then on there is no pressure to report
            status, reason = "sin_servicio", "suministro_agotado"
            pc = d = hour = None
            loss_hour = _r(lost_service[name])
        else:
            loss_hour = None
            pc = _r(shutdown_min.get(name))
            d = _r(delta_min.get(name))
            seg = worst_idx.get(name)
            hour = (
                _r(float(seg) / 3600.0, 2)
                if seg is not None and not (isinstance(seg, float) and math.isnan(seg))
                else None
            )
            if is_supply:
                status = "fuente"
            else:
                status, reason = classify_node(pb, pc, d, min_pressure, threshold_drop)
            if not is_supply and d is not None:
                drops.append(d)
        if status == "sin_servicio":
            dem = _base_demand_ls(node)
            if dem:
                unserved_demand += dem
        count_value[status] += 1
        nodes.append(
            {
                "id": name,
                "tipo_nodo": node.node_type.lower(),
                "estado": status,
                # unserved: "sin_fuente" (topology), "suministro_agotado" (the tank empties) or "presion_nula" (≤ 0 mwc
                # with the shutdown)
                "motivo_estado": reason,
                "presion_base_min_mca": pb,
                "presion_cierre_min_mca": pc,
                "delta_peor_mca": d,
                "hora_peor_h": hour,
                # Hour from which it has no source (0 = from the start); null = it always has one
                "hora_sin_suministro_h": loss_hour,
            }
        )

    depleted = [n["hora_sin_suministro_h"] for n in nodes if n["motivo_estado"] == "suministro_agotado"]
    worst_drop = min(drops) if drops else None
    if depleted and worst_drop is not None and worst_drop >= 0:
        worst_drop = None  # the nodes that would drop have no pressure: a rise of the rest is not the worst drop
    worst_items = [c for c in drops if c <= -TOLERANCE_MWC]
    return {
        "aislamiento": isolation,
        "presion_minima_mca": min_pressure,
        "caida_umbral_mca": threshold_drop,
        "resumen": {
            "total_nodos": len(nodes),
            "nodos_en_modelo": wn_base.num_nodes,
            "por_estado": count_value,
            "afectados": sum(count_value[e] for e in AFFECTED),
            "sin_servicio_por_presion_nula": sum(1 for n in nodes if n["motivo_estado"] == "presion_nula"),
            "sin_servicio_por_agotamiento": len(depleted),
            "primera_hora_sin_suministro_h": min(depleted) if depleted else None,
            "tanques_agotados": [{"id": name, "hora_h": _r(hour)} for name, hour in sorted(emptied.items())],
            "demanda_sin_servicio_ls": _r(unserved_demand, 3),
            "caida_maxima_mca": _r(worst_drop),
            "caida_promedio_afectados_mca": _r(sum(worst_items) / len(worst_items)) if worst_items else None,
            # Nodes with service whose pressure drops with the shutdown, whether or not they were already below the
            # minimum (por_estado separates them)
            "nodos_con_caida": len(worst_items),
        },
        "simulacion": {
            "motor": f"EPANET 2.2 (WNTR {wntr.__version__})",
            "modelo_demanda": wn_base.options.hydraulic.demand_model,
            "duracion_h": _r(float(hours[-1]) if len(hours) else 0.0),
            "pasos": int(len(hours)),
            # F27 step 0A: only pressures of the first day; the base is reused per model version
            "calidad_omitida": adjustments.get("calidad_omitida"),
            "duracion_modelo_h": adjustments.get("duracion_modelo_h"),
            "base_reutilizada": reused_base,
            "segundos_base": round(t_base, 2),
            "segundos_cierre": round(t_shutdown, 2),
            "segundos": {
                **timings,
                "base": round(t_base, 2),
                "cierre": round(t_shutdown, 2),
                "total_motor": round(time.perf_counter() - t_start, 2),
            },
        },
        "nodos": nodes,
    }
