# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Paso 0 de F26: distancia entre hidrantes y avisos de revisión en las reglas.

Hallazgos de la auditoría del proyecto "Altos de las Acacias" sobre la red de
demostración ``cerete_demo_v10`` (en el PC del usuario):

- ``HIDRANTE_DIST_MAX``: regla nueva del motor normativo. La investigación de la
  red cita una distancia máxima de 300 m entre hidrantes según la Res. 0330 de
  2017; el ingeniero civil debe confirmarla contra el texto vigente, así que
  entra **pendiente**: sus hallazgos solo advierten y el dictamen sale "con
  observaciones" hasta que alguien la confirme en el panel "Reglas normativas".
- ``audit_rules.aviso_revision``: texto que el panel muestra como advertencia
  (▲) sobre una regla que necesita una decisión del ingeniero. Se llena para
  ``INCENDIO_CAUDAL``: la investigación cita 10 L/s y la regla vigente (migración
  022, "aprobada por ingeniería") es de 5 L/s. **El valor no cambia** sin su
  confirmación. El aviso se borra cuando un ingeniero guarda la regla.

Revisión: 0004_reglas_hidrantes_y_avisos
Anterior: 0003_importacion_universal
Creada: 2026-12-04
"""

from sqlalchemy import text

from alembic import op

revision = "0004_reglas_hidrantes_y_avisos"
down_revision = "0003_importacion_universal"
branch_labels = None
depends_on = None

AVISO_INCENDIO = (
    "Discrepancia por resolver con el ingeniero civil: la investigación de la red de demostración "
    "cita un caudal de incendio de 10 L/s en la Res. 0330 de 2017, y esta regla (migración 022, "
    "aprobada por ingeniería para el piloto) usa 5 L/s. El valor no se cambió: confírmelo contra "
    "el texto vigente y guarde la regla."
)

NOTA_HIDRANTES = (
    "Distancia máxima entre hidrantes medida por la red. La investigación de la red cita 300 m según la "
    "Res. 0330 de 2017: confirmar contra el texto vigente. Un hidrante es un nudo con la etiqueta "
    "HIDRANTE en la sección [TAGS] del .inp. Se exige que ningún nudo del proyecto quede a más de la "
    "mitad de esta distancia (por las tuberías) del hidrante más cercano; si no, falta un hidrante."
)


def upgrade() -> None:
    """Columna de avisos, aviso del caudal de incendio y regla de hidrantes."""
    op.execute(text("ALTER TABLE audit_rules ADD COLUMN IF NOT EXISTS aviso_revision TEXT"))
    op.execute(
        text(
            "COMMENT ON COLUMN audit_rules.aviso_revision IS "
            "'Advertencia para el ingeniero sobre esta regla (se muestra en el panel Reglas normativas). "
            "Se borra cuando un ingeniero guarda la regla.'"
        )
    )
    # Solo si nadie la ha guardado desde la migración 022 (versión 2): no se pisa
    # una decisión ya tomada por un ingeniero.
    op.execute(
        text(
            "UPDATE audit_rules SET aviso_revision = :aviso "
            "WHERE codigo = 'INCENDIO_CAUDAL' AND actualizado_por IS NULL AND valor_min = 5.0"
        ).bindparams(aviso=AVISO_INCENDIO)
    )
    op.execute(
        text("""
        INSERT INTO audit_rules (codigo, nombre, norma_referencia, articulo, parametro, escenario,
                                 valor_min, valor_max, unidad, estado_confirmacion, nota, activo, version)
        VALUES ('HIDRANTE_DIST_MAX', 'Distancia máxima entre hidrantes', 'Res. 0330 de 2017', NULL,
                'distancia_hidrantes', 'diseno', NULL, 300, 'm', 'pendiente_revision_ingeniero',
                :nota, TRUE, 1)
        ON CONFLICT (codigo) DO NOTHING
        """).bindparams(nota=NOTA_HIDRANTES)
    )


def downgrade() -> None:
    """Las migraciones de Aquality solo avanzan; para volver atrás se restaura un respaldo (F7)."""
    raise NotImplementedError("Para volver atrás, restaure un respaldo (docs/operacion/GUIA_BACKUP_RESTORE.md)")
