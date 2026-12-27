# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0c: materialized views of the reports and the read-only role Grafana connects with.

**Views.** Six ``mv_*`` that ``api.services.bi_views`` refreshes and the ``bi/`` dashboards read. They replace
``sql/legacy/010`` and ``011``, which never entered this chain:

- They read the simulation results and what was loaded, and nothing is made up: no pipe risk score (the
  schema has none) and no "IRCA" (that index of Res. 2115 of 2007 is another calculation).
- What is missing stays NULL, never 0: pressures below the minimum when the network has no rule, and
  breaks when none was recorded (the column of ``pipes`` starts at 0).
- Days, weeks and months are those of ``America/Bogota``. Each one has the unique index that
  ``REFRESH ... CONCURRENTLY`` needs.

**Permissions.** A materialized view has no RLS, so ``aquality_rls`` can never read one. ``grafana_bi`` sees
every organization: Grafana is for whoever operates the installation. It reads the views and, of four
tables, only the columns of the ``general/`` dashboards. ``aq_grant_bi()`` holds the whole list; ``init``
calls it on every start, because a restored backup brings no permissions.

The role is created without LOGIN; ``init`` gives it the password of ``GRAFANA_BI_PASSWORD``.

``network_min_pressure()`` names ``public.networks``: since PostgreSQL 17 a materialized view evaluates its
functions with a safe ``search_path`` and did not find the table.

``downgrade()`` drops all of it except the role, which belongs to the server and may serve another
database. No data is lost: the views are computed again.
"""

from __future__ import annotations

from alembic import op

revision = "0025_bi_views"
down_revision = "0024_service_accounts"
branch_labels = None
depends_on = None

_MIN_PRESSURE = """
CREATE OR REPLACE FUNCTION public.network_min_pressure(p_red_id integer) RETURNS numeric LANGUAGE sql STABLE AS $$
    SELECT r.min_value
      FROM {schema}networks n
      JOIN {schema}audit_rules r
        ON r.is_active AND r.parameter = 'presion' AND r.scenario = 'qmh' AND r.min_value IS NOT NULL
       AND (r.min_population IS NULL OR n.population >= r.min_population)
       AND (r.max_population IS NULL OR n.population <= r.max_population)
     WHERE n.id = p_red_id AND n.population IS NOT NULL
     ORDER BY r.min_value DESC
     LIMIT 1
$$
"""

# name: (query, columns of the unique index, comment)
VIEWS: dict[str, tuple[str, str, str]] = {
    "mv_network_pressure_daily": (
        """
        SELECT n.id AS network_id, n.organization_id, n.code AS network_code,
               (r.timestamp AT TIME ZONE 'America/Bogota')::date AS day,
               count(DISTINCT r.node_id) AS simulated_junctions,
               round(avg(r.pressure), 2) AS average_pressure_mwc,
               min(r.pressure) AS minimum_pressure_mwc,
               max(r.pressure) AS maximum_pressure_mwc,
               m.required AS required_pressure_mwc,
               CASE WHEN m.required IS NOT NULL
                    THEN count(DISTINCT r.node_id) FILTER (WHERE r.pressure < m.required) END AS low_pressure_junctions
          FROM networks n
          CROSS JOIN LATERAL (SELECT network_min_pressure(n.id) AS required) m
          JOIN simulation_results r ON r.network_id = n.id
          JOIN nodes j ON j.network_id = r.network_id AND j.id = r.node_id AND j.type = 'junction'
         WHERE n.is_active AND r.pressure IS NOT NULL AND r.timestamp > now() - interval '90 days'
         GROUP BY n.id, n.organization_id, n.code, day, m.required
        """,
        "network_id, day",
        "E0c: presión simulada por red y día, solo en nudos; sin regla de presión mínima no se cuentan nudos bajos",
    ),
    "mv_network_nrw_daily": (
        """
        SELECT n.id AS network_id, n.organization_id, n.code AS network_code,
               (b.timestamp AT TIME ZONE 'America/Bogota')::date AS day,
               round(avg(b.inflow_ls), 2) AS average_inflow_ls,
               round(avg(b.lost_flow_ls), 2) AS average_lost_flow_ls,
               round(avg(b.nrw_pct), 2) AS average_nrw_pct
          FROM networks n
          JOIN water_balance b ON b.network_id = n.id AND b.sector_id IS NULL
         WHERE n.is_active AND b.nrw_pct IS NOT NULL AND b.timestamp > now() - interval '90 days'
         GROUP BY n.id, n.organization_id, n.code, day
        """,
        "network_id, day",
        "E0c: IANC por red y día, según el balance del modelo (no de macromedidores ni facturación)",
    ),
    "mv_water_quality_weekly": (
        """
        SELECT n.id AS network_id, n.organization_id, n.code AS network_code,
               date_trunc('week', q.timestamp AT TIME ZONE 'America/Bogota')::date AS week,
               count(*) AS evaluated_results,
               count(*) FILTER (WHERE NOT q.is_compliant) AS non_compliant_results,
               round(100.0 * count(*) FILTER (WHERE NOT q.is_compliant) / count(*), 2) AS non_compliant_pct,
               round(avg(q.residual_chlorine), 2) AS average_residual_chlorine_mg_l
          FROM networks n
          JOIN quality_results q ON q.network_id = n.id
         WHERE n.is_active AND q.is_compliant IS NOT NULL AND q.timestamp > now() - interval '90 days'
         GROUP BY n.id, n.organization_id, n.code, week
        """,
        "network_id, week",
        "E0c: cloro residual simulado por red y semana. No es el IRCA: no son muestras de laboratorio",
    ),
    "mv_alerts_weekly": (
        """
        SELECT n.id AS network_id, n.organization_id, n.code AS network_code,
               date_trunc('week', a.created_at AT TIME ZONE 'America/Bogota')::date AS week,
               a.type, a.severity,
               count(*) AS total_alerts,
               count(a.acknowledged_at) AS acknowledged_alerts
          FROM networks n
          JOIN alerts a ON a.network_id = n.id
         WHERE n.is_active AND a.created_at > now() - interval '90 days'
         GROUP BY n.id, n.organization_id, n.code, week, a.type, a.severity
        """,
        "network_id, week, type, severity",
        "E0c: alertas creadas y atendidas por red, semana, tipo y severidad",
    ),
    "mv_billed_consumption_monthly": (
        """
        SELECT n.id AS network_id, n.organization_id, n.code AS network_code,
               make_date(d.period_year, d.period_month, 1) AS month,
               count(DISTINCT d.connection_id) AS billed_connections,
               sum(d.consumption_m3) AS total_consumption_m3
          FROM networks n
          JOIN billing_data d ON d.network_id = n.id
         WHERE n.is_active AND d.period_month IS NOT NULL AND d.consumption_m3 IS NOT NULL
           AND d.period_year BETWEEN 1900 AND 9999
         GROUP BY n.id, n.organization_id, n.code, month
        """,
        "network_id, month",
        "E0c: consumo facturado cargado, por red y mes",
    ),
    "mv_network_pipes": (
        """
        SELECT n.id AS network_id, n.organization_id, n.code AS network_code,
               count(*) AS total_pipes,
               round(sum(p.length_m) / 1000.0, 2) AS total_length_km,
               NULLIF(count(*) FILTER (WHERE p.past_breaks > 0), 0) AS pipes_with_breaks,
               NULLIF(sum(p.past_breaks), 0) AS recorded_breaks
          FROM networks n
          JOIN pipes p ON p.network_id = n.id AND p.is_active AND p.type = 'pipe'
         WHERE n.is_active
         GROUP BY n.id, n.organization_id, n.code
        """,
        "network_id",
        "E0c: tuberías y roturas registradas por red. Sin roturas registradas queda NULL, no 0, y no hay puntaje de riesgo",
    ),
}

# Columns the general/ dashboards read. Never users, keys, the access log or what may name a person
# (alerts.acknowledged_by, alerts.detail).
COLUMNS = {
    "networks": "id, organization_id, code, name, is_active",
    "nodes": "id, network_id, type, is_active",
    "simulation_results": "network_id, node_id, timestamp, pressure, demand",
    "alerts": "network_id, node_id, type, severity, description, is_active, created_at",
}

ROLE = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'grafana_bi') THEN
        CREATE ROLE grafana_bi NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
    END IF;
END $$
"""

GRANT_BI = f"""
CREATE FUNCTION aq_grant_bi() RETURNS void LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
DECLARE
    view_name text;
BEGIN
    ALTER ROLE grafana_bi SET statement_timeout = '5s';
    ALTER ROLE grafana_bi SET default_transaction_read_only = on;
    REVOKE ALL ON ALL TABLES IN SCHEMA public FROM grafana_bi;
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO grafana_bi', current_database());
    GRANT USAGE ON SCHEMA public TO grafana_bi;
    {" ".join(f"GRANT SELECT ({columns}) ON {table} TO grafana_bi;" for table, columns in COLUMNS.items())}
    -- Without RLS, a materialized view would show the application the rows of other organizations
    FOR view_name IN SELECT c.relname FROM pg_class c
                      WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'm' LOOP
        EXECUTE format('REVOKE ALL ON %I FROM PUBLIC, aquality_rls', view_name);
        EXECUTE format('GRANT SELECT ON %I TO grafana_bi', view_name);
    END LOOP;
END $$;
COMMENT ON FUNCTION aq_grant_bi() IS
    'E0c: permisos de lectura del rol grafana_bi (Grafana); el init la llama en cada arranque';
"""


def upgrade() -> None:
    op.execute(_MIN_PRESSURE.format(schema="public."))
    op.execute(ROLE)
    for name, (query, key, comment) in VIEWS.items():
        op.execute(f"CREATE MATERIALIZED VIEW {name} AS {query}")
        op.execute(f"CREATE UNIQUE INDEX uq_{name} ON {name} ({key})")
        op.execute(f"COMMENT ON MATERIALIZED VIEW {name} IS '{comment}'")
    for table in COLUMNS:
        op.execute(f"CREATE POLICY aq_bi_read ON {table} FOR SELECT TO grafana_bi USING (true)")
    op.execute(GRANT_BI)
    op.execute("SELECT aq_grant_bi()")


def downgrade() -> None:
    op.execute("DROP FUNCTION aq_grant_bi()")
    for name in VIEWS:
        op.execute(f"DROP MATERIALIZED VIEW {name}")
    for table in COLUMNS:
        op.execute(f"DROP POLICY aq_bi_read ON {table}")
    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM grafana_bi")
    op.execute("REVOKE USAGE ON SCHEMA public FROM grafana_bi")
    op.execute("""
        DO $$ BEGIN EXECUTE format('REVOKE CONNECT ON DATABASE %I FROM grafana_bi', current_database()); END $$
    """)
    op.execute(_MIN_PRESSURE.format(schema=""))
