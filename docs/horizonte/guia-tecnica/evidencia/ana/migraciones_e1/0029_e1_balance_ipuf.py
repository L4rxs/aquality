# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E1 (R-ETA-01, R-MER-08, R-BRE-09): balance en IPUF con datos agregados y umbrales del IANC.

- ``balance_ipuf``: volumen de entrada **macromedido**, volumen facturado y **número** de
  suscriptores facturados del periodo, por red o sector (R-PRI-03: ningún dato de un
  suscriptor individual). ``ipuf`` queda NULL mientras la fórmula no se coteje con el
  texto oficial de la Res. CRA 1032/1038 de 2026. Se corrige con una fila nueva
  (``reemplaza_id``): en ``aq_permisos_rls`` queda con SELECT e INSERT.
- Reglas operativas con los umbrales que hoy están fijos en el código: IANC técnico del
  modelo (30 % y 20 %) y pérdidas reales (15 %). No son indicadores regulatorios
  (R-MER-03.06): por eso ``escenario='operacion'`` y ``criterio_tecnico``.
- No se siembran los IPUF de referencia (4 y 6): una regla ``normativa`` exige
  ``articulo`` y el artículo no se ha cotejado.
"""

from __future__ import annotations

from sqlalchemy import text

from alembic import op

revision = "0029_e1_balance_ipuf"
down_revision = "0028_e1_rugosidad"
branch_labels = None
depends_on = None

JUSTIFICACION = (
    "E1: umbral que estaba fijo en el código (balance_tasks, panel_general). Indicador técnico del modelo, no "
    "regulatorio (R-MER-03.06); lo confirma o cambia el ingeniero civil del piloto."
)
REGLAS = [
    ("IANC_TECNICO_CRITICO", "IANC técnico del modelo: crítico (más de)", "ianc_tecnico", None, 30.0, "%"),
    ("IANC_TECNICO_ELEVADO", "IANC técnico del modelo: elevado (más de)", "ianc_tecnico", None, 20.0, "%"),
    ("PERDIDAS_REALES_TECNICO", "Pérdidas reales del modelo (más de)", "perdidas_reales", None, 15.0, "%"),
]

SQL = """
CREATE TABLE balance_ipuf (
    id BIGSERIAL PRIMARY KEY,
    red_id INTEGER NOT NULL REFERENCES redes(id) ON DELETE CASCADE,
    sector_id INTEGER REFERENCES sectores_hidraulicos(id) ON DELETE SET NULL,
    periodo_inicio DATE NOT NULL,
    periodo_fin DATE NOT NULL,
    volumen_entrada_m3 NUMERIC(14,2) NOT NULL CHECK (volumen_entrada_m3 >= 0),
    fuente_entrada VARCHAR(30) NOT NULL CHECK (fuente_entrada IN ('macromedicion')),
    volumen_facturado_m3 NUMERIC(14,2) NOT NULL CHECK (volumen_facturado_m3 >= 0),
    suscriptores_facturados INTEGER NOT NULL CHECK (suscriptores_facturados > 0),
    ipuf NUMERIC(10,4),
    formula_version VARCHAR(40),
    nota TEXT,
    reemplaza_id BIGINT REFERENCES balance_ipuf(id),
    cargado_por INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_balance_ipuf_periodo CHECK (periodo_fin > periodo_inicio),
    CONSTRAINT ck_balance_ipuf_formula CHECK (ipuf IS NULL OR formula_version IS NOT NULL)
);
CREATE INDEX idx_balance_ipuf_red_periodo ON balance_ipuf (red_id, periodo_inicio DESC);
COMMENT ON TABLE balance_ipuf IS
    'E1: entradas agregadas del IPUF (macromedición, facturado, número de suscriptores); sin datos individuales';
INSERT INTO aq_permisos_rls (tabla, permisos, motivo)
    VALUES ('balance_ipuf', '{SELECT,INSERT}', 'E1: el balance se corrige con una fila nueva (reemplaza_id)');
ALTER TABLE balance_ipuf ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_aislamiento ON balance_ipuf TO aquality_rls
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
                    :vmin, :vmax, :u, 'pendiente_revision_ingeniero', 'E1', TRUE, 1, 'criterio_tecnico', :j)
            ON CONFLICT (codigo) DO NOTHING
            """),
            {"c": codigo, "n": nombre, "p": parametro, "vmin": vmin, "vmax": vmax, "u": unidad, "j": JUSTIFICACION},
        )
    op.execute("SELECT aq_otorgar_rls()")


def downgrade() -> None:
    op.get_bind().execute(text("DELETE FROM auditoria_reglas WHERE codigo = ANY(:c)"), {"c": [r[0] for r in REGLAS]})
    op.execute("""
        DELETE FROM aq_permisos_rls WHERE tabla = 'balance_ipuf';
        DROP TABLE balance_ipuf;
    """)
