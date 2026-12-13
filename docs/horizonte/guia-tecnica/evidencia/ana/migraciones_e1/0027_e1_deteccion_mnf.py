# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E1 · F15 (R-ETA-01, R-MAT-01.10): residuo modelo-medición con CUSUM y caudal mínimo nocturno.

- ``detecciones_anomalias``: ``metodo`` (``cusum_residuo``, ``cusum_mnf`` o
  ``matrix_profile`` de STUMPY), ``parametros`` (k, h, μ₀, σ₀, ventana de referencia y
  códigos de regla) y ``evidencia``.
- ``caudal_minimo_nocturno``: una fila por serie y noche (hora local), con la hora del
  mínimo y cuántas horas de la ventana tenían dato. RLS por red.
- ``alertas``: origen ``analitica`` (código determinista, no IA) y tipos
  ``caudal_nocturno_alto`` y ``residuo_persistente``.
- Reglas operativas en ``auditoria_reglas`` (``escenario='operacion'``, fuera del dictamen
  y del aval): parámetros de CUSUM, ventana nocturna y el umbral de desviación de la
  telemetría (15 %) que hoy está fijo en ``api.tasks.telemetry_tasks``. Todas quedan
  ``pendiente_revision_ingeniero``.
"""

from __future__ import annotations

from sqlalchemy import text

from alembic import op

revision = "0027_e1_deteccion_mnf"
down_revision = "0026_e1_pronostico"
branch_labels = None
depends_on = None

ORIGENES_0001 = "'simulacion', 'telemetria', 'ia_telemetria', 'ia_sobre_simulacion', 'manual'"
TIPOS_0001 = (
    "'presion_baja', 'presion_alta', 'calidad', 'edad_agua', 'demanda_anomala', 'rotura_probable', "
    "'desviacion_telemetria', 'patron_atipico'"
)

JUSTIFICACION = (
    "E1 (F15): parámetro de un método estadístico estándar. Valor inicial de la guía técnica; lo confirma o "
    "cambia el ingeniero civil del piloto."
)
# (codigo, nombre, parametro, valor_min, valor_max, unidad, tipo_fuente)
REGLAS = [
    ("CUSUM_K", "CUSUM: holgura k (en desviaciones estándar)", "cusum_k", None, 0.5, "sigma", "criterio_tecnico"),
    ("CUSUM_H", "CUSUM: umbral de decisión h (en desviaciones estándar)", "cusum_h", None, 5.0, "sigma",
     "criterio_tecnico"),
    ("MNF_VENTANA", "Ventana del caudal mínimo nocturno (hora local, [inicio, fin))", "mnf_ventana", 2.0, 5.0, "h",
     "criterio_tecnico"),
    ("MNF_HORAS_MIN", "Horas con dato mínimas para evaluar una noche", "mnf_horas_min", 2.0, None, "h",
     "criterio_tecnico"),
    ("DESVIACION_TELEMETRIA_PCT", "Desviación |medido − simulado| / simulado que genera alerta",
     "desviacion_telemetria", None, 15.0, "%", "criterio_operativo"),
]

SQL = f"""
ALTER TABLE detecciones_anomalias
    ADD COLUMN metodo VARCHAR(30),
    ADD COLUMN parametros JSONB,
    ADD COLUMN evidencia JSONB,
    ADD CONSTRAINT ck_detecciones_metodo
        CHECK (metodo IS NULL OR metodo IN ('cusum_residuo', 'cusum_mnf', 'matrix_profile'));

CREATE TABLE caudal_minimo_nocturno (
    id BIGSERIAL PRIMARY KEY,
    red_id INTEGER NOT NULL REFERENCES redes(id) ON DELETE CASCADE,
    serie_id VARCHAR(100) NOT NULL,
    noche DATE NOT NULL,
    mnf_ls NUMERIC(12,4) NOT NULL,
    hora_minimo TIMESTAMPTZ NOT NULL,
    horas_con_dato SMALLINT NOT NULL CHECK (horas_con_dato > 0),
    ventana VARCHAR(20) NOT NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_caudal_minimo_nocturno UNIQUE (red_id, serie_id, noche)
);
COMMENT ON TABLE caudal_minimo_nocturno IS
    'E1 (F15): caudal mínimo nocturno medido por serie y noche (hora local); solo telemetría real';
ALTER TABLE caudal_minimo_nocturno ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_aislamiento ON caudal_minimo_nocturno TO aquality_rls
    USING (red_id = ANY ((SELECT aq_redes_visibles())::integer[]));

ALTER TABLE alertas DROP CONSTRAINT alertas_origen_check;
ALTER TABLE alertas ADD CONSTRAINT alertas_origen_check
    CHECK (origen IN ({ORIGENES_0001}, 'analitica'));
ALTER TABLE alertas DROP CONSTRAINT alertas_tipo_check;
ALTER TABLE alertas ADD CONSTRAINT alertas_tipo_check
    CHECK (tipo IN ({TIPOS_0001}, 'caudal_nocturno_alto', 'residuo_persistente'));
"""


def upgrade() -> None:
    op.execute(SQL)
    for codigo, nombre, parametro, vmin, vmax, unidad, fuente in REGLAS:
        op.get_bind().execute(
            text("""
            INSERT INTO auditoria_reglas (codigo, nombre, norma_referencia, articulo, parametro, escenario,
                                          valor_min, valor_max, unidad, estado_confirmacion, nota, activo, version,
                                          tipo_fuente, justificacion)
            VALUES (:c, :n, 'Criterio técnico (E1, guía técnica)', NULL, :p, 'operacion',
                    :vmin, :vmax, :u, 'pendiente_revision_ingeniero', 'E1 (F15)', TRUE, 1, :f, :j)
            ON CONFLICT (codigo) DO NOTHING
            """),
            {"c": codigo, "n": nombre, "p": parametro, "vmin": vmin, "vmax": vmax, "u": unidad, "f": fuente,
             "j": JUSTIFICACION},
        )
    op.execute("SELECT aq_otorgar_rls()")


def downgrade() -> None:
    op.get_bind().execute(text("DELETE FROM auditoria_reglas WHERE codigo = ANY(:c)"), {"c": [r[0] for r in REGLAS]})
    op.execute(f"""
        DELETE FROM alertas WHERE origen = 'analitica' OR tipo IN ('caudal_nocturno_alto', 'residuo_persistente');
        ALTER TABLE alertas DROP CONSTRAINT alertas_tipo_check;
        ALTER TABLE alertas ADD CONSTRAINT alertas_tipo_check CHECK (tipo IN ({TIPOS_0001}));
        ALTER TABLE alertas DROP CONSTRAINT alertas_origen_check;
        ALTER TABLE alertas ADD CONSTRAINT alertas_origen_check CHECK (origen IN ({ORIGENES_0001}));
        DROP TABLE caudal_minimo_nocturno;
        ALTER TABLE detecciones_anomalias DROP CONSTRAINT ck_detecciones_metodo,
            DROP COLUMN evidencia, DROP COLUMN parametros, DROP COLUMN metodo;
    """)
