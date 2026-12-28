# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""What only the owner of the database can do with ``access_logs`` (E0a). For tests, never for the product."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text

from tests.owner_db import owner_session


@contextmanager
def without_guards(db) -> Iterator[None]:
    """Turns the triggers of ``access_logs`` off inside the current transaction."""
    db.execute(text("ALTER TABLE access_logs DISABLE TRIGGER USER"))
    yield
    db.execute(text("ALTER TABLE access_logs ENABLE TRIGGER USER"))


def rechain(db) -> None:
    """Recomputes the whole chain over the rows there are. Call it inside ``without_guards``."""
    db.execute(
        text("""
        DO $$
        DECLARE
            a access_logs;
            previous text := repeat('0', 64);
            n bigint := 0;
        BEGIN
            UPDATE access_logs SET chain_position = -chain_position;  -- frees the unique positions
            FOR a IN SELECT * FROM access_logs ORDER BY chain_position DESC LOOP
                n := n + 1;
                a.chain_position := n;
                a.previous_fingerprint := previous;
                previous := aq_access_log_fingerprint(a);
                UPDATE access_logs
                   SET chain_position = n, previous_fingerprint = a.previous_fingerprint, row_fingerprint = previous
                 WHERE id = a.id;
            END LOOP;
            UPDATE aq_access_log_head SET last_position = n, last_fingerprint = previous;
        END $$
        """)
    )


def delete_organization_logs(organization_id: int) -> None:
    """Deletes the log of a fictitious organization, so the test can delete the organization too."""
    with owner_session() as db, without_guards(db):
        db.execute(text("DELETE FROM access_logs WHERE organization_id = :o"), {"o": organization_id})
        rechain(db)
