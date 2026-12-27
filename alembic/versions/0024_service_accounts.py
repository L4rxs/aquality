# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0c: service accounts, so other systems connect without a person's session.

- ``service_accounts``: one row per key of an organization. Only the SHA-256 of the key is stored; the
  key (``aqs_…``) is shown once, when it is created. ``scopes`` keeps its values in Spanish (ADR 0018).
- A key is never deleted nor reactivated: triggers let ``last_used_at`` change and the revocation be
  written once, also for the owner of the tables.
- RLS by organization, and ``SELECT, INSERT, UPDATE`` for ``aquality_rls`` (no ``DELETE``). The lookup by
  fingerprint happens before the organization is known, in system mode, like the login.

``downgrade()`` drops the table: every key is LOST and the systems that use them stop connecting. The
access log keeps who created and revoked each one.
"""

from __future__ import annotations

from alembic import op

revision = "0024_service_accounts"
down_revision = "0023_recorded_order"
branch_labels = None
depends_on = None

TABLE = """
CREATE TABLE service_accounts (
    id SERIAL PRIMARY KEY,
    organization_id INTEGER NOT NULL REFERENCES organizations(id),
    name VARCHAR(100) NOT NULL,
    scopes TEXT[] NOT NULL,
    token_sha256 CHAR(64) NOT NULL,
    token_prefix VARCHAR(12) NOT NULL,
    created_by INTEGER NOT NULL REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    revoked_by INTEGER REFERENCES users(id),
    revocation_reason TEXT,
    last_used_at TIMESTAMPTZ,
    CONSTRAINT uq_service_accounts_token_sha256 UNIQUE (token_sha256),
    CONSTRAINT ck_service_accounts_name CHECK (length(btrim(name)) >= 3),
    CONSTRAINT ck_service_accounts_scopes CHECK (
        cardinality(scopes) > 0
        AND scopes <@ ARRAY['telemetria:escribir', 'herramientas:leer', 'herramientas:calcular']::text[]
    ),
    CONSTRAINT ck_service_accounts_token_sha256 CHECK (token_sha256 ~ '^[0-9a-f]{64}$'),
    -- coalesce: with a NULL reason, length(NULL) >= 5 is NULL and the check would pass
    CONSTRAINT ck_service_accounts_revocation CHECK (
        (revoked_at IS NULL AND revoked_by IS NULL AND revocation_reason IS NULL)
        OR (revoked_at IS NOT NULL AND revoked_by IS NOT NULL
            AND coalesce(length(btrim(revocation_reason)), 0) >= 5)
    )
);
CREATE UNIQUE INDEX uq_service_accounts_name ON service_accounts (organization_id, lower(btrim(name)))
    WHERE revoked_at IS NULL;
COMMENT ON TABLE service_accounts IS
    'E0c: claves con las que otros sistemas se conectan a una organización; se revocan, no se borran';
COMMENT ON COLUMN service_accounts.token_sha256 IS 'E0c: huella de la clave; la clave no se guarda';
COMMENT ON COLUMN service_accounts.token_prefix IS 'E0c: primeros caracteres de la clave, para reconocerla';
COMMENT ON COLUMN service_accounts.last_used_at IS 'E0c: último uso, anotado como máximo una vez por minuto';

CREATE TRIGGER aq_fill_organization BEFORE INSERT ON service_accounts
    FOR EACH ROW EXECUTE FUNCTION aq_fill_organization('created_by', 'users', 'org');
"""

GUARD = """
CREATE FUNCTION service_accounts_guard() RETURNS trigger LANGUAGE plpgsql
    SET search_path = public, pg_temp AS $$
DECLARE
    revocation CONSTANT text[] := ARRAY['revoked_at', 'revoked_by', 'revocation_reason'];
BEGIN
    IF TG_OP <> 'UPDATE' THEN
        RAISE EXCEPTION 'cuenta_servicio_protegida: una cuenta de servicio no se borra; se revoca'
            USING ERRCODE = 'check_violation';
    END IF;
    IF to_jsonb(NEW) - 'last_used_at' - revocation <> to_jsonb(OLD) - 'last_used_at' - revocation THEN
        RAISE EXCEPTION 'cuenta_servicio_protegida: de una cuenta de servicio solo cambian el último uso y la revocación'
            USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.revoked_at IS NOT NULL
       AND (NEW.revoked_at, NEW.revoked_by, NEW.revocation_reason)
           IS DISTINCT FROM (OLD.revoked_at, OLD.revoked_by, OLD.revocation_reason) THEN
        RAISE EXCEPTION 'cuenta_servicio_protegida: la cuenta de servicio % ya está revocada', OLD.id
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
COMMENT ON FUNCTION service_accounts_guard() IS
    'E0c: una cuenta de servicio no se borra, no se reactiva y no cambia de clave ni de alcances';
CREATE TRIGGER tr_service_accounts_guard BEFORE UPDATE OR DELETE ON service_accounts
    FOR EACH ROW EXECUTE FUNCTION service_accounts_guard();
CREATE TRIGGER tr_service_accounts_no_truncate BEFORE TRUNCATE ON service_accounts
    FOR EACH STATEMENT EXECUTE FUNCTION service_accounts_guard();
"""

ACCESS = """
INSERT INTO aq_rls_permissions (table_name, permissions, reason) VALUES
    ('service_accounts', ARRAY['SELECT', 'INSERT', 'UPDATE'], 'Una cuenta de servicio se revoca, no se borra (E0c)');
GRANT SELECT, INSERT, UPDATE ON service_accounts TO aquality_rls;
GRANT USAGE, SELECT, UPDATE ON SEQUENCE service_accounts_id_seq TO aquality_rls;
ALTER TABLE service_accounts ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_isolation ON service_accounts TO aquality_rls
    USING (organization_id = (SELECT aq_current_org()));
"""


def upgrade() -> None:
    op.execute(TABLE)
    op.execute(GUARD)
    op.execute(ACCESS)


def downgrade() -> None:
    op.execute("""
        DELETE FROM aq_rls_permissions WHERE table_name = 'service_accounts';
        DROP TABLE service_accounts;
        DROP FUNCTION service_accounts_guard();
    """)
