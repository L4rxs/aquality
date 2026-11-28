# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Enlace de visita reimprimible (paso 0 de F10a).

Cada impresión del PDF de un plan creaba un enlace público nuevo, porque la base
solo guarda el SHA-256 del token y el servidor no podía volver a escribir la URL
de un enlace vigente. Se agrega `token_semilla`: 32 bytes aleatorios a partir de
los cuales el servidor deriva el token con HMAC-SHA256 y la SECRET_KEY
(`api.services.visitas.token_de_semilla`). Así la hoja se reimprime con el mismo
enlace; quien solo tenga la base no puede reconstruir el token sin la clave.

Los enlaces anteriores quedan con la semilla en NULL: siguen funcionando, pero
no se pueden reimprimir (la pantalla pide generar uno nuevo, que los revoca).

Revisión: 0002_enlace_visita_reimprimible
Anterior: 0001_esquema_base
Creada: 2026-11-28
"""

from sqlalchemy import text

from alembic import op

revision = "0002_enlace_visita_reimprimible"
down_revision = "0001_esquema_base"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Agrega la semilla del token a los enlaces de visita."""
    op.execute(text("ALTER TABLE planes_visita_enlaces ADD COLUMN IF NOT EXISTS token_semilla TEXT"))
    op.execute(
        text(
            "COMMENT ON COLUMN planes_visita_enlaces.token_semilla IS "
            "'Semilla aleatoria (hex) del token: token = HMAC-SHA256(SECRET_KEY, semilla). "
            "NULL en enlaces anteriores a F10a, que no se pueden reimprimir.'"
        )
    )


def downgrade() -> None:
    """Las migraciones de Aquality solo avanzan; para volver atrás se restaura un respaldo (F7)."""
    raise NotImplementedError("Para volver atrás, restaure un respaldo (docs/operacion/GUIA_BACKUP_RESTORE.md)")
