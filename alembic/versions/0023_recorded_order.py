# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0a: an approved remote control order is "recorded", not "executed".

Aquality acts on no equipment. In ``scada_commands``:

- status ``'ejecutado'`` → ``'orden_registrada'`` (stored values stay in Spanish, ADR 0018);
- ``executed_at`` → ``recorded_at``;
- ``approved_by``: who approved the order. It stays NULL in the orders approved before.

``downgrade()`` restores the names; who approved each order (``approved_by``) is LOST there, although
``access_logs`` still has it.
"""

from __future__ import annotations

from alembic import op

revision = "0023_recorded_order"
down_revision = "0022_chained_access_log"
branch_labels = None
depends_on = None

_STATUS = """
ALTER TABLE scada_commands DROP CONSTRAINT scada_commands_status_check;
UPDATE scada_commands SET status = '{new}' WHERE status = '{old}';
ALTER TABLE scada_commands ADD CONSTRAINT scada_commands_status_check CHECK (status IN (
    'pendiente_simulacion', 'simulacion_exitosa', 'simulacion_fallida', 'pendiente_aprobacion',
    'aprobado', '{new}', 'rechazado', 'rollback'));
COMMENT ON COLUMN scada_commands.status IS
    'Ciclo de vida: pendiente_simulacion → simulacion_exitosa → pendiente_aprobacion → aprobado → {new}';
"""


def upgrade() -> None:
    op.execute(_STATUS.format(old="ejecutado", new="orden_registrada"))
    op.execute("""
        ALTER TABLE scada_commands RENAME COLUMN executed_at TO recorded_at;
        ALTER TABLE scada_commands
            ADD COLUMN approved_by INTEGER REFERENCES users(id) ON DELETE SET NULL;
        COMMENT ON COLUMN scada_commands.recorded_at IS
            'E0a: cuándo se registró la orden aprobada; no se actúa sobre ningún equipo';
        COMMENT ON COLUMN scada_commands.approved_by IS
            'E0a: quién aprobó la orden; NULL si se aprobó antes de esta columna o el usuario se borró';
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE scada_commands DROP COLUMN approved_by;
        COMMENT ON COLUMN scada_commands.recorded_at IS NULL;
        ALTER TABLE scada_commands RENAME COLUMN recorded_at TO executed_at;
    """)
    op.execute(_STATUS.format(old="orden_registrada", new="ejecutado"))
