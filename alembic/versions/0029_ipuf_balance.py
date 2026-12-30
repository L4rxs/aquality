# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E1c2: IPUF aggregate balance, technical NRW thresholds and Grafana demo labeling.

- ``ipuf_balances``: period aggregates only, never subscriber-level rows or PII. ``inflow_source`` accepts only
  ``'macromedicion'``; ``ipuf`` is only stored when ``formula_version`` is present (NULL while the official CRA
  1032/1038 text is not confirmed with an engineer). Corrections insert a new row with ``replaces_id`` pointing to
  a previous row of the same network: ``aquality_rls`` and ``aquality_system`` only get ``SELECT`` and ``INSERT``.
- ``water_balance.nrw_source``: where the NRW of a row comes from. A simulated network cannot measure losses (what
  enters always equals what leaves), so only ``'macromedicion'`` is shown; the rows of the model keep it NULL. The
  figures stored before are kept as they are, and ``mv_network_nrw_daily`` leaves them out.
- Three operational rules in ``audit_rules``, pending review by the civil engineer: ``IANC_TECNICO_CRITICO`` (30 %),
  ``IANC_TECNICO_ELEVADO`` (20 %) and ``PERDIDAS_REALES_TECNICO`` (15 %). ``DESVIACION_TELEMETRIA_PCT`` already
  exists (0027) and ``IPUF_REF_*`` rules are not seeded until the official articles are transcribed.
- ``aq_grant_bi()`` grants ``grafana_bi`` read access to ``networks.is_demo`` (and nothing else new) so the five
  Grafana dashboards can label synthetic demo networks clearly.

``downgrade()`` works with IPUF balances already loaded and restores ``aq_grant_bi()`` exactly as ``0025_bi_views``
left it (revoking ``networks.is_demo`` from ``grafana_bi``). What is lost: the rows of ``ipuf_balances`` and the
three operational rules with any value the engineer had changed, and ``nrw_source``. Existing data from previous migrations stays intact.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text

from alembic import op

revision = "0029_ipuf_balance"
down_revision = "0028_roughness_calibration"
branch_labels = None
depends_on = None

IPUF_TABLE = """
CREATE TABLE ipuf_balances (
    id BIGSERIAL PRIMARY KEY,
    network_id INTEGER NOT NULL,
    sector_id INTEGER,
    period_start DATE NOT NULL,
    period_end DATE NOT NULL,
    inflow_m3 NUMERIC(16, 3) NOT NULL,
    inflow_source VARCHAR(30) NOT NULL DEFAULT 'macromedicion',
    billed_m3 NUMERIC(16, 3) NOT NULL,
    billed_subscribers INTEGER NOT NULL,
    ipuf NUMERIC(12, 4),
    formula_version VARCHAR(60),
    replaces_id BIGINT,
    note TEXT,
    created_by INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_ipuf_balances_network FOREIGN KEY (network_id) REFERENCES networks(id) ON DELETE RESTRICT,
    CONSTRAINT fk_ipuf_balances_sector FOREIGN KEY (sector_id) REFERENCES hydraulic_sectors(id) ON DELETE RESTRICT,
    CONSTRAINT fk_ipuf_balances_created_by FOREIGN KEY (created_by) REFERENCES users(id),
    CONSTRAINT uq_ipuf_balances_network UNIQUE (id, network_id),
    CONSTRAINT fk_ipuf_balances_replaces FOREIGN KEY (replaces_id, network_id)
        REFERENCES ipuf_balances (id, network_id),
    CONSTRAINT ck_ipuf_balances_replaces_self CHECK (replaces_id IS NULL OR replaces_id <> id),
    CONSTRAINT ck_ipuf_balances_inflow_source CHECK (inflow_source = 'macromedicion'),
    CONSTRAINT ck_ipuf_balances_period CHECK (
        period_start < period_end
        AND period_start >= DATE '1990-01-01'
        AND period_end <= DATE '2100-12-31'
    ),
    CONSTRAINT ck_ipuf_balances_aggregates CHECK (
        inflow_m3 > 0 AND inflow_m3 < 'NaN'
        AND billed_m3 >= 0 AND billed_m3 < 'NaN'
        AND billed_subscribers > 0
    ),
    CONSTRAINT ck_ipuf_balances_formula CHECK (
        (ipuf IS NULL AND formula_version IS NULL)
        OR (ipuf IS NOT NULL AND ipuf >= 0 AND ipuf < 'NaN'
            AND formula_version IS NOT NULL AND btrim(formula_version) <> '')
    )
);
CREATE INDEX idx_ipuf_balances_period ON ipuf_balances (network_id, period_start DESC, id DESC);
CREATE UNIQUE INDEX uq_ipuf_balances_replaces ON ipuf_balances (replaces_id) WHERE replaces_id IS NOT NULL;
COMMENT ON TABLE ipuf_balances IS
    'E1c2: balance IPUF por periodo con datos agregados sin información personal; se corrige insertando otra fila con replaces_id';
COMMENT ON COLUMN ipuf_balances.inflow_m3 IS
    'E1c2: volumen total de entrada del periodo medido por macromedición (m³), nunca simulado';
COMMENT ON COLUMN ipuf_balances.inflow_source IS
    'E1c2: origen del volumen de entrada; solo se admite macromedicion';
COMMENT ON COLUMN ipuf_balances.billed_m3 IS
    'E1c2: volumen total facturado agregado del periodo (m³), sin filas por suscriptor';
COMMENT ON COLUMN ipuf_balances.billed_subscribers IS
    'E1c2: cantidad agregada de suscriptores facturados en el periodo';
COMMENT ON COLUMN ipuf_balances.ipuf IS
    'E1c2: índice de pérdidas por usuario facturado; vacío mientras no se confirme la fórmula oficial';
COMMENT ON COLUMN ipuf_balances.formula_version IS
    'E1c2: versión verificada de la fórmula oficial; obligatoria si ipuf tiene valor';
COMMENT ON COLUMN ipuf_balances.replaces_id IS
    'E1c2: registro anterior de la misma red que esta fila corrige sin borrarlo';
COMMENT ON COLUMN ipuf_balances.created_by IS
    'E1c2: usuario que cargó el registro agregado';
"""

NRW_SOURCE = """
ALTER TABLE water_balance ADD COLUMN nrw_source VARCHAR(30),
    ADD CONSTRAINT ck_water_balance_nrw_source CHECK (nrw_source = 'macromedicion');
COMMENT ON COLUMN water_balance.nrw_source IS
    'E1c2: origen del IANC; vacío si la fila sale del modelo, que no puede medir pérdidas';
"""
NRW_VIEW = "mv_network_nrw_daily"
NRW_VIEW_COMMENT = "E1c2: IANC medido por red y día; no incluye los balances del modelo, que no miden pérdidas"

ACCESS = """
INSERT INTO aq_rls_permissions (table_name, permissions, system_permissions, reason) VALUES
    ('ipuf_balances', ARRAY['SELECT', 'INSERT'], ARRAY['SELECT', 'INSERT'],
     'El balance IPUF se corrige con otra fila (replaces_id); no se modifica ni se borra (E1c2)');
GRANT SELECT, INSERT ON ipuf_balances TO aquality_rls, aquality_system;
GRANT USAGE, SELECT, UPDATE ON SEQUENCE ipuf_balances_id_seq TO aquality_rls;
GRANT USAGE, SELECT ON SEQUENCE ipuf_balances_id_seq TO aquality_system;
ALTER TABLE ipuf_balances ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_isolation ON ipuf_balances TO aquality_rls
    USING (network_id = ANY ((SELECT aq_visible_networks())::integer[]));
CREATE POLICY aq_system ON ipuf_balances TO aquality_system USING (true) WITH CHECK (true);
"""

# Same column grants as 0025_bi_views, adding only networks.is_demo so Grafana can label demo networks.
BI_COLUMNS = {
    "networks": "id, organization_id, code, name, is_active, is_demo",
    "nodes": "id, network_id, type, is_active",
    "simulation_results": "network_id, node_id, timestamp, pressure, demand",
    "alerts": "network_id, node_id, type, severity, description, is_active, created_at",
}

GRANT_BI = f"""
CREATE OR REPLACE FUNCTION aq_grant_bi() RETURNS void LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
DECLARE
    view_name text;
BEGIN
    ALTER ROLE grafana_bi SET statement_timeout = '5s';
    ALTER ROLE grafana_bi SET default_transaction_read_only = on;
    REVOKE ALL ON ALL TABLES IN SCHEMA public FROM grafana_bi;
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO grafana_bi', current_database());
    GRANT USAGE ON SCHEMA public TO grafana_bi;
    {" ".join(f"GRANT SELECT ({columns}) ON {table} TO grafana_bi;" for table, columns in BI_COLUMNS.items())}
    -- Without RLS, a materialized view would show the application the rows of other organizations
    FOR view_name IN SELECT c.relname FROM pg_class c
                      WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'm' LOOP
        EXECUTE format('REVOKE ALL ON %I FROM PUBLIC, aquality_rls', view_name);
        EXECUTE format('GRANT SELECT ON %I TO grafana_bi', view_name);
    END LOOP;
END $$;
COMMENT ON FUNCTION aq_grant_bi() IS
    'E0c y E1c2: permisos de lectura del rol grafana_bi (Grafana, incluye networks.is_demo); el init la llama en cada arranque';
"""

_BALANCE = "Criterio técnico de seguimiento operativo del balance hídrico"
_NOT_IN_AUDIT = "no se evalúa en la auditoría de proyectos ni constituye indicador regulatorio."
# code, name, reference, parameter, min_value, max_value, unit, justification, note
RULES = [
    (
        "IANC_TECNICO_CRITICO",
        "Umbral técnico crítico del IANC",
        _BALANCE,
        "ianc_tecnico_critico",
        None,
        30,
        "%",
        f"Valor operativo heredado del panel antes de E1c2; {_NOT_IN_AUDIT}",
        "Marca como crítico el IANC medido con macromedición y facturación sobre este porcentaje.",
    ),
    (
        "IANC_TECNICO_ELEVADO",
        "Umbral técnico elevado del IANC",
        _BALANCE,
        "ianc_tecnico_elevado",
        None,
        20,
        "%",
        f"Valor operativo heredado de las recomendaciones antes de E1c2; {_NOT_IN_AUDIT}",
        "Genera aviso técnico de revisión cuando el IANC medido supera este porcentaje.",
    ),
    (
        "PERDIDAS_REALES_TECNICO",
        "Umbral técnico de pérdidas reales",
        _BALANCE,
        "perdidas_reales_tecnico",
        None,
        15,
        "%",
        f"Valor operativo heredado de las recomendaciones antes de E1c2; {_NOT_IN_AUDIT}",
        "Genera aviso técnico de inspección cuando las pérdidas reales medidas superan este porcentaje.",
    ),
]


def _bi_views() -> Any:
    """The migration ``0025_bi_views``, to start from its view and put back what it left."""
    scripts: Any = op.get_context().script
    return scripts.get_revision("0025_bi_views").module


def _recreate_nrw_view(*, only_measured: bool) -> None:
    query, key, comment = _bi_views().VIEWS[NRW_VIEW]
    if only_measured:
        condition = "b.nrw_pct IS NOT NULL"
        assert query.count(condition) == 1
        query = query.replace(condition, f"{condition} AND b.nrw_source = 'macromedicion'")
        comment = NRW_VIEW_COMMENT
    op.execute(f"DROP MATERIALIZED VIEW {NRW_VIEW}")
    op.execute(f"CREATE MATERIALIZED VIEW {NRW_VIEW} AS {query}")
    op.execute(f"CREATE UNIQUE INDEX uq_{NRW_VIEW} ON {NRW_VIEW} ({key})")
    op.execute(f"COMMENT ON MATERIALIZED VIEW {NRW_VIEW} IS '{comment}'")
    # A new view starts without the permission of 0025a: the hourly refresh would fail until the next start
    op.execute(f"GRANT MAINTAIN ON {NRW_VIEW} TO aquality_system")


def upgrade() -> None:
    op.execute(IPUF_TABLE)
    op.execute(ACCESS)
    op.execute(NRW_SOURCE)
    _recreate_nrw_view(only_measured=True)
    names = ("code", "name", "reference", "parameter", "min", "max", "unit", "justification", "note")
    op.get_bind().execute(
        text("""
        INSERT INTO audit_rules (code, name, regulation_reference, parameter, scenario, min_value, max_value, unit,
                                 confirmation_status, source_type, justification, note)
        VALUES (:code, :name, :reference, :parameter, 'operacion', :min, :max, :unit,
                'pendiente_revision_ingeniero', 'criterio_tecnico', :justification,
                :note || ' Confirmar con el ingeniero civil.')
        ON CONFLICT (code) DO NOTHING
    """),
        [dict(zip(names, rule, strict=True)) for rule in RULES],
    )
    op.execute(GRANT_BI)
    op.execute("SELECT aq_grant_bi()")


def downgrade() -> None:
    _recreate_nrw_view(only_measured=False)
    op.execute("ALTER TABLE water_balance DROP COLUMN nrw_source")
    op.execute("DROP FUNCTION aq_grant_bi()")
    op.execute(_bi_views().GRANT_BI)
    op.execute("SELECT aq_grant_bi()")
    op.get_bind().execute(text("DELETE FROM audit_rules WHERE code = ANY(:codes)"), {"codes": [r[0] for r in RULES]})
    op.execute("SELECT setval('audit_rules_id_seq', max(id)) FROM audit_rules")
    op.execute("""
        DELETE FROM aq_rls_permissions WHERE table_name = 'ipuf_balances';
        DROP TABLE ipuf_balances;
    """)
