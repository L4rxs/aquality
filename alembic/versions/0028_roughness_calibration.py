# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E1c: calibration of the roughness of the pipes by groups.

- ``calibrations``: ``type`` (``demanda`` in every existing row, or ``rugosidad``), ``base_calibration_id`` (the
  demand calibration it starts from, of the same network), and ``holdout_mae`` and ``holdout_pairs``: the error at
  the measuring points that were not used to adjust, which is what judges the candidate. ``evaluation`` keeps how it
  was judged: errors of the three models, points of each side, seed and rules with their version. A roughness
  calibration cannot be pending or approved without its holdout error, and a network has only one running.
- ``calibration_roughness_groups``: one row per group of pipes. The key carries the network, so not even the system
  mode can cross two organizations. The rows are inserted once and not changed.
- Three operational rules, pending the review of the engineer. A rule that already exists is not touched.

``downgrade()`` works with roughness calibrations already stored, and this is what is lost: the roughness
calibrations, approved or not, with their groups and errors, and the three rules, with any value the engineer had
changed. **The active model does not change:** if it came from a roughness calibration it stays active, and its
version in ``model_versions`` stays without the link to the calibration. The demand calibrations stay as they were.
"""

from __future__ import annotations

from sqlalchemy import text

from alembic import op

revision = "0028_roughness_calibration"
down_revision = "0027_leak_detection"
branch_labels = None
depends_on = None

CALIBRATIONS = """
ALTER TABLE calibrations
    ADD COLUMN type VARCHAR(20) NOT NULL DEFAULT 'demanda',
    ADD COLUMN base_calibration_id INTEGER,
    ADD COLUMN holdout_mae NUMERIC(10, 4),
    ADD COLUMN holdout_pairs INTEGER,
    ADD COLUMN evaluation JSONB,
    ADD CONSTRAINT uq_calibrations_network UNIQUE (id, network_id),
    ADD CONSTRAINT ck_calibrations_type CHECK (type IN ('demanda', 'rugosidad')),
    ADD CONSTRAINT ck_calibrations_base CHECK (
        CASE type WHEN 'rugosidad' THEN base_calibration_id IS NOT NULL AND base_calibration_id <> id
                                        AND network_id IS NOT NULL
                  ELSE base_calibration_id IS NULL AND holdout_mae IS NULL AND holdout_pairs IS NULL
                       AND evaluation IS NULL END
    ),
    -- In PostgreSQL NaN is greater than any number: the upper bound also rejects it
    ADD CONSTRAINT ck_calibrations_holdout CHECK (
        (holdout_mae IS NULL AND holdout_pairs IS NULL)
        OR (holdout_mae IS NOT NULL AND holdout_pairs IS NOT NULL AND holdout_mae >= 0 AND holdout_mae < 'NaN'
            AND holdout_pairs > 0)
    ),
    ADD CONSTRAINT ck_calibrations_roughness_status CHECK (
        type <> 'rugosidad' OR (
            status IS NOT NULL AND status <> 'calibrado_solo_facturacion'
            AND (status NOT IN ('pendiente_aprobacion', 'aprobado') OR holdout_mae IS NOT NULL)
        )
    ),
    ADD CONSTRAINT fk_calibrations_base FOREIGN KEY (base_calibration_id, network_id)
        REFERENCES calibrations (id, network_id);
CREATE INDEX idx_calibrations_base ON calibrations (base_calibration_id) WHERE base_calibration_id IS NOT NULL;
CREATE UNIQUE INDEX uq_calibrations_roughness_running ON calibrations (network_id)
    WHERE type = 'rugosidad' AND status = 'ejecutando';
COMMENT ON COLUMN calibrations.type IS 'E1c: demanda (escala las demandas con la facturación) o rugosidad (por grupos)';
COMMENT ON COLUMN calibrations.base_calibration_id IS
    'E1c: calibración de demanda de la que parte una de rugosidad, de la misma red';
COMMENT ON COLUMN calibrations.holdout_mae IS
    'E1c: error absoluto medio (mca) en los puntos de medición reservados, que no se usaron para ajustar';
COMMENT ON COLUMN calibrations.holdout_pairs IS 'E1c: pares punto-hora de las mediciones reservadas';
COMMENT ON COLUMN calibrations.evaluation IS
    'E1c: cómo se juzgó: error de los tres modelos, puntos de cada lado, semilla y reglas con su versión';
COMMENT ON INDEX uq_calibrations_roughness_running IS 'E1c: una sola calibración de rugosidad en curso por red';
"""

GROUPS = """
CREATE TABLE calibration_roughness_groups (
    id BIGSERIAL PRIMARY KEY,
    calibration_id INTEGER NOT NULL,
    network_id INTEGER NOT NULL,
    name VARCHAR(120) NOT NULL,
    material VARCHAR(50),
    decade SMALLINT,
    min_diameter_mm NUMERIC(8, 1) NOT NULL,
    max_diameter_mm NUMERIC(8, 1) NOT NULL,
    pipe_count INTEGER NOT NULL,
    length_m NUMERIC(14, 1) NOT NULL,
    min_factor NUMERIC(6, 4) NOT NULL,
    max_factor NUMERIC(6, 4) NOT NULL,
    factor NUMERIC(6, 4) NOT NULL,
    sensitivity_mwc NUMERIC(10, 4),
    is_identifiable BOOLEAN NOT NULL,
    is_at_limit BOOLEAN NOT NULL,
    note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_roughness_groups_calibration FOREIGN KEY (calibration_id, network_id)
        REFERENCES calibrations (id, network_id) ON DELETE CASCADE,
    CONSTRAINT uq_roughness_groups_name UNIQUE (calibration_id, name),
    CONSTRAINT ck_roughness_groups_sizes CHECK (
        pipe_count > 0 AND length_m >= 0 AND min_diameter_mm > 0 AND min_diameter_mm <= max_diameter_mm
        AND max_diameter_mm < 'NaN' AND sensitivity_mwc >= 0 AND sensitivity_mwc < 'NaN'
    ),
    CONSTRAINT ck_roughness_groups_factor CHECK (
        min_factor > 0 AND min_factor <= 1 AND max_factor >= 1 AND max_factor < 'NaN'
        AND factor BETWEEN min_factor AND max_factor
    ),
    -- A group that is not identifiable is never stored as calibrated, and it says why
    CONSTRAINT ck_roughness_groups_identifiable CHECK (
        CASE WHEN is_identifiable THEN sensitivity_mwc IS NOT NULL
             ELSE factor = 1 AND NOT is_at_limit AND note IS NOT NULL END
    )
);
COMMENT ON TABLE calibration_roughness_groups IS
    'E1c: factor de rugosidad de cada grupo de tuberías de una calibración; solo se insertan y se leen';
COMMENT ON COLUMN calibration_roughness_groups.decade IS
    'E1c: década de instalación; vacía si la tubería no tiene material o año, y entonces se agrupa solo por diámetro';
COMMENT ON COLUMN calibration_roughness_groups.factor IS
    'E1c: multiplica la C de Hazen-Williams; 1 en un grupo no identificable, que no se calibró';
COMMENT ON COLUMN calibration_roughness_groups.sensitivity_mwc IS
    'E1c: cambio medio de presión (mca), en el punto de ajuste que más lo nota, si la C del grupo baja 10 %';
COMMENT ON COLUMN calibration_roughness_groups.is_at_limit IS
    'E1c: el factor quedó en el límite: suele indicar un dato malo o una válvula cerrada, no rugosidad';
"""

ACCESS = """
INSERT INTO aq_rls_permissions (table_name, permissions, system_permissions, reason) VALUES
    ('calibration_roughness_groups', ARRAY['SELECT', 'INSERT'], ARRAY['SELECT', 'INSERT'],
     'Los grupos de una calibración de rugosidad no se modifican ni se borran (E1c)');
GRANT SELECT, INSERT ON calibration_roughness_groups TO aquality_rls, aquality_system;
GRANT USAGE, SELECT, UPDATE ON SEQUENCE calibration_roughness_groups_id_seq TO aquality_rls;
GRANT USAGE, SELECT ON SEQUENCE calibration_roughness_groups_id_seq TO aquality_system;
ALTER TABLE calibration_roughness_groups ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_isolation ON calibration_roughness_groups TO aquality_rls
    USING (network_id = ANY ((SELECT aq_visible_networks())::integer[]));
CREATE POLICY aq_system ON calibration_roughness_groups TO aquality_system USING (true) WITH CHECK (true);
"""

_CALIBRATION = "Criterio técnico de calibración de modelos hidráulicos"
_NOT_IN_AUDIT = "no se evalúa en la auditoría de proyectos."
# code, name, reference, parameter, min_value, max_value, unit, justification, note
RULES = [
    (
        "RUGOSIDAD_FACTOR",
        "Factor permitido al calibrar la rugosidad de un grupo de tuberías",
        _CALIBRATION,
        "factor_rugosidad",
        0.5,
        1.3,
        "factor",
        f"Un cambio mayor suele venir de otra causa (válvula cerrada, diámetro o dato malo); {_NOT_IN_AUDIT}",
        "Multiplica la C de Hazen-Williams del modelo. Debe incluir el 1, que es no cambiar.",
    ),
    (
        "RUGOSIDAD_C_HW",
        "C de Hazen-Williams permitida al calibrar",
        _CALIBRATION,
        "c_hazen_williams",
        40,
        150,
        "C",
        f"Rango usual entre una tubería muy incrustada y una lisa nueva; {_NOT_IN_AUDIT}",
        "La calibración no lleva ninguna tubería fuera de este rango.",
    ),
    (
        "RUIDO_MANOMETRO",
        "Ruido de una lectura de presión en campo",
        _CALIBRATION,
        "ruido_manometro",
        None,
        0.5,
        "mca",
        f"0,5 % de un manómetro de 0 a 10 bar; {_NOT_IN_AUDIT}",
        "Un grupo de tuberías que mueve la presión menos que esto no se calibra, y un candidato solo se puede aprobar "
        "si mejora más de lo que este ruido explica. Póngale el valor de los equipos que se usan.",
    ),
]


def upgrade() -> None:
    op.execute(CALIBRATIONS)
    op.execute(GROUPS)
    op.execute(ACCESS)
    names = ("code", "name", "reference", "parameter", "min", "max", "unit", "justification", "note")
    op.get_bind().execute(
        text("""
        INSERT INTO audit_rules (code, name, regulation_reference, parameter, scenario, min_value, max_value, unit,
                                 confirmation_status, source_type, justification, note)
        VALUES (:code, :name, :reference, :parameter, 'operacion', :min, :max, :unit, 'pendiente_revision_ingeniero',
                'criterio_tecnico', :justification, :note || ' Confirmar con el ingeniero civil.')
        ON CONFLICT (code) DO NOTHING
    """),
        [dict(zip(names, rule, strict=True)) for rule in RULES],
    )


def downgrade() -> None:
    op.get_bind().execute(text("DELETE FROM audit_rules WHERE code = ANY(:codes)"), {"codes": [r[0] for r in RULES]})
    op.execute("SELECT setval('audit_rules_id_seq', max(id)) FROM audit_rules")
    op.execute("""
        DELETE FROM aq_rls_permissions WHERE table_name = 'calibration_roughness_groups';
        DROP TABLE calibration_roughness_groups;
        -- As demand calibrations they would say something false: they are deleted, not converted
        DELETE FROM calibrations WHERE type = 'rugosidad';
        DROP INDEX uq_calibrations_roughness_running;
        DROP INDEX idx_calibrations_base;
        ALTER TABLE calibrations
            DROP CONSTRAINT fk_calibrations_base,
            DROP CONSTRAINT ck_calibrations_roughness_status,
            DROP CONSTRAINT ck_calibrations_holdout,
            DROP CONSTRAINT ck_calibrations_base,
            DROP CONSTRAINT ck_calibrations_type,
            DROP CONSTRAINT uq_calibrations_network,
            DROP COLUMN evaluation, DROP COLUMN holdout_pairs, DROP COLUMN holdout_mae,
            DROP COLUMN base_calibration_id, DROP COLUMN type;
    """)
