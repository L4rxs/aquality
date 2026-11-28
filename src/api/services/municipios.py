# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.

from sqlalchemy import text

from api.core.database import SessionLocal


def listar_activos() -> list[dict]:
    """Lista todos los municipios activos con conteos y encuadre geografico.

    Incluye total_nodos/total_tuberias (solo activos) y bbox/centro calculados
    desde los nodos, para que el frontend pinte/centre redes nuevas sin
    hardcodear coordenadas. bbox/centro son None si la red aun no tiene nodos.
    """
    with SessionLocal() as db:
        query = text("""
            SELECT m.id, m.codigo, m.nombre, m.departamento, m.poblacion, m.activo,
                (SELECT COUNT(*) FROM nodos n
                 WHERE n.municipio_id = m.id AND n.activo = true) AS total_nodos,
                (SELECT COUNT(*) FROM tuberias t
                 WHERE t.municipio_id = m.id AND t.activo = true) AS total_tuberias,
                e.xmin, e.ymin, e.xmax, e.ymax
            FROM municipios m
            LEFT JOIN LATERAL (
                SELECT ST_XMin(ST_Extent(n.geom)) AS xmin,
                       ST_YMin(ST_Extent(n.geom)) AS ymin,
                       ST_XMax(ST_Extent(n.geom)) AS xmax,
                       ST_YMax(ST_Extent(n.geom)) AS ymax
                FROM nodos n
                WHERE n.municipio_id = m.id AND n.activo = true
            ) e ON true
            WHERE m.activo = true
            ORDER BY m.nombre;
        """)
        rows = db.execute(query).mappings().all()
        out = []
        for r in rows:
            d = dict(r)
            if d.get("xmin") is None:
                d["bbox"] = None
                d["centro"] = None
            else:
                d["bbox"] = [float(d.pop("xmin")), float(d.pop("ymin")), float(d.pop("xmax")), float(d.pop("ymax"))]
                d["centro"] = [(d["bbox"][0] + d["bbox"][2]) / 2, (d["bbox"][1] + d["bbox"][3]) / 2]
                d.pop("ymin", None)
                d.pop("xmax", None)
                d.pop("ymax", None)
            out.append(d)
        return out


def obtener_por_id(municipio_id: int) -> dict | None:
    """Recupera un municipio específico por su ID."""
    with SessionLocal() as db:
        query = text("SELECT * FROM municipios WHERE id = :id;")
        result = db.execute(query, {"id": municipio_id}).mappings().first()
        return dict(result) if result else None


def crear(data: dict) -> dict:
    """Crea un nuevo municipio en la base de datos."""
    with SessionLocal() as db:
        query = text("""
            INSERT INTO municipios (codigo, nombre, departamento, poblacion, activo)
            VALUES (:codigo, :nombre, :departamento, :poblacion, :activo)
            RETURNING *;
        """)
        result = (
            db.execute(
                query,
                {
                    "codigo": data.get("codigo"),
                    "nombre": data.get("nombre"),
                    "departamento": data.get("departamento"),
                    "poblacion": data.get("poblacion"),
                    "activo": data.get("activo", True),
                },
            )
            .mappings()
            .first()
        )
        db.commit()
        return dict(result) if result else {}
