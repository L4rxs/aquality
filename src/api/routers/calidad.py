from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from api.core.database import SessionLocal
from api.core.security import require_role

router = APIRouter(prefix="/api/v1/calidad", tags=["Calidad Agua"])

@router.get("/cloro")
def obtener_calidad(
    municipio: str = Query(..., description="Código municipio"), 
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"]))
):
    with SessionLocal() as db:
        mun = db.execute(text("SELECT id FROM municipios WHERE codigo=:c"), {"c": municipio}).fetchone()
        if not mun: 
            raise HTTPException(404, "Municipio no encontrado")
        
        res = db.execute(text("""
            SELECT nodo_id, timestamp, cloro_residual, edad_agua_horas, cumple_norma, tipo_alerta 
            FROM resultados_calidad 
            WHERE municipio_id = :m 
            ORDER BY timestamp DESC LIMIT 500
        """), {"m": mun[0]}).fetchall()
        
        datos = [{
            "nodo": r[0], 
            "timestamp": r[1].isoformat(), 
            "cloro_mg": float(r[2]) if r[2] is not None else 0.0, 
            "edad_h": float(r[3]) if r[3] is not None else 0.0, 
            "cumple": r[4], 
            "alerta": r[5]
        } for r in res]
        
        return {"total": len(datos), "datos": datos}
