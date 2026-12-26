"""
Ayudas de autenticación para los tests (F2).

Desde F2 un token de acceso solo vale si lleva el `sid` de una sesión viva en
Redis, así que los tests ya no firman tokens sueltos con create_access_token:
abren una sesión real con emitir_tokens().
"""

from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.security import emitir_tokens


def tokens_para(username: str) -> dict:
    """Abre una sesión para un usuario existente y devuelve sus tokens."""
    with SessionLocal() as db:
        row = db.execute(
            text("SELECT id, username, email, role_id AS rol_id FROM users WHERE username = :u"), {"u": username}
        ).fetchone()
    assert row is not None, f"El usuario de prueba '{username}' no existe"
    return emitir_tokens({"id": row.id, "username": row.username, "email": row.email, "rol_id": row.rol_id})


def token_para(username: str) -> str:
    """Token de acceso (Bearer) de una sesión nueva del usuario."""
    return tokens_para(username)["access_token"]
