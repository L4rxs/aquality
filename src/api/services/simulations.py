# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Queries of stored simulations and their results (the caller passes the session)."""

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.column_lists import columns


def list_latest(db: Session, network_id: int, limit: int = 10) -> list[dict[str, Any]]:
    """Last ``limit`` simulations of a network, most recent first."""
    query = text(f"""
        SELECT {columns("simulations")} FROM simulations
        WHERE network_id = :mun_id
        ORDER BY timestamp DESC
        LIMIT :limit
    """)
    return [dict(r) for r in db.execute(query, {"mun_id": network_id, "limit": limit}).mappings().all()]


def get_results(db: Session, sim_id: int) -> list[dict[str, Any]]:
    """Results per node and hour of a simulation, with the node's description."""
    query = text(f"""
        SELECT {columns("simulation_results", "rs")}, n.description AS nodo_descripcion
        FROM simulation_results rs
        JOIN nodes n ON rs.node_id = n.id AND rs.network_id = n.network_id
        WHERE rs.simulation_id = :sim_id
        ORDER BY rs.timestamp ASC, n.id ASC
    """)
    return [dict(r) for r in db.execute(query, {"sim_id": sim_id}).mappings().all()]
