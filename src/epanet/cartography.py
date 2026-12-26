# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Data of the network's cartography that come from the simulation (F24a).

- **Flow and velocity per link** (``pipe_flows``): the signed average flow of the simulated
  window (L/s; positive from ``start_node`` to ``end_node``, the direction in which the pipe is
  drawn) and the average absolute velocity (m/s). The map animates the flow with them. Without
  a simulation there is no row and the map draws no flow (a direction is not made up).
- **Attributes of the model for the symbology** of networks imported before F24a: type, initial
  status and setting of the valves and the ``[TAGS]`` tag of each node. New imports already
  store them; here only the missing ones are filled in.

Every time flows are written, the network's ``tiles_version`` changes: the URL of the tiles
changes and neither Martin nor the browser serves the previous flow.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

_FLOW_COLUMNS = (
    ("tuberia_id", "text"),
    ("caudal_lps", "float8"),
    ("velocidad_ms", "float8"),
)


def mean_flows(results: Any, from_s: int, until_s: int) -> dict[str, tuple[float, float]]:
    """``{link: (signed average flow L/s, average absolute velocity m/s)}`` in ``[from_s, until_s)``.

    If the window has no steps (shorter results), the whole simulation is used.
    """
    flow = results.link["flowrate"]
    velocity = results.link.get("velocity")
    sel = (flow.index >= from_s) & (flow.index < until_s)
    if not sel.any():
        sel = flow.index >= 0
    q = flow.loc[sel].mean(axis=0) * 1000.0  # m3/s -> L/s
    v = velocity.loc[sel].abs().mean(axis=0) if velocity is not None else None
    output: dict[str, tuple[float, float]] = {}
    for link in flow.columns:
        qe = float(q[link])
        ve = float(v[link]) if v is not None else 0.0
        if qe != qe or ve != ve:  # NaN: EPANET gave no value; it is not stored
            continue
        output[str(link)] = (qe, ve)
    return output


def network_without_flows(db: Session, network_id: int) -> bool:
    """Does the network still have no stored flow at all?"""
    return (
        db.execute(
            text("SELECT NOT EXISTS (SELECT 1 FROM pipe_flows WHERE network_id = :r)"), {"r": network_id}
        ).scalar()
        is True
    )


def save_flows(db: Session, network_id: int, simulation_id: int | None, flows: dict[str, tuple[float, float]]) -> int:
    """Replaces the network's flows and changes its ``tiles_version``. It does not commit the transaction."""
    from api.core.bulk_copy import copy_rows, create_temp_table

    db.execute(text("DELETE FROM pipe_flows WHERE network_id = :r"), {"r": network_id})
    if flows:
        create_temp_table(db, "_carga_caudales", _FLOW_COLUMNS)
        copy_rows(db, "_carga_caudales", _FLOW_COLUMNS, ((k, q, v) for k, (q, v) in flows.items()))
        db.execute(
            text("""
            INSERT INTO pipe_flows (network_id, pipe_id, flow_lps, velocity_ms, simulation_id)
            SELECT :r, c.tuberia_id, c.caudal_lps, c.velocidad_ms, :s
              FROM _carga_caudales c
              JOIN pipes t ON t.network_id = :r AND t.id = c.tuberia_id
        """),
            {"r": network_id, "s": simulation_id or None},
        )
    db.execute(
        text(
            "UPDATE networks SET tiles_version = substr(md5(random()::text || clock_timestamp()::text), 1, 12) "
            "WHERE id = :r"
        ),
        {"r": network_id},
    )
    return len(flows)


def fill_attributes(db: Session, network_id: int, wn: Any) -> dict[str, int]:
    """Fills in the missing type, status and setting of valves and node tags (networks from before F24a)."""
    from epanet.importer import _label, _valve_attributes

    links = []
    for name in list(wn.valve_name_list) + list(wn.pipe_name_list) + list(wn.pump_name_list):
        link = wn.get_link(name)
        kind = str(link.link_type).lower()
        tv, status, setpoint = _valve_attributes(link, kind)
        if tv or status or setpoint is not None:
            links.append({"r": network_id, "id": name, "tv": tv, "e": status, "c": setpoint})
    junctions = [{"r": network_id, "id": n, "et": _label(wn.get_node(n))} for n in wn.node_name_list]
    junctions = [n for n in junctions if n["et"]]
    if links:
        db.execute(
            text("""
            UPDATE pipes SET valve_type = COALESCE(valve_type, :tv),
                                initial_status = COALESCE(initial_status, :e),
                                setpoint = COALESCE(setpoint, :c)
             WHERE network_id = :r AND id = :id
               AND (valve_type IS NULL OR initial_status IS NULL OR setpoint IS NULL)
        """),
            links,
        )
    if junctions:
        db.execute(
            text("UPDATE nodes SET tag = :et WHERE network_id = :r AND id = :id AND tag IS NULL"),
            junctions,
        )
    return {"enlaces": len(links), "nudos": len(junctions)}


def update_cartography(
    db: Session,
    network_id: int,
    simulation_id: int | None,
    wn: Any,
    results: Any,
    from_s: int,
    until_s: int,
    rewritten_window: bool,
) -> int | None:
    """Writes the flows if the window was rewritten or the network has none; returns how many (``None``: nothing
    touched).
    """
    if not rewritten_window and not network_without_flows(db, network_id):
        return None
    if network_without_flows(db, network_id):
        fill_attributes(db, network_id, wn)
    n = save_flows(db, network_id, simulation_id, mean_flows(results, from_s, until_s))
    logger.info("Caudales del mapa: red=%s enlaces=%s simulacion=%s", network_id, n, simulation_id)
    return n
