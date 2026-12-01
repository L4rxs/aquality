# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Consultas de simulaciones guardadas y de sus resultados (la sesión la pasa quien llama)."""

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session


def listar_ultimas(db: Session, municipio_id: int, limit: int = 10) -> list[dict[str, Any]]:
    """Últimas ``limit`` simulaciones de una red, de la más reciente a la más antigua."""
    query = text("""
        SELECT * FROM simulaciones
        WHERE municipio_id = :mun_id
        ORDER BY timestamp DESC
        LIMIT :limit
    """)
    return [dict(r) for r in db.execute(query, {"mun_id": municipio_id, "limit": limit}).mappings().all()]


def obtener_resultados(db: Session, sim_id: int) -> list[dict[str, Any]]:
    """Resultados por nodo y hora de una simulación, con la descripción del nodo."""
    query = text("""
        SELECT rs.*, n.descripcion AS nodo_descripcion
        FROM resultados_simulacion rs
        JOIN nodos n ON rs.nodo_id = n.id AND rs.municipio_id = n.municipio_id
        WHERE rs.simulacion_id = :sim_id
        ORDER BY rs.timestamp ASC, n.id ASC
    """)
    return [dict(r) for r in db.execute(query, {"sim_id": sim_id}).mappings().all()]
