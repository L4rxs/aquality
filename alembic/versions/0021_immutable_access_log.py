# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0a: ``access_logs`` is insert-only, and ``aq_grant_rls()`` respects a permission table.

- ``aq_rls_permissions``: tables where ``aquality_rls`` gets less than ``SELECT, INSERT, UPDATE,
  DELETE``. ``aq_grant_rls()`` runs on every start and used to give everything back, so the exceptions
  live in a table and not in the script that calls it.
- Triggers that reject ``UPDATE``, ``DELETE`` and ``TRUNCATE``, also for the owner of the tables. The
  only accepted change is the ``ON DELETE SET NULL`` of ``user_id``: it comes from the foreign key (it
  runs inside another trigger), the user no longer exists and no other column changes.

The owner of the database can still disable a trigger: ``0022`` makes that detectable.

``downgrade()`` restores the function of ``0020b`` and the permissions the application had. No data is
lost.
"""

from __future__ import annotations

from alembic import op

revision = "0021_immutable_access_log"
down_revision = "0020c_mvt_english"
branch_labels = None
depends_on = None

# {declare} and {table}: what changes between the function of 0020b and this one
_GRANT_RLS = """
CREATE OR REPLACE FUNCTION public.aq_grant_rls() RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    r record;{declare}
BEGIN
    EXECUTE 'GRANT USAGE ON SCHEMA public TO aquality_rls';
    FOR r IN SELECT c.relname, c.relkind, c.relispartition FROM pg_class c
              WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p', 'v', 'S')
                AND c.relname NOT IN ('alembic_version', 'spatial_ref_sys')
                AND left(c.relname, 3) <> 'aq_'  -- records of the migrations
                AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass
                                   AND d.objid = c.oid AND d.deptype = 'e') LOOP
        IF r.relispartition THEN
            -- Only through the parent, which has the policies; RLS without policies as a backstop
            EXECUTE format('REVOKE ALL ON public.%I FROM aquality_rls', r.relname);
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', r.relname);
        ELSIF r.relkind = 'S' THEN
            EXECUTE format('GRANT USAGE, SELECT, UPDATE ON SEQUENCE public.%I TO aquality_rls', r.relname);
        ELSIF r.relkind = 'v' THEN
            EXECUTE format('GRANT SELECT ON public.%I TO aquality_rls', r.relname);
        ELSE
{table}
        END IF;
    END LOOP;
    EXECUTE 'GRANT SELECT ON public.spatial_ref_sys TO aquality_rls';
    -- Temporary tables of the COPY loads (api.core.copia)
    EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO aquality_rls', current_database());
END $$"""

GRANT_RLS_0020B = _GRANT_RLS.format(
    declare="",
    table="            EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON public.%I TO aquality_rls', r.relname);",
)

GRANT_RLS = _GRANT_RLS.format(
    declare="\n    listed text[];",
    table="""\
            SELECT p.permissions INTO listed FROM aq_rls_permissions p WHERE p.table_name = r.relname;
            IF FOUND THEN
                EXECUTE format('REVOKE ALL ON public.%I FROM aquality_rls', r.relname);
                EXECUTE format('GRANT %s ON public.%I TO aquality_rls', array_to_string(listed, ', '), r.relname);
            ELSE
                EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON public.%I TO aquality_rls', r.relname);
            END IF;""",
)

PERMISSIONS = """
CREATE TABLE aq_rls_permissions (
    table_name TEXT PRIMARY KEY,
    permissions TEXT[] NOT NULL
        CHECK (cardinality(permissions) > 0 AND permissions <@ ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']),
    reason TEXT NOT NULL
);
COMMENT ON TABLE aq_rls_permissions IS
    'E0a: tablas en las que el rol aquality_rls tiene menos permisos; aq_grant_rls() la respeta en cada arranque';
INSERT INTO aq_rls_permissions (table_name, permissions, reason) VALUES
    ('access_logs', ARRAY['SELECT', 'INSERT'], 'El registro de accesos no se modifica ni se borra (E0a)'),
    ('organizations', ARRAY['SELECT'], 'La aplicación no crea ni cambia organizaciones (F13)');
REVOKE ALL ON aq_rls_permissions FROM PUBLIC;
REVOKE UPDATE, DELETE, TRUNCATE ON access_logs FROM aquality_rls;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON organizations FROM aquality_rls;
"""

IMMUTABLE = """
CREATE FUNCTION access_logs_immutable() RETURNS trigger LANGUAGE plpgsql
    SET search_path = public, pg_temp AS $$
BEGIN
    -- ON DELETE SET NULL of users: the foreign key runs it from its own trigger, with the user already deleted
    IF TG_OP = 'UPDATE' AND pg_trigger_depth() > 1 AND OLD.user_id IS NOT NULL AND NEW.user_id IS NULL
       AND to_jsonb(NEW) - 'user_id' = to_jsonb(OLD) - 'user_id'
       AND NOT EXISTS (SELECT 1 FROM users u WHERE u.id = OLD.user_id) THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'registro_accesos_inmutable: el registro de accesos no se modifica ni se borra (%)', TG_OP
        USING ERRCODE = 'check_violation';
END $$;
COMMENT ON FUNCTION access_logs_immutable() IS
    'E0a: rechaza UPDATE, DELETE y TRUNCATE en access_logs, salvo el SET NULL de user_id al borrar el usuario';
CREATE TRIGGER tr_access_logs_immutable BEFORE UPDATE OR DELETE ON access_logs
    FOR EACH ROW EXECUTE FUNCTION access_logs_immutable();
CREATE TRIGGER tr_access_logs_no_truncate BEFORE TRUNCATE ON access_logs
    FOR EACH STATEMENT EXECUTE FUNCTION access_logs_immutable();
"""


def upgrade() -> None:
    op.execute(PERMISSIONS)
    op.execute(GRANT_RLS)
    op.execute(IMMUTABLE)


def downgrade() -> None:
    op.execute("""
        DROP TRIGGER tr_access_logs_no_truncate ON access_logs;
        DROP TRIGGER tr_access_logs_immutable ON access_logs;
        DROP FUNCTION access_logs_immutable();
    """)
    op.execute(GRANT_RLS_0020B)
    # `organizations` stays read-only: before this revision the start script revoked it after each grant
    op.execute("""
        DROP TABLE aq_rls_permissions;
        GRANT UPDATE, DELETE ON access_logs TO aquality_rls;
    """)
