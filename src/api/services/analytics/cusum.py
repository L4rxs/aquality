# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
One-sided CUSUM over daily values with a robust baseline (E1b). No database and no thresholds of its own.

``z = (x − median) / (1.4826 · MAD)`` with the baseline of the first `BASELINE_DAYS` days with data, and
``S = max(0, S + z − k)``. The series is over the limit while ``S > h``. The baseline and the days being
evaluated never overlap. If the median absolute deviation is 0 (a constant sensor) there is nothing to
standardize with: it is not evaluated, and that is said.

`BASELINE_DAYS` is an amount of data, not a threshold: 8 full weeks, so every weekday weighs the same. With 4
weeks the median and the MAD are estimated so poorly that the CUSUM accumulates that error as if it were a leak
(docs/verificaciones/2026-12-29-e1b-posibles-fugas.md has the comparison).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from statistics import median

BASELINE_DAYS = 56
# Consistency factor of the MAD with the standard deviation of a normal distribution
MAD_TO_SIGMA = 1.4826
# Decimals stored by the telemetry: below them a difference is arithmetic noise, not a measurement
DECIMALS = 4


@dataclass(frozen=True)
class Baseline:
    median: float
    sigma: float
    days: int
    since: date
    until: date


@dataclass(frozen=True)
class Evaluation:
    """``reason`` says why it was not evaluated; then there is no baseline or no evaluated day."""

    reason: str | None = None
    baseline: Baseline | None = None
    # Day → accumulated value, only for the evaluated days
    cusum: dict[date, float] = field(default_factory=dict)
    last_value: float | None = None
    # First day of the current stretch over the limit; None if the last day is not over it
    first_day_over: date | None = None

    @property
    def last_day(self) -> date | None:
        return max(self.cusum) if self.cusum else None

    @property
    def score(self) -> float | None:
        return self.cusum[self.last_day] if self.last_day else None


def evaluate(points: list[tuple[date, float]], k: float, h: float, restart_after: date | None = None) -> Evaluation:
    """
    Evaluates the days with data, in order. Days without data are not filled: the sum waits for the next one.

    ``restart_after``: day on which a person attended the previous alert. The sum starts again after it, with
    the same baseline.
    """
    points = [(day, round(value, DECIMALS)) for day, value in points]
    if len(points) <= BASELINE_DAYS:
        return Evaluation(
            reason=f"Sin datos suficientes: se necesitan {BASELINE_DAYS} días con dato para la línea base "
            f"y al menos uno para evaluar, y hay {len(points)}"
        )
    reference = [value for _, value in points[:BASELINE_DAYS]]
    center = median(reference)
    sigma = MAD_TO_SIGMA * median(abs(value - center) for value in reference)
    if round(sigma, DECIMALS) <= 0:
        return Evaluation(reason="Sin evaluar: la línea base no varía (sensor constante) y no permite comparar")
    baseline = Baseline(center, sigma, BASELINE_DAYS, points[0][0], points[BASELINE_DAYS - 1][0])

    total, first_day_over = 0.0, None
    cusum: dict[date, float] = {}
    for day, value in points[BASELINE_DAYS:]:
        if restart_after and day <= restart_after:
            continue
        total = max(0.0, total + (value - center) / sigma - k)
        cusum[day] = total
        first_day_over = (first_day_over or day) if total > h else None
    if not cusum:
        return Evaluation(reason="Sin evaluar: no hay días con dato después de atender la última alerta")
    return Evaluation(None, baseline, cusum, points[-1][1], first_day_over)
