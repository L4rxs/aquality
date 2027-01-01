# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E3a: assistant sessions, questions and pending approvals (ADR 0021).

Four tables, the smallest model that keeps the rules of the ADR:

- ``assistant_settings``: days an organization keeps the text (30 to 365). Without a row, 90.
- ``assistant_sessions``: a personal session and its secret ``fingerprint_key``. The fingerprints that go into
  ``agent_ledger`` are calculated with that key: when the session is deleted nobody can check whether a phrase matches.
- ``assistant_messages``: one row per question, with its answer. The ``id`` **is** the execution identifier that
  ``agent_ledger`` stores, so a question cannot have two executions nor two answers. An answer without its question
  would not make sense, which is why they are not two rows.
- ``assistant_approvals``: tool calls that wait for a person. The arguments live here because they can be deleted.

**Personal:** ``aq_isolation`` asks for the organization *and* the user. Somebody else of the same organization, whatever
their role, sees zero rows; a service account (without a user) neither.

**A decision does not change, but the text can be deleted.** ``assistant_approvals_guard`` rejects any ``UPDATE`` of a
decision already taken, or of what was going to be approved. It does not reject ``DELETE``: the lasting evidence of the
decision is the event ``aprobacion`` or ``rechazo`` of ``agent_ledger``, immutable and with fingerprints only. So
the person's text is erased and the fact that they decided is not.

``downgrade()`` drops the four tables. What is lost: sessions, questions, answers and approvals. ``agent_ledger`` stays
untouched, except for the comment of ``question_sha256``.
"""

from __future__ import annotations

from alembic import op

revision = "0031_assistant"
down_revision = "0030_agent_ledger"
branch_labels = None
depends_on = None

TABLES = """
CREATE TABLE assistant_settings (
    organization_id INTEGER PRIMARY KEY REFERENCES organizations(id),
    retention_days INTEGER NOT NULL DEFAULT 90,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_assistant_settings_retention CHECK (retention_days BETWEEN 30 AND 365)
);
COMMENT ON TABLE assistant_settings IS
    'E3a: días que cada organización conserva las sesiones del asistente; sin fila, 90 (ADR 0021)';

CREATE TABLE assistant_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id INTEGER NOT NULL REFERENCES organizations(id),
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    fingerprint_key BYTEA NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_assistant_sessions_key CHECK (octet_length(fingerprint_key) = 32)
);
CREATE INDEX idx_assistant_sessions_owner ON assistant_sessions (organization_id, user_id, created_at DESC);
CREATE INDEX idx_assistant_sessions_created_at ON assistant_sessions (created_at);
COMMENT ON TABLE assistant_sessions IS
    'E3a: sesión personal del asistente; se borra a pedido de su dueño o al vencer el plazo de la organización';
COMMENT ON COLUMN assistant_sessions.fingerprint_key IS
    'E3a: clave secreta de las huellas que van a agent_ledger; se borra junto con el texto';

CREATE TABLE assistant_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES assistant_sessions(id) ON DELETE CASCADE,
    organization_id INTEGER NOT NULL REFERENCES organizations(id),
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'en_cola',
    reason TEXT,
    question TEXT NOT NULL,
    answer TEXT,
    verified_figures JSONB NOT NULL DEFAULT '[]'::jsonb,
    sources JSONB NOT NULL DEFAULT '[]'::jsonb,
    model_profile TEXT,
    resume_state JSONB,
    task_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    CONSTRAINT ck_assistant_messages_status CHECK (
        status IN ('en_cola', 'en_curso', 'espera_aprobacion', 'respondida', 'bloqueada', 'fallida')
    ),
    CONSTRAINT ck_assistant_messages_answer CHECK ((status = 'respondida') = (answer IS NOT NULL)),
    CONSTRAINT ck_assistant_messages_reason CHECK ((status IN ('bloqueada', 'fallida')) = (reason IS NOT NULL)),
    CONSTRAINT ck_assistant_messages_completed CHECK (
        (status IN ('respondida', 'bloqueada', 'fallida')) = (completed_at IS NOT NULL)
    )
);
CREATE INDEX idx_assistant_messages_session ON assistant_messages (session_id, created_at);
CREATE INDEX idx_assistant_messages_task ON assistant_messages (task_id);
CREATE UNIQUE INDEX uq_assistant_messages_open ON assistant_messages (session_id)
    WHERE status IN ('en_cola', 'en_curso', 'espera_aprobacion');
COMMENT ON TABLE assistant_messages IS
    'E3a: una pregunta y su respuesta; su id es el execution_id de agent_ledger';
COMMENT ON COLUMN assistant_messages.reason IS
    'E3a: código del motivo de un bloqueo o una falla; nunca texto de la pregunta ni de la respuesta';
COMMENT ON COLUMN assistant_messages.verified_figures IS
    'E3a: cifras de la respuesta que el verificador encontró, con la herramienta y el campo de donde salen';
COMMENT ON COLUMN assistant_messages.sources IS
    'E3a: procedencia (provenance) de cada herramienta usada en la respuesta';
COMMENT ON COLUMN assistant_messages.resume_state IS
    'E3a: conversación guardada mientras se espera una aprobación; se vacía al terminar';

CREATE TABLE assistant_approvals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id UUID NOT NULL REFERENCES assistant_messages(id) ON DELETE CASCADE,
    organization_id INTEGER NOT NULL REFERENCES organizations(id),
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tool_call_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    arguments JSONB NOT NULL,
    input_sha256 CHAR(64) NOT NULL,
    context_sha256 CHAR(64) NOT NULL,
    status TEXT NOT NULL DEFAULT 'pendiente',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL DEFAULT now() + interval '24 hours',
    decided_at TIMESTAMPTZ,
    used_at TIMESTAMPTZ,
    CONSTRAINT uq_assistant_approvals_call UNIQUE (message_id, tool_call_id),
    CONSTRAINT ck_assistant_approvals_status CHECK (status IN ('pendiente', 'aprobada', 'rechazada', 'vencida')),
    CONSTRAINT ck_assistant_approvals_decided CHECK ((status = 'pendiente') = (decided_at IS NULL)),
    CONSTRAINT ck_assistant_approvals_used CHECK (used_at IS NULL OR status = 'aprobada'),
    CONSTRAINT ck_assistant_approvals_expiry CHECK (expires_at <= created_at + interval '24 hours'),
    CONSTRAINT ck_assistant_approvals_fingerprints CHECK (
        input_sha256 ~ '^[0-9a-f]{64}$' AND context_sha256 ~ '^[0-9a-f]{64}$'
    )
);
COMMENT ON TABLE assistant_approvals IS
    'E3a: llamadas que esperan la decisión de una persona; la prueba permanente queda en agent_ledger';
COMMENT ON COLUMN assistant_approvals.context_sha256 IS
    'E3a: huella del modelo hidráulico y de las reglas al pedir la aprobación; si cambian, la aprobación vence';
COMMENT ON COLUMN assistant_approvals.used_at IS
    'E3a: momento en que se ejecutó; una aprobación sirve una sola vez';

COMMENT ON COLUMN agent_ledger.question_sha256 IS
    'E3a: HMAC-SHA-256 de la pregunta con la clave de su sesión, que se borra con el texto; nunca el texto libre. '
    'Antes de E3a la sal era execution_id';
"""

GUARD = """
CREATE FUNCTION assistant_approvals_guard() RETURNS trigger LANGUAGE plpgsql
    SET search_path = public, pg_temp AS $$
BEGIN
    IF (NEW.id, NEW.message_id, NEW.organization_id, NEW.user_id, NEW.tool_call_id, NEW.tool_name, NEW.arguments,
        NEW.input_sha256, NEW.context_sha256, NEW.created_at, NEW.expires_at)
       IS DISTINCT FROM
       (OLD.id, OLD.message_id, OLD.organization_id, OLD.user_id, OLD.tool_call_id, OLD.tool_name, OLD.arguments,
        OLD.input_sha256, OLD.context_sha256, OLD.created_at, OLD.expires_at) THEN
        RAISE EXCEPTION 'aprobacion_inmutable: lo que se va a aprobar no se modifica'
            USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.status <> 'pendiente'
       AND ((NEW.status, NEW.decided_at) IS DISTINCT FROM (OLD.status, OLD.decided_at) OR OLD.used_at IS NOT NULL) THEN
        RAISE EXCEPTION 'aprobacion_inmutable: una decisión ya tomada no se cambia'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
COMMENT ON FUNCTION assistant_approvals_guard() IS
    'E3a: una decisión tomada no cambia ni se usa dos veces; borrar la fila con su sesión sí se permite';
CREATE TRIGGER tr_assistant_approvals_guard BEFORE UPDATE ON assistant_approvals
    FOR EACH ROW EXECUTE FUNCTION assistant_approvals_guard();
"""

ACCESS = """
INSERT INTO aq_rls_permissions (table_name, permissions, system_permissions, reason) VALUES
    ('assistant_settings', ARRAY['SELECT', 'INSERT', 'UPDATE'], ARRAY['SELECT'],
     'El plazo de conservación se cambia, no se borra (E3a)'),
    ('assistant_sessions', ARRAY['SELECT', 'INSERT', 'DELETE'], ARRAY['SELECT', 'DELETE'],
     'Una sesión del asistente no se modifica: se borra completa, a pedido o por vencimiento (E3a)'),
    ('assistant_messages', ARRAY['SELECT', 'INSERT', 'UPDATE'], ARRAY['SELECT', 'UPDATE'],
     'Una pregunta se borra solo con su sesión (E3a)'),
    ('assistant_approvals', ARRAY['SELECT', 'INSERT', 'UPDATE'], ARRAY['SELECT', 'UPDATE'],
     'Una aprobación se borra solo con su sesión (E3a)');

GRANT SELECT, INSERT, UPDATE ON assistant_settings TO aquality_rls;
GRANT SELECT ON assistant_settings TO aquality_system;
GRANT SELECT, INSERT, DELETE ON assistant_sessions TO aquality_rls;
GRANT SELECT, DELETE ON assistant_sessions TO aquality_system;
GRANT SELECT, INSERT, UPDATE ON assistant_messages, assistant_approvals TO aquality_rls;
GRANT SELECT, UPDATE ON assistant_messages, assistant_approvals TO aquality_system;

ALTER TABLE assistant_settings ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_isolation ON assistant_settings TO aquality_rls
    USING (organization_id = (SELECT aq_current_org()))
    WITH CHECK (organization_id = (SELECT aq_current_org()));
CREATE POLICY aq_system ON assistant_settings TO aquality_system USING (true) WITH CHECK (true);
"""

# A row also hangs from a parent the person can see: a foreign key alone does not go through RLS
PERSONAL = """
ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_isolation ON {table} TO aquality_rls
    USING (organization_id = (SELECT aq_current_org()) AND user_id = (SELECT aq_current_user()))
    WITH CHECK (organization_id = (SELECT aq_current_org()) AND user_id = (SELECT aq_current_user()){parent});
CREATE POLICY aq_system ON {table} TO aquality_system USING (true) WITH CHECK (true);
"""


def upgrade() -> None:
    op.execute(TABLES)
    op.execute(GUARD)
    op.execute(ACCESS)
    for table, parent in (
        ("assistant_sessions", ""),
        ("assistant_messages", " AND session_id IN (SELECT s.id FROM assistant_sessions s)"),
        ("assistant_approvals", " AND message_id IN (SELECT m.id FROM assistant_messages m)"),
    ):
        op.execute(PERSONAL.format(table=table, parent=parent))


def downgrade() -> None:
    op.execute("""
        DELETE FROM aq_rls_permissions WHERE table_name IN
            ('assistant_settings', 'assistant_sessions', 'assistant_messages', 'assistant_approvals');
        DROP TABLE assistant_approvals;
        DROP FUNCTION assistant_approvals_guard();
        DROP TABLE assistant_messages;
        DROP TABLE assistant_sessions;
        DROP TABLE assistant_settings;
        COMMENT ON COLUMN agent_ledger.question_sha256 IS
            'E2a: huella SHA-256 de la pregunta con sal de ejecución; nunca el texto libre';
    """)
