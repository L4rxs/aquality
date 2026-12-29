# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""SYNTHETIC network with known roughness for the tests of the roughness calibration (E1c).

The network is invented: one reservoir, a trunk of 450 mm and three branches of 300, 200 and 100 mm, with enough
flow for each class to move the pressure. A first pipe of 700 mm and 30 m moves almost nothing, on purpose. The
"measurements" are the pressures of the same network with other roughness, plus the noise of a gauge.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import wntr
from sqlalchemy import text

from api.core import rls
from api.core.database import SessionLocal
from api.services import documents
from api.services.analytics.roughness import Limits
from api.services.model_versions import ModelStore
from epanet.simulator import adjust_times
from tests.owner_db import owner_session

LIMITS = Limits(0.5, 1.3, 40, 150)
NOISE = 0.5
# Diameter (mm) of each class -> name of its group
NAMES = {
    100: "Diámetro hasta 125 mm",
    200: "Diámetro 125 a 225 mm",
    300: "Diámetro 225 a 350 mm",
    450: "Diámetro 350 a 550 mm",
    700: "Diámetro más de 550 mm",
}
# Factors the "real" network has; the one of 700 mm cannot be noticed
TRUTH = {100: 0.8, 200: 1.1, 300: 0.75, 450: 0.9, 700: 0.6}
BRANCHES = "ABC"


def build(
    factors: Mapping[int, float] | None = None, *, c: float = 110, headloss: str = "H-W"
) -> wntr.network.WaterNetworkModel:
    """The network with C = ``c`` times the factor of each diameter."""
    factors = factors or {}
    wn = wntr.network.WaterNetworkModel()
    wn.options.hydraulic.headloss = headloss
    wn.options.hydraulic.inpfile_units = "LPS"
    hours = np.arange(24)
    wn.add_pattern("DIA", list(1 + 0.45 * np.sin(2 * np.pi * (hours - 6) / 24)))
    wn.add_reservoir("R", base_head=150, coordinates=(0, 0))

    def junction(name: str, x: float, y: float, elevation: float, demand_ls: float) -> None:
        wn.add_junction(
            name, base_demand=demand_ls / 1000, demand_pattern="DIA", elevation=elevation, coordinates=(x, y)
        )

    def pipe(start: str, end: str, length: float, diameter: int) -> None:
        roughness = c * factors.get(diameter, 1.0) if headloss == "H-W" else 0.1
        wn.add_pipe(f"P-{end}", start, end, length=length, diameter=diameter / 1000, roughness=roughness)

    junction("T0", 30, 0, 60, 0)
    pipe("R", "T0", 30, 700)
    previous = "T0"
    for i, branch in enumerate(BRANCHES, 1):
        trunk = f"T{i}"
        junction(trunk, i * 1000, 0, 58 - i, 10)
        pipe(previous, trunk, 1200, 450)
        previous = start = trunk
        for k, (diameter, demand, length) in enumerate(
            ((300, 12, 1500), (300, 12, 1500), (200, 9, 900), (200, 9, 900), (100, 1.8, 900), (100, 1.8, 900)), 1
        ):
            name = f"{branch}{k}"
            junction(name, i * 1000, k * 300, 55 - k, demand)
            pipe(start, name, length, diameter)
            start = name
    return wn


def write(wn: wntr.network.WaterNetworkModel, path: Path) -> str:
    wntr.network.write_inpfile(wn, str(path))
    return str(path)


def pressures(wn: wntr.network.WaterNetworkModel, directory: Path) -> dict[str, np.ndarray]:
    """Pressure (mwc) of each junction in the 24 hours, from a simulation apart from the one of the product."""
    adjust_times(wn, 24)
    result = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=str(directory / "verdad"))
    return {n: result.node["pressure"][n].to_numpy()[:24] for n in wn.junction_name_list}


def measure(
    directory: Path,
    seed: int,
    *,
    factors: Mapping[int, float] = TRUTH,
    noise: float = 0.2,
    points: Sequence[str] | None = None,
    consumption: float = 1.0,
) -> dict[tuple[str, int], float]:
    """What gauges with ``noise`` mwc of random error would read from 1:00 to 23:00 at ``points`` (all by default).

    ``consumption``: how many times the water of the model really leaves the network (1 / 0.75 with 25 % of leaks).
    """
    rng = np.random.default_rng(seed)
    wn = build(factors)
    wn.options.hydraulic.demand_multiplier = consumption
    real = pressures(wn, directory)
    return {
        (node, hour): float(real[node][hour] + rng.normal(0, noise))
        for node in (points or sorted(real))
        for hour in range(1, 24)
    }


# ─── In the database ────────────────────────────────────────────────────────


@contextmanager
def calibrated_network(code: str, organization_id: int = 1, *, headloss: str = "H-W") -> Iterator[tuple[int, int]]:
    """
    Network with its active model and a finished demand calibration; returns the two ids.

    It needs a temporary object storage (`isolated_storage`). The owner deletes everything at the end.
    """
    from api.tasks.calibration import candidate_key

    content = _inp(build(headloss=headloss))
    with rls.context(rls.for_organization(organization_id)), SessionLocal() as db:
        network_id = db.execute(
            text(
                "INSERT INTO networks (code, name, is_active, organization_id) VALUES (:c, :n, TRUE, :o) RETURNING id"
            ),
            {"c": code, "n": f"SINTETICO E1C {code}", "o": organization_id},
        ).scalar_one()
        db.commit()
    try:
        with rls.context(rls.for_organization(organization_id)), SessionLocal() as db:
            wn = build(headloss=headloss)
            db.execute(
                text("""
                INSERT INTO nodes (id, network_id, type, elevation, geom, is_active)
                VALUES (:id, :r, 'junction', 10, ST_SetSRID(ST_MakePoint(-75.8, 8.9), 4326), TRUE)
            """),
                [{"id": n, "r": network_id} for n in wn.junction_name_list],
            )
            version = ModelStore(db).promote(network_id, content, source="reemplazo")
            calibration_id = db.execute(text("SELECT nextval('calibrations_id_seq')")).scalar_one()
            candidate = content + b"\n; demanda\n"
            reference = documents.save_bytes(candidate_key(code, calibration_id), candidate, content_type="text/plain")
            db.execute(
                text("""
                INSERT INTO calibrations (id, network_id, period_month, period_year, status, inp_base_sha256,
                                          candidate_inp_file, candidate_sha256, completed_at)
                VALUES (:id, :r, 4, 2026, 'pendiente_aprobacion', :base, :file, :sha, now())
            """),
                {
                    "id": calibration_id,
                    "r": network_id,
                    "base": version.sha256,
                    "file": reference,
                    "sha": documents.sha256_bytes(candidate),
                },
            )
            db.commit()
        yield int(network_id), int(calibration_id)
    finally:
        with owner_session() as db:
            db.execute(text("UPDATE networks SET model_version_id = NULL WHERE id = :r"), {"r": network_id})
            for table in (
                "model_versions",
                "calibration_roughness_groups",
                "calibrations WHERE type = 'rugosidad' AND network_id = :r; DELETE FROM calibrations",
                "async_tasks",
                "telemetry_averages",
                "field_measurements",
                "nodes",
            ):
                for statement in f"DELETE FROM {table} WHERE network_id = :r".split(";"):
                    db.execute(text(statement), {"r": network_id})
            db.execute(text("DELETE FROM networks WHERE id = :r"), {"r": network_id})


def _inp(wn: wntr.network.WaterNetworkModel) -> bytes:
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        return Path(write(wn, Path(directory) / "red.inp")).read_bytes()


def save_pressures(network_id: int, measurements: Mapping[tuple[str, int], float], *, samples: int = 1) -> None:
    """The measurements as averaged telemetry of yesterday, at their hour in Colombia."""
    yesterday = (datetime.now(UTC) - timedelta(hours=5)).date() - timedelta(days=1)
    midnight = datetime(yesterday.year, yesterday.month, yesterday.day, 5, tzinfo=UTC)
    with SessionLocal() as db:
        db.execute(
            text("""
            INSERT INTO telemetry_averages (network_id, node_id, window_start, window_end, sensor_type, mean_value,
                                            samples)
            VALUES (:r, :n, :t, CAST(:t AS timestamptz) + INTERVAL '5 minutes', 'presion', :v, :s)
        """),
            [
                {"r": network_id, "n": node, "t": midnight + timedelta(hours=hour), "v": value, "s": samples}
                for (node, hour), value in measurements.items()
            ],
        )
        db.commit()
