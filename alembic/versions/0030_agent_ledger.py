# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E2a: immutable, SHA-256 chained agent event ledger (REG).

- ``agent_ledger``: one row per agent/tool event, separated by organization, with a gap-free
  ``chain_position`` (1, 2, 3…), ``previous_fingerprint`` and ``row_fingerprint`` (SHA-256 hex).
  The trigger ``agent_ledger_chain()`` (``SECURITY DEFINER``) locks the organization's row in
  ``agent_ledger_heads`` and sets ``chain_position``, ``created_at``, ``previous_fingerprint`` and
  ``row_fingerprint``, ignoring anything sent by the client.
- Only hashes of questions, tool inputs and tool outputs are stored — never raw text — because the
  table is append-only (Ley 1581 de 2012, derecho de supresión).
- Immutability triggers reject ``UPDATE``, ``DELETE`` and ``TRUNCATE`` on ``agent_ledger``, and
  ``DELETE`` and ``TRUNCATE`` on ``agent_ledger_heads``, even for the table owner.
- RLS: ``agent_ledger`` allows ``SELECT`` and ``INSERT`` for the caller's organization
  (``aq_isolation``) and all organizations in system mode (``aq_system``). ``agent_ledger_heads``
  is closed to both application roles (empty permission arrays in ``aq_rls_permissions``, plus
  ``USING (false) WITH CHECK (false)`` on ``aq_isolation``); system-mode verification reads heads
  only through ``aq_agent_ledger_heads()`` (``SECURITY DEFINER``, granted exclusively to
  ``aquality_system``).
- Difference from ``0029_ipuf_balance``: ``aq_rls_permissions`` relaxes ``cardinality(...) > 0`` to
  allow empty permission arrays (needed so ``agent_ledger_heads`` remains completely closed to the
  application across every ``prepare_rls`` / ``aq_grant_rls()`` start-up). ``aq_grant_rls()`` is
  updated accordingly and restored verbatim to ``0025a_app_role`` on ``downgrade()``.

``downgrade()`` drops ``agent_ledger``, ``agent_ledger_heads``, their functions/triggers, removes
their ``aq_rls_permissions`` entries, and restores the ``aq_rls_permissions`` CHECK constraints and
``aq_grant_rls()`` from ``0025a_app_role``. What is lost: all rows in ``agent_ledger`` and
``agent_ledger_heads``. All data from ``0029_ipuf_balance`` and earlier stays untouched.
"""

from __future__ import annotations

from typing import Any

from alembic import op

revision = "0030_agent_ledger"
down_revision = "0029_ipuf_balance"
branch_labels = None
depends_on = None

TABLES = """
CREATE TABLE agent_ledger (
    id BIGSERIAL PRIMARY KEY,
    organization_id INTEGER NOT NULL REFERENCES organizations(id),
    chain_position BIGINT NOT NULL,
    execution_id UUID NOT NULL,
    event_type TEXT NOT NULL,
    user_id INTEGER REFERENCES users(id),
    service_account_id INTEGER REFERENCES service_accounts(id),
    question_sha256 CHAR(64),
    tool_name TEXT,
    tool_version TEXT,
    idempotency_key CHAR(64),
    input_sha256 CHAR(64),
    output_sha256 CHAR(64),
    is_error BOOLEAN NOT NULL DEFAULT false,
    model_profile TEXT,
    rules_version TEXT,
    model_version_id INTEGER,
    approval JSONB,
    detail JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL,
    previous_fingerprint CHAR(64) NOT NULL,
    row_fingerprint CHAR(64) NOT NULL,
    CONSTRAINT uq_agent_ledger_org_position UNIQUE (organization_id, chain_position),
    CONSTRAINT uq_agent_ledger_row_fingerprint UNIQUE (row_fingerprint),
    CONSTRAINT ck_agent_ledger_event_type CHECK (
        event_type IN ('pregunta', 'llamada_herramienta', 'respuesta', 'aprobacion', 'rechazo', 'error')
    ),
    CONSTRAINT ck_agent_ledger_actor CHECK (user_id IS NOT NULL OR service_account_id IS NOT NULL),
    CONSTRAINT ck_agent_ledger_tool_call CHECK (
        event_type <> 'llamada_herramienta'
        OR (tool_name IS NOT NULL AND tool_version IS NOT NULL AND input_sha256 IS NOT NULL)
    ),
    CONSTRAINT ck_agent_ledger_approval CHECK (
        event_type <> 'aprobacion'
        OR (user_id IS NOT NULL AND approval IS NOT NULL AND approval->>'reautenticado' = 'true')
    ),
    CONSTRAINT ck_agent_ledger_fingerprints CHECK (
        previous_fingerprint ~ '^[0-9a-f]{64}$'
        AND row_fingerprint ~ '^[0-9a-f]{64}$'
        AND (question_sha256 IS NULL OR question_sha256 ~ '^[0-9a-f]{64}$')
        AND (idempotency_key IS NULL OR idempotency_key ~ '^[0-9a-f]{64}$')
        AND (input_sha256 IS NULL OR input_sha256 ~ '^[0-9a-f]{64}$')
        AND (output_sha256 IS NULL OR output_sha256 ~ '^[0-9a-f]{64}$')
    )
);
CREATE INDEX idx_agent_ledger_org_execution ON agent_ledger (organization_id, execution_id);
CREATE INDEX idx_agent_ledger_org_created_at ON agent_ledger (organization_id, created_at);
COMMENT ON TABLE agent_ledger IS
    'E2a: registro inmutable y encadenado con SHA-256 de eventos de agentes y herramientas por organización';
COMMENT ON COLUMN agent_ledger.chain_position IS
    'E2a: posición secuencial por organización sin huecos, fijada por el disparador';
COMMENT ON COLUMN agent_ledger.execution_id IS
    'E2a: identificador UUID que agrupa los eventos de una ejecución del agente';
COMMENT ON COLUMN agent_ledger.event_type IS
    'E2a: tipo de evento (pregunta, llamada_herramienta, respuesta, aprobacion, rechazo, error)';
COMMENT ON COLUMN agent_ledger.question_sha256 IS
    'E2a: huella SHA-256 de la pregunta con sal de ejecución; nunca el texto libre';
COMMENT ON COLUMN agent_ledger.idempotency_key IS
    'E2a: huella SHA-256 canónica de herramienta, versión, organización y entrada';
COMMENT ON COLUMN agent_ledger.model_profile IS
    'E2a: etiqueta interna del perfil de configuración; nunca un identificador de modelo de proveedor';
COMMENT ON COLUMN agent_ledger.previous_fingerprint IS
    'E2a: huella de la fila anterior de la organización (64 ceros en la primera)';
COMMENT ON COLUMN agent_ledger.row_fingerprint IS
    'E2a: SHA-256 de previous_fingerprint y el canon JSONB de la fila';

CREATE TABLE agent_ledger_heads (
    organization_id INTEGER PRIMARY KEY REFERENCES organizations(id),
    last_position BIGINT NOT NULL,
    last_fingerprint CHAR(64) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT ck_agent_ledger_heads_fingerprint CHECK (last_fingerprint ~ '^[0-9a-f]{64}$')
);
COMMENT ON TABLE agent_ledger_heads IS
    'E2a: último eslabón del registro de agentes por organización; serializa las inserciones y queda cerrada para la aplicación';
REVOKE ALL ON agent_ledger_heads FROM PUBLIC;
"""

FUNCTIONS_AND_TRIGGERS = """
CREATE FUNCTION aq_agent_ledger_canon(r agent_ledger) RETURNS jsonb LANGUAGE sql IMMUTABLE
    SET search_path = public, pg_temp AS $$
    SELECT jsonb_build_object(
        'organization_id', r.organization_id,
        'chain_position', r.chain_position,
        'execution_id', r.execution_id,
        'event_type', r.event_type,
        'user_id', r.user_id,
        'service_account_id', r.service_account_id,
        'question_sha256', r.question_sha256,
        'tool_name', r.tool_name,
        'tool_version', r.tool_version,
        'idempotency_key', r.idempotency_key,
        'input_sha256', r.input_sha256,
        'output_sha256', r.output_sha256,
        'is_error', r.is_error,
        'model_profile', r.model_profile,
        'rules_version', r.rules_version,
        'model_version_id', r.model_version_id,
        'approval', r.approval,
        'detail', r.detail,
        'created_at', to_char(r.created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"')
    )
$$;
COMMENT ON FUNCTION aq_agent_ledger_canon(agent_ledger) IS
    'E2a: representación JSONB canónica de una fila de agent_ledger (sin id ni huellas)';

CREATE FUNCTION aq_agent_ledger_fingerprint(r agent_ledger) RETURNS text LANGUAGE sql IMMUTABLE
    SET search_path = public, pg_temp AS $$
    SELECT encode(
        sha256(convert_to(r.previous_fingerprint || '|' || aq_agent_ledger_canon(r)::text, 'UTF8')),
        'hex'
    )
$$;
COMMENT ON FUNCTION aq_agent_ledger_fingerprint(agent_ledger) IS
    'E2a: SHA-256 de una fila de agent_ledger enlazada con la anterior de su organización';

CREATE FUNCTION agent_ledger_chain() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
DECLARE
    head agent_ledger_heads;
BEGIN
    INSERT INTO agent_ledger_heads (organization_id, last_position, last_fingerprint, updated_at)
    VALUES (NEW.organization_id, 0, repeat('0', 64), clock_timestamp())
    ON CONFLICT (organization_id) DO NOTHING;

    SELECT * INTO STRICT head
      FROM agent_ledger_heads
     WHERE organization_id = NEW.organization_id
       FOR UPDATE;

    NEW.chain_position := head.last_position + 1;
    NEW.previous_fingerprint := head.last_fingerprint;
    NEW.created_at := clock_timestamp();
    NEW.row_fingerprint := aq_agent_ledger_fingerprint(NEW);

    UPDATE agent_ledger_heads
       SET last_position = NEW.chain_position,
           last_fingerprint = NEW.row_fingerprint,
           updated_at = NEW.created_at
     WHERE organization_id = NEW.organization_id;

    RETURN NEW;
END $$;
COMMENT ON FUNCTION agent_ledger_chain() IS
    'E2a: serializa por organización y calcula chain_position, created_at y huellas en agent_ledger';
REVOKE ALL ON FUNCTION agent_ledger_chain() FROM PUBLIC, aquality_rls, aquality_system;

CREATE TRIGGER tr_agent_ledger_chain BEFORE INSERT ON agent_ledger
    FOR EACH ROW EXECUTE FUNCTION agent_ledger_chain();

CREATE FUNCTION agent_ledger_immutable() RETURNS trigger LANGUAGE plpgsql
    SET search_path = public, pg_temp AS $$
BEGIN
    RAISE EXCEPTION 'registro_agente_inmutable: el registro de agentes no se modifica ni se borra (%)' , TG_OP
        USING ERRCODE = 'check_violation';
END $$;
COMMENT ON FUNCTION agent_ledger_immutable() IS
    'E2a: rechaza UPDATE, DELETE y TRUNCATE sobre agent_ledger, incluso para el dueño de la tabla';

CREATE TRIGGER tr_agent_ledger_immutable BEFORE UPDATE OR DELETE ON agent_ledger
    FOR EACH ROW EXECUTE FUNCTION agent_ledger_immutable();
CREATE TRIGGER tr_agent_ledger_no_truncate BEFORE TRUNCATE ON agent_ledger
    FOR EACH STATEMENT EXECUTE FUNCTION agent_ledger_immutable();

CREATE FUNCTION agent_ledger_heads_immutable() RETURNS trigger LANGUAGE plpgsql
    SET search_path = public, pg_temp AS $$
BEGIN
    RAISE EXCEPTION 'registro_agente_cabeza_inmutable: la cabeza del registro de agentes no se borra (%)', TG_OP
        USING ERRCODE = 'check_violation';
END $$;
COMMENT ON FUNCTION agent_ledger_heads_immutable() IS
    'E2a: rechaza DELETE y TRUNCATE sobre agent_ledger_heads, incluso para el dueño de la tabla';

CREATE TRIGGER tr_agent_ledger_heads_no_delete BEFORE DELETE ON agent_ledger_heads
    FOR EACH ROW EXECUTE FUNCTION agent_ledger_heads_immutable();
CREATE TRIGGER tr_agent_ledger_heads_no_truncate BEFORE TRUNCATE ON agent_ledger_heads
    FOR EACH STATEMENT EXECUTE FUNCTION agent_ledger_heads_immutable();

CREATE FUNCTION aq_agent_ledger_heads() RETURNS TABLE (
    organization_id integer,
    last_position bigint,
    last_fingerprint text,
    updated_at timestamptz
) LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT h.organization_id, h.last_position, h.last_fingerprint::text, h.updated_at
      FROM agent_ledger_heads h
     ORDER BY h.organization_id
$$;
COMMENT ON FUNCTION aq_agent_ledger_heads() IS
    'E2a: lectura controlada de las cabezas de agent_ledger para verificación en modo sistema';
REVOKE ALL ON FUNCTION aq_agent_ledger_heads() FROM PUBLIC, aquality_rls, aquality_system;
GRANT EXECUTE ON FUNCTION aq_agent_ledger_heads() TO aquality_system;
"""

RELAX_PERMISSIONS_CHECKS = """
ALTER TABLE aq_rls_permissions
    DROP CONSTRAINT aq_rls_permissions_permissions_check,
    DROP CONSTRAINT aq_rls_permissions_system_permissions_check,
    ADD CONSTRAINT aq_rls_permissions_permissions_check
        CHECK (permissions <@ ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']),
    ADD CONSTRAINT aq_rls_permissions_system_permissions_check
        CHECK (system_permissions <@ ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']);
"""

RESTORE_PERMISSIONS_CHECKS = """
ALTER TABLE aq_rls_permissions
    DROP CONSTRAINT aq_rls_permissions_permissions_check,
    DROP CONSTRAINT aq_rls_permissions_system_permissions_check,
    ADD CONSTRAINT aq_rls_permissions_permissions_check
        CHECK (cardinality(permissions) > 0 AND permissions <@ ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']),
    ADD CONSTRAINT aq_rls_permissions_system_permissions_check
        CHECK (cardinality(system_permissions) > 0 AND system_permissions <@ ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']);
"""

GRANT_RLS = """
CREATE OR REPLACE FUNCTION public.aq_grant_rls() RETURNS void LANGUAGE plpgsql
    SET search_path = public, pg_temp AS $$
DECLARE
    r record;
    listed aq_rls_permissions;
    has_entry boolean;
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
            has_entry := FOUND;
            EXECUTE format('REVOKE ALL ON %I FROM aquality_rls, aquality_system', r.relname);
            IF NOT has_entry THEN
                EXECUTE format('GRANT %s ON %I TO aquality_rls', everything, r.relname);
                EXECUTE format('GRANT %s ON %I TO aquality_system', everything, r.relname);
            ELSE
                IF cardinality(listed.permissions) > 0 THEN
                    EXECUTE format('GRANT %s ON %I TO aquality_rls',
                                   array_to_string(listed.permissions, ', '), r.relname);
                END IF;
                IF cardinality(listed.system_permissions) > 0 THEN
                    EXECUTE format('GRANT %s ON %I TO aquality_system',
                                   array_to_string(listed.system_permissions, ', '), r.relname);
                END IF;
            END IF;
        END IF;
    END LOOP;
    GRANT SELECT ON spatial_ref_sys TO aquality_rls, aquality_system;
    -- Record of the installations from before F9
    IF to_regclass('public.migraciones_sql') IS NOT NULL THEN
        REVOKE ALL ON migraciones_sql FROM aquality_rls, aquality_system;
    END IF;

    REVOKE ALL ON FUNCTION aq_single_org(), aq_visible_networks(), aq_restricted_user(),
        aq_taken_network_codes(text), aq_fill_organization(), access_logs_chain(), aq_verify_access_logs(),
        agent_ledger_chain(), aq_agent_ledger_heads(),
        aq_ensure_month_partition(text, date), aq_retain_partitions(text, integer),
        aq_default_partition_rows(text), aq_analyze_network_model() FROM PUBLIC, aquality_rls, aquality_system;
    GRANT EXECUTE ON FUNCTION aq_single_org(), aq_visible_networks(), aq_restricted_user(),
        aq_taken_network_codes(text), aq_analyze_network_model() TO aquality_rls, aquality_system;
    GRANT EXECUTE ON FUNCTION aq_verify_access_logs(), aq_agent_ledger_heads(),
        aq_ensure_month_partition(text, date), aq_retain_partitions(text, integer),
        aq_default_partition_rows(text) TO aquality_system;

    -- Temporary tables of the COPY loads (api.core.bulk_copy)
    EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC', current_database());
    EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO aquality_rls, aquality_system', current_database());
END $$;
COMMENT ON FUNCTION aq_grant_rls() IS
    'E0c2 y E2a: permisos de aquality_rls y aquality_system (idempotente; la llama el init en cada arranque)';
"""

ACCESS = """
INSERT INTO aq_rls_permissions (table_name, permissions, system_permissions, reason) VALUES
    ('agent_ledger', ARRAY['SELECT', 'INSERT'], ARRAY['SELECT', 'INSERT'],
     'El registro encadenado de agentes es de solo inserción; no se modifica ni se borra (E2a)'),
    ('agent_ledger_heads', ARRAY[]::text[], ARRAY[]::text[],
     'La cabeza del registro de agentes queda cerrada para la aplicación; solo la escribe el disparador (E2a)');

GRANT SELECT, INSERT ON agent_ledger TO aquality_rls, aquality_system;
GRANT USAGE, SELECT, UPDATE ON SEQUENCE agent_ledger_id_seq TO aquality_rls;
GRANT USAGE, SELECT ON SEQUENCE agent_ledger_id_seq TO aquality_system;
REVOKE ALL ON agent_ledger_heads FROM PUBLIC, aquality_rls, aquality_system;

ALTER TABLE agent_ledger ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_isolation ON agent_ledger TO aquality_rls
    USING (organization_id = (SELECT aq_current_org()))
    WITH CHECK (organization_id = (SELECT aq_current_org()));
CREATE POLICY aq_system ON agent_ledger TO aquality_system USING (true) WITH CHECK (true);

ALTER TABLE agent_ledger_heads ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_isolation ON agent_ledger_heads TO aquality_rls
    USING (false)
    WITH CHECK (false);
CREATE POLICY aq_system ON agent_ledger_heads TO aquality_system USING (true) WITH CHECK (true);
"""


def _app_role_migration() -> Any:
    """The migration ``0025a_app_role``, to restore ``aq_grant_rls()`` verbatim on downgrade."""
    scripts: Any = op.get_context().script
    return scripts.get_revision("0025a_app_role").module


def upgrade() -> None:
    op.execute(TABLES)
    op.execute(FUNCTIONS_AND_TRIGGERS)
    op.execute(RELAX_PERMISSIONS_CHECKS)
    op.execute(GRANT_RLS)
    op.execute(ACCESS)


def downgrade() -> None:
    op.execute("""
        DELETE FROM aq_rls_permissions WHERE table_name IN ('agent_ledger', 'agent_ledger_heads');
        DROP FUNCTION aq_agent_ledger_heads();
        DROP TRIGGER tr_agent_ledger_heads_no_truncate ON agent_ledger_heads;
        DROP TRIGGER tr_agent_ledger_heads_no_delete ON agent_ledger_heads;
        DROP FUNCTION agent_ledger_heads_immutable();
        DROP TRIGGER tr_agent_ledger_no_truncate ON agent_ledger;
        DROP TRIGGER tr_agent_ledger_immutable ON agent_ledger;
        DROP FUNCTION agent_ledger_immutable();
        DROP TRIGGER tr_agent_ledger_chain ON agent_ledger;
        DROP FUNCTION agent_ledger_chain();
        DROP FUNCTION aq_agent_ledger_fingerprint(agent_ledger);
        DROP FUNCTION aq_agent_ledger_canon(agent_ledger);
        DROP TABLE agent_ledger_heads;
        DROP TABLE agent_ledger;
    """)
    op.execute(RESTORE_PERMISSIONS_CHECKS)
    op.execute(_app_role_migration().GRANT_RLS)
