# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F27b: auditoría de proyectos acoplados a una red existente.

- ``HIDRANTE_DIST_MAX`` (art. 71, normativa) pasa a comprobar la **separación
  entre hidrantes** por la red (D-F11-7), como dice el texto literal: "La
  distancia máxima entre hidrantes debe ser de 300 m para zonas residenciales".
  Antes rechazaba por la cobertura (ningún nudo a más de 150 m).
- ``HIDRANTE_COBERTURA``: la cobertura de 150 m queda como **criterio técnico**
  (solo observaciones; la norma no la fija).
- ``P_MIN_DIN_*`` (art. 61): sus tolerancias por área se aplican también al
  impacto del proyecto sobre los usuarios existentes (D-F11-9).
- ``audit_projects.demanda_existente``: nudos de la red existente con demanda
  dentro del área del proyecto (D-F11-8), detectados en el informe previo; el
  usuario confirma cuáles atiende ahora el proyecto y la auditoría no los cuenta
  dos veces.

Las reglas cuya interpretación cambia suben de versión: el conjunto de reglas
cambia de versión y queda **sin aval** hasta que un ingeniero lo avale de nuevo.
Los documentos firmados no cambian.

Solo hacia adelante.
"""

from __future__ import annotations

from sqlalchemy import text

from alembic import op

revision = "0013_auditoria_acoplada"
down_revision = "0012_repositorio_modelos"
branch_labels = None
depends_on = None

NOTA_SEPARACION = (
    "F27b (D-F11-7): separación entre hidrantes consecutivos, medida por la red (árbol de expansión mínima de los "
    "hidrantes del proyecto). Sin hidrantes en más tubería que esta distancia, incumple (arts. 70 num. 2 y 71). "
    "Fuera de zona residencial manda la distancia del cuerpo de bomberos o del prestador declarada en el proyecto."
)
JUSTIFICACION_COBERTURA = (
    "Con hidrantes a 300 m entre sí (art. 71), ningún punto de la red queda a más de 150 m del hidrante más cercano. "
    "La norma no fija una cobertura: es un criterio técnico que solo produce observaciones (F27b, D-F11-7)."
)
NOTA_ART61 = (
    " F27b (D-F11-9): las tolerancias por área también se aplican a los usuarios existentes que el proyecto lleva "
    "bajo el mínimo (solo cuenta el área que el proyecto empuja a cada banda, sobre el área de la red existente)."
)

SQL = """
ALTER TABLE audit_projects ADD COLUMN demanda_existente JSONB NOT NULL DEFAULT '[]'::jsonb;
COMMENT ON COLUMN audit_projects.demanda_existente IS
    'F27b: nudos de la red existente con demanda dentro del área del proyecto [{nodo, demanda_lps, confirmado}]';
"""


def upgrade() -> None:
    op.execute(SQL)
    op.execute(
        text("""
        UPDATE audit_rules SET nombre = 'Distancia máxima entre hidrantes (separación por la red)',
               nota = :nota, version = version + 1, actualizado_en = NOW()
        WHERE codigo = 'HIDRANTE_DIST_MAX'
        """).bindparams(nota=NOTA_SEPARACION)
    )
    op.execute(
        text("""
        INSERT INTO audit_rules (codigo, nombre, norma_referencia, articulo, parametro, escenario,
                                 valor_min, valor_max, unidad, estado_confirmacion, nota, activo, version,
                                 tipo_fuente, justificacion)
        VALUES ('HIDRANTE_COBERTURA', 'Cobertura de hidrantes (distancia de cada nudo al hidrante más cercano)',
                'Criterio técnico (la Res. 0330 de 2017 no la fija)', NULL, 'cobertura_hidrantes', 'diseno',
                NULL, 150, 'm', 'confirmado', 'F27b: antes era la regla normativa del art. 71', TRUE, 1,
                'criterio_tecnico', :just)
        ON CONFLICT (codigo) DO NOTHING
        """).bindparams(just=JUSTIFICACION_COBERTURA)
    )
    op.execute(
        text("""
        UPDATE audit_rules SET nota = COALESCE(nota, '') || :nota, version = version + 1, actualizado_en = NOW()
        WHERE codigo IN ('P_MIN_DIN_HASTA_12500', 'P_MIN_DIN_MAS_12500')
        """).bindparams(nota=NOTA_ART61)
    )


def downgrade() -> None:
    """Las revisiones solo avanzan: para volver atrás se restaura un respaldo (F7)."""
    raise NotImplementedError("Las revisiones solo avanzan: restaure un respaldo anterior (guía de respaldos).")
