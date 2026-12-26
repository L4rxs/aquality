# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Consultas de simulaciones guardadas y de sus resultados (la sesión la pasa quien llama)."""

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.column_lists import columns


def listar_ultimas(db: Session, red_id: int, limit: int = 10) -> list[dict[str, Any]]:
    """Últimas ``limit`` simulaciones de una red, de la más reciente a la más antigua."""
    query = text(f"""
        SELECT {columns("simulations")} FROM simulations
        WHERE network_id = :mun_id
        ORDER BY timestamp DESC
        LIMIT :limit
    """)
    return [dict(r) for r in db.execute(query, {"mun_id": red_id, "limit": limit}).mappings().all()]


def obtener_resultados(db: Session, sim_id: int) -> list[dict[str, Any]]:
    """Resultados por nodo y hora de una simulación, con la descripción del nodo."""
    query = text(f"""
        SELECT {columns("simulation_results", "rs")}, n.description AS nodo_descripcion
        FROM simulation_results rs
        JOIN nodes n ON rs.node_id = n.id AND rs.network_id = n.network_id
        WHERE rs.simulation_id = :sim_id
        ORDER BY rs.timestamp ASC, n.id ASC
    """)
    return [dict(r) for r in db.execute(query, {"sim_id": sim_id}).mappings().all()]
