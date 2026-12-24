# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0n: stretches of the network between bulk meters, to know where water is lost.

- ``flow_zones``: one stretch of a network and the tolerance (meter error) a civil engineer
  sets for it. Without a tolerance no difference is called a loss.
- ``flow_zone_meters``: the meters around it. ``node_id`` is the node whose flow readings
  arrive by telemetry, ``pipe_id`` the pipe it measures and ``direction`` whether that water
  enters or leaves the stretch.

``node_id`` and ``pipe_id`` have no foreign key on purpose: re-importing a network deletes
and recreates its nodes and pipes, and a cascade would silently drop a meter and turn the
balance into a wrong one. The service checks them against the network on every read.
"""

from __future__ import annotations

from alembic import op

revision = "0020a_flow_zones"
down_revision = "0020_presion_baja_alarma"
branch_labels = None
depends_on = None

TABLES = ("flow_zones", "flow_zone_meters")


def upgrade() -> None:
    op.execute("""
        CREATE TABLE flow_zones (
            id SERIAL PRIMARY KEY,
            red_id INTEGER NOT NULL REFERENCES redes(id) ON DELETE CASCADE,
            name VARCHAR(100) NOT NULL CHECK (btrim(name) <> ''),
            tolerance_pct NUMERIC(5, 2) CHECK (tolerance_pct >= 0 AND tolerance_pct < 100),
            tolerance_set_by INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
            tolerance_set_at TIMESTAMPTZ,
            created_by INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (id, red_id)
        );
        CREATE UNIQUE INDEX uq_flow_zones_name ON flow_zones (red_id, lower(btrim(name)));
        CREATE TABLE flow_zone_meters (
            id SERIAL PRIMARY KEY,
            zone_id INTEGER NOT NULL,
            red_id INTEGER NOT NULL,
            node_id VARCHAR(50) NOT NULL,
            pipe_id VARCHAR(50) NOT NULL,
            direction VARCHAR(3) NOT NULL CHECK (direction IN ('in', 'out')),
            reading_interval_min SMALLINT NOT NULL DEFAULT 5
                CHECK (reading_interval_min IN (5, 10, 15, 20, 30, 60)),
            FOREIGN KEY (zone_id, red_id) REFERENCES flow_zones (id, red_id) ON DELETE CASCADE,
            UNIQUE (zone_id, pipe_id),
            UNIQUE (zone_id, node_id)
        );
        CREATE INDEX idx_flow_zone_meters_network ON flow_zone_meters (red_id);
        COMMENT ON TABLE flow_zones IS 'E0n: tramos de red entre macromedidores';
        COMMENT ON COLUMN flow_zones.tolerance_pct IS
            'Porcentaje de la entrada que se atribuye al error de los medidores; NULL = sin fijar por un ingeniero';
        COMMENT ON TABLE flow_zone_meters IS 'E0n: macromedidores que rodean cada tramo';
        COMMENT ON COLUMN flow_zone_meters.reading_interval_min IS
            'Cada cuántos minutos reporta el medidor: una hora solo cuenta si no falta ninguna lectura';
    """)
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY aq_aislamiento ON {table} TO aquality_rls "
            "USING (red_id = ANY ((SELECT aq_redes_visibles())::integer[]))"
        )
        # Not aq_otorgar_rls(): it would also give back the writes 0016 revoked on organizaciones
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO aquality_rls")
        op.execute(f"GRANT USAGE, SELECT, UPDATE ON SEQUENCE {table}_id_seq TO aquality_rls")


def downgrade() -> None:
    op.execute("DROP TABLE flow_zone_meters")
    op.execute("DROP TABLE flow_zones")
