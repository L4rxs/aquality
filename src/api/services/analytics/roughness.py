# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Calibration of the roughness of the pipes by groups (E1c): the calculation, without the database.

One factor per group multiplies the Hazen-Williams C of its pipes. The steps:

1. `group_pipes`: material, decade and diameter class; only the diameter class for a pipe without material or year.
2. `split_points`: the measuring points are divided into fit and holdout. **A point is never on both sides**, and
   the split only depends on the seed and the names of the points, so repeating it gives the same one.
3. `calibrate`: how much each group moves the pressure at the fit points. A group that moves it less than the noise
   of the gauge, or whose effect cannot be told apart from the others', is **not identifiable** and stays at 1.
   The rest are adjusted with Powell, minimising `misfit` at the fit points.

`calibrate` never sees the holdout: the result is judged with it afterwards, and `required_improvement` says how
much better it has to be. Asking only for "better" approves about 40 % of the candidates of a network with nothing to
correct (docs/verificaciones/2026-12-29-e1c-rugosidad.md).

**Pressures alone cannot tell rough pipes from water that is not in the demands** (leaks, for example): with
Hazen-Williams, C times ``f`` loses the same as the flow divided by ``f``. `fit_consumption` looks for that other
explanation, so the engineer is told when it is as good as the roughness.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from epanet.toolkit_network import ToolkitNetwork

logger = logging.getLogger(__name__)

SPLIT_SEED = 20261229
HOLDOUT_SHARE = 1 / 3
# Amounts of data, not thresholds of the engineer: docs/verificaciones/2026-12-29-e1c-rugosidad.md has the measurement
MIN_FIT_POINTS = 6
MIN_HOLDOUT_POINTS = 3

# Upper limit (mm) of each class, halfway between commercial diameters (up to 4", 6-8", 10-12", 14-20", larger)
DIAMETER_CLASSES_MM = (125.0, 225.0, 350.0, 550.0)
# Links drawn to connect a pump, a tank or a valve, without a real pipe behind
CONNECTOR_DIAMETER_MM = 2000.0
CONNECTOR_LENGTH_M = 1.0

PROBE_FACTOR = 0.9  # the sensitivity is the change of pressure when C drops 10 %
AT_LIMIT_TOLERANCE = 0.01
MAX_RUNS_PER_GROUP = 150
SEARCH_BUDGET_S = float(os.getenv("ROUGHNESS_BUDGET_S", "400"))
DURATION_S = 24 * 3600
UNSOLVED = 1e9
# Other explanation of the pressures: every demand times one factor (3 = two thirds of the water is lost)
CONSUMPTION_RANGE = (0.5, 3.0)
CONSUMPTION_SWEEP = 40  # factors of the first pass
CONSUMPTION_REFINE = 8  # factors around each of the best ones, in each of the next two passes
CONSUMPTION_BUDGET_S = 90.0

AT_LIMIT_NOTE = "Quedó en el límite: suele indicar un dato malo o una válvula cerrada, no rugosidad. Revíselo en campo."

Pair = tuple[str, int]  # node and hour of the day
Measurements = Mapping[Pair, float]


class RoughnessUnavailable(ValueError):
    """The roughness cannot be calibrated; the text is the reason for people."""


@dataclass(frozen=True)
class Limits:
    min_factor: float
    max_factor: float
    min_c: float
    max_c: float


@dataclass(frozen=True)
class PipeGroup:
    """Pipes that share a factor. ``min_factor`` and ``max_factor``: beyond them no pipe of the group changes."""

    name: str
    material: str | None
    decade: int | None
    min_diameter_mm: float
    max_diameter_mm: float
    pipes: tuple[str, ...]
    length_m: float
    min_factor: float = 1.0
    max_factor: float = 1.0
    factor: float = 1.0
    sensitivity_mwc: float | None = None
    is_identifiable: bool = False
    is_at_limit: bool = False
    note: str | None = None


@dataclass(frozen=True)
class Split:
    fit: tuple[str, ...]
    holdout: tuple[str, ...]


@dataclass(frozen=True)
class Result:
    groups: list[PipeGroup]
    runs: int
    failed_runs: int
    seconds: float
    stopped_by_budget: bool


@dataclass(frozen=True)
class Consumption:
    """The best factor for every demand, with the roughness of the base."""

    factor: float
    holdout_mae: float


# ─── Groups ─────────────────────────────────────────────────────────────────


def _class_label(diameter_mm: float) -> str:
    low = 0.0
    for high in DIAMETER_CLASSES_MM:
        if diameter_mm <= high:
            return f"hasta {high:.0f} mm" if low == 0 else f"{low:.0f} a {high:.0f} mm"
        low = high
    return f"más de {low:.0f} mm"


def is_connector(diameter_mm: float, length_m: float) -> bool:
    """A link that only connects a pump, a tank or a valve in the drawing."""
    return diameter_mm >= CONNECTOR_DIAMETER_MM or length_m < CONNECTOR_LENGTH_M


def group_pipes(wn: Any, attributes: Mapping[str, tuple[str | None, int | None]], limits: Limits) -> list[PipeGroup]:
    """
    Groups of the pipes of ``wn`` (the valves and pumps are not pipes), in a stable order.

    ``attributes``: material and year of installation by pipe. ``wn`` is only read.
    """
    members: dict[tuple[str, int, str], list[tuple[str, float, float, float]]] = {}
    for name in wn.pipe_name_list:
        pipe = wn.get_link(name)
        diameter, length = pipe.diameter * 1000, pipe.length
        if is_connector(diameter, length):
            continue
        material, year = attributes.get(name, (None, None))
        material = (material or "").strip().upper()
        known = bool(material) and year is not None
        key = (material if known else "", year // 10 * 10 if known and year is not None else 0, _class_label(diameter))
        members.setdefault(key, []).append((name, diameter, length, float(pipe.roughness)))

    groups = []
    for (material, decade, label), pipes in members.items():
        c = [p[3] for p in pipes]
        diameters = [p[1] for p in pipes]
        groups.append(
            PipeGroup(
                name=f"{material} · {decade} a {decade + 9} · {label}" if material else f"Diámetro {label}",
                material=material or None,
                decade=decade or None,
                min_diameter_mm=round(min(diameters), 1),
                max_diameter_mm=round(max(diameters), 1),
                pipes=tuple(p[0] for p in pipes),
                length_m=round(sum(p[2] for p in pipes), 1),
                min_factor=round(min(1.0, max(limits.min_factor, limits.min_c / max(c))), 4),
                max_factor=round(max(1.0, min(limits.max_factor, limits.max_c / min(c))), 4),
            )
        )
    return sorted(groups, key=lambda g: (g.material or "", g.decade or 0, g.min_diameter_mm))


def scaled_c(c: float, factor: float, limits: Limits) -> float:
    """``c * factor`` inside the limits. A pipe that was already outside never goes further away, and 1 changes nothing."""
    return min(max(c * factor, min(c, limits.min_c)), max(c, limits.max_c))


def apply_factors(wn: Any, groups: Iterable[PipeGroup], limits: Limits) -> int:
    """Changes C in ``wn`` (a candidate, never the active model); returns how many pipes changed."""
    changed = 0
    for group in groups:
        if group.factor == 1:
            continue
        for name in group.pipes:
            pipe = wn.get_link(name)
            pipe.roughness = scaled_c(float(pipe.roughness), group.factor, limits)
            changed += 1
    return changed


# ─── Measurements ───────────────────────────────────────────────────────────


def split_points(points: Iterable[str], seed: int = SPLIT_SEED) -> Split:
    """
    Fit and holdout points. The order comes from a hash of the seed and the name, not from a random generator:
    it is the same with any version of the libraries, and a new point does not shuffle the others.
    """
    order = sorted(set(points), key=lambda p: hashlib.sha256(f"{seed}:{p}".encode()).hexdigest())
    holdout = round(len(order) * HOLDOUT_SHARE)
    if holdout < MIN_HOLDOUT_POINTS or len(order) - holdout < MIN_FIT_POINTS:
        needed = MIN_FIT_POINTS + MIN_HOLDOUT_POINTS
        raise RoughnessUnavailable(
            f"Mediciones insuficientes: hay {len(order)} puntos con presión medida en los últimos 30 días y se "
            f"necesitan al menos {needed}, para ajustar con unos y juzgar con otros. No se calibró."
        )
    return Split(tuple(sorted(order[holdout:])), tuple(sorted(order[:holdout])))


def only(measurements: Measurements, points: Iterable[str]) -> dict[Pair, float]:
    wanted = set(points)
    return {pair: value for pair, value in measurements.items() if pair[0] in wanted}


def required_improvement(noise_mwc: float, points: int) -> float:
    """How much (mwc) the mean error of ``points`` gauges can move just because of their noise."""
    return noise_mwc / math.sqrt(points)


# ─── Simulation ─────────────────────────────────────────────────────────────


def day_copy(inp_path: str, directory: str) -> str:
    """Copy of the model with 24 h and hourly results, the same times as the other simulations."""
    import wntr

    from epanet.simulator import adjust_times

    wn = wntr.network.WaterNetworkModel(inp_path)
    adjust_times(wn, DURATION_S // 3600)
    path = os.path.join(directory, "day.inp")
    wntr.network.write_inpfile(wn, path, version=2.2)
    return path


def mean_errors(inp_path: str, *measurement_sets: Measurements) -> list[float] | None:
    """Mean absolute error (mwc) of the model with each set, or None if EPANET cannot solve it. It is only read."""
    pairs = sorted({pair for measurements in measurement_sets for pair in measurements})
    with tempfile.TemporaryDirectory(prefix="aq_rough_") as directory, _quiet_toolkit():
        simulator = _Simulator(day_copy(inp_path, directory), directory, [], None, pairs)
        try:
            simulated = simulator.pressures([])
        finally:
            simulator.network.close()
    if simulated is None:
        return None
    by_pair = dict(zip(pairs, simulated, strict=True))
    return [float(np.mean([abs(by_pair[p] - value) for p, value in m.items()])) for m in measurement_sets]


@contextmanager
def _quiet_toolkit() -> Iterator[None]:
    """The warnings of EPANET (negative pressures) come at every step; `did_not_converge` reads the ones that matter."""
    toolkit_log = logging.getLogger("wntr.epanet.toolkit")
    level = toolkit_log.level
    toolkit_log.setLevel(logging.CRITICAL)
    try:
        yield
    finally:
        toolkit_log.setLevel(level)


class _Simulator:
    """The candidate opened once in EPANET; each run only changes C of the groups whose factor changed."""

    def __init__(
        self, inp_path: str, directory: str, groups: Sequence[PipeGroup], limits: Limits | None, pairs: Sequence[Pair]
    ) -> None:
        self.network = ToolkitNetwork(inp_path, directory)
        self.limits = limits
        self.pipes = [
            [(i, self.network.roughness(i)) for i in self.network.pipe_indices(list(g.pipes))] for g in groups
        ]
        self.current = [1.0] * len(groups)
        nodes = sorted({node for node, _ in pairs})
        self.nodes = self.network.junction_indices(nodes)
        position = {node: k for k, node in enumerate(nodes)}
        self.columns = np.array([position[node] for node, _ in pairs])
        self.hours = np.array([hour for _, hour in pairs])
        self.runs = 0
        self.failed = 0

    def pressures(self, factors: Sequence[float]) -> np.ndarray | None:
        """Simulated pressure (mwc) of each pair, or None if EPANET could not solve the network."""
        from wntr.epanet.exceptions import EpanetException

        for k, factor in enumerate(factors):
            if factor != self.current[k]:
                assert self.limits is not None
                for i, c in self.pipes[k]:
                    self.network.set_roughness(i, scaled_c(c, factor, self.limits))
                self.current[k] = factor
        self.runs += 1
        try:
            hourly = self.network.run_block(self.nodes, DURATION_S, hourly=True)
        except EpanetException as exc:  # EPANET stops with an error code: discarded and counted
            logger.info("[RUGOSIDAD] EPANET no resolvió una combinación de factores: %s", exc)
            hourly = {}
        if len(hourly) != DURATION_S // 3600 + 1 or self.network.did_not_converge():
            self.failed += 1
            return None
        # Hour 0 is the mean of the start and the end of the day, as in `compute_mae_vs_measurements`
        by_hour = np.vstack([hourly[h * 3600] for h in range(24)])
        by_hour[0] = (hourly[0] + hourly[DURATION_S]) / 2
        return by_hour[self.hours, self.columns]


class _BudgetSpent(Exception):
    pass


# ─── Sensitivity and fit ────────────────────────────────────────────────────


def _at_most_affected_point(change: np.ndarray, columns: np.ndarray) -> float:
    """Mean absolute change at the measuring point that notices it most."""
    totals = np.bincount(columns, weights=np.abs(change))
    return float((totals / np.maximum(np.bincount(columns), 1)).max())


def misfit(difference: np.ndarray, noise_mwc: float) -> float:
    """
    What Powell minimises (pseudo-Huber): quadratic up to the noise of the gauge and linear beyond, so a broken gauge
    does not pull the rest. The mean absolute error, which is what judges and is shown, has edges where Powell stops
    halfway: with a known roughness it left errors of 0.28 in a factor where this leaves 0.01.
    """
    return float(np.mean(np.sqrt(1 + (difference / noise_mwc) ** 2) - 1))


def _identify(
    groups: list[PipeGroup], effects: dict[int, np.ndarray], columns: np.ndarray, noise_mwc: float
) -> list[PipeGroup]:
    """Marks which groups can be adjusted, and why the others cannot."""
    marked = list(groups)
    candidates = []
    for k, group in enumerate(groups):
        if k not in effects:
            marked[k] = replace(group, note="EPANET no pudo simular el cambio de este grupo.")
            continue
        sensitivity = round(_at_most_affected_point(effects[k], columns), 4)
        marked[k] = replace(group, sensitivity_mwc=sensitivity)
        if group.min_factor == group.max_factor:
            marked[k] = replace(marked[k], note="Su C ya está en los límites permitidos: no hay margen para ajustar.")
        elif sensitivity < noise_mwc:
            marked[k] = replace(marked[k], note="Su efecto en los puntos medidos es menor que el ruido del manómetro.")
        else:
            candidates.append(k)

    # What is left of each effect after what the others can explain. The one with the least is taken out, and the
    # rest are looked at again without it.
    while len(candidates) > 1:
        own = {}
        for k in candidates:
            others = np.column_stack([effects[j] for j in candidates if j != k])
            solution = np.linalg.lstsq(others, effects[k], rcond=None)[0]
            own[k] = _at_most_affected_point(effects[k] - others @ solution, columns)
        weakest = min(candidates, key=lambda k: (own[k], k))
        if own[weakest] >= noise_mwc:
            break
        candidates.remove(weakest)
        marked[weakest] = replace(
            marked[weakest], note="Con estos puntos de medición, su efecto no se distingue del de otros grupos."
        )
    return [replace(g, is_identifiable=k in candidates) for k, g in enumerate(marked)]


def calibrate(
    inp_path: str,
    groups: list[PipeGroup],
    fit: Measurements,
    limits: Limits,
    noise_mwc: float,
    *,
    budget_s: float | None = None,
    progress: Callable[[float], None] | None = None,
) -> Result:
    """
    Factor of each group from the ``fit`` measurements. ``inp_path`` is only read (C changes in memory).

    If the time runs out, the best combination found until then is used and ``stopped_by_budget`` says so.
    """
    from scipy.optimize import minimize

    start = time.perf_counter()
    budget = SEARCH_BUDGET_S if budget_s is None else budget_s
    pairs = sorted(fit)
    measured = np.array([fit[p] for p in pairs])
    with tempfile.TemporaryDirectory(prefix="aq_rough_") as directory, _quiet_toolkit():
        simulator = _Simulator(day_copy(inp_path, directory), directory, groups, limits, pairs)
        try:
            ones = [1.0] * len(groups)
            base = simulator.pressures(ones)
            if base is None:
                raise RoughnessUnavailable(
                    "EPANET no logra resolver el modelo de la calibración de demanda en las 24 horas: no hay con qué "
                    "comparar. Revise el modelo antes de calibrar la rugosidad."
                )
            effects = {}
            for k in range(len(groups)):
                if time.perf_counter() - start > budget:
                    raise RoughnessUnavailable(
                        f"La red es muy grande: en {budget:.0f} s no alcanzó a medirse el efecto de cada grupo. "
                        "No se calibró."
                    )
                changed = simulator.pressures([PROBE_FACTOR if j == k else 1.0 for j in range(len(groups))])
                if changed is not None:
                    effects[k] = changed - base
            groups = _identify(groups, effects, simulator.columns, noise_mwc)
            active = [k for k, g in enumerate(groups) if g.is_identifiable]
            stopped = False
            if active:
                best = (misfit(base - measured, noise_mwc), [1.0] * len(active))
                seen: dict[tuple[float, ...], float] = {}
                max_runs = MAX_RUNS_PER_GROUP * len(active)

                def error(x: np.ndarray) -> float:
                    nonlocal best
                    values = [round(float(v), 4) for v in x]
                    if (key := tuple(values)) in seen:
                        return seen[key]
                    elapsed = time.perf_counter() - start
                    if elapsed > budget:
                        raise _BudgetSpent
                    factors = list(ones)
                    for k, value in zip(active, values, strict=True):
                        factors[k] = value
                    simulated = simulator.pressures(factors)
                    # A combination EPANET cannot solve is worse than any other
                    value = UNSOLVED if simulated is None else misfit(simulated - measured, noise_mwc)
                    seen[key] = value
                    if value < best[0]:
                        best = (value, values)
                    if progress and len(seen) % 10 == 0:
                        progress(min(1.0, max(len(seen) / max_runs, elapsed / budget)))
                    return value

                try:
                    minimize(
                        error,
                        x0=np.ones(len(active)),
                        method="Powell",
                        bounds=[(groups[k].min_factor, groups[k].max_factor) for k in active],
                        # Directions in which the groups, combined, move the pressures apart from each other: it
                        # arrives at the same place with half of the runs
                        options={
                            "xtol": 1e-3,
                            "ftol": 1e-3,
                            "maxfev": max_runs,
                            "direc": np.linalg.svd(np.column_stack([effects[k] for k in active]), full_matrices=False)[
                                2
                            ],
                        },
                    )
                except _BudgetSpent:
                    stopped = True
                for k, value in zip(active, best[1], strict=True):
                    groups[k] = _with_factor(groups[k], value)
            return Result(groups, simulator.runs, simulator.failed, round(time.perf_counter() - start, 2), stopped)
        finally:
            simulator.network.close()


def fit_consumption(inp_path: str, fit: Measurements, holdout: Measurements, noise_mwc: float) -> Consumption | None:
    """
    How well the pressures are explained by changing the consumption and not the pipes, or None if it was not found.

    The factor comes from ``fit`` and the error from ``holdout``, the same as with the roughness. ``inp_path`` is only
    read. Without time for the whole search the best found is not good to compare with, so there is no answer.

    It sweeps the range and then looks closer: where pumps and tanks change state the error has several valleys, and
    a search that only goes down stopped in a false one (in Net3 with leaks, 19 of 20 times).
    """
    start = time.perf_counter()
    pairs = sorted({*fit, *holdout})
    in_fit = np.array([p in fit for p in pairs])
    measured = np.array([fit[p] if p in fit else holdout[p] for p in pairs])
    with tempfile.TemporaryDirectory(prefix="aq_rough_") as directory, _quiet_toolkit():
        simulator = _Simulator(day_copy(inp_path, directory), directory, [], None, pairs)
        original = simulator.network.demand_multiplier()

        tried: dict[float, np.ndarray | None] = {}

        def error(factor: float) -> float:
            if factor not in tried:
                if time.perf_counter() - start > CONSUMPTION_BUDGET_S:
                    raise _BudgetSpent
                simulator.network.set_demand_multiplier(original * factor)
                simulated = simulator.pressures([])
                tried[factor] = None if simulated is None else simulated - measured
            found = tried[factor]
            return UNSOLVED if found is None else misfit(found[in_fit], noise_mwc)

        try:
            low, high = CONSUMPTION_RANGE
            candidates = [float(f) for f in np.geomspace(low, high, CONSUMPTION_SWEEP)]
            step = (high / low) ** (1 / (CONSUMPTION_SWEEP - 1))  # ratio between neighbours
            for valleys in (3, 2):
                for center in sorted(candidates, key=error)[:valleys]:
                    around = np.geomspace(center / step, center * step, CONSUMPTION_REFINE + 1)
                    candidates += [float(f) for f in np.clip(around, low, high)]
                step **= 2 / CONSUMPTION_REFINE
            factor = min(candidates, key=error)
            best = tried[factor]
        except _BudgetSpent:
            return None
        finally:
            simulator.network.close()
    return None if best is None else Consumption(round(factor, 4), round(float(np.mean(np.abs(best[~in_fit]))), 4))


def _with_factor(group: PipeGroup, factor: float) -> PipeGroup:
    at_limit = (factor <= group.min_factor + AT_LIMIT_TOLERANCE and group.min_factor < 1) or (
        factor >= group.max_factor - AT_LIMIT_TOLERANCE and group.max_factor > 1
    )
    return replace(group, factor=factor, is_at_limit=at_limit, note=AT_LIMIT_NOTE if at_limit else None)
