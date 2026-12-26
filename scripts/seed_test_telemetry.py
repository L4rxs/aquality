# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
TEST telemetry fixture (F24b): seeds 24 h of made-up 5 min averages in
`telemetry_averages` for a network, with the cases the Telemetry module must show
(normal, below the band, no connection, flow and chlorine). Only for tests, screenshots
and visual regression: never in production.

The seeded rows carry ``samples = -1`` (a real average never has negative samples), so
they are recognized and deleted without touching real readings.

    python -m scripts.seed_test_telemetry --red 1          # seeds (replaces the previous one)
    python -m scripts.seed_test_telemetry --red 1 --limpiar
"""

from __future__ import annotations

import argparse
import math
import os
import sys
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

FIXTURE_SAMPLES = -1
WINDOW = timedelta(minutes=5)
HOURS_LIST = 24


def _shape(case: str, t_h: float, minimum: float) -> float | None:
    """Value of the case at `t_h` hours from the start of the 24 h window (deterministic)."""
    wave = math.sin(2 * math.pi * t_h / 24)
    if case == "presion_normal":
        return round(minimum + 12 + 3 * wave, 2)
    if case == "presion_cae":
        # Normal until the last 3 h; then it drops below the minimum.
        return round(minimum + 8 + 2 * wave if t_h < 21 else minimum + 8 - (t_h - 21) * 4.2, 2)
    if case == "presion_cortada":
        # The sensor stops reporting 4 h before the end.
        return None if t_h >= 20 else round(minimum + 10 + 2 * wave, 2)
    if case == "caudal":
        return round(60 + 10 * math.sin(2 * math.pi * (t_h - 6) / 24), 2)
    if case == "cloro_normal":
        return round(0.6 + 0.08 * wave, 3)
    if case == "cloro_bajo_borde":
        return round(0.26 + 0.03 * wave, 3)
    raise ValueError(case)


CASES: list[tuple[str, str]] = [
    ("presion", "presion_normal"),
    ("presion", "presion_cae"),
    ("presion", "presion_cortada"),
    ("caudal", "caudal"),
    ("cloro", "cloro_normal"),
    ("cloro", "cloro_bajo_borde"),
]


def clean(db: Session, network_id: int) -> int:
    """Deletes only the rows seeded by this fixture."""
    n = db.execute(
        text("DELETE FROM telemetry_averages WHERE network_id = :r AND samples = :m"),
        {"r": network_id, "m": FIXTURE_SAMPLES},
    ).rowcount
    return int(n or 0)


def seed_rows(db: Session, network_id: int, now: datetime | None = None) -> dict[str, Any]:
    """Replaces the test telemetry of the network. Returns the seeded sensors."""
    from api.services.regulatory import RegulatoryService

    now = (now or datetime.now(UTC)).replace(second=0, microsecond=0)
    now = now - timedelta(minutes=now.minute % 5)
    start = now - timedelta(hours=HOURS_LIST)
    clean(db, network_id)

    # Demand nodes of the network, in a stable order: the fixture works for any network.
    nodes = [
        r[0]
        for r in db.execute(
            text("""
            SELECT id FROM nodes
             WHERE network_id = :r AND geom IS NOT NULL AND lower(type) IN ('junction', 'nudo', 'union')
             ORDER BY id LIMIT :n
        """),
            {"r": network_id, "n": len(CASES)},
        )
    ]
    if len(nodes) < len(CASES):
        raise RuntimeError(
            f"La red {network_id} no tiene {len(CASES)} nudos con coordenadas para la telemetría de prueba"
        )

    minimum = float(RegulatoryService(db).network_pressure_thresholds(network_id)["minima"]["valor"])
    rows = []
    for (kind, case), node in zip(CASES, nodes, strict=True):
        t = start
        while t < now:
            value = _shape(case, (t - start).total_seconds() / 3600, minimum)
            if value is not None:
                rows.append({
                    "r": network_id, "n": node, "i": t, "f": t + WINDOW, "t": kind,
                    "v": value, "vmin": value, "vmax": value, "m": FIXTURE_SAMPLES,
                })  # fmt: skip
            t += WINDOW
    db.execute(
        text("""
        INSERT INTO telemetry_averages
               (network_id, node_id, window_start, window_end, sensor_type, mean_value, min_value, max_value, samples)
        VALUES (:r, :n, :i, :f, :t, :v, :vmin, :vmax, :m)
    """),
        rows,
    )
    return {
        "red_id": network_id,
        "filas": len(rows),
        "sensores": [{"nodo_id": n, "tipo": t, "caso": c} for (t, c), n in zip(CASES, nodes, strict=True)],
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Siembra 24 h de telemetría de PRUEBA para una red (nunca en producción).")
    p.add_argument("--red", type=int, required=True, help="id de la red")
    p.add_argument("--limpiar", action="store_true", help="solo borra la telemetría de prueba")
    args = p.parse_args(argv)
    if os.getenv("APP_ENV", "").lower() == "production":
        print("❌ La telemetría de prueba no se siembra en producción (APP_ENV=production).", file=sys.stderr)
        return 2

    from api.core import rls
    from api.core.database import SessionLocal

    rls.use_defaults(rls.SYSTEM)
    db = SessionLocal()
    try:
        if args.limpiar:
            print(f"Borradas {clean(db, args.red)} filas de telemetría de prueba de la red {args.red}")
        else:
            r = seed_rows(db, args.red)
            print(f"Sembradas {r['filas']} filas de telemetría de PRUEBA en la red {args.red}:")
            for s in r["sensores"]:
                print(f"  {s['nodo_id']:<24} {s['tipo']:<8} {s['caso']}")
        db.commit()
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
