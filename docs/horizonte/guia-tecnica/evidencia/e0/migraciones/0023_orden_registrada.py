# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0.4 (R-EST-03.02, R-CON-08): el telecontrol registra órdenes; nunca dice "ejecutado".

Aquality no actúa sobre equipos físicos (R-AUT-04): aprobar una orden la deja
**registrada**. El estado ``ejecutado`` desaparece del ciclo de vida:

- ``comandos_scada.estado``: ``ejecutado`` pasa a ``orden_registrada`` (también las
  filas existentes) y la restricción ya no admite ``ejecutado``.
- ``ejecutado_en`` se renombra ``registrada_en``.
- ``aprobado_por``: quien aprobó la orden con reautenticación (E0.1).

``downgrade()`` devuelve los nombres y estados anteriores (``aprobado_por`` se pierde).
"""

from __future__ import annotations

from alembic import op

revision = "0023_orden_registrada"
down_revision = "0022_bitacora_encadenada"
branch_labels = None
depends_on = None

ESTADOS_ANTES = (
    "'pendiente_simulacion', 'simulacion_exitosa', 'simulacion_fallida', 'pendiente_aprobacion', "
    "'aprobado', 'ejecutado', 'rechazado', 'rollback'"
)
ESTADOS_E0 = ESTADOS_ANTES.replace("'ejecutado'", "'orden_registrada'")


def upgrade() -> None:
    op.execute(f"""
        ALTER TABLE comandos_scada DROP CONSTRAINT comandos_scada_estado_check;
        UPDATE comandos_scada SET estado = 'orden_registrada' WHERE estado = 'ejecutado';
        ALTER TABLE comandos_scada ADD CONSTRAINT comandos_scada_estado_check CHECK (estado IN ({ESTADOS_E0}));
        ALTER TABLE comandos_scada RENAME COLUMN ejecutado_en TO registrada_en;
        ALTER TABLE comandos_scada ADD COLUMN aprobado_por INTEGER REFERENCES usuarios(id) ON DELETE SET NULL;
        COMMENT ON COLUMN comandos_scada.estado IS
            'E0.4: pendiente_simulacion → simulacion_exitosa → orden_registrada (registro; Aquality no actúa sobre equipos)';
        COMMENT ON COLUMN comandos_scada.registrada_en IS 'E0.4: cuándo se aprobó y registró la orden';
        COMMENT ON COLUMN comandos_scada.aprobado_por IS 'E0.4: usuario que aprobó la orden con reautenticación';
    """)


def downgrade() -> None:
    op.execute(f"""
        ALTER TABLE comandos_scada DROP COLUMN aprobado_por;
        ALTER TABLE comandos_scada RENAME COLUMN registrada_en TO ejecutado_en;
        ALTER TABLE comandos_scada DROP CONSTRAINT comandos_scada_estado_check;
        UPDATE comandos_scada SET estado = 'ejecutado' WHERE estado = 'orden_registrada';
        ALTER TABLE comandos_scada ADD CONSTRAINT comandos_scada_estado_check CHECK (estado IN ({ESTADOS_ANTES}));
        COMMENT ON COLUMN comandos_scada.estado IS
            'Ciclo de vida: pendiente_simulacion → simulacion_exitosa → pendiente_aprobacion → aprobado → ejecutado';
        COMMENT ON COLUMN comandos_scada.ejecutado_en IS NULL;
    """)
