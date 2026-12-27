# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0a: approving a calibration or an order and revoking an endorsement ask for the password again."""

from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.security import hash_password
from api.core.sessions import redis_client
from tests.auth_util import token_for

LOCKED = "Demasiados intentos con contraseña incorrecta: espere 15 minutos"
WRONG = "clave-errada-ficticia"


@pytest.fixture
def engineer(client):
    name, password = f"e0a_{uuid.uuid4().hex[:8]}", uuid.uuid4().hex
    with SessionLocal() as s:
        uid = s.execute(
            text("""
            INSERT INTO users (username, email, hashed_password, full_name, role_id, is_active, organization_id)
            SELECT :u, :e, :h, 'Persona Ficticia E0a', r.id, TRUE, 1 FROM roles r WHERE r.name = 'ingeniero'
            RETURNING id
        """),
            {"u": name, "e": f"{name}@prueba.invalid", "h": hash_password(password)},
        ).scalar_one()
        order = s.execute(
            text("""
            INSERT INTO scada_commands (valve_id, requested_status, status, user_id, network_id)
            VALUES ('E0A-V1', 'closed', 'simulacion_exitosa', :u, 1) RETURNING id
        """),
            {"u": uid},
        ).scalar_one()
        s.commit()
    yield {
        "id": uid,
        "name": name,
        "password": password,
        "headers": {"Authorization": f"Bearer {token_for(name)}"},
        "order": order,
    }
    redis_client().delete(f"aq:firma:fallos:{uid}")
    with SessionLocal() as s:
        s.execute(text("DELETE FROM scada_commands WHERE user_id = :u"), {"u": uid})
        s.execute(text("DELETE FROM endorsement_revocations WHERE revoked_by = :u"), {"u": uid})
        s.execute(text("DELETE FROM users WHERE id = :u"), {"u": uid})
        s.commit()


@pytest.fixture
def endorsement(engineer):
    """An endorsement by the fictitious engineer, written straight in the database."""
    with SessionLocal() as s:
        profile = s.execute(
            text("""
            INSERT INTO professional_profiles (user_id, full_name, profession, license_number, license_issued_on,
                                               consented_at, purpose_version)
            VALUES (:u, 'Persona Ficticia E0a', 'Ingeniería civil', :m, '2020-01-01', NOW(), 'v1') RETURNING id
        """),
            {"u": engineer["id"], "m": f"PRUEBA-{engineer['name'][-8:]}-FICT"},
        ).scalar_one()
        eid = s.execute(
            text("""
            INSERT INTO rule_endorsements (rules_version, rules, engineer_id, profile_id, engineer, statement)
            VALUES (:v, '[]', :u, :p, '{"nombre": "Persona Ficticia E0a", "matricula": "PRUEBA"}', 'Declaro') RETURNING id
        """),
            {"v": f"R-{engineer['name']}", "u": engineer["id"], "p": profile},
        ).scalar_one()
        s.commit()
    yield eid
    with SessionLocal() as s:
        # Endorsements are immutable: the owner of the test database removes the fictitious one
        for table in ("endorsement_revocations", "rule_endorsements"):
            s.execute(text(f"ALTER TABLE {table} DISABLE TRIGGER USER"))
        s.execute(text("DELETE FROM endorsement_revocations WHERE endorsement_id = :e"), {"e": eid})
        s.execute(text("DELETE FROM rule_endorsements WHERE id = :e"), {"e": eid})
        for table in ("endorsement_revocations", "rule_endorsements"):
            s.execute(text(f"ALTER TABLE {table} ENABLE TRIGGER USER"))
        s.execute(text("DELETE FROM professional_profiles WHERE id = :p"), {"p": profile})
        s.commit()


CASES = {
    "calibration": ("calibracion_aprobada", "no se registró la aprobación de la calibración"),
    "order": ("telecontrol_aprobado", "no se registró la aprobación de la orden"),
    "endorsement": ("reglas_aval_revocado", "no se registró la revocación del aval"),
}


@pytest.fixture
def ask(client, engineer, endorsement):
    """Calls one of the three actions with a body."""
    urls = {
        "calibration": "/api/v1/calibrations/999999999/approve",
        "order": f"/api/v1/scada/control/commands/{engineer['order']}/approve",
        "endorsement": f"/api/v1/signatures/rules/endorsement/{endorsement}/revoke",
    }

    def _ask(case: str, password: str | None):
        body = {"reason": "Motivo ficticio"} if case == "endorsement" else {}
        return client.post(
            urls[case],
            headers=engineer["headers"],
            json=body | ({"password": password} if password is not None else {}),
        )

    return _ask


def _last_log(action: str, user_id: int):
    with SessionLocal() as s:
        return s.execute(
            text("""
            SELECT succeeded, detail FROM access_logs WHERE action = :a AND user_id = :u ORDER BY id DESC LIMIT 1
        """),
            {"a": action, "u": user_id},
        ).one()


@pytest.mark.parametrize("case", CASES)
def test_missing_wrong_and_locked(client, engineer, ask, case):
    action, message = CASES[case]
    for absent in (None, ""):
        r = ask(case, absent)
        assert r.status_code == 422 and r.json()["errors"][0]["field"] == "password", r.text
    for _ in range(4):
        r = ask(case, WRONG)
        assert r.status_code == 403 and r.json()["detail"] == f"Contraseña incorrecta: {message}", r.text
        assert WRONG not in r.text
    log = _last_log(action, engineer["id"])
    assert log.succeeded is False and log.detail["estado_http"] == 403 and WRONG not in json.dumps(log.detail)

    r = ask(case, WRONG)
    assert r.status_code == 429 and r.json()["detail"] == LOCKED
    log = _last_log(action, engineer["id"])
    assert log.succeeded is False and log.detail["estado_http"] == 429
    assert ask(case, engineer["password"]).status_code == 429, "con la clave correcta sigue bloqueado"

    # The session goes on and nothing was approved
    assert client.get("/api/v1/auth/me", headers=engineer["headers"]).status_code == 200
    with SessionLocal() as s:
        status = s.execute(text("SELECT status FROM scada_commands WHERE id = :i"), {"i": engineer["order"]}).scalar()
        assert status == "simulacion_exitosa"
        assert not s.execute(
            text("SELECT count(*) FROM endorsement_revocations WHERE revoked_by = :u"), {"u": engineer["id"]}
        ).scalar()


def test_the_failures_of_every_action_add_up(engineer, ask):
    for case in ("calibration", "calibration", "order", "endorsement"):
        assert ask(case, WRONG).status_code == 403
    assert ask("order", WRONG).status_code == 429
    assert ask("endorsement", engineer["password"]).status_code == 429


def test_the_right_password_approves_and_clears_the_failures(engineer, ask):
    key = f"aq:firma:fallos:{engineer['id']}"
    for _ in range(4):
        assert ask("order", WRONG).status_code == 403
    assert 0 < redis_client().ttl(key) <= 15 * 60
    r = ask("order", engineer["password"])
    assert r.status_code == 200, r.text
    assert redis_client().get(key) is None
    log = _last_log("telecontrol_aprobado", engineer["id"])
    assert log.succeeded is True and engineer["password"] not in json.dumps(log.detail)
    with SessionLocal() as s:
        row = s.execute(
            text("SELECT status, approved_by, recorded_at IS NOT NULL FROM scada_commands WHERE id = :i"),
            {"i": engineer["order"]},
        ).one()
    assert tuple(row) == ("orden_registrada", engineer["id"], True)
    # Repeating it does not even get to the password
    assert ask("order", WRONG).status_code == 400

    assert ask("endorsement", engineer["password"]).status_code == 200


def test_an_unknown_order_or_calibration_is_404(client, engineer, ask):
    r = client.post(
        "/api/v1/scada/control/commands/999999999/approve",
        headers=engineer["headers"],
        json={"password": engineer["password"]},
    )
    assert r.status_code == 404
    assert ask("calibration", engineer["password"]).status_code == 404
