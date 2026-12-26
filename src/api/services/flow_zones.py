# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Losses per stretch (E0n): what enters minus what leaves minus what is consumed.

A stretch is the part of the network that its bulk meters isolate. It is never drawn by
hand: it is what remains connected inside when the metered pipes are cut, so a stretch
that water can enter or leave without being measured is rejected.

Rules:
- Meter readings are never completed. An hour counts only if no reading is missing in any
  meter, and a period only if all its hours count; otherwise it is "Sin datos".
- Consumption is an estimate (the demand of the latest simulation, by hour of the day),
  because there are no hourly customer meters, and it is labelled as such.
- A difference is called a loss only above the tolerance a civil engineer sets for the
  stretch (meter error). There is no default tolerance.
- Test readings (``muestras`` < 0) are used but always flagged.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, NamedTuple

import numpy as np
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.core.errores import ErrorDeDominio
from api.core.horario import ZONA_COLOMBIA

HOURS = 24
DAYS = 7
HOUR = timedelta(hours=1)
SETTLING_MIN = 15
"""Readings reach the 5-minute averages a few minutes late: an hour closes after this margin."""
CLOCK_ALERT_MIN = 10
"""Difference between a reading's time and its arrival that is worth checking."""
MIN_FLOW_LPS = 0.01
LPS_TO_M3_PER_HOUR = 3.6

STATE_ORDER = {"loss": 0, "no_tolerance": 0, "within_tolerance": 0, "negative": 0, "no_data": 1, "invalid": 2}


class Meter(NamedTuple):
    """Bulk meter around a stretch."""

    node_id: str
    pipe_id: str
    direction: str
    reading_interval_min: int = 5


# ─── Topology ───────────────────────────────────────────────────────────────


@dataclass
class Topology:
    """Network as a graph. ``links``: (id, start, end, closed); ``sources``: tanks and ``intakes``."""

    nodes: list[str]
    links: list[tuple[str, str, str, bool]]
    sources: set[str]
    intakes: set[str] = field(default_factory=set)
    index: dict[str, int] = field(init=False)
    link_index: dict[str, int] = field(init=False)

    def __post_init__(self) -> None:
        self.index = {n: i for i, n in enumerate(self.nodes)}
        self.links = [x for x in self.links if x[1] in self.index and x[2] in self.index]
        self.link_index = {x[0]: i for i, x in enumerate(self.links)}
        self.start = np.array([self.index[x[1]] for x in self.links], dtype=int)
        self.end = np.array([self.index[x[2]] for x in self.links], dtype=int)
        self.open = np.array([not x[3] for x in self.links], dtype=bool)

    def components(self, cut: Iterable[str]) -> Any:
        """Component label of each node when the ``cut`` links carry no water."""
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components

        keep = self.open.copy()
        keep[[self.link_index[c] for c in cut]] = False
        n = len(self.nodes)
        graph = coo_matrix((np.ones(int(keep.sum())), (self.start[keep], self.end[keep])), shape=(n, n))
        return connected_components(graph, directed=False)[1]


@dataclass
class Interior:
    """Nodes and pipes inside a stretch, or why its meters do not define one."""

    nodes: list[str] = field(default_factory=list)
    pipes: list[str] = field(default_factory=list)
    closed_boundaries: list[str] = field(default_factory=list)
    problem: str | None = None


def find_interior(topology: Topology, meters: Sequence[Meter]) -> Interior:
    """The part of the network isolated by ``meters``, checked against the topology."""
    for m in meters:
        if m.pipe_id not in topology.link_index:
            return Interior(problem=f"La tubería {m.pipe_id} ya no está en la red.")
        _, a, b, _ = topology.links[topology.link_index[m.pipe_id]]
        if m.node_id not in (a, b):
            return Interior(problem=f"El medidor {m.node_id} no está en un extremo de la tubería {m.pipe_id}.")
    if not any(m.direction == "in" for m in meters):
        return Interior(problem="Falta un medidor de entrada.")

    labels = topology.components(m.pipe_id for m in meters)
    sides = {}
    for m in meters:
        _, a, b, _ = topology.links[topology.link_index[m.pipe_id]]
        sides[m.pipe_id] = (int(labels[topology.index[a]]), int(labels[topology.index[b]]))
    with_source: dict[int, str] = {}
    for s in sorted(topology.sources, key=lambda s: (s not in topology.intakes, s)):
        with_source.setdefault(int(labels[topology.index[s]]), s)

    candidates = sorted({side for pair in sides.values() for side in pair})
    surrounded = [c for c in candidates if all(c in pair for pair in sides.values())]
    enclosed = [c for c in surrounded if all(pair[0] != pair[1] for pair in sides.values())]
    valid = [c for c in enclosed if c not in with_source]
    if not valid:
        if looped := [p for p, (x, y) in sides.items() if x == y]:
            return Interior(
                problem=f"El agua puede pasar por otro camino sin cruzar el medidor de {looped[0]}: "
                "falta medir ese camino o tener una válvula cerrada en él."
            )
        if enclosed:
            # The side of the intake is where the water comes from: the stretch is the other one
            inner = min(enclosed, key=lambda c: with_source[c] in topology.intakes)
            return Interior(
                problem=f"Dentro del tramo queda {with_source[inner]}, un tanque o captación: su nivel cambia "
                "la cuenta. Mida también su salida para dejarlo por fuera."
            )
        return Interior(problem="Los medidores no rodean un mismo tramo de la red.")
    if len(valid) > 1:
        return Interior(problem="Con estos medidores no se sabe de qué lado está el tramo.")

    zone = valid[0]
    for m in meters:
        x, y = sides[m.pipe_id]
        outside = y if x == zone else x
        if m.direction == "in" and outside not in with_source:
            return Interior(problem=f"Por {m.pipe_id} el agua sale del tramo: márquelo como salida.")
    inside = labels == zone
    start_in, end_in = inside[topology.start], inside[topology.end]
    metered = {m.pipe_id for m in meters}
    return Interior(
        nodes=[n for n, i in topology.index.items() if inside[i]],
        pipes=[topology.links[i][0] for i in np.flatnonzero(start_in & end_in)],
        closed_boundaries=[
            topology.links[i][0]
            for i in np.flatnonzero((start_in != end_in) & ~topology.open)
            if topology.links[i][0] not in metered
        ],
    )


# ─── Balance ────────────────────────────────────────────────────────────────


def _r(value: float | None, digits: int = 2) -> float | None:
    return None if value is None else round(float(value), digits)


def hourly_balance(
    hours: Sequence[datetime],
    meters: Sequence[Meter],
    readings: dict[tuple[str, int], dict[datetime, float]],
    consumption: dict[int, float],
) -> list[dict[str, Any]]:
    """
    Inflow, outflow, consumption and loss (L/s) of each hour.

    ``readings``: only complete hours, by (node, reading interval). ``consumption``: L/s by
    hour of the day in Colombia. Anything missing leaves the hour without a loss.
    """
    out = []
    for hour in hours:
        values = [(m, readings.get((m.node_id, m.reading_interval_min), {}).get(hour)) for m in meters]
        flows: dict[str, float | None] = {}
        for direction in ("in", "out"):
            side = [v for m, v in values if m.direction == direction]
            flows[direction] = None if any(v is None for v in side) else sum(v for v in side if v is not None)
        used = consumption.get(hour.astimezone(ZONA_COLOMBIA).hour)
        inflow, outflow = flows["in"], flows["out"]
        loss = None if inflow is None or outflow is None or used is None else inflow - outflow - used
        out.append(
            {"start": hour, "inflow_lps": inflow, "outflow_lps": outflow, "consumption_lps": used, "loss_lps": loss}
        )
    return out


def period_total(hours: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Average flows and lost volume of a period. With one hour missing there is no total."""
    with_data = sum(h["loss_lps"] is not None for h in hours)
    total: dict[str, Any] = {
        "hours": len(hours),
        "hours_with_data": with_data,
        **dict.fromkeys(("inflow_lps", "outflow_lps", "consumption_lps", "loss_lps", "loss_m3", "loss_pct")),
    }
    if not hours or with_data < len(hours):
        return total
    for key in ("inflow_lps", "outflow_lps", "consumption_lps", "loss_lps"):
        total[key] = sum(h[key] for h in hours) / len(hours)
    total["loss_m3"] = total["loss_lps"] * LPS_TO_M3_PER_HOUR * len(hours)
    if total["inflow_lps"] >= MIN_FLOW_LPS:
        total["loss_pct"] = total["loss_lps"] / total["inflow_lps"] * 100
    return total


def zone_state(total: dict[str, Any], tolerance_pct: float | None) -> str:
    """loss · within_tolerance · negative (more leaves than enters) · no_tolerance · no_data."""
    if total["loss_lps"] is None:
        return "no_data"
    if tolerance_pct is None:
        return "no_tolerance"
    margin = max(MIN_FLOW_LPS, total["inflow_lps"] * tolerance_pct / 100)
    if total["loss_lps"] > margin:
        return "loss"
    return "negative" if total["loss_lps"] < -margin else "within_tolerance"


def ranked(zones: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Largest difference first; stretches without a total go last, never as a zero."""
    return sorted(zones, key=lambda z: (STATE_ORDER[z["state"]], -(z["last_24h"]["loss_lps"] or 0.0), z["name"]))


def last_closed_hour(now: datetime) -> datetime:
    """End of the last hour whose readings have had time to arrive."""
    return (now.astimezone(UTC) - timedelta(minutes=SETTLING_MIN)).replace(minute=0, second=0, microsecond=0)


# ─── Data ───────────────────────────────────────────────────────────────────


def _require_network(db: Session, network_id: int) -> None:
    if not db.execute(text("SELECT 1 FROM networks WHERE id = :id"), {"id": network_id}).first():
        raise ErrorDeDominio(404, f"La red {network_id} no existe")


def load_topology(db: Session, network_id: int) -> Topology:
    """Active nodes and links. A pump that starts off can start later, so it never isolates."""
    nodes = db.execute(
        text("SELECT id, type AS tipo FROM nodes WHERE network_id = :r AND is_active"), {"r": network_id}
    ).all()
    links = db.execute(
        text("""
        SELECT id, start_node AS nodo_inicio, end_node AS nodo_fin,
               COALESCE(initial_status = 'cerrada' AND type <> 'pump', FALSE) AS closed
          FROM pipes
         WHERE network_id = :r AND is_active AND start_node IS NOT NULL AND end_node IS NOT NULL
         ORDER BY id
    """),
        {"r": network_id},
    ).all()
    return Topology(
        nodes=[n.id for n in nodes],
        links=[(x.id, x.nodo_inicio, x.nodo_fin, x.closed) for x in links],
        sources={n.id for n in nodes if n.tipo in ("tank", "reservoir")},
        intakes={n.id for n in nodes if n.tipo == "reservoir"},
    )


def _readings(
    db: Session, network_id: int, keys: set[tuple[str, int]], start: datetime, end: datetime
) -> tuple[dict[tuple[str, int], dict[datetime, float]], set[str]]:
    """Mean flow of the hours with every expected reading, and the nodes with test readings."""
    rows = db.execute(
        text("""
        WITH slots AS (
            SELECT m.node_id, m.minutes,
                   date_bin(make_interval(mins => m.minutes), t.window_start,
                   TIMESTAMPTZ '2000-01-01 00:00+00') AS slot,
                   AVG(t.mean_value) AS flow, BOOL_OR(t.samples < 0) AS test
              FROM unnest(CAST(:nodes AS text[]), CAST(:minutes AS integer[])) AS m(node_id, minutes)
              JOIN telemetry_averages t
                ON t.network_id = :r AND t.node_id = m.node_id AND t.sensor_type = 'caudal'
               AND t.window_start >= :start AND t.window_start < :end AND t.mean_value IS NOT NULL
             GROUP BY 1, 2, 3
        )
        SELECT node_id, minutes, date_bin('1 hour', slot, TIMESTAMPTZ '2000-01-01 00:00+00') AS hour,
               AVG(flow) AS flow, COUNT(*) = 60 / minutes AS complete, BOOL_OR(test) AS test
          FROM slots GROUP BY 1, 2, 3
    """),
        {"r": network_id, "nodes": [k[0] for k in keys], "minutes": [k[1] for k in keys], "start": start, "end": end},
    ).all()
    readings: dict[tuple[str, int], dict[datetime, float]] = defaultdict(dict)
    for row in rows:
        if row.complete:
            readings[(row.node_id, row.minutes)][row.hour.astimezone(UTC)] = float(row.flow)
    return readings, {row.node_id for row in rows if row.test}


def _consumption(
    db: Session, network_id: int, interiors: dict[int, Interior]
) -> tuple[dict[int, dict[int, float]], datetime | None]:
    """
    Simulated demand (L/s) of each stretch by hour of the day, from the last 24 simulated hours.

    An hour is left out if the simulation lacks any node of the stretch.
    """
    pairs = [(zone, node) for zone, interior in interiors.items() for node in interior.nodes]
    latest = db.execute(
        text("SELECT MAX(timestamp) FROM simulation_results WHERE network_id = :r"), {"r": network_id}
    ).scalar()
    if not pairs or latest is None:
        return {}, latest
    rows = db.execute(
        text("""
        SELECT z.zone_id, s.timestamp, SUM(s.demand) AS demand, COUNT(s.demand) AS nodes
          FROM unnest(CAST(:zones AS integer[]), CAST(:nodes AS text[])) AS z(zone_id, node_id)
          JOIN simulation_results s
            ON s.network_id = :r AND s.node_id = z.node_id
           AND s.timestamp > :latest - INTERVAL '24 hours' AND s.timestamp <= :latest
         GROUP BY 1, 2
    """),
        {"r": network_id, "zones": [p[0] for p in pairs], "nodes": [p[1] for p in pairs], "latest": latest},
    ).all()
    out: dict[int, dict[int, float]] = defaultdict(dict)
    for row in rows:
        if row.nodes == len(interiors[row.zone_id].nodes):
            out[row.zone_id][row.timestamp.astimezone(ZONA_COLOMBIA).hour] = float(row.demand)
    return out, latest


def _clock_offsets(db: Session, network_id: int, nodes: set[str], now: datetime) -> dict[str, float]:
    """Median minutes between the time of a reading and its arrival (positive: arrives late)."""
    rows = db.execute(
        text("""
        SELECT node_id AS nodo_id,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM received_at - timestamp)) / 60 AS minutes
          FROM telemetry_raw
         WHERE network_id = :r AND node_id = ANY(:nodes) AND sensor_type = 'caudal'
           AND received_at > :since AND received_at IS NOT NULL
         GROUP BY node_id
    """),
        {"r": network_id, "nodes": sorted(nodes), "since": now - timedelta(hours=HOURS)},
    ).all()
    return {row.nodo_id: float(row.minutes) for row in rows}


def _stored(db: Session, network_id: int) -> tuple[list[Any], dict[int, list[Meter]]]:
    zones = db.execute(
        text("""
        SELECT z.id, z.name, z.tolerance_pct, z.tolerance_set_at,
               COALESCE(NULLIF(u.full_name, ''), u.username) AS tolerance_set_by
          FROM flow_zones z LEFT JOIN users u ON u.id = z.tolerance_set_by
         WHERE z.network_id = :r ORDER BY z.id
    """),
        {"r": network_id},
    ).all()
    meters: dict[int, list[Meter]] = defaultdict(list)
    for row in db.execute(
        text("""
        SELECT zone_id, node_id, pipe_id, direction, reading_interval_min
          FROM flow_zone_meters WHERE network_id = :r ORDER BY direction, id
    """),
        {"r": network_id},
    ).all():
        meters[row.zone_id].append(Meter(row.node_id, row.pipe_id, row.direction, row.reading_interval_min))
    return list(zones), meters


def balance(db: Session, network_id: int, now: datetime | None = None) -> dict[str, Any]:
    """Balance of every stretch of the network: last 24 hours, by hour, and last days."""
    _require_network(db, network_id)
    now = now or datetime.now(UTC)
    end = last_closed_hour(now)
    midnight = end.astimezone(ZONA_COLOMBIA).replace(hour=0, minute=0)
    days = [midnight - timedelta(days=d) for d in range(DAYS, 0, -1)]
    base: dict[str, Any] = {"network_id": network_id, "until": end, "consumption_simulated_at": None, "zones": []}
    zones, meters = _stored(db, network_id)
    if not zones:
        return base

    topology = load_topology(db, network_id)
    interiors = {z.id: find_interior(topology, meters[z.id]) for z in zones}
    usable = {k: v for k, v in interiors.items() if v.problem is None}
    keys = {(m.node_id, m.reading_interval_min) for z in usable for m in meters[z]}
    readings, test_nodes = _readings(db, network_id, keys, days[0], end) if keys else ({}, set())
    consumption, base["consumption_simulated_at"] = _consumption(db, network_id, usable)
    offsets = _clock_offsets(db, network_id, {k[0] for k in keys}, now) if keys else {}

    last_hours = [end - HOUR * h for h in range(HOURS, 0, -1)]
    out = []
    for z in zones:
        around, interior = meters[z.id], interiors[z.id]
        tolerance = None if z.tolerance_pct is None else float(z.tolerance_pct)

        def of(hours: list[datetime], zone_id: int = z.id, around: list[Meter] = around) -> list[dict[str, Any]]:
            return hourly_balance(hours, around, readings, consumption.get(zone_id, {}))

        hourly = of(last_hours) if interior.problem is None else []
        total = period_total(hourly)
        out.append(
            {
                "id": z.id,
                "name": z.name,
                "state": "invalid" if interior.problem else zone_state(total, tolerance),
                "problem": interior.problem,
                "tolerance_pct": tolerance,
                "tolerance_set_by": z.tolerance_set_by,
                "tolerance_set_at": z.tolerance_set_at,
                "nodes": len(interior.nodes),
                "closed_boundaries": interior.closed_boundaries,
                "test_data": any(m.node_id in test_nodes for m in around),
                "no_consumption": interior.problem is None and len(consumption.get(z.id, {})) < HOURS,
                "meters": [
                    {
                        **m._asdict(),
                        "hours_without_data": None
                        if interior.problem
                        else sum(h not in readings.get((m.node_id, m.reading_interval_min), {}) for h in last_hours),
                        "clock_offset_min": _r(offsets.get(m.node_id), 0)
                        if abs(offsets.get(m.node_id, 0.0)) >= CLOCK_ALERT_MIN
                        else None,
                    }
                    for m in around
                ],
                "last_24h": total,
                "hourly": hourly,
                "daily": []
                if interior.problem
                else [
                    {"date": d.date(), **period_total(of([(d + HOUR * h).astimezone(UTC) for h in range(24)]))}
                    for d in days
                ],
            }
        )
    for zone in out:
        for period in (zone["last_24h"], *zone["hourly"], *zone["daily"]):
            for key in ("inflow_lps", "outflow_lps", "consumption_lps", "loss_lps", "loss_m3", "loss_pct"):
                if key in period:
                    period[key] = _r(period[key], 1 if key in ("loss_m3", "loss_pct") else 2)
    base["zones"] = ranked(out)
    return base


def zone_pipes(db: Session, network_id: int) -> dict[str, Any]:
    """Pipes of each stretch, and its metered pipes, as GeoJSON for the map."""
    _require_network(db, network_id)
    zones, meters = _stored(db, network_id)
    if not zones:
        return {"type": "FeatureCollection", "features": []}
    topology = load_topology(db, network_id)
    rows = []
    for z in zones:
        interior = find_interior(topology, meters[z.id])
        rows += [(z.id, p, "inside") for p in interior.pipes]
        if interior.problem is None:
            rows += [(z.id, m.pipe_id, m.direction) for m in meters[z.id]]
    features = db.execute(
        text("""
        SELECT jsonb_build_object('type', 'Feature', 'geometry', ST_AsGeoJSON(t.geom)::jsonb,
                   'properties', jsonb_build_object('zone_id', p.zone_id, 'pipe_id', p.pipe_id, 'role', p.role))
          FROM unnest(CAST(:zones AS integer[]), CAST(:pipes AS text[]), CAST(:roles AS text[])) AS p(zone_id,
          pipe_id, role)
          JOIN pipes t ON t.network_id = :r AND t.id = p.pipe_id
         WHERE t.geom IS NOT NULL
         ORDER BY p.zone_id, p.pipe_id
    """),
        {"r": network_id, "zones": [r[0] for r in rows], "pipes": [r[1] for r in rows], "roles": [r[2] for r in rows]},
    ).scalars()
    return {"type": "FeatureCollection", "features": list(features)}


def available_meters(db: Session, network_id: int) -> dict[str, Any]:
    """Nodes with flow readings in the last days and the pipes each one could be measuring."""
    _require_network(db, network_id)
    rows = db.execute(
        text("""
        SELECT n.node_id AS node_id, array_agg(t.id ORDER BY t.id) AS pipes
          FROM (SELECT DISTINCT node_id FROM telemetry_averages
                 WHERE network_id = :r AND sensor_type = 'caudal' AND window_start > NOW() - make_interval(days => :days)) n
          JOIN pipes t ON t.network_id = :r AND t.is_active AND n.node_id IN (t.start_node, t.end_node)
         GROUP BY n.node_id ORDER BY n.node_id
    """),
        {"r": network_id, "days": DAYS},
    ).all()
    return {"network_id": network_id, "meters": [{"node_id": r.node_id, "pipes": r.pipes} for r in rows]}


# ─── Changes ────────────────────────────────────────────────────────────────


def create(db: Session, network_id: int, name: str, meters: Sequence[Meter], user_id: int) -> int:
    """Save a stretch if its meters isolate one in the current network."""
    _require_network(db, network_id)
    for attribute, label in (("pipe_id", "la tubería"), ("node_id", "el medidor")):
        values = [getattr(m, attribute) for m in meters]
        if repeated := next((v for v in values if values.count(v) > 1), None):
            raise ErrorDeDominio(422, f"Repitió {label} {repeated}.")
    interior = find_interior(load_topology(db, network_id), meters)
    if interior.problem:
        raise ErrorDeDominio(422, interior.problem)
    try:
        zone_id = db.execute(
            text("INSERT INTO flow_zones (network_id, name, created_by) VALUES (:r, :n, :u) RETURNING id"),
            {"r": network_id, "n": name.strip(), "u": user_id},
        ).scalar_one()
    except IntegrityError as exc:
        db.rollback()
        raise ErrorDeDominio(409, f"Ya hay un tramo llamado «{name.strip()}» en esta red.") from exc
    db.execute(
        text("""
        INSERT INTO flow_zone_meters (zone_id, network_id, node_id, pipe_id, direction, reading_interval_min)
        VALUES (:z, :r, :node_id, :pipe_id, :direction, :reading_interval_min)
    """),
        [{"z": zone_id, "r": network_id, **m._asdict()} for m in meters],
    )
    db.commit()
    return int(zone_id)


def set_tolerance(db: Session, zone_id: int, tolerance_pct: float | None, user_id: int) -> None:
    """Record the meter error of a stretch and who set it; ``None`` removes it."""
    row = db.execute(
        text("""
        UPDATE flow_zones SET tolerance_pct = :t,
               tolerance_set_by = CASE WHEN CAST(:t AS numeric) IS NULL THEN NULL ELSE CAST(:u AS integer) END,
               tolerance_set_at = CASE WHEN CAST(:t AS numeric) IS NULL THEN NULL ELSE NOW() END
         WHERE id = :id RETURNING id
    """),
        {"t": tolerance_pct, "u": user_id, "id": zone_id},
    ).first()
    if row is None:
        raise ErrorDeDominio(404, "El tramo no existe")
    db.commit()


def delete(db: Session, zone_id: int) -> None:
    """Delete the definition of a stretch. Its readings are kept."""
    if db.execute(text("DELETE FROM flow_zones WHERE id = :id RETURNING id"), {"id": zone_id}).first() is None:
        raise ErrorDeDominio(404, "El tramo no existe")
    db.commit()
