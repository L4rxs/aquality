"""
Week 1 — Block 3: python-jose -> PyJWT and passlib -> bcrypt directly.

The LEGACY_* artefacts were generated with the earlier stack (passlib 1.7.4 + bcrypt 3.2.2 and python-jose 3.3.0)
to show that the hashes and tokens already issued are still valid after the migration.
"""

from datetime import timedelta

import jwt as pyjwt
import pytest
from fastapi import HTTPException
from sqlalchemy import text

from api.core import security
from api.core.security import create_access_token, decode_token, hash_password, verify_password

LEGACY_PASSLIB_HASH = "$2b$12$SszLivMpxVdW/bcFkHCAbu1e50YnUbz6OUhWwoB6lK5HEoxtLvz3O"
LEGACY_PASSWORD = "ClaveLegacy2025!"

LEGACY_JOSE_SECRET = "clave-legacy-jose"
LEGACY_JOSE_TOKEN = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJzdWIiOiJ1c3VhcmlvX2xlZ2FjeSIsInJvbF9pZCI6MSwiZXhwIjo0MTAyNDQ0ODAwLCJpYXQiOjE3NjcyMjU2MDB9."
    "b0murbKpaOdQmLPCn49YCqmY-iwpEyN66cIWweiWGH4"
)


class TestBcrypt:
    def test_new_hash_format_bcrypt_cost12(self):
        h = hash_password("OtraClave123!")
        assert h.startswith("$2b$12$") and len(h) == 60

    def test_verifies_right_and_wrong(self):
        h = hash_password("OtraClave123!")
        assert verify_password("OtraClave123!", h) is True
        assert verify_password("otraclave123!", h) is False

    def test_hash_generated_by_passlib_is_still_valid(self):
        assert verify_password(LEGACY_PASSWORD, LEGACY_PASSLIB_HASH) is True
        assert verify_password("incorrecta", LEGACY_PASSLIB_HASH) is False

    def test_invalid_or_empty_hash_does_not_raise(self):
        assert verify_password("x", "no-es-un-hash") is False
        assert verify_password("x", "") is False

    def test_password_over_72_bytes_is_compatible(self):
        """bcrypt usa 72 bytes; passlib truncaba. No debe lanzar ValueError."""
        long_one = "a" * 100
        h = hash_password(long_one)
        assert verify_password(long_one, h) is True
        assert verify_password("a" * 72, h) is True


class TestPyJWT:
    def test_token_roundtrip(self):
        tok = create_access_token({"sub": "ana", "role_id": 3})
        payload = decode_token(tok)
        assert payload["sub"] == "ana" and payload["role_id"] == 3
        assert "exp" in payload and "iat" in payload

    def test_token_is_standard_hs256(self):
        tok = create_access_token({"sub": "ana"})
        assert pyjwt.get_unverified_header(tok)["alg"] == "HS256"
        assert pyjwt.decode(tok, security.SECRET_KEY, algorithms=["HS256"])["sub"] == "ana"

    def test_expired_token_401(self):
        tok = create_access_token({"sub": "ana"}, expires_delta=timedelta(seconds=-5))
        with pytest.raises(HTTPException) as e:
            decode_token(tok)
        assert e.value.status_code == 401

    def test_tampered_token_401(self):
        tok = create_access_token({"sub": "ana"})
        header, payload_text, signature = tok.split(".")
        with pytest.raises(HTTPException) as e:
            decode_token(f"{header}.{payload_text}.{signature[:-2]}xx")
        assert e.value.status_code == 401

    def test_none_algorithm_rejected(self):
        tok = pyjwt.encode({"sub": "ana"}, key=None, algorithm="none")
        with pytest.raises(HTTPException):
            decode_token(tok)

    def test_token_issued_by_python_jose_is_still_valid(self, monkeypatch):
        monkeypatch.setattr(security, "SECRET_KEY", LEGACY_JOSE_SECRET)
        payload = decode_token(LEGACY_JOSE_TOKEN)
        assert payload["sub"] == "usuario_legacy" and payload["rol_id"] == 1


class TestLoginEndToEnd:
    @pytest.fixture
    def legacy_user(self, db):
        db.execute(
            text("""
            INSERT INTO users (role_id, username, email, hashed_password, is_active)
            VALUES (1, 'usuario_legacy_s1', 'legacy_s1@test.local', :h, TRUE)
            ON CONFLICT (username) DO UPDATE SET hashed_password = EXCLUDED.hashed_password
        """),
            {"h": LEGACY_PASSLIB_HASH},
        )
        db.commit()
        yield "usuario_legacy_s1"
        db.execute(text("DELETE FROM users WHERE username = 'usuario_legacy_s1'"))
        db.commit()

    def test_login_with_a_passlib_hash_and_token_use(self, client, legacy_user):
        res = client.post("/api/v1/auth/login", data={"username": legacy_user, "password": LEGACY_PASSWORD})
        assert res.status_code == 200, res.text
        token = res.json()["access_token"]
        client.cookies.clear()
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["username"] == legacy_user

    def test_login_wrong_password_401(self, client, legacy_user):
        res = client.post("/api/v1/auth/login", data={"username": legacy_user, "password": "mala"})
        assert res.status_code == 401

    def test_protected_route_without_token_401(self, client):
        assert client.get("/api/v1/auth/me").status_code == 401
