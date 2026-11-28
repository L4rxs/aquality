# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.security import require_role

router = APIRouter(prefix="/api/v1/calidad", tags=["Calidad Agua"])


@router.get("/cloro")
def obtener_calidad(
    municipio: str = Query(..., description="Código municipio"),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
):
    with SessionLocal() as db:
        mun = db.execute(text("SELECT id FROM municipios WHERE codigo=:c"), {"c": municipio}).fetchone()
        if not mun:
            raise HTTPException(404, "Red hidráulica no encontrada")

        res = db.execute(
            text("""
            SELECT c.nodo_id, c.timestamp, c.cloro_residual, c.edad_agua_horas,
                   c.cumple_norma, c.tipo_alerta,
                   ST_Y(n.geom) AS lat, ST_X(n.geom) AS lon
            FROM resultados_calidad c
            LEFT JOIN nodos n ON n.municipio_id = c.municipio_id AND n.id = c.nodo_id
            WHERE c.municipio_id = :m
            ORDER BY c.timestamp DESC LIMIT 500
        """),
            {"m": mun[0]},
        ).fetchall()

        datos = [
            {
                "nodo": r[0],
                "timestamp": r[1].isoformat(),
                # Sin dato -> null (antes 0.0, que se leía como "agua sin cloro")
                "cloro_mg": float(r[2]) if r[2] is not None else None,
                "edad_h": float(r[3]) if r[3] is not None else None,
                "cumple": r[4],
                "alerta": r[5],
                "lat": float(r[6]) if r[6] is not None else None,
                "lon": float(r[7]) if r[7] is not None else None,
            }
            for r in res
        ]

        return {"total": len(datos), "datos": datos}
