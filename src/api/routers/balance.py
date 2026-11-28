# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Fase 6A: Router de Balance Hídrico (IANC).
Expone endpoint GET /api/v1/balance/ianc con filtro opcional por municipio.
Protegido con RBAC: admin, gerencia, ingeniero.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.security import require_role

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/balance", tags=["Balance Hídrico"])


@router.get("/ianc")
def obtener_ianc(
    municipio: str = Query(None, description="Código municipio (ej: cerete)"),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
):
    """
    Obtener historial de IANC (Índice de Agua No Contabilizada).

    - Sin parámetro: últimos 48 registros de TODOS los municipios.
    - Con municipio: últimos 24 registros del municipio específico.

    Retorna lista con timestamp, municipio, caudales y alerta SSPD.
    """
    with SessionLocal() as db:
        base_q = """
            SELECT b.timestamp, m.nombre, b.caudal_entrada_ls,
                   b.caudal_facturado_ls, b.caudal_perdido_ls,
                   b.ianc_pct, b.alerta_regulatoria
            FROM balance_hidrico b
            JOIN municipios m ON b.municipio_id = m.id
        """

        if municipio:
            # Validar que el municipio existe
            mun_check = db.execute(
                text("SELECT id FROM municipios WHERE codigo = :c"),
                {"c": municipio},
            ).fetchone()

            if not mun_check:
                raise HTTPException(404, "Red hidráulica no encontrada")

            q = text(base_q + " WHERE m.codigo = :c ORDER BY b.timestamp DESC LIMIT 24")
            res = db.execute(q, {"c": municipio}).fetchall()
        else:
            q = text(base_q + " ORDER BY b.timestamp DESC LIMIT 48")
            res = db.execute(q).fetchall()

        if not res:
            return {
                "mensaje": "Sin datos de balance aún. Ejecute la tarea Celery calcular_balance_hidrico.",
                "datos": [],
            }

        datos = [
            {
                "timestamp": r[0].isoformat(),
                "municipio": r[1],
                "entrada_ls": float(r[2]),
                "facturado_ls": float(r[3]),
                "perdido_ls": float(r[4]),
                "ianc_pct": float(r[5]),
                "alerta_sspd": r[6],
            }
            for r in res
        ]

        return {"total": len(datos), "datos": datos}
