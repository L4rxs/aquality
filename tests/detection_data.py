# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""SYNTHETIC measured and simulated series for the tests of the leak detection (E1b).

The network is invented: 40 L/s on average with a daily and a weekly curve, 4 % of noise in the measurement and
3 % in the model, both by hour. They are the figures of the technical guide (G-ANA-07 and G-ANA-08), not those of
a real network. ``samples = 1`` because the product ignores, on purpose, the test readings (``samples = -1``).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta

import numpy as np
from sqlalchemy import text

from api.core.database import SessionLocal
from tests.forecast_data import synthetic_network
from tests.owner_db import owner_session

LEAK_LS = 2.0
MODEL = "sintetico-modelo-1"
# 00:00 in Colombia
LOCAL_MIDNIGHT = timedelta(hours=5)


def synthetic_hours(
    seed: int, days: int, *, leak_from_hour: int | None = None, leak: float = LEAK_LS
) -> tuple[np.ndarray, np.ndarray]:
    """Hourly measured and simulated flow (L/s) from a local midnight; the leak only exists in the measurement."""
    rng = np.random.default_rng(seed)
    hours = np.arange(days * 24)
    hour, weekday = hours % 24, (hours // 24) % 7
    daily = 0.35 * np.sin(2 * np.pi * (hour - 6) / 24) + 0.15 * np.sin(4 * np.pi * (hour - 6) / 24)
    demand = 40.0 * (1 + daily + np.where(weekday >= 5, -0.08, 0.03))
    measured = demand * (1 + rng.normal(0, 0.04, len(hours)))
    simulated = demand * (1 + rng.normal(0, 0.03, len(hours)))
    if leak_from_hour is not None:
        measured = measured + np.where(hours >= leak_from_hour, leak, 0.0)
    return measured, simulated


def night_points(measured: np.ndarray, first: date) -> list[tuple[date, float]]:
    """Lowest hour from 2:00 to 5:00 of each day."""
    lowest = measured.reshape(-1, 24)[:, 2:5].min(axis=1)
    return [(first + timedelta(days=i), float(v)) for i, v in enumerate(lowest)]


def residual_points(measured: np.ndarray, simulated: np.ndarray, first: date) -> list[tuple[date, float]]:
    means = (measured - simulated).reshape(-1, 24).mean(axis=1)
    return [(first + timedelta(days=i), float(v)) for i, v in enumerate(means)]


def lasting_errors(seed: int, days: int, memory: float, first: date) -> list[tuple[date, float]]:
    """Daily difference without a leak where each day keeps part (``memory``) of the error of the day before."""
    rng = np.random.default_rng(seed)
    # The same daily deviation that `synthetic_hours` leaves in the mean of its 24 hours
    noise = rng.normal(0, 40 * np.hypot(0.04, 0.03) / np.sqrt(24), days)
    values = [noise[0]]
    for value in noise[1:]:
        values.append(memory * values[-1] + np.sqrt(1 - memory**2) * value)
    return [(first + timedelta(days=i), float(v)) for i, v in enumerate(values)]


def local_midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=UTC) + LOCAL_MIDNIGHT


def save_measured(
    network_id: int, node_id: str, start: datetime, values, *, sensor_type: str = "caudal", samples: int = 1
) -> None:
    """One reading per hour from ``start``; None leaves the gap."""
    with SessionLocal() as db:
        db.execute(
            text("""
            INSERT INTO telemetry_averages (network_id, node_id, window_start, window_end, sensor_type, mean_value,
                                            samples)
            VALUES (:network, :node, :since, CAST(:since AS timestamptz) + INTERVAL '5 minutes', :type, :value, :samples)
        """),
            [
                {
                    "network": network_id,
                    "node": node_id,
                    "since": start + timedelta(hours=i),
                    "type": sensor_type,
                    "value": round(float(value), 4),
                    "samples": samples,
                }
                for i, value in enumerate(values)
                if value is not None
            ],
        )
        db.commit()


def save_simulated(
    network_id: int, node_id: str, start: datetime, values, *, column: str = "demand", model: str = MODEL
) -> None:
    """Hourly results of a run with that model. The outflow of a source is stored as a negative demand."""
    sign = -1 if column == "demand" else 1
    with SessionLocal() as db:
        run = db.execute(
            text("""
            INSERT INTO simulations (network_id, type, status, parameters)
            VALUES (:network, 'extended', 'completada', jsonb_build_object('modelo_sha256', CAST(:model AS text)))
            RETURNING id
        """),
            {"network": network_id, "model": model},
        ).scalar_one()
        db.execute(
            text(f"""
            INSERT INTO simulation_results (network_id, node_id, simulation_id, timestamp, {column})
            VALUES (:network, :node, :run, :hour, :value)
        """),
            [
                {
                    "network": network_id,
                    "node": node_id,
                    "run": run,
                    "hour": start + timedelta(hours=i),
                    "value": sign * round(float(value), 4),
                }
                for i, value in enumerate(values)
            ],
        )
        db.commit()


@contextmanager
def detection_network(
    code: str, sources: list[str], junctions: tuple[str, ...] = (), organization_id: int = 1
) -> Iterator[int]:
    """Network with flow sensors at its sources. The owner deletes it with its nights, alerts and detections."""
    with synthetic_network(code, [*sources, *junctions], organization_id) as network_id:
        with SessionLocal() as db:
            db.execute(
                text("UPDATE nodes SET type = 'reservoir' WHERE network_id = :r AND id = ANY(:n)"),
                {"r": network_id, "n": sources},
            )
            db.commit()
        try:
            yield network_id
        finally:
            clean(network_id)


def clean(network_id: int) -> None:
    """Everything the tests of the detection write, except the network and its nodes."""
    tables = (
        "alerts",
        "anomaly_detections",
        "night_flows",
        "async_tasks",
        "telemetry_averages",
        "simulation_results",
        "simulations",
    )
    with owner_session() as db:
        for table in tables:
            db.execute(text(f"DELETE FROM {table} WHERE network_id = :r"), {"r": network_id})
