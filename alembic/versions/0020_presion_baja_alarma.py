# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F24c (D-M2-9): "Presión baja" de la simulación es una alarma (■), no una advertencia.

La alerta agrupada de presión bajo la mínima del art. 61 se creaba con severidad
``warning`` (▲ en /overview) mientras el mapa y la barra superior la trataban como alarma
(■). Desde F24c el simulador la crea ``critical``; esta migración corrige las alertas
vigentes para que /overview no siga mostrando ▲ hasta la próxima simulación. Las alertas
históricas (inactivas) se dejan como se emitieron.
"""

from __future__ import annotations

from sqlalchemy import text

from alembic import op

revision = "0020_presion_baja_alarma"
down_revision = "0019_impacto_incremental_empalme"
branch_labels = None
depends_on = None

FILTRO = "origen = 'simulacion' AND tipo = 'presion_baja' AND activa"


def upgrade() -> None:
    op.get_bind().execute(text(f"UPDATE alertas SET severidad = 'critical' WHERE {FILTRO} AND severidad = 'warning'"))


def downgrade() -> None:
    op.get_bind().execute(text(f"UPDATE alertas SET severidad = 'warning' WHERE {FILTRO} AND severidad = 'critical'"))
