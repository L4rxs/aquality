"""
Authentication helpers for the tests (F2).

Since F2 an access token is only valid if it carries the `sid` of a live session in
Redis, so the tests no longer sign loose tokens with create_access_token: they open a real
session with issue_tokens().
"""

from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.security import issue_tokens

# Password of the test admin created by the `admin_token` fixture (tests/conftest.py)
ADMIN_PASSWORD = "SecureTestPass75!"


def tokens_for(username: str) -> dict:
    """Opens a session for an existing user and returns its tokens."""
    with SessionLocal() as db:
        row = db.execute(
            text("SELECT id, username, email, role_id FROM users WHERE username = :u"), {"u": username}
        ).fetchone()
    assert row is not None, f"El usuario de prueba '{username}' no existe"
    return issue_tokens({"id": row.id, "username": row.username, "email": row.email, "role_id": row.role_id})


def token_for(username: str) -> str:
    """Access token (Bearer) of a new session of the user."""
    return tokens_for(username)["access_token"]
