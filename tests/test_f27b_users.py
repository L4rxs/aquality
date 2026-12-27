# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F27b · users, profiles and endorsement (priority 2).

- D-F11-11: an admin creates users with a role and an initial password; the user changes it on their first
  sign-in and, meanwhile, the API only lets them change it;
- D-F11-13: deactivating and reactivating users and profiles keeps documents and log; a deactivated one does
  not get in (user) or does not sign or endorse (profile);
- D-F11-12: the endorsement is revoked with a reason; new audit opinions say "reglas sin aval profesional"
  again; the signed ones do not change. A profile that is deactivated or whose certificate expired stops
  endorsing;
- the log records the attempt to validate oneself and the reason of each failed signature;
- the signed report says "reporte".

Fictitious data; random passwords per process (none in the repository).
"""

from __future__ import annotations

import secrets

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.services import signature
from tests.f27_signature_util import ENG_PASSWORD, auth, create_user, pdf_text, token
from tests.test_audit import _audit, isolated_audit  # noqa: F401
from tests.test_f27_endorsement import ENDORSEMENT, _endorse, without_endorsements  # noqa: F401
from tests.test_f27_signature import _sign, _validate, pending_opinion, signer  # noqa: F401

USERS = "/api/v1/users"
PROFILE = "/api/v1/professional-profile"
PREFIX = "f27b_prueba_"


def _password() -> str:
    return f"Temp-{secrets.token_urlsafe(16)}"


@pytest.fixture
def clean_users(db):
    """Deletes the fictitious users of this test (without signed documents) before and after."""

    def clean() -> None:
        db.rollback()
        db.execute(
            text("""
            DELETE FROM users WHERE username LIKE :p
              AND id NOT IN (SELECT user_id FROM professional_profiles)
        """),
            {"p": PREFIX + "%"},
        )
        db.commit()

    clean()
    yield
    clean()


def _create(client, tok, username, role="operador", password=None, email=None):
    return client.post(
        USERS,
        headers=auth(tok),
        json={
            "username": username,
            "email": email or f"{username}@prueba.invalid",
            "full_name": "Persona Ficticia de Pruebas",
            "role": role,
            "password": password or _password(),
        },
    )


def _login(client, username, password):
    """Login through the API; it deletes the cookies so each request only uses the token it is given."""
    r = client.post("/api/v1/auth/login", data={"username": username, "password": password})
    client.cookies.clear()
    return r


def _latest(db, action):
    return (
        db.execute(
            text("SELECT succeeded, detail, resource FROM access_logs WHERE action = :a ORDER BY id DESC LIMIT 1"),
            {"a": action},
        )
        .mappings()
        .first()
    )


class TestCreateUsers:
    def test_create_change_initial_password_and_access_log(self, client, admin_token, clean_users, db):
        key = _password()
        r = _create(client, admin_token, PREFIX + "ana", role="ingeniero", password=key)
        assert r.status_code == 201, r.text
        u = r.json()
        assert u["role"] == "ingeniero" and u["is_active"] is True and u["must_change_password"] is True
        assert "hashed_password" not in u

        b = _latest(db, "usuario_creado")
        assert b["succeeded"] is True and b["detail"]["usuario_id"] == u["id"]
        assert key not in str(b["detail"])

        # First sign-in: they can enter, but only see their profile and change the password.
        login = _login(client, PREFIX + "ana", key)
        assert login.status_code == 200, login.text
        assert login.json()["user_info"]["must_change_password"] is True
        tok = login.json()["access_token"]
        me = client.get("/api/v1/auth/me", headers=auth(tok))
        assert me.status_code == 200 and me.json()["must_change_password"] is True
        locked = client.get(PROFILE, headers=auth(tok))
        assert locked.status_code == 403
        assert locked.headers.get("X-Must-Change-Password") == "1"

        equal = client.post(
            "/api/v1/auth/change-password", headers=auth(tok), json={"current_password": key, "new_password": key}
        )
        assert equal.status_code == 400
        new_item = _password()
        ok = client.post(
            "/api/v1/auth/change-password", headers=auth(tok), json={"current_password": key, "new_password": new_item}
        )
        assert ok.status_code == 200, ok.text
        assert client.get(PROFILE, headers=auth(tok)).status_code == 200
        assert client.get("/api/v1/auth/me", headers=auth(tok)).json()["must_change_password"] is False

    def test_validations_and_only_admin(self, client, admin_token, clean_users, db):
        assert _create(client, admin_token, PREFIX + "dup").status_code == 201
        assert _create(client, admin_token, PREFIX + "dup").status_code == 409
        assert _create(client, admin_token, PREFIX + "otro", email=f"{PREFIX}dup@prueba.invalid").status_code == 409
        assert _create(client, admin_token, "X").status_code == 422
        assert _create(client, admin_token, PREFIX + "corta", password="corta-123").status_code == 422
        assert _create(client, admin_token, PREFIX + "rol", role="superusuario").status_code == 422
        assert _latest(db, "usuario_creado")["succeeded"] is False

        create_user(PREFIX + "ing", "ingeniero", ENG_PASSWORD)
        t_ing = token(PREFIX + "ing")
        assert client.get(USERS, headers=auth(t_ing)).status_code == 403
        assert _create(client, t_ing, PREFIX + "x").status_code == 403

        items = client.get(USERS, headers=auth(admin_token))
        assert items.status_code == 200
        assert set(items.json()["roles"]) == {"admin", "gerencia", "ingeniero", "operador"}
        assert any(x["username"] == PREFIX + "dup" for x in items.json()["users"])


class TestDeactivateUsers:
    def test_deactivating_closes_sessions_and_reactivating(self, client, admin_token, clean_users, db):
        key = _password()
        uid = _create(client, admin_token, PREFIX + "bea", password=key).json()["id"]
        db.execute(text("UPDATE users SET must_change_password = FALSE WHERE id = :i"), {"i": uid})
        db.commit()
        tok = _login(client, PREFIX + "bea", key).json()["access_token"]
        assert client.get("/api/v1/auth/me", headers=auth(tok)).status_code == 200

        r = client.post(f"{USERS}/{uid}/activation", headers=auth(admin_token), json={"is_active": False})
        assert r.status_code == 200, r.text
        assert r.json()["is_active"] is False and r.json()["deactivated_at"]
        assert client.get("/api/v1/auth/me", headers=auth(tok)).status_code == 401
        assert _login(client, PREFIX + "bea", key).status_code == 401
        assert _latest(db, "usuario_desactivado")["detail"]["usuario_id"] == uid
        # Nothing was deleted: the user is still in the database
        assert db.execute(text("SELECT count(*) FROM users WHERE id = :i"), {"i": uid}).scalar() == 1
        again = client.post(f"{USERS}/{uid}/activation", headers=auth(admin_token), json={"is_active": False})
        assert again.status_code == 409

        r = client.post(f"{USERS}/{uid}/activation", headers=auth(admin_token), json={"is_active": True})
        assert r.status_code == 200 and r.json()["is_active"] is True and r.json()["deactivated_at"] is None
        assert _login(client, PREFIX + "bea", key).status_code == 200
        assert _latest(db, "usuario_reactivado")["succeeded"] is True

    def test_nobody_deactivates_themselves(self, client, admin_token, db):
        me = client.get("/api/v1/auth/me", headers=auth(admin_token)).json()["id"]
        r = client.post(f"{USERS}/{me}/activation", headers=auth(admin_token), json={"is_active": False})
        assert r.status_code == 403
        b = _latest(db, "usuario_desactivado")
        assert b["succeeded"] is False and "propia cuenta" in b["detail"]["motivo"]

    def test_resetting_the_password_forces_changing_it(self, client, admin_token, clean_users):
        uid = _create(client, admin_token, PREFIX + "caro").json()["id"]
        temporary = _password()
        r = client.post(f"{USERS}/{uid}/password", headers=auth(admin_token), json={"password": temporary})
        assert r.status_code == 200 and r.json()["must_change_password"] is True
        assert _login(client, PREFIX + "caro", temporary).status_code == 200


class TestProfilesAndAccessLog:
    def test_self_validation_is_logged(self, client, signer, db):  # noqa: F811
        # The ingeniero cannot validate (not an admin); an admin with their own profile does not validate themselves
        # either.
        adm_id = signer["admin_id"]
        r = client.put(
            PROFILE,
            headers=auth(signer["admin_token"]),
            data={**_data("PRUEBA-AUTO-FICT")},
            files=_files(),
        )
        assert r.status_code == 200, r.text
        own = r.json()["id"]
        v = client.post(f"{PROFILE}/{own}/validation", headers=auth(signer["admin_token"]), json={"approve": True})
        assert v.status_code == 403
        b = _latest(db, "perfil_profesional_validacion_rechazada")
        assert b["succeeded"] is False and b["detail"]["perfil_id"] == own
        assert "propio perfil" in b["detail"]["motivo"]
        db.execute(text("DELETE FROM professional_profiles WHERE user_id = :u"), {"u": adm_id})
        db.commit()

    def test_failed_signature_records_the_reason(self, client, signer, pending_opinion, db):  # noqa: F811
        _validate(client, signer)
        r = _sign(client, signer["token"], pending_opinion["doc_id"], password="clave-equivocada-ficticia")
        assert r.status_code == 403
        b = _latest(db, "documento_firma_fallida")
        assert b["succeeded"] is False and "Contraseña incorrecta" in b["detail"]["motivo"]

    def test_deactivating_the_profile_prevents_signing_and_reactivating(self, client, signer, pending_opinion, db):  # noqa: F811
        _validate(client, signer)
        url = f"{PROFILE}/{signer['profile_id']}/activation"
        assert client.post(url, headers=auth(signer["admin_token"]), json={"is_active": False}).status_code == 422
        assert (
            client.post(url, headers=auth(signer["token"]), json={"is_active": False, "reason": "x" * 6}).status_code
            == 403
        )
        r = client.post(
            url,
            headers=auth(signer["admin_token"]),
            json={"is_active": False, "reason": "Retiro de la empresa (ficticio)"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["is_active"] is False and r.json()["can_sign"] is False
        f = _sign(client, signer["token"], pending_opinion["doc_id"])
        assert f.status_code == 403 and "desactivado" in f.json()["detail"]
        assert _latest(db, "perfil_profesional_desactivado")["detail"]["perfil_id"] == signer["profile_id"]

        r = client.post(url, headers=auth(signer["admin_token"]), json={"is_active": True})
        assert r.status_code == 200 and r.json()["is_active"] is True and r.json()["can_sign"] is True
        assert _sign(client, signer["token"], pending_opinion["doc_id"]).status_code == 200


def _data(license_number):
    from tests.f27_signature_util import profile_data

    return profile_data(license_number)


def _files():
    from tests.f27_signature_util import profile_files

    return profile_files()


class TestRevokeEndorsement:
    def test_revoke_with_a_reason_and_opinions(
        self,
        client,
        admin_token,
        signer,  # noqa: F811
        without_endorsements,  # noqa: F811
        pending_opinion,  # noqa: F811
        db,
    ):
        _validate(client, signer)
        v = client.get(ENDORSEMENT, headers=auth(signer["token"])).json()["rules_version"]
        endorsement = _endorse(client, signer["token"], v).json()["endorsement"]
        assert endorsement["is_endorsed"] is True

        # An audit opinion signed with the endorsement
        res = _audit(client, admin_token, pending_opinion["pid"])
        signed = _sign(client, signer["token"], res["signature"]["document_id"])
        assert signed.status_code == 200, signed.text
        sha_before = signed.json()["pdf_sha256"] if "pdf_sha256" in signed.json() else None
        pdf_before = client.get(f"/api/v1/signatures/{res['signature']['document_id']}/pdf", headers=auth(admin_token))

        # Another ingeniero cannot revoke it; not without a reason either
        create_user(PREFIX + "otro_ing", "ingeniero", ENG_PASSWORD)
        url = f"{ENDORSEMENT}/{endorsement['endorsement_id']}/revoke"
        assert (
            client.post(
                url,
                headers=auth(token(PREFIX + "otro_ing")),
                json={"reason": "No me parece", "password": ENG_PASSWORD},
            ).status_code
            == 403
        )
        assert (
            client.post(url, headers=auth(signer["token"]), json={"reason": "x", "password": ENG_PASSWORD}).status_code
            == 422
        )
        r = client.post(
            url,
            headers=auth(signer["token"]),
            json={"reason": "Revisión de la regla del art. 71", "password": ENG_PASSWORD},
        )
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["endorsement"]["is_endorsed"] is False
        assert d["history"][0]["revoked_at"] and d["history"][0]["endorses"] is False
        assert (
            client.post(url, headers=auth(admin_token), json={"reason": "Otra vez", "password": "da igual"}).status_code
            == 409
        )
        b = _latest(db, "reglas_aval_revocado")
        assert b["succeeded"] is False and b["detail"]["estado_http"] == 409

        # The revocation is immutable
        for sql in ("UPDATE endorsement_revocations SET reason = 'cambiado'", "DELETE FROM endorsement_revocations"):
            with pytest.raises(DBAPIError, match="revocacion_inmutable"):
                db.execute(text(sql))
            db.rollback()

        # The signed audit opinion does not change: same PDF and same endorsement inside what was signed
        pdf_after = client.get(f"/api/v1/signatures/{res['signature']['document_id']}/pdf", headers=auth(admin_token))
        assert pdf_after.content == pdf_before.content
        assert pdf_after.headers["X-Content-SHA256"] == pdf_before.headers["X-Content-SHA256"]
        det = client.get(f"/api/v1/signatures/{res['signature']['document_id']}", headers=auth(admin_token)).json()
        assert det["rule_endorsement"]["is_endorsed"] is True
        del sha_before

        # A new audit opinion says "reglas sin aval profesional" again
        new_item = _audit(client, admin_token, pending_opinion["pid"])
        pdf = client.get(f"/api/v1/signatures/{new_item['signature']['document_id']}/pdf", headers=auth(admin_token))
        assert "REGLAS SIN AVAL PROFESIONAL" in pdf_text(pdf.content)
        _clear_revocations(db)

    def test_deactivated_or_expired_profile_stops_endorsing(self, client, signer, without_endorsements, db):  # noqa: F811
        _validate(client, signer)
        v = client.get(ENDORSEMENT, headers=auth(signer["token"])).json()["rules_version"]
        assert _endorse(client, signer["token"], v).json()["endorsement"]["is_endorsed"] is True
        url = f"{PROFILE}/{signer['profile_id']}/activation"
        client.post(url, headers=auth(signer["admin_token"]), json={"is_active": False, "reason": "Prueba ficticia"})
        d = client.get(ENDORSEMENT, headers=auth(signer["token"])).json()
        assert (
            d["endorsement"]["is_endorsed"] is False and d["history"][0]["not_endorsing_reason"] == "perfil desactivado"
        )
        client.post(url, headers=auth(signer["admin_token"]), json={"is_active": True})
        assert client.get(ENDORSEMENT, headers=auth(signer["token"])).json()["endorsement"]["is_endorsed"] is True

        db.execute(
            text("UPDATE professional_profiles SET certificate_expires_on = CURRENT_DATE - 1 WHERE id = :i"),
            {"i": signer["profile_id"]},
        )
        db.commit()
        d = client.get(ENDORSEMENT, headers=auth(signer["token"])).json()
        assert d["endorsement"]["is_endorsed"] is False
        assert d["history"][0]["not_endorsing_reason"] == "certificado de vigencia vencido"


def _clear_revocations(db) -> None:
    db.rollback()
    db.execute(text("ALTER TABLE endorsement_revocations DISABLE TRIGGER tr_endorsement_revocations_immutable"))
    db.execute(text("DELETE FROM endorsement_revocations"))
    db.execute(text("ALTER TABLE endorsement_revocations ENABLE TRIGGER tr_endorsement_revocations_immutable"))
    db.commit()


class TestReportSaysReport:
    def test_statement_and_signed_pdf_of_the_report(self, client, signer, db, tmp_path, monkeypatch):  # noqa: F811
        assert "del reporte" in signature.statement("reporte_regulatorio")
        assert "del dictamen" in signature.statement("dictamen_auditoria")
        assert signature.statement("dictamen_auditoria") == signature.STATEMENT  # the audit opinions do not change

        from api.tasks import report_tasks

        monkeypatch.setenv("REPORTES_DIR", str(tmp_path / "rep"))
        monkeypatch.setenv("AUDIT_DIR", str(tmp_path / "aud"))
        r = report_tasks.generate_weekly_pdf.run("cerete")
        doc = signature.reference_items(db, "reporte_regulatorio", r["reporte_id"])
        _validate(client, signer)
        f = _sign(client, signer["token"], doc["id"])
        assert f.status_code == 200, f.text
        assert "del reporte" in f.json()["statement"]
        pdf = client.get(f"/api/v1/signatures/{doc['id']}/pdf", headers=auth(signer["token"]))
        text_value = pdf_text(pdf.content)
        assert "responsabilidad técnica del reporte" in text_value
        assert "del dictamen" not in text_value
