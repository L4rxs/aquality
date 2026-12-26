# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Queries of stored simulations and their results (the caller passes the session)."""

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.core.stored_json import to_api
from api.services import networks
from core.tracked_task import enqueue


def enqueue_interactive(db: Session, network_id: int) -> str:
    """Enqueues the simulation requested by a user; returns the ``task_id``. 404 if the network is not visible.

    It goes to the interactive queue (task_routes decides it). S0 (P1-02): ``enqueue`` records it in async_tasks;
    without a record, its query stayed as PENDING.
    """
    # F13: only networks visible to the user (the task also runs in their organization)
    if not networks.exists(db, network_id):
        raise DomainError(404, "Red no encontrada")
    return enqueue(
        db,
        "tasks.simulation_tasks.simulate_network_interactive",
        kind="simulacion",
        reference_id=network_id,
        network_id=network_id,
        args=[network_id],
    )


def list_latest(db: Session, network_id: int, limit: int = 10) -> list[dict[str, Any]]:
    """Last ``limit`` simulations of a network, most recent first."""
    query = text("""
        SELECT * FROM simulations
        WHERE network_id = :network_id
        ORDER BY timestamp DESC
        LIMIT :limit
    """)
    rows = db.execute(query, {"network_id": network_id, "limit": limit}).mappings().all()
    return [{**r, "parameters": to_api(r["parameters"])} for r in rows]


def get_results(db: Session, sim_id: int) -> list[dict[str, Any]]:
    """Results per node and hour of a simulation, with the node's description."""
    query = text("""
        SELECT rs.*, n.description AS node_description
        FROM simulation_results rs
        JOIN nodes n ON rs.node_id = n.id AND rs.network_id = n.network_id
        WHERE rs.simulation_id = :sim_id
        ORDER BY rs.timestamp ASC, n.id ASC
    """)
    return [dict(r) for r in db.execute(query, {"sim_id": sim_id}).mappings().all()]
