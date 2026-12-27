# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0a: each row of ``access_logs`` carries the fingerprint of the previous one.

- ``chain_position`` (1, 2, 3… with no gaps), ``previous_fingerprint`` and ``row_fingerprint`` (SHA-256 in
  hexadecimal). The first row links to 64 zeros. The database computes them on insert and ignores
  whatever the client sends.
- ``user_id`` is not in the fingerprint: deleting the user sets it to NULL (``0021``). ``username`` is.
- ``aq_access_log_head`` has a single row with the last position and its fingerprint. Locking it puts the
  inserts in line, so two rows never link to the same one; and since it says how far the chain goes,
  deleting the last rows is also detected.
- ``aq_verify_access_logs()`` returns the rows where the chain breaks (none = it matches).
- Existing rows are chained by ``id``. The fingerprints prove nothing about changes made before this
  revision.

The chain detects changes; it does not prevent them. Whoever owns the database can recompute it whole:
only a copy of the head kept elsewhere (the manifest of each backup has one) reveals that.

``downgrade()`` drops the columns: the original fingerprints are LOST. Upgrading again computes them over
the rows as they are at that moment, so a change made in between goes unnoticed.
"""

from __future__ import annotations

from alembic import op

revision = "0022_chained_access_log"
down_revision = "0021_immutable_access_log"
branch_labels = None
depends_on = None

COLUMNS = """
ALTER TABLE access_logs
    ADD COLUMN chain_position BIGINT,
    ADD COLUMN previous_fingerprint CHAR(64),
    ADD COLUMN row_fingerprint CHAR(64);

CREATE FUNCTION aq_access_log_fingerprint(a access_logs) RETURNS text LANGUAGE sql STABLE
    SET search_path = public, pg_temp AS $$
    SELECT encode(sha256(convert_to(
        a.previous_fingerprint || '|' || jsonb_build_object(
            'chain_position', a.chain_position,
            'id', a.id,
            'logged_at', to_char(a.logged_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
            'username', a.username,
            'ip', a.ip,
            'action', a.action,
            'succeeded', a.succeeded,
            'resource', a.resource,
            'detail', a.detail,
            'organization_id', a.organization_id
        )::text, 'UTF8')), 'hex')
$$;
COMMENT ON FUNCTION aq_access_log_fingerprint(access_logs) IS
    'E0a: SHA-256 de una fila de access_logs enlazada con la anterior (sin user_id)';

CREATE TABLE aq_access_log_head (
    is_head BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (is_head),
    last_position BIGINT NOT NULL,
    last_fingerprint CHAR(64) NOT NULL
);
COMMENT ON TABLE aq_access_log_head IS
    'E0a: última posición y huella del registro de accesos; una sola fila, que también ordena las escrituras';
REVOKE ALL ON aq_access_log_head FROM PUBLIC;
"""

# The immutability trigger is off only inside the transaction of this migration
BACKFILL = """
ALTER TABLE access_logs DISABLE TRIGGER tr_access_logs_immutable;
DO $$
DECLARE
    a access_logs;
    previous text := repeat('0', 64);
    n bigint := 0;
BEGIN
    FOR a IN SELECT * FROM access_logs ORDER BY id LOOP
        n := n + 1;
        a.chain_position := n;
        a.previous_fingerprint := previous;
        previous := aq_access_log_fingerprint(a);
        UPDATE access_logs
           SET chain_position = n, previous_fingerprint = a.previous_fingerprint, row_fingerprint = previous
         WHERE id = a.id;
    END LOOP;
    INSERT INTO aq_access_log_head (last_position, last_fingerprint) VALUES (n, previous);
END $$;
ALTER TABLE access_logs ENABLE TRIGGER tr_access_logs_immutable;

ALTER TABLE access_logs
    ALTER COLUMN chain_position SET NOT NULL,
    ALTER COLUMN previous_fingerprint SET NOT NULL,
    ALTER COLUMN row_fingerprint SET NOT NULL;
CREATE UNIQUE INDEX uq_access_logs_chain_position ON access_logs (chain_position);
COMMENT ON COLUMN access_logs.chain_position IS 'E0a: lugar de la fila en la cadena, sin saltos';
COMMENT ON COLUMN access_logs.previous_fingerprint IS 'E0a: huella de la fila anterior (64 ceros en la primera)';
COMMENT ON COLUMN access_logs.row_fingerprint IS 'E0a: SHA-256 de la huella anterior y los datos de la fila';
"""

# SECURITY DEFINER: the application role has no permission on the head, and the previous row may belong to
# another organization. By name, it runs after `aq_fill_organization`, which sets organization_id.
CHAIN = """
CREATE FUNCTION access_logs_chain() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
DECLARE
    head aq_access_log_head;
BEGIN
    SELECT * INTO STRICT head FROM aq_access_log_head FOR UPDATE;
    NEW.chain_position := head.last_position + 1;
    NEW.previous_fingerprint := head.last_fingerprint;
    NEW.row_fingerprint := aq_access_log_fingerprint(NEW);
    UPDATE aq_access_log_head SET last_position = NEW.chain_position, last_fingerprint = NEW.row_fingerprint;
    RETURN NEW;
END $$;
COMMENT ON FUNCTION access_logs_chain() IS 'E0a: enlaza cada fila nueva de access_logs con la anterior';
CREATE TRIGGER tr_access_logs_chain BEFORE INSERT ON access_logs
    FOR EACH ROW EXECUTE FUNCTION access_logs_chain();

CREATE FUNCTION aq_verify_access_logs() RETURNS TABLE (chain_position bigint, id bigint, problem text)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    WITH linked AS (
        SELECT a.chain_position AS place, a.id AS log_id, a.previous_fingerprint AS link,
               a.row_fingerprint AS stored, aq_access_log_fingerprint(a) AS computed,
               COALESCE(lag(a.chain_position) OVER w, 0) AS before_place,
               COALESCE(lag(a.row_fingerprint) OVER w, repeat('0', 64)) AS before_fingerprint
          FROM access_logs a WINDOW w AS (ORDER BY a.chain_position)
    ), last_row AS (
        SELECT COALESCE(max(place), 0) AS place,
               COALESCE((SELECT l.stored FROM linked l ORDER BY l.place DESC LIMIT 1), repeat('0', 64)) AS fingerprint
          FROM linked
    ), problems AS (
        SELECT place, log_id, CASE
                   WHEN place <> before_place + 1 THEN 'faltan filas antes de esta'
                   WHEN stored <> computed THEN 'la fila no coincide con su huella'
                   WHEN link <> before_fingerprint THEN 'no enlaza con la fila anterior'
               END AS problem
          FROM linked
        UNION ALL
        SELECT l.place, NULL, CASE
                   WHEN h.last_position IS NULL THEN 'falta el registro de la última posición'
                   WHEN h.last_position > l.place THEN format('faltan filas al final: la última debía ser la %s',
                                                              h.last_position)
                   WHEN h.last_position <> l.place OR h.last_fingerprint <> l.fingerprint
                       THEN 'la última fila no es la que se registró'
               END
          FROM last_row l LEFT JOIN aq_access_log_head h ON TRUE
    )
    SELECT p.place, p.log_id, p.problem FROM problems p WHERE p.problem IS NOT NULL ORDER BY p.place, p.log_id
$$;
REVOKE ALL ON FUNCTION aq_verify_access_logs() FROM PUBLIC;
COMMENT ON FUNCTION aq_verify_access_logs() IS
    'E0a: filas donde se rompe la cadena de access_logs; ninguna fila = la cadena coincide';
"""


def upgrade() -> None:
    op.execute(COLUMNS)
    op.execute(BACKFILL)
    op.execute(CHAIN)


def downgrade() -> None:
    op.execute("""
        DROP FUNCTION aq_verify_access_logs();
        DROP TRIGGER tr_access_logs_chain ON access_logs;
        DROP FUNCTION access_logs_chain();
        DROP TABLE aq_access_log_head;
        DROP FUNCTION aq_access_log_fingerprint(access_logs);
        DROP INDEX uq_access_logs_chain_position;
        ALTER TABLE access_logs
            DROP COLUMN row_fingerprint, DROP COLUMN previous_fingerprint, DROP COLUMN chain_position;
    """)
