# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
from typing import List, Dict, Optional
from api.core.database import SessionLocal
from sqlalchemy import text

def crear_registro(municipio_id: int) -> int:
    with SessionLocal() as db:
        query = text("""
            INSERT INTO simulaciones (municipio_id, timestamp, estado)
            VALUES (:mun_id, CURRENT_TIMESTAMP, 'en_proceso')
            RETURNING id;
        """)
        result = db.execute(query, {"mun_id": municipio_id}).mappings().first()
        db.commit()
        return result["id"] if result else -1

def insertar_resultados_bulk(sim_id: int, resultados_list: List[tuple]) -> int:
    with SessionLocal() as db:
        query = text("""
            INSERT INTO resultados_simulacion
            (simulacion_id, nodo_id, timestamp, presion, demanda, calidad, edad_agua, municipio_id)
            VALUES (:sim_id, :nodo_id, :timestamp, :presion, :demanda, :calidad, :edad_agua, :municipio_id)
        """)
        params = [
            {
                "sim_id": r[0],
                "nodo_id": r[1],
                "timestamp": r[2],
                "presion": r[3],
                "demanda": r[4],
                "calidad": r[5],
                "edad_agua": r[6],
                "municipio_id": r[7] if len(r) > 7 else -1
            }
            for r in resultados_list
        ]
        db.execute(query, params)
        db.commit()
        return len(params)

def listar_ultimas(municipio_id: int, limit: int = 10) -> List[Dict]:
    with SessionLocal() as db:
        query = text("""
            SELECT * FROM simulaciones 
            WHERE municipio_id = :mun_id
            ORDER BY timestamp DESC
            LIMIT :limit;
        """)
        results = db.execute(query, {"mun_id": municipio_id, "limit": limit}).mappings().all()
        return [dict(r) for r in results]

def obtener_resultados(sim_id: int) -> List[Dict]:
    with SessionLocal() as db:
        query = text("""
            SELECT 
                rs.*,
                n.descripcion as nodo_descripcion 
            FROM resultados_simulacion rs
            JOIN nodos n ON rs.nodo_id = n.id AND rs.municipio_id = n.municipio_id
            WHERE rs.simulacion_id = :sim_id
            ORDER BY rs.timestamp ASC, n.id ASC;
        """)
        results = db.execute(query, {"sim_id": sim_id}).mappings().all()
        return [dict(r) for r in results]
