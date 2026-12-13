# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E1 · F16 (R-ETA-01, R-BRE-05, R-MER-04.03): calibración de rugosidad por grupos.

- ``calibraciones``: ``tipo`` (``demanda``, el pipeline actual, o ``rugosidad``),
  ``calibracion_base_id`` (candidato de demanda del que parte; NULL = modelo activo),
  ``mae_reservados`` y ``pares_reservados`` (puntos de campo que no entraron al ajuste).
- ``calibracion_grupos_rugosidad``: factor por grupo de tuberías, criterio del grupo,
  límites aplicados y sensibilidad medida antes de optimizar. RLS por red.
- Reglas operativas: límites del factor y de C de Hazen-Williams, ``pendiente_revision_ingeniero``.

La aprobación del candidato de rugosidad es la misma de ``aprobar_calibracion`` (con la
reautenticación de E0.1): esta revisión no cambia ese flujo.
"""

from __future__ import annotations

from sqlalchemy import text

from alembic import op

revision = "0028_e1_rugosidad"
down_revision = "0027_e1_deteccion_mnf"
branch_labels = None
depends_on = None

JUSTIFICACION = (
    "E1 (F16): límite físico inicial de la guía técnica para la calibración de rugosidad por grupos; lo confirma "
    "o cambia el ingeniero civil del piloto."
)
REGLAS = [
    ("RUGOSIDAD_FACTOR", "Factor multiplicativo de rugosidad por grupo (mín. y máx.)", "rugosidad_factor", 0.5, 1.3,
     "—"),
    ("RUGOSIDAD_C_HW", "Coeficiente C de Hazen-Williams tras calibrar (mín. y máx.)", "rugosidad_c_hw", 40.0, 150.0,
     "—"),
]

SQL = """
ALTER TABLE calibraciones
    ADD COLUMN tipo VARCHAR(20) NOT NULL DEFAULT 'demanda',
    ADD COLUMN calibracion_base_id INTEGER REFERENCES calibraciones(id) ON DELETE SET NULL,
    ADD COLUMN mae_reservados NUMERIC(10,4),
    ADD COLUMN pares_reservados INTEGER,
    ADD CONSTRAINT ck_calibraciones_tipo CHECK (tipo IN ('demanda', 'rugosidad')),
    ADD CONSTRAINT ck_calibraciones_base_rugosidad CHECK (tipo = 'rugosidad' OR calibracion_base_id IS NULL);

CREATE TABLE calibracion_grupos_rugosidad (
    id BIGSERIAL PRIMARY KEY,
    calibracion_id INTEGER NOT NULL REFERENCES calibraciones(id) ON DELETE CASCADE,
    red_id INTEGER NOT NULL REFERENCES redes(id) ON DELETE CASCADE,
    grupo VARCHAR(80) NOT NULL,
    criterio JSONB NOT NULL,
    n_tuberias INTEGER NOT NULL CHECK (n_tuberias >= 0),
    factor NUMERIC(8,4) NOT NULL CHECK (factor > 0),
    identificable BOOLEAN NOT NULL,
    c_min_aplicado NUMERIC(8,2),
    c_max_aplicado NUMERIC(8,2),
    sensibilidad_m NUMERIC(10,4),
    CONSTRAINT uq_calibracion_grupo UNIQUE (calibracion_id, grupo)
);
CREATE INDEX idx_cal_grupos_red ON calibracion_grupos_rugosidad (red_id);
COMMENT ON TABLE calibracion_grupos_rugosidad IS
    'E1 (F16): factor de rugosidad por grupo de tuberías de un candidato de calibración';
ALTER TABLE calibracion_grupos_rugosidad ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_aislamiento ON calibracion_grupos_rugosidad TO aquality_rls
    USING (red_id = ANY ((SELECT aq_redes_visibles())::integer[]));
"""


def upgrade() -> None:
    op.execute(SQL)
    for codigo, nombre, parametro, vmin, vmax, unidad in REGLAS:
        op.get_bind().execute(
            text("""
            INSERT INTO auditoria_reglas (codigo, nombre, norma_referencia, articulo, parametro, escenario,
                                          valor_min, valor_max, unidad, estado_confirmacion, nota, activo, version,
                                          tipo_fuente, justificacion)
            VALUES (:c, :n, 'Criterio técnico (E1, guía técnica)', NULL, :p, 'operacion',
                    :vmin, :vmax, :u, 'pendiente_revision_ingeniero', 'E1 (F16)', TRUE, 1, 'criterio_tecnico', :j)
            ON CONFLICT (codigo) DO NOTHING
            """),
            {"c": codigo, "n": nombre, "p": parametro, "vmin": vmin, "vmax": vmax, "u": unidad, "j": JUSTIFICACION},
        )
    op.execute("SELECT aq_otorgar_rls()")


def downgrade() -> None:
    op.get_bind().execute(text("DELETE FROM auditoria_reglas WHERE codigo = ANY(:c)"), {"c": [r[0] for r in REGLAS]})
    op.execute("""
        DROP TABLE calibracion_grupos_rugosidad;
        DELETE FROM calibraciones WHERE tipo = 'rugosidad';
        ALTER TABLE calibraciones DROP CONSTRAINT ck_calibraciones_base_rugosidad, DROP CONSTRAINT ck_calibraciones_tipo,
            DROP COLUMN pares_reservados, DROP COLUMN mae_reservados, DROP COLUMN calibracion_base_id, DROP COLUMN tipo;
    """)
