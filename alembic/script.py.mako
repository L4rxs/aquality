"""${message}

Revisión: ${up_revision}
Anterior: ${down_revision | comma,n}
Creada: ${create_date}
"""
from alembic import op
from sqlalchemy import text

revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}
branch_labels = ${repr(branch_labels)}
depends_on = ${repr(depends_on)}


def upgrade() -> None:
    """Describa aquí, en español, qué cambia y por qué."""
    ${upgrades if upgrades else 'op.execute(text("SELECT 1"))'}


def downgrade() -> None:
    """Las migraciones de Aquality solo avanzan; para volver atrás se restaura un respaldo (F7)."""
    raise NotImplementedError("Para volver atrás, restaure un respaldo (docs/operacion/GUIA_BACKUP_RESTORE.md)")
