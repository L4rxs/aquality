# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""SYNTHETIC flow for the tests of the demand forecast (E1a).

The curve is invented: its errors say nothing about the accuracy in a real network. Everything it creates
has ``SINTETICO`` in its name and is deleted at the end. ``samples = 1`` because the product ignores, on
purpose, the readings marked as test data (``samples = -1``).
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from api.core.database import SessionLocal
from tests.owner_db import owner_session

BRAND = "SINTETICO E1A"


def last_full_hour() -> datetime:
    """Start of the last hour that already ended."""
    return datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)


def synthetic_flow(
    hours: int = 720, *, seed: int = 1, level: float = 40.0, end: datetime | None = None
) -> list[tuple[datetime, float]]:
    """Invented flow (L/s): daily curve, more use on weekends and fixed-seed noise."""
    noise = random.Random(seed)
    end = end or last_full_hour()
    points = []
    for i in range(hours):
        hour = end - timedelta(hours=hours - 1 - i)
        local = hour - timedelta(hours=5)
        daily = 0.3 * level * math.sin(2 * math.pi * (local.hour - 6) / 24)
        weekend = 0.15 * level if local.weekday() >= 5 else 0.0
        points.append((hour, round(level + daily + weekend + noise.gauss(0, level / 40), 4)))
    return points


def save_flow(network_id: int, node_id: str, points: list[tuple[datetime, float]], samples: int = 1) -> None:
    with SessionLocal() as db:
        db.execute(
            text("""
            INSERT INTO telemetry_averages (network_id, node_id, window_start, window_end, sensor_type, mean_value,
                                            samples)
            VALUES (:network, :node, :since, :until, 'caudal', :value, :samples)
        """),
            [
                {
                    "network": network_id,
                    "node": node_id,
                    "since": hour,
                    "until": hour + timedelta(minutes=5),
                    "value": value,
                    "samples": samples,
                }
                for hour, value in points
            ],
        )
        db.commit()


@contextmanager
def synthetic_network(code: str, nodes: list[str], organization_id: int = 1) -> Iterator[int]:
    """Network with nodes and no telemetry. It is deleted with its forecasts, which only the owner can do."""
    with SessionLocal() as db:
        network_id = db.execute(
            text("""
            INSERT INTO networks (code, name, is_active, organization_id) VALUES (:c, :n, TRUE, :o) RETURNING id
        """),
            {"c": code, "n": f"{BRAND} {code}", "o": organization_id},
        ).scalar_one()
        for node_id in nodes:
            db.execute(
                text("""
                INSERT INTO nodes (id, network_id, type, elevation, geom, is_active)
                VALUES (:id, :r, 'junction', 10, ST_SetSRID(ST_MakePoint(-75.8, 8.9), 4326), TRUE)
            """),
                {"id": node_id, "r": network_id},
            )
        db.commit()
    try:
        yield int(network_id)
    finally:
        with owner_session() as db:
            for table in (
                "ipuf_balances",
                "demand_forecasts",
                "forecast_runs",
                "async_tasks",
                "telemetry_averages",
                "nodes",
            ):
                db.execute(text(f"DELETE FROM {table} WHERE network_id = :r"), {"r": network_id})
            db.execute(text("DELETE FROM networks WHERE id = :r"), {"r": network_id})
