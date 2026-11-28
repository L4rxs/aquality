# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Revisión base: el esquema de Aquality al empezar F9.

Equivale exactamente a la cadena SQL anterior a Alembic (sql/legacy/:
schema.sql y las migraciones hasta 027_planes_visita.sql, incluidas las de
números repetidos 005, 010 y 011 que estaban en la cadena), con sus vistas,
funciones, triggers, índices y datos semilla (roles, audit_rules,
plantillas_reportes, municipios, configuración de alertas y calidad, patrones
de demanda). La comparación de esquemas en CI y en
tests/test_f09_alembic.py lo comprueba.

El SQL está en alembic/sql/0001_esquema_base.sql, generado con
scripts/generar_base_alembic.py desde la cadena (pg_dump de PostgreSQL 15 +
PostGIS 3.3, la imagen de los compose).

Una base anterior a F9 no ejecuta esta revisión: se estampa
(`alembic stamp 0001_esquema_base`) y sigue con las revisiones siguientes.

Revisión: 0001_esquema_base
Anterior: ninguna
Creada: 2026-11-24
"""

from pathlib import Path

from alembic import op

revision = "0001_esquema_base"
down_revision = None
branch_labels = None
depends_on = None

SQL = Path(__file__).resolve().parents[1] / "sql" / "0001_esquema_base.sql"


def upgrade() -> None:
    """Crea el esquema completo y sus semillas."""
    # El volcado trae funciones con '%' y ':' en su cuerpo: se ejecuta por el
    # cursor del driver, sin parámetros, para que no se interpreten como
    # marcadores (text() trataría ':nombre' como un parámetro).
    conn = op.get_bind()
    driver = conn.connection.driver_connection
    assert driver is not None, "conexión del driver no disponible"
    with driver.cursor() as cur:
        cur.execute(SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    """La base no se deshace: para volver atrás se restaura un respaldo (F7)."""
    raise NotImplementedError("Para volver atrás, restaure un respaldo (docs/operacion/GUIA_BACKUP_RESTORE.md)")
