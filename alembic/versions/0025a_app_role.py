# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0c2: the application stops connecting as the owner of the database (ADR 0020, option A).

**Roles.** They belong to the server, not to the database:

- ``aquality_app_login``: the API, the workers and beat connect with it. It has no permission of its own;
  it can only switch to one of the two roles below. It is created without LOGIN; ``init`` gives it the
  password of ``APP_DB_PASSWORD``.
- ``aquality_system``: the system mode of ``api.core.rls``. It sees every organization through one
  ``aq_system`` policy per table with RLS, not through BYPASSRLS, and owns nothing.

**Permissions.** ``aq_grant_rls()`` still holds the whole list and ``init`` still calls it on every start,
because a restored backup brings none. Now it covers both roles and also functions:

- ``aq_rls_permissions`` has a column per role. ``system_permissions`` has no default on purpose: whoever
  restricts a table has to decide for both.
- PUBLIC cannot run any SECURITY DEFINER function: with only a connection they told the codes and ids of
  the networks of every organization. PUBLIC cannot create temporary tables either.
- MAINTAIN (PostgreSQL 17) on the ``mv_*`` views, to refresh and vacuum them without reading them.

**Partitions.** Creating and dropping them needs the owner, so ``aq_ensure_month_partition`` and
``aq_retain_partitions`` become SECURITY DEFINER, only for the three known tables.
``aq_default_partition_rows`` is new: a partition has RLS and no policy, so counting its rows without being
the owner answered 0 without any error.

**Statistics.** ``aq_analyze_network_model()`` updates the ones of ``nodes`` and ``pipes`` after a model is
loaded. PostgreSQL skips an ANALYZE without permission with a warning, not an error, and that already happened
to every model imported by a user. MAINTAIN would also let an organization lock those tables.

``downgrade()`` drops the policies and permissions, and leaves the functions as they were. No row is lost.
The roles stay; ``aquality_app_login`` cannot log in any more, unless another database of the server uses it.
"""

from __future__ import annotations

from typing import Any

from alembic import op

revision = "0025a_app_role"
down_revision = "0025_bi_views"
branch_labels = None
depends_on = None

ROLES = """
DO $$
BEGIN
    IF current_user = 'aquality_app_login' THEN
        RAISE EXCEPTION 'POSTGRES_USER no puede ser aquality_app_login: ese es el usuario de la aplicación';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aquality_system') THEN
        CREATE ROLE aquality_system NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aquality_app_login') THEN
        CREATE ROLE aquality_app_login NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
    END IF;
    IF NOT pg_has_role(current_user, 'aquality_system', 'MEMBER') THEN
        EXECUTE format('GRANT aquality_system TO %I', current_user);
    END IF;
    GRANT aquality_rls, aquality_system TO aquality_app_login WITH INHERIT FALSE, SET TRUE;
END $$
"""

PERMISSIONS = """
ALTER TABLE aq_rls_permissions ADD COLUMN system_permissions TEXT[]
    CHECK (cardinality(system_permissions) > 0
           AND system_permissions <@ ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']);
UPDATE aq_rls_permissions SET system_permissions = permissions;
ALTER TABLE aq_rls_permissions ALTER COLUMN system_permissions SET NOT NULL;
COMMENT ON TABLE aq_rls_permissions IS
    'E0a y E0c2: tablas en las que aquality_rls (permissions) o aquality_system (system_permissions) tienen menos permisos; aq_grant_rls() la respeta en cada arranque';
"""

# Which role runs each SECURITY DEFINER function. The ones that only a trigger runs are for nobody: the
# permission is checked when the trigger is created, not when it fires.
GRANT_RLS = """
CREATE OR REPLACE FUNCTION public.aq_grant_rls() RETURNS void LANGUAGE plpgsql
    SET search_path = public, pg_temp AS $$
DECLARE
    r record;
    listed aq_rls_permissions;
    everything CONSTANT text := 'SELECT, INSERT, UPDATE, DELETE';
BEGIN
    GRANT USAGE ON SCHEMA public TO aquality_rls, aquality_system;
    REVOKE CREATE ON SCHEMA public FROM PUBLIC;
    FOR r IN SELECT c.relname, c.relkind, c.relispartition FROM pg_class c
              WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p', 'v', 'm', 'S')
                AND c.relname NOT IN ('alembic_version', 'spatial_ref_sys', 'migraciones_sql')
                AND left(c.relname, 3) <> 'aq_'  -- records of the migrations
                AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass
                                   AND d.objid = c.oid AND d.deptype = 'e') LOOP
        IF r.relispartition THEN
            -- Only through the parent, which has the policies; RLS without policies as a backstop
            EXECUTE format('REVOKE ALL ON %I FROM aquality_rls, aquality_system', r.relname);
            EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', r.relname);
        ELSIF r.relkind = 'S' THEN
            EXECUTE format('GRANT USAGE, SELECT, UPDATE ON SEQUENCE %I TO aquality_rls', r.relname);
            EXECUTE format('GRANT USAGE, SELECT ON SEQUENCE %I TO aquality_system', r.relname);
        ELSIF r.relkind = 'v' THEN
            EXECUTE format('GRANT SELECT ON %I TO aquality_rls, aquality_system', r.relname);
        ELSIF r.relkind = 'm' THEN
            -- It has no RLS: the application refreshes it and never reads it
            EXECUTE format('REVOKE ALL ON %I FROM aquality_system', r.relname);
            EXECUTE format('GRANT MAINTAIN ON %I TO aquality_system', r.relname);
        ELSE
            SELECT * INTO listed FROM aq_rls_permissions p WHERE p.table_name = r.relname;
            EXECUTE format('REVOKE ALL ON %I FROM aquality_rls, aquality_system', r.relname);
            EXECUTE format('GRANT %s ON %I TO aquality_rls',
                           COALESCE(array_to_string(listed.permissions, ', '), everything), r.relname);
            EXECUTE format('GRANT %s ON %I TO aquality_system',
                           COALESCE(array_to_string(listed.system_permissions, ', '), everything), r.relname);
        END IF;
    END LOOP;
    GRANT SELECT ON spatial_ref_sys TO aquality_rls, aquality_system;
    -- Record of the installations from before F9
    IF to_regclass('public.migraciones_sql') IS NOT NULL THEN
        REVOKE ALL ON migraciones_sql FROM aquality_rls, aquality_system;
    END IF;

    REVOKE ALL ON FUNCTION aq_single_org(), aq_visible_networks(), aq_restricted_user(),
        aq_taken_network_codes(text), aq_fill_organization(), access_logs_chain(), aq_verify_access_logs(),
        aq_ensure_month_partition(text, date), aq_retain_partitions(text, integer),
        aq_default_partition_rows(text), aq_analyze_network_model() FROM PUBLIC, aquality_rls, aquality_system;
    GRANT EXECUTE ON FUNCTION aq_single_org(), aq_visible_networks(), aq_restricted_user(),
        aq_taken_network_codes(text), aq_analyze_network_model() TO aquality_rls, aquality_system;
    GRANT EXECUTE ON FUNCTION aq_verify_access_logs(), aq_ensure_month_partition(text, date),
        aq_retain_partitions(text, integer), aq_default_partition_rows(text) TO aquality_system;

    -- Temporary tables of the COPY loads (api.core.bulk_copy)
    EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC', current_database());
    EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO aquality_rls, aquality_system', current_database());
END $$;
COMMENT ON FUNCTION aq_grant_rls() IS
    'E0c2: permisos de aquality_rls y aquality_system (idempotente; la llama el init en cada arranque)';
"""

KNOWN_TABLES = "'simulation_results', 'telemetry_raw', 'field_measurements'"

_ENSURE = """
CREATE OR REPLACE FUNCTION public.aq_ensure_month_partition(p_table text, p_month date) RETURNS boolean
    LANGUAGE plpgsql{security} AS $$
DECLARE
    v_month date := date_trunc('month', p_month)::date;
    v_name text := p_table || '_p' || to_char(date_trunc('month', p_month), 'YYYYMM');
    v_default text := p_table || '_pdefault';
    v_from timestamptz := v_month::timestamp AT TIME ZONE 'UTC';
    v_to timestamptz := (v_month + interval '1 month')::timestamp AT TIME ZONE 'UTC';
    v_col text;
BEGIN{check}
    IF to_regclass(format('public.%I', v_name)) IS NOT NULL THEN
        RETURN false;
    END IF;
    v_col := public.aq_partition_column(format('public.%I', p_table)::regclass);
    IF v_col IS NULL THEN
        RAISE EXCEPTION 'La tabla % no está particionada', p_table;
    END IF;
    -- A loose table and ATTACH: it locks the parent less than CREATE TABLE … PARTITION OF and
    -- lets the rows of that month leave the default partition first.
    EXECUTE format(
        'CREATE TABLE public.%I (LIKE public.%I INCLUDING DEFAULTS INCLUDING CONSTRAINTS '
        'INCLUDING STORAGE INCLUDING COMPRESSION)', v_name, p_table);
    IF to_regclass(format('public.%I', v_default)) IS NOT NULL THEN
        EXECUTE format(
            'WITH moved AS (DELETE FROM public.%I WHERE %I >= $1 AND %I < $2 RETURNING *) '
            'INSERT INTO public.%I SELECT * FROM moved', v_default, v_col, v_col, v_name)
            USING v_from, v_to;
    END IF;
    EXECUTE format('ALTER TABLE public.%I ATTACH PARTITION public.%I FOR VALUES FROM (%L) TO (%L)',
                   p_table, v_name, v_from, v_to);{after}
    RETURN true;
END $$;
"""

_RETAIN = """
CREATE OR REPLACE FUNCTION public.aq_retain_partitions(p_table text, p_months integer) RETURNS integer
    LANGUAGE plpgsql{security} AS $$
DECLARE
    v_cutoff date;
    v_col text;
    v_n integer := 0;
    r record;
BEGIN{check}
    IF p_months IS NULL OR p_months < 1 THEN
        RAISE EXCEPTION 'La retención debe ser de al menos 1 mes (recibido %)', p_months;
    END IF;
    v_col := public.aq_partition_column(format('public.%I', p_table)::regclass);
    IF v_col IS NULL THEN
        RAISE EXCEPTION 'La tabla % no está particionada', p_table;
    END IF;
    -- The current month and the p_months full months before it are kept
    v_cutoff := (date_trunc('month', now() AT TIME ZONE 'UTC') - make_interval(months => p_months))::date;
    FOR r IN
        SELECT c.relname
          FROM pg_inherits i
          JOIN pg_class c ON c.oid = i.inhrelid
         WHERE i.inhparent = format('public.%I', p_table)::regclass
           AND c.relname ~ ('^' || p_table || '_p[0-9]{{6}}$')
           AND to_date(right(c.relname, 6), 'YYYYMM') < v_cutoff
         ORDER BY c.relname
    LOOP
        EXECUTE format('DROP TABLE public.%I', r.relname);
        v_n := v_n + 1;
    END LOOP;
    IF to_regclass(format('public.%I', p_table || '_pdefault')) IS NOT NULL THEN
        EXECUTE format('DELETE FROM public.%I WHERE %I < $1', p_table || '_pdefault', v_col)
            USING v_cutoff::timestamp AT TIME ZONE 'UTC';
    END IF;
    RETURN v_n;
END $$;
"""

_SECURITY = " SECURITY DEFINER\n    SET search_path = public, pg_temp"
_CHECK_TABLE = f"""
    -- It runs as the owner of the tables: only the ones it is for
    IF p_table IS NULL OR p_table NOT IN ({KNOWN_TABLES}) THEN
        RAISE EXCEPTION 'La tabla % no es una de las particionadas por mes', p_table
            USING ERRCODE = 'invalid_parameter_value';
    END IF;"""
_CHECK_MONTH = """
    IF p_month IS NULL OR p_month NOT BETWEEN current_date - 50 * 366 AND current_date + 50 * 366 THEN
        RAISE EXCEPTION 'El mes de la partición no es válido (recibido %)', p_month
            USING ERRCODE = 'invalid_parameter_value';
    END IF;"""
_AFTER = "\n    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', v_name);"

PARTITIONS = (
    _ENSURE.format(security=_SECURITY, check=_CHECK_TABLE + _CHECK_MONTH, after=_AFTER)
    + _RETAIN.format(security=_SECURITY, check=_CHECK_TABLE)
    + f"""
CREATE FUNCTION public.aq_default_partition_rows(p_table text) RETURNS bigint
    LANGUAGE plpgsql STABLE{_SECURITY} AS $$
DECLARE
    v_rows bigint;
BEGIN{_CHECK_TABLE}
    EXECUTE format('SELECT count(*) FROM ONLY public.%I', p_table || '_pdefault') INTO v_rows;
    RETURN v_rows;
END $$;
COMMENT ON FUNCTION aq_default_partition_rows(text) IS
    'E0c2: filas en la partición por defecto de una tabla particionada por mes; no muestra ninguna fila';
"""
)

STATISTICS = f"""
CREATE FUNCTION public.aq_analyze_network_model() RETURNS void LANGUAGE plpgsql{_SECURITY} AS $$
BEGIN
    ANALYZE public.nodes;
    ANALYZE public.pipes;
END $$;
COMMENT ON FUNCTION aq_analyze_network_model() IS
    'E0c2: estadísticas de nodes y pipes después de importar un modelo, que solo su dueño puede actualizar';
"""

POLICIES = """
DO $$
DECLARE
    r record;
BEGIN
    FOR r IN SELECT c.relname FROM pg_class c
              WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p')
                AND c.relrowsecurity AND NOT c.relispartition LOOP
        EXECUTE format('CREATE POLICY aq_system ON public.%I TO aquality_system USING (true) WITH CHECK (true)',
                       r.relname);
    END LOOP;
END $$
"""

DROP_ACCESS = """
DO $$
DECLARE
    r record;
BEGIN
    FOR r IN SELECT tablename FROM pg_policies WHERE schemaname = 'public' AND policyname = 'aq_system' LOOP
        EXECUTE format('DROP POLICY aq_system ON public.%I', r.tablename);
    END LOOP;
    REVOKE ALL ON ALL TABLES IN SCHEMA public FROM aquality_system;
    REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM aquality_system;
    REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM aquality_system;
    REVOKE ALL ON SCHEMA public FROM aquality_system;
    EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM aquality_system', current_database());
    EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO PUBLIC', current_database());
    GRANT EXECUTE ON FUNCTION aq_single_org(), aq_visible_networks(), aq_restricted_user(),
        aq_taken_network_codes(text), aq_fill_organization(), access_logs_chain(),
        aq_ensure_month_partition(text, date), aq_retain_partitions(text, integer) TO PUBLIC;
    REVOKE EXECUTE ON FUNCTION aq_single_org(), aq_visible_networks(), aq_restricted_user(),
        aq_taken_network_codes(text) FROM aquality_rls;  -- they had it through PUBLIC
    -- The role belongs to the server: it keeps logging in if another database gives permissions to the platform
    IF NOT EXISTS (SELECT 1 FROM pg_shdepend d
                    WHERE d.refclassid = 'pg_authid'::regclass AND d.refobjid = 'aquality_system'::regrole
                      AND d.dbid NOT IN (0, (SELECT oid FROM pg_database WHERE datname = current_database()))) THEN
        ALTER ROLE aquality_app_login NOLOGIN;
    END IF;
END $$
"""


def _function_before() -> str:
    """``aq_grant_rls()`` as ``0021`` left it."""
    scripts: Any = op.get_context().script
    return str(scripts.get_revision("0021_immutable_access_log").module.GRANT_RLS)


def upgrade() -> None:
    op.execute(ROLES)
    op.execute(PERMISSIONS)
    op.execute(PARTITIONS)
    op.execute(STATISTICS)
    op.execute(GRANT_RLS)
    op.execute(POLICIES)
    op.execute("SELECT aq_grant_rls()")


def downgrade() -> None:
    op.execute(DROP_ACCESS)
    op.execute("DROP FUNCTION aq_default_partition_rows(text), aq_analyze_network_model()")
    op.execute(_ENSURE.format(security="", check="", after=""))
    op.execute(_RETAIN.format(security="", check=""))
    # CREATE OR REPLACE keeps neither SECURITY DEFINER nor search_path when the new definition omits them
    op.execute("ALTER TABLE aq_rls_permissions DROP COLUMN system_permissions")
    op.execute(_function_before())
    op.execute("""
        COMMENT ON TABLE aq_rls_permissions IS
            'E0a: tablas en las que el rol aquality_rls tiene menos permisos; aq_grant_rls() la respeta en cada arranque'
    """)
