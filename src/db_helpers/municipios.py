from typing import List, Dict, Optional
from api.core.database import SessionLocal
from sqlalchemy import text

def listar_activos() -> List[Dict]:
    """Lista todos los municipios que están actualmente activos."""
    with SessionLocal() as db:
        query = text("SELECT * FROM municipios WHERE activo = true ORDER BY nombre;")
        results = db.execute(query).mappings().all()
        return [dict(r) for r in results]

def obtener_por_id(municipio_id: int) -> Optional[Dict]:
    """Recupera un municipio específico por su ID."""
    with SessionLocal() as db:
        query = text("SELECT * FROM municipios WHERE id = :id;")
        result = db.execute(query, {"id": municipio_id}).mappings().first()
        return dict(result) if result else None

def crear(data: Dict) -> Dict:
    """Crea un nuevo municipio en la base de datos."""
    with SessionLocal() as db:
        query = text("""
            INSERT INTO municipios (codigo, nombre, departamento, poblacion, activo)
            VALUES (:codigo, :nombre, :departamento, :poblacion, :activo)
            RETURNING *;
        """)
        result = db.execute(query, {
            "codigo": data.get("codigo"),
            "nombre": data.get("nombre"),
            "departamento": data.get("departamento"),
            "poblacion": data.get("poblacion"),
            "activo": data.get("activo", True)
        }).mappings().first()
        db.commit()
        return dict(result) if result else {}
