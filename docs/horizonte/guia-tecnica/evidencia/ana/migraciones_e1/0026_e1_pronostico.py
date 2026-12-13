# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E1 · F14 (R-ETA-01, R-BRE-06, R-SOB-01): corridas de pronóstico con su error medido.

- ``pronostico_corridas``: una fila por serie (sensor de caudal o sector) y corrida, con
  el error del modelo y de la línea base ingenua estacional en el periodo reservado
  (``metricas_modelo``, ``metricas_base``) y si la supera (``supera_base``). Solo
  telemetría real (``fuente_datos='telemetria'``, R-PRI-05).
- ``predicciones_demanda.corrida_id``: cada punto pronosticado apunta a su corrida.
- RLS por red (``aq_aislamiento``, patrón de 0016). En ``aq_permisos_rls``,
  ``pronostico_corridas`` queda con SELECT e INSERT: una métrica publicada no se edita.

``downgrade()`` existe para las pruebas de migración.
"""

from __future__ import annotations

from alembic import op

revision = "0026_e1_pronostico"
down_revision = "0025_vistas_bi"
branch_labels = None
depends_on = None

SQL = """
CREATE TABLE pronostico_corridas (
    id BIGSERIAL PRIMARY KEY,
    red_id INTEGER NOT NULL REFERENCES redes(id) ON DELETE CASCADE,
    sector_id INTEGER REFERENCES sectores_hidraulicos(id) ON DELETE SET NULL,
    serie_id VARCHAR(100) NOT NULL,
    tipo_serie VARCHAR(20) NOT NULL CHECK (tipo_serie IN ('sensor_caudal', 'sector')),
    fuente_datos VARCHAR(30) NOT NULL DEFAULT 'telemetria' CHECK (fuente_datos IN ('telemetria')),
    modelo VARCHAR(50) NOT NULL,
    modelo_base VARCHAR(50) NOT NULL,
    horizonte_horas INTEGER NOT NULL CHECK (horizonte_horas > 0),
    ventanas_validacion INTEGER NOT NULL CHECK (ventanas_validacion > 0),
    metricas_modelo JSONB NOT NULL,
    metricas_base JSONB NOT NULL,
    supera_base BOOLEAN NOT NULL,
    n_observaciones INTEGER NOT NULL CHECK (n_observaciones > 0),
    datos_desde TIMESTAMPTZ NOT NULL,
    datos_hasta TIMESTAMPTZ NOT NULL,
    versiones JSONB NOT NULL,
    task_id VARCHAR(60),
    creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_pronostico_corridas_periodo CHECK (datos_hasta > datos_desde)
);
CREATE INDEX idx_pronostico_corridas_red_serie ON pronostico_corridas (red_id, serie_id, creado_en DESC);
COMMENT ON TABLE pronostico_corridas IS
    'E1 (F14): corrida de pronóstico por serie con su error medido en el periodo reservado frente a la línea base';

ALTER TABLE predicciones_demanda
    ADD COLUMN corrida_id BIGINT REFERENCES pronostico_corridas(id) ON DELETE CASCADE;
CREATE INDEX idx_pred_demanda_corrida ON predicciones_demanda (corrida_id);

INSERT INTO aq_permisos_rls (tabla, permisos, motivo)
    VALUES ('pronostico_corridas', '{SELECT,INSERT}', 'E1 (F14): una métrica publicada no se edita (R-PRI-05)');
ALTER TABLE pronostico_corridas ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_aislamiento ON pronostico_corridas TO aquality_rls
    USING (red_id = ANY ((SELECT aq_redes_visibles())::integer[]));
"""


def upgrade() -> None:
    op.execute(SQL)
    op.execute("SELECT aq_otorgar_rls()")


def downgrade() -> None:
    op.execute("""
        ALTER TABLE predicciones_demanda DROP COLUMN corrida_id;
        DELETE FROM aq_permisos_rls WHERE tabla = 'pronostico_corridas';
        DROP TABLE pronostico_corridas;
    """)
