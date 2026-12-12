# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F24c (D-M2-5): cumplimiento normativo separado del impacto incremental en el empalme.

Criterio técnico del ingeniero civil revisor (ADR 0017), no concepto jurídico:

- ``P_MIN_DIN_*`` (art. 61, normativa): se verifica en los nudos de consumo del
  proyecto, en la hora de máxima demanda y con sus tolerancias por área. Sobre los
  usuarios existentes ya no se aplican las tolerancias por área: se mide el impacto
  incremental (A sin el proyecto, B con él). Su versión sube.
- Umbrales técnicos de la caída en usuarios existentes, editables por versión del
  conjunto de reglas: ``EMPALME_CAIDA_MENOR`` (0,05 m), ``EMPALME_CAIDA_REVISION``
  (0,10 m) y ``EMPALME_CAIDA_SIGNIFICATIVA`` (0,30 m).
- ``EMPALME_DELTA_MAX`` (2,0 mca, criterio de interventoría del piloto) queda
  inactiva: la reemplaza la clasificación de la caída.
- ``auditoria_corridas.veredicto_automatico`` y ``excepcion``: la excepción
  justificada del ingeniero firmante (solo cuando lo único que rechaza son usuarios
  existentes llevados bajo el límite absoluto) conserva el veredicto automático.

El conjunto de reglas cambia de versión y queda **sin aval**. Los documentos
firmados no cambian. ``downgrade()`` existe para las pruebas de migración; en
producción se vuelve atrás restaurando un respaldo.
"""

from __future__ import annotations

from sqlalchemy import text

from alembic import op

revision = "0019_impacto_incremental_empalme"
down_revision = "0018_teselas_todas_tuberias"
branch_labels = None
depends_on = None

JUSTIFICACION = (
    "Criterio técnico del ingeniero civil revisor (F24c, ADR 0017), no concepto jurídico: clasificación de la caída "
    "de presión que el proyecto causa en un usuario existente en la hora de máxima demanda (< 0,05 m despreciable; "
    "0,05–0,10 m menor; 0,10–0,30 m requiere revisión; > 0,30 m significativa). Un umbral nunca oculta un cruce de "
    "límite del art. 61."
)
NOTA_ART61 = (
    " F24c (D-M2-5, criterio técnico del ingeniero civil revisor): el art. 61 y sus tolerancias por área se verifican "
    "en los nudos de consumo del proyecto, en la hora de máxima demanda. Sobre los usuarios existentes se mide el "
    "impacto incremental (A sin proyecto, B con él): rechaza llevar a un usuario bajo el límite absoluto (última "
    "banda) con una caída >= EMPALME_CAIDA_REVISION; los demás cruces de límite son revisión técnica."
)
NOTA_DELTA = (
    " F24c: inactiva. La reemplaza la clasificación de la caída (EMPALME_CAIDA_MENOR, EMPALME_CAIDA_REVISION y "
    "EMPALME_CAIDA_SIGNIFICATIVA)."
)
REGLAS = [
    ("EMPALME_CAIDA_MENOR", "Caída menor en usuarios existentes (desde)", "impacto_caida_menor", 0.05),
    ("EMPALME_CAIDA_REVISION", "Caída que requiere revisión técnica (desde)", "impacto_caida_revision", 0.10),
    ("EMPALME_CAIDA_SIGNIFICATIVA", "Caída significativa (más de)", "impacto_caida_significativa", 0.30),
]


def upgrade() -> None:
    for codigo, nombre, parametro, valor in REGLAS:
        op.get_bind().execute(
            text("""
            INSERT INTO auditoria_reglas (codigo, nombre, norma_referencia, articulo, parametro, escenario,
                                          valor_min, valor_max, unidad, estado_confirmacion, nota, activo, version,
                                          tipo_fuente, justificacion)
            VALUES (:c, :n, 'Criterio técnico del ingeniero civil revisor (F24c)', NULL, :p, 'empalme',
                    NULL, :v, 'm', 'confirmado', 'F24c (D-M2-5)', TRUE, 1, 'criterio_tecnico', :j)
            ON CONFLICT (codigo) DO NOTHING
            """),
            {"c": codigo, "n": nombre, "p": parametro, "v": valor, "j": JUSTIFICACION},
        )
    op.get_bind().execute(
        text("""
        UPDATE auditoria_reglas SET nota = COALESCE(nota, '') || :nota, version = version + 1, actualizado_en = NOW()
        WHERE codigo IN ('P_MIN_DIN_HASTA_12500', 'P_MIN_DIN_MAS_12500')
        """),
        {"nota": NOTA_ART61},
    )
    op.get_bind().execute(
        text("""
        UPDATE auditoria_reglas SET activo = FALSE, nota = COALESCE(nota, '') || :nota, version = version + 1,
               actualizado_en = NOW()
        WHERE codigo = 'EMPALME_DELTA_MAX'
        """),
        {"nota": NOTA_DELTA},
    )
    op.execute("""
        ALTER TABLE auditoria_corridas ADD COLUMN veredicto_automatico VARCHAR(30);
        ALTER TABLE auditoria_corridas ADD COLUMN excepcion JSONB;
        COMMENT ON COLUMN auditoria_corridas.veredicto_automatico IS
            'F24c: veredicto del motor cuando el ingeniero firmante emitió una excepción justificada';
        COMMENT ON COLUMN auditoria_corridas.excepcion IS
            'F24c: excepción justificada {justificacion, mitigacion, usuario_id, nombre, matricula, emitida_en}';
    """)


def downgrade() -> None:
    """Deshace 0019 (lo usa la prueba de migración de F13, que baja hasta 0014).

    En producción las revisiones solo avanzan: para volver atrás se restaura un respaldo (F7).
    """
    op.execute("ALTER TABLE auditoria_corridas DROP COLUMN excepcion, DROP COLUMN veredicto_automatico")
    op.get_bind().execute(
        text("DELETE FROM auditoria_reglas WHERE codigo = ANY(:c)"), {"c": [r[0] for r in REGLAS]}
    )
    op.get_bind().execute(
        text("""
        UPDATE auditoria_reglas SET activo = TRUE, nota = replace(nota, :nota, ''), version = version - 1
        WHERE codigo = 'EMPALME_DELTA_MAX'
        """),
        {"nota": NOTA_DELTA},
    )
    op.get_bind().execute(
        text("""
        UPDATE auditoria_reglas SET nota = replace(nota, :nota, ''), version = version - 1
        WHERE codigo IN ('P_MIN_DIN_HASTA_12500', 'P_MIN_DIN_MAS_12500')
        """),
        {"nota": NOTA_ART61},
    )
