# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E1a: demand forecast runs, with their error and whether they beat repeating last week.

- ``forecast_runs``: one row per flow sensor and run. It keeps the published model, its mean absolute
  error over the validation windows, that of the 168-hour seasonal baseline and ``beats_baseline``, which
  the database itself checks against both errors. It is only inserted and read (``SELECT, INSERT``).
- The only accepted source is ``telemetria``: a simulation result cannot be stored as a measurement.
- ``network_id`` is ``ON DELETE RESTRICT`` (G-HAL-04 #8): a network with history is not deleted. The
  tables from before keep their rules.
- ``demand_forecasts.run_id`` links each forecast hour with its run. The key also carries ``network_id``,
  so a forecast cannot point to the run of another network.

``downgrade()`` drops the runs and the forecasts that came from them: they are derived data, and they are
computed again from the telemetry. The forecasts from before (without ``run_id``) stay as they were.
"""

from __future__ import annotations

from alembic import op

revision = "0026_forecast_runs"
down_revision = "0025a_app_role"
branch_labels = None
depends_on = None

TABLE = """
CREATE TABLE forecast_runs (
    id BIGSERIAL PRIMARY KEY,
    network_id INTEGER NOT NULL,
    node_id VARCHAR(50) NOT NULL,
    data_source VARCHAR(20) NOT NULL DEFAULT 'telemetria',
    model VARCHAR(100) NOT NULL,
    baseline_model VARCHAR(100) NOT NULL,
    horizon_hours INTEGER NOT NULL,
    validation_windows INTEGER NOT NULL,
    mae DOUBLE PRECISION NOT NULL,
    baseline_mae DOUBLE PRECISION NOT NULL,
    beats_baseline BOOLEAN NOT NULL,
    metrics JSONB NOT NULL,
    observation_count INTEGER NOT NULL,
    observed_min DOUBLE PRECISION NOT NULL,
    observed_max DOUBLE PRECISION NOT NULL,
    data_from TIMESTAMPTZ NOT NULL,
    data_until TIMESTAMPTZ NOT NULL,
    random_seed INTEGER NOT NULL,
    versions JSONB NOT NULL,
    task_id VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_forecast_runs_network FOREIGN KEY (network_id) REFERENCES networks(id) ON DELETE RESTRICT,
    CONSTRAINT uq_forecast_runs_network UNIQUE (id, network_id),
    CONSTRAINT uq_forecast_runs_task_node UNIQUE (task_id, network_id, node_id),
    CONSTRAINT ck_forecast_runs_data_source CHECK (data_source = 'telemetria'),
    CONSTRAINT ck_forecast_runs_sizes CHECK (
        horizon_hours > 0 AND validation_windows > 0 AND observation_count > 0 AND data_from < data_until
        AND observed_min <= observed_max
    ),
    -- In PostgreSQL NaN is greater than any number: the upper bound also rejects it
    CONSTRAINT ck_forecast_runs_errors CHECK (
        mae >= 0 AND mae < 'Infinity' AND baseline_mae >= 0 AND baseline_mae < 'Infinity'
    ),
    CONSTRAINT ck_forecast_runs_beats_baseline CHECK (beats_baseline = (mae < baseline_mae))
);
CREATE INDEX idx_forecast_runs_latest ON forecast_runs (network_id, node_id, created_at DESC, id DESC);
COMMENT ON TABLE forecast_runs IS
    'E1a: corridas del pronóstico de demanda por sensor de caudal, con su error; solo se insertan y se leen';
COMMENT ON COLUMN forecast_runs.data_source IS 'E1a: solo telemetría medida, nunca resultados de simulación';
COMMENT ON COLUMN forecast_runs.mae IS
    'E1a: error absoluto medio (L/s) del modelo publicado en las ventanas de validación';
COMMENT ON COLUMN forecast_runs.baseline_mae IS
    'E1a: error absoluto medio (L/s) de repetir la semana anterior, en las mismas ventanas';
COMMENT ON COLUMN forecast_runs.beats_baseline IS 'E1a: si el modelo publicado mejora repetir la semana anterior';
"""

LINK = """
ALTER TABLE demand_forecasts ADD COLUMN run_id BIGINT;
ALTER TABLE demand_forecasts ADD CONSTRAINT fk_demand_forecasts_run
    FOREIGN KEY (run_id, network_id) REFERENCES forecast_runs (id, network_id) ON DELETE RESTRICT;
CREATE UNIQUE INDEX uq_demand_forecasts_run_hour ON demand_forecasts (run_id, "timestamp");
COMMENT ON COLUMN demand_forecasts.run_id IS 'E1a: corrida que produjo la predicción; vacío en las anteriores a E1a';
"""

ACCESS = """
INSERT INTO aq_rls_permissions (table_name, permissions, system_permissions, reason) VALUES
    ('forecast_runs', ARRAY['SELECT', 'INSERT'], ARRAY['SELECT', 'INSERT'],
     'Una corrida de pronóstico no se modifica ni se borra (E1a)');
GRANT SELECT, INSERT ON forecast_runs TO aquality_rls, aquality_system;
GRANT USAGE, SELECT, UPDATE ON SEQUENCE forecast_runs_id_seq TO aquality_rls;
GRANT USAGE, SELECT ON SEQUENCE forecast_runs_id_seq TO aquality_system;
ALTER TABLE forecast_runs ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_isolation ON forecast_runs TO aquality_rls
    USING (network_id = ANY ((SELECT aq_visible_networks())::integer[]));
CREATE POLICY aq_system ON forecast_runs TO aquality_system USING (true) WITH CHECK (true);
"""


def upgrade() -> None:
    op.execute(TABLE)
    op.execute(LINK)
    op.execute(ACCESS)


def downgrade() -> None:
    op.execute("""
        DELETE FROM demand_forecasts WHERE run_id IS NOT NULL;
        DROP INDEX uq_demand_forecasts_run_hour;
        ALTER TABLE demand_forecasts DROP CONSTRAINT fk_demand_forecasts_run, DROP COLUMN run_id;
        DELETE FROM aq_rls_permissions WHERE table_name = 'forecast_runs';
        DROP TABLE forecast_runs;
    """)
