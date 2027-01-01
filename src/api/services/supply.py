# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Simulated pressures without the meaningless values of the nodes that lose every source.

With a fixed demand, EPANET keeps solving a node that no longer has a path to a reservoir or a tank with water and
returns values around -10⁶ or -10⁸ mwc. It happens when the main feed is closed and the tank supplies the network for
some hours until it empties. Those values are not pressures: here they become NaN ("Sin datos").

There is no pressure threshold: whether a node has a source is read, hour by hour, from the status of the links that
EPANET itself reports (it closes the outlet of an empty tank).
"""

from __future__ import annotations

import logging
import math
import re
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import pandas as pd

logger = logging.getLogger(__name__)

NOT_SOLVED = (
    "El simulador no pudo resolver la red con este cambio: no hay una solución confiable. "
    "Resultado: Sin datos. Revise la topología y las demandas del modelo."
)
# Extra iterations EPANET gets when it goes on after an hour it could not balance
EXTRA_TRIALS = 10
# Precision of the tank levels in EPANET's output (32-bit numbers)
LEVEL_TOLERANCE_M = 0.01
_UNBALANCED = re.compile(r"System unbalanced at (\d+):(\d{2}):(\d{2})")
_CLOSED = 0


class SimulationNotSolvedError(ValueError):
    """EPANET has no reliable solution; the message is for the user."""


def simulate_pressures(wn: Any, prefix: str) -> pd.DataFrame:
    """Pressure (mwc) per time and node; NaN where the node has no path to any source at that time."""
    from wntr.sim import EpanetSimulator

    try:
        results = EpanetSimulator(wn).run_sim(file_prefix=prefix)
    except Exception:
        # By default EPANET stops at the first hour it cannot balance, and WNTR fails reading the cut file. If that
        # hour is the one in which the nodes run out of source, the rest of the day is still valid.
        if not _unbalanced_times(prefix):
            raise
        logger.info("EPANET se detuvo sin converger; se repite dejándolo continuar")
        options = wn.options.hydraulic
        previous = (options.unbalanced, options.unbalanced_value)
        options.unbalanced, options.unbalanced_value = "CONTINUE", EXTRA_TRIALS
        try:
            results = EpanetSimulator(wn).run_sim(file_prefix=prefix)
        except Exception as exc:
            raise SimulationNotSolvedError(NOT_SOLVED) from exc
        finally:
            options.unbalanced, options.unbalanced_value = previous
    pressure = results.node["pressure"]
    masked = pressure.where(_supplied(wn, results.link["status"], pressure))
    _require_solved(wn, masked, _unbalanced_times(prefix))
    return masked


def _unbalanced_times(prefix: str) -> list[int]:
    """Seconds of the simulation in which EPANET's report says it could not balance the network."""
    try:
        with open(f"{prefix}.rpt", encoding="utf-8", errors="replace") as report:
            return [int(h) * 3600 + int(m) * 60 + int(s) for h, m, s in _UNBALANCED.findall(report.read())]
    except FileNotFoundError:
        return []


def _require_solved(wn: Any, pressure: pd.DataFrame, unbalanced: list[int]) -> None:
    """An hour that was not balanced only matters if some node still had a source: its pressure is not reliable."""
    junctions = wn.junction_name_list
    for seconds in unbalanced:
        later = pressure.index[pressure.index >= seconds]
        if len(later) and pressure.loc[later[0], junctions].notna().any():
            raise SimulationNotSolvedError(NOT_SOLVED)


def _supplied(wn: Any, status: pd.DataFrame, pressure: pd.DataFrame) -> pd.DataFrame:
    """Whether each node has a path to a reservoir or tank through the links open at each time."""
    import networkx as nx
    import numpy as np
    import pandas as pd

    ends = [(name, link.start_node_name, link.end_node_name) for name, link in wn.links()]
    closed = status[[name for name, _, _ in ends]].to_numpy() == _CLOSED
    sources = [*wn.reservoir_name_list, *wn.tank_name_list]
    known: dict[bytes, Any] = {}  # the same links are closed during most of the day
    rows = []
    for closed_now in closed:
        key = closed_now.tobytes()
        if key not in known:
            graph = nx.Graph()
            graph.add_nodes_from(wn.node_name_list)
            graph.add_edges_from((a, b) for (_, a, b), is_closed in zip(ends, closed_now, strict=True) if not is_closed)
            reached: set[str] = set()
            for source in sources:
                if source not in reached:
                    reached |= nx.node_connected_component(graph, source)
            known[key] = np.fromiter((name in reached for name in pressure.columns), dtype=bool)
        rows.append(known[key])
    return pd.DataFrame(np.array(rows), index=pressure.index, columns=pressure.columns)


def service_loss(base: pd.DataFrame, changed: pd.DataFrame) -> dict[str, float]:
    """Node → first hour in which the change leaves it without any source, if without the change it had one."""
    lost = changed.isna() & base.notna()
    return {str(name): float(lost.index[lost[name].argmax()]) / 3600.0 for name in lost.columns[lost.any()]}


def emptied_tanks(wn: Any, base: pd.DataFrame, changed: pd.DataFrame) -> dict[str, float]:
    """Tank → first hour in which the change leaves it at its minimum level, if without the change it did not."""
    emptied = {}
    for name in wn.tank_name_list:
        minimum = float(wn.get_node(name).min_level) + LEVEL_TOLERANCE_M
        at_minimum = (changed[name] <= minimum) & ~(base[name] <= minimum)
        if at_minimum.any():
            emptied[str(name)] = float(at_minimum.index[at_minimum.argmax()]) / 3600.0
    return emptied


def or_none(value: Any, digits: int = 4) -> float | None:
    """Rounded number, or None ("Sin datos") for NaN."""
    number = float(value)
    return None if math.isnan(number) or math.isinf(number) else round(number, digits)
