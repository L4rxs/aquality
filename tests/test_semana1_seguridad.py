"""
Semana 1 — Bloque 3: python-jose -> PyJWT y passlib -> bcrypt directo.

Los artefactos LEGACY_* se generaron con la pila anterior
(passlib 1.7.4 + bcrypt 3.2.2 y python-jose 3.3.0) para demostrar que los
hashes y tokens ya emitidos siguen siendo válidos tras la migración.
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
    def test_hash_nuevo_formato_bcrypt_cost12(self):
        h = hash_password("OtraClave123!")
        assert h.startswith("$2b$12$") and len(h) == 60

    def test_verifica_correcta_e_incorrecta(self):
        h = hash_password("OtraClave123!")
        assert verify_password("OtraClave123!", h) is True
        assert verify_password("otraclave123!", h) is False

    def test_hash_generado_por_passlib_sigue_valido(self):
        assert verify_password(LEGACY_PASSWORD, LEGACY_PASSLIB_HASH) is True
        assert verify_password("incorrecta", LEGACY_PASSLIB_HASH) is False

    def test_hash_invalido_o_vacio_no_lanza(self):
        assert verify_password("x", "no-es-un-hash") is False
        assert verify_password("x", "") is False

    def test_password_mayor_72_bytes_compatible(self):
        """bcrypt usa 72 bytes; passlib truncaba. No debe lanzar ValueError."""
        larga = "a" * 100
        h = hash_password(larga)
        assert verify_password(larga, h) is True
        assert verify_password("a" * 72, h) is True


class TestPyJWT:
    def test_token_roundtrip(self):
        tok = create_access_token({"sub": "ana", "rol_id": 3})
        payload = decode_token(tok)
        assert payload["sub"] == "ana" and payload["rol_id"] == 3
        assert "exp" in payload and "iat" in payload

    def test_token_es_hs256_estandar(self):
        tok = create_access_token({"sub": "ana"})
        assert pyjwt.get_unverified_header(tok)["alg"] == "HS256"
        assert pyjwt.decode(tok, security.SECRET_KEY, algorithms=["HS256"])["sub"] == "ana"

    def test_token_expirado_401(self):
        tok = create_access_token({"sub": "ana"}, expires_delta=timedelta(seconds=-5))
        with pytest.raises(HTTPException) as e:
            decode_token(tok)
        assert e.value.status_code == 401

    def test_token_manipulado_401(self):
        tok = create_access_token({"sub": "ana"})
        cab, carga, firma = tok.split(".")
        with pytest.raises(HTTPException) as e:
            decode_token(f"{cab}.{carga}.{firma[:-2]}xx")
        assert e.value.status_code == 401

    def test_algoritmo_none_rechazado(self):
        tok = pyjwt.encode({"sub": "ana"}, key=None, algorithm="none")
        with pytest.raises(HTTPException):
            decode_token(tok)

    def test_token_emitido_por_python_jose_sigue_valido(self, monkeypatch):
        monkeypatch.setattr(security, "SECRET_KEY", LEGACY_JOSE_SECRET)
        payload = decode_token(LEGACY_JOSE_TOKEN)
        assert payload["sub"] == "usuario_legacy" and payload["rol_id"] == 1


class TestLoginEndToEnd:
    @pytest.fixture
    def usuario_legacy(self, db):
        db.execute(text("""
            INSERT INTO usuarios (rol_id, username, email, hashed_password, activo)
            VALUES (1, 'usuario_legacy_s1', 'legacy_s1@test.local', :h, TRUE)
            ON CONFLICT (username) DO UPDATE SET hashed_password = EXCLUDED.hashed_password
        """), {"h": LEGACY_PASSLIB_HASH})
        db.commit()
        yield "usuario_legacy_s1"
        db.execute(text("DELETE FROM usuarios WHERE username = 'usuario_legacy_s1'"))
        db.commit()

    def test_login_con_hash_passlib_y_uso_del_token(self, client, usuario_legacy):
        res = client.post("/api/v1/auth/login",
                          data={"username": usuario_legacy, "password": LEGACY_PASSWORD})
        assert res.status_code == 200, res.text
        token = res.json()["access_token"]
        client.cookies.clear()
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["username"] == usuario_legacy

    def test_login_password_incorrecta_401(self, client, usuario_legacy):
        res = client.post("/api/v1/auth/login",
                          data={"username": usuario_legacy, "password": "mala"})
        assert res.status_code == 401

    def test_ruta_protegida_sin_token_401(self, client):
        assert client.get("/api/v1/auth/me").status_code == 401
