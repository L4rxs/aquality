# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E1b: possible leaks by minimum night flow and by the difference between measured and simulated, with CUSUM.

- ``night_flows``: the lowest hourly flow of each night, one row per network, flow sensor and night. A night
  with few hours keeps its row **without a value and with the reason**, never with 0: the database checks it.
  ``network_id`` is ``ON DELETE RESTRICT`` as in ``forecast_runs`` (G-HAL-04 #8).
- ``anomaly_detections`` keeps the CUSUM evaluations: ``method``, ``parameters`` (rules with their version) and
  ``evidence`` (baseline, dates and values). One row per sensor, method and evaluated day. The rows from before
  keep ``method`` empty. ``anomaly_score`` and ``threshold`` are widened: a CUSUM has no upper
  limit and its limit comes from a rule.
- ``alerts`` accepts the origin ``analitica`` and the types ``caudal_nocturno_alto`` and
  ``residuo_persistente``. The database allows only one open alert (active and not attended) of that origin per
  network, node, type and kind of sensor, so two runs at the same time cannot leave two.
- Six operational rules, pending the review of the engineer. A rule that already exists is not touched.

``downgrade()`` works with alerts and evaluations already stored, and this is what is lost: the ``analitica``
alerts, attended or not, with their evidence (a field order that pointed to one stays, without the alert); the
CUSUM evaluations and the nights, which are computed again from the telemetry; and the six rules, with any value
the engineer had changed. The rest of the alerts and detections stay as they were.
"""

from __future__ import annotations

from sqlalchemy import text

from alembic import op

revision = "0027_leak_detection"
down_revision = "0026_forecast_runs"
branch_labels = None
depends_on = None

ORIGINS = "'simulacion', 'telemetria', 'ia_telemetria', 'ia_sobre_simulacion', 'manual'"
TYPES = (
    "'presion_baja', 'presion_alta', 'calidad', 'edad_agua', 'demanda_anomala', 'rotura_probable', "
    "'desviacion_telemetria', 'patron_atipico'"
)

NIGHTS = """
CREATE TABLE night_flows (
    id BIGSERIAL PRIMARY KEY,
    network_id INTEGER NOT NULL,
    node_id VARCHAR(50) NOT NULL,
    night DATE NOT NULL,
    data_source VARCHAR(20) NOT NULL DEFAULT 'telemetria',
    min_flow DOUBLE PRECISION,
    min_flow_at TIMESTAMPTZ,
    measured_hours SMALLINT NOT NULL,
    required_hours SMALLINT NOT NULL,
    window_start_hour SMALLINT NOT NULL,
    window_end_hour SMALLINT NOT NULL,
    reason TEXT,
    computed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_night_flows_network FOREIGN KEY (network_id) REFERENCES networks(id) ON DELETE RESTRICT,
    CONSTRAINT uq_night_flows_night UNIQUE (network_id, node_id, night),
    CONSTRAINT ck_night_flows_data_source CHECK (data_source = 'telemetria'),
    CONSTRAINT ck_night_flows_window CHECK (
        window_start_hour >= 0 AND window_start_hour < window_end_hour AND window_end_hour <= 24
        AND required_hours BETWEEN 1 AND window_end_hour - window_start_hour
        AND measured_hours BETWEEN 0 AND window_end_hour - window_start_hour
    ),
    -- In PostgreSQL NaN is greater than any number: the upper bound also rejects it
    CONSTRAINT ck_night_flows_value CHECK (
        (measured_hours >= required_hours AND min_flow IS NOT NULL AND min_flow_at IS NOT NULL AND reason IS NULL
         AND min_flow > '-Infinity' AND min_flow < 'Infinity')
        OR (measured_hours < required_hours AND min_flow IS NULL AND min_flow_at IS NULL AND reason IS NOT NULL)
    )
);
COMMENT ON TABLE night_flows IS
    'E1b: caudal mínimo nocturno medido, una fila por red, sensor de caudal y noche (hora de Colombia)';
COMMENT ON COLUMN night_flows.night IS 'E1b: fecha local (America/Bogota) de la madrugada';
COMMENT ON COLUMN night_flows.min_flow IS
    'E1b: menor media horaria (L/s) dentro de la ventana; vacío si la noche no tiene horas suficientes';
COMMENT ON COLUMN night_flows.min_flow_at IS 'E1b: inicio de la hora con el menor caudal';
COMMENT ON COLUMN night_flows.reason IS 'E1b: por qué la noche queda sin dato';
"""

DETECTIONS = """
ALTER TABLE anomaly_detections
    ALTER COLUMN anomaly_score TYPE NUMERIC(20, 6),
    ALTER COLUMN threshold TYPE NUMERIC(20, 6),
    ADD COLUMN method VARCHAR(30),
    ADD COLUMN parameters JSONB,
    ADD COLUMN evidence JSONB,
    ADD CONSTRAINT ck_anomaly_detections_method
        CHECK (method IN ('cusum_residuo', 'cusum_mnf', 'matrix_profile')),
    ADD CONSTRAINT ck_anomaly_detections_evidence
        CHECK (method IS NULL OR (parameters IS NOT NULL AND evidence IS NOT NULL));
CREATE UNIQUE INDEX uq_anomaly_detections_cusum_day
    ON anomaly_detections (network_id, method, node_id, metric, "timestamp")
    WHERE method IN ('cusum_residuo', 'cusum_mnf');
COMMENT ON COLUMN anomaly_detections.method IS 'E1b: método que evaluó; vacío en las filas anteriores';
COMMENT ON COLUMN anomaly_detections.parameters IS 'E1b: reglas usadas, con su valor y su versión';
COMMENT ON COLUMN anomaly_detections.evidence IS 'E1b: línea base, días evaluados y valores que sustentan el resultado';
"""

ALERTS = f"""
ALTER TABLE alerts DROP CONSTRAINT alerts_origin_check, DROP CONSTRAINT alerts_type_check;
ALTER TABLE alerts
    ADD CONSTRAINT alerts_origin_check CHECK (origin IN ({ORIGINS}, 'analitica')),
    ADD CONSTRAINT alerts_type_check CHECK (type IN ({TYPES}, 'caudal_nocturno_alto', 'residuo_persistente')),
    -- The key of the open alert reads the kind of sensor from the evidence: it cannot be missing
    ADD CONSTRAINT ck_alerts_analytics_evidence CHECK (
        origin <> 'analitica' OR (network_id IS NOT NULL AND node_id IS NOT NULL
                                  AND COALESCE(detail ->> 'tipo_sensor', '') <> ''
                                  AND COALESCE(detail ->> 'metodo', '') <> '')
    );
CREATE UNIQUE INDEX uq_alerts_open_analytics
    ON alerts (network_id, node_id, type, (detail ->> 'tipo_sensor'))
    WHERE origin = 'analitica' AND is_active AND acknowledged_at IS NULL;
COMMENT ON INDEX uq_alerts_open_analytics IS
    'E1b: una sola alerta de analítica sin atender por red, sensor y tipo';
"""

ACCESS = """
INSERT INTO aq_rls_permissions (table_name, permissions, system_permissions, reason) VALUES
    ('night_flows', ARRAY['SELECT', 'INSERT', 'UPDATE'], ARRAY['SELECT', 'INSERT', 'UPDATE'],
     'Una noche se recalcula, pero no se borra (E1b)');
GRANT SELECT, INSERT, UPDATE ON night_flows TO aquality_rls, aquality_system;
GRANT USAGE, SELECT, UPDATE ON SEQUENCE night_flows_id_seq TO aquality_rls;
GRANT USAGE, SELECT ON SEQUENCE night_flows_id_seq TO aquality_system;
ALTER TABLE night_flows ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_isolation ON night_flows TO aquality_rls
    USING (network_id = ANY ((SELECT aq_visible_networks())::integer[]));
CREATE POLICY aq_system ON night_flows TO aquality_system USING (true) WITH CHECK (true);
"""

_SPC = "Criterio técnico de control estadístico de procesos"
_NIGHT = "Criterio técnico de análisis de caudal nocturno"
_NOT_IN_AUDIT = "no se evalúa en la auditoría de proyectos."
# code, name, reference, parameter, min_value, max_value, unit, source_type, justification, note
RULES = [
    (
        "CUSUM_K",
        "Holgura del CUSUM (k)",
        _SPC,
        "cusum_k",
        None,
        0.5,
        "sigma",
        "criterio_tecnico",
        f"Valor de uso común para notar un corrimiento de una desviación típica; {_NOT_IN_AUDIT}",
        "Cuánto se descuenta cada día al acumular la diferencia con la línea base. Más alto: menos sensible.",
    ),
    (
        "CUSUM_H",
        "Límite del CUSUM (h) del caudal nocturno",
        _SPC,
        "cusum_h",
        None,
        5,
        "sigma",
        "criterio_tecnico",
        f"Valor de uso común en control estadístico; {_NOT_IN_AUDIT}",
        "Acumulado del caudal nocturno que abre una alerta de posible fuga. Más alto: menos falsas alarmas y detección "
        "más lenta.",
    ),
    (
        "CUSUM_H_RESIDUO",
        "Límite del CUSUM (h) de la diferencia con el modelo",
        _SPC,
        "cusum_h_residuo",
        None,
        10,
        "sigma",
        "criterio_tecnico",
        f"Con 5, casi la mitad de los sensores de ensayo sin fuga daba una falsa alarma al año; {_NOT_IN_AUDIT}",
        "Acumulado de la diferencia entre lo medido y el modelo que abre una alerta de posible fuga. Mida las falsas "
        "alarmas con datos del operador antes de encenderla.",
    ),
    (
        "MNF_VENTANA",
        "Ventana del caudal mínimo nocturno",
        _NIGHT,
        "ventana_nocturna",
        2,
        5,
        "h",
        "criterio_tecnico",
        f"Horas de menor consumo, en hora de Colombia; {_NOT_IN_AUDIT}",
        "Desde la hora mínima hasta antes de la máxima, en horas enteras del mismo día.",
    ),
    (
        "MNF_HORAS_MIN",
        "Horas medidas que necesita una noche",
        _NIGHT,
        "horas_minimas_noche",
        2,
        None,
        "h",
        "criterio_tecnico",
        f"Una noche con menos horas queda «Sin datos»; {_NOT_IN_AUDIT}",
        "Horas de la ventana que deben tener caudal medido para calcular el mínimo de la noche.",
    ),
    (
        "DESVIACION_TELEMETRIA_PCT",
        "Diferencia entre la presión medida y la simulada que abre una alerta",
        "Criterio de operación del prestador",
        "desviacion_telemetria",
        None,
        15,
        "%",
        "criterio_operativo",
        f"Criterio de operación del prestador; {_NOT_IN_AUDIT}",
        "Valor que el código usaba fijo antes de E1b (15 %). Sin valor o inactiva, esa alerta no se evalúa.",
    ),
]


def upgrade() -> None:
    op.execute(NIGHTS)
    op.execute(DETECTIONS)
    op.execute(ALERTS)
    op.execute(ACCESS)
    names = ("code", "name", "reference", "parameter", "min", "max", "unit", "source", "justification", "note")
    op.get_bind().execute(
        text("""
        INSERT INTO audit_rules (code, name, regulation_reference, parameter, scenario, min_value, max_value, unit,
                                 confirmation_status, source_type, justification, note)
        VALUES (:code, :name, :reference, :parameter, 'operacion', :min, :max, :unit,
                'pendiente_revision_ingeniero', :source, :justification, :note || ' Confirmar con el ingeniero civil.')
        ON CONFLICT (code) DO NOTHING
    """),
        [dict(zip(names, rule, strict=True)) for rule in RULES],
    )


def downgrade() -> None:
    op.get_bind().execute(text("DELETE FROM audit_rules WHERE code = ANY(:codes)"), {"codes": [r[0] for r in RULES]})
    op.execute("SELECT setval('audit_rules_id_seq', max(id)) FROM audit_rules")
    op.execute("""
        DELETE FROM alerts WHERE origin = 'analitica' OR type IN ('caudal_nocturno_alto', 'residuo_persistente');
        DROP INDEX uq_alerts_open_analytics;
        ALTER TABLE alerts DROP CONSTRAINT ck_alerts_analytics_evidence, DROP CONSTRAINT alerts_origin_check,
            DROP CONSTRAINT alerts_type_check;
    """)
    # Written as the base schema has them, so going back leaves the same definition
    op.execute(f"""
        ALTER TABLE alerts
            ADD CONSTRAINT alerts_origin_check CHECK (origin IN ({ORIGINS})),
            ADD CONSTRAINT alerts_type_check CHECK (type IN ({TYPES}));
        DELETE FROM anomaly_detections WHERE method IN ('cusum_residuo', 'cusum_mnf');
        DROP INDEX uq_anomaly_detections_cusum_day;
        ALTER TABLE anomaly_detections
            DROP CONSTRAINT ck_anomaly_detections_evidence,
            DROP CONSTRAINT ck_anomaly_detections_method,
            DROP COLUMN evidence, DROP COLUMN parameters, DROP COLUMN method,
            ALTER COLUMN anomaly_score TYPE NUMERIC(10, 6),
            ALTER COLUMN threshold TYPE NUMERIC(10, 6);
        DELETE FROM aq_rls_permissions WHERE table_name = 'night_flows';
        DROP TABLE night_flows;
    """)
