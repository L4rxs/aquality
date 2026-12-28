# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
E0c: service accounts. Two organizations, each with its admin, its network and its key.

A key only opens the telemetry ingestion, only for its organization and only while it is valid; and it
does not stay anywhere: neither the database, nor the access log, nor the application log, nor a later
answer has it.
"""

from __future__ import annotations

import logging
import re
import secrets
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.core import rls
from api.core.database import SessionLocal, task_session
from api.core.security import ALL_ROLES, hash_password
from api.core.service_accounts import SCOPES, fingerprint
from api.core.sessions import SERVICE_MAX_FAILURES, redis_client
from tests.access_log_util import delete_organization_logs
from tests.auth_util import token_for
from tests.owner_db import owner_session, owner_sql, without_triggers
from tests.test_f02_access_security import PUBLIC_ROUTES, REFRESH_ROUTES, _api_routes, _concrete_path

ACCOUNTS = "/api/v1/service-accounts"
INGESTION = "/api/v1/telemetry/ingestion"
WRITE = "telemetria:escribir"
PASSWORD = secrets.token_urlsafe(24)
ORGS = ("e0c-a", "e0c-b")
NODE = "E0C-N1"


def _h(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _sql(sql: str, **params):
    with SessionLocal() as db:
        result = db.execute(text(sql), params)
        rows = result.mappings().all() if result.returns_rows else []
        db.commit()
        return [SimpleNamespace(**r) for r in rows]


def _clean() -> None:
    with SessionLocal() as db:
        left = db.execute(text("SELECT id FROM organizations WHERE code = ANY(:c)"), {"c": list(ORGS)}).scalars().all()
        for org in left:
            with without_triggers("service_accounts") as owner:  # its rows cannot be deleted by the product
                owner.execute(text("DELETE FROM service_accounts WHERE organization_id = :o"), {"o": org})
            for table in ("telemetry_raw", "nodes"):
                db.execute(
                    text(
                        f"DELETE FROM {table} WHERE network_id IN (SELECT id FROM networks WHERE organization_id = :o)"
                    ),  # noqa: S608
                    {"o": org},
                )
            delete_organization_logs(org)
            for table in ("networks", "users"):
                db.execute(text(f"DELETE FROM {table} WHERE organization_id = :o"), {"o": org})  # noqa: S608
            db.commit()
            owner_sql("DELETE FROM organizations WHERE id = :o", o=org)


@pytest.fixture(scope="module")
def orgs(client):
    """Two organizations with a user of each role and a network with one node."""
    _clean()
    made = {}
    for code in ORGS:
        org = owner_sql("INSERT INTO organizations (code, name) VALUES (:c, :c) RETURNING id", c=code)[0].id
        for role in ALL_ROLES:
            _sql(
                """INSERT INTO users (role_id, username, email, hashed_password, is_active, organization_id)
                   VALUES ((SELECT id FROM roles WHERE name = :r), :u, :u || '@prueba.invalid', :h, TRUE, :o)""",
                r=role, u=f"{code}-{role}", h=hash_password(PASSWORD), o=org,
            )  # fmt: skip
        network = _sql(
            "INSERT INTO networks (code, name, is_active, organization_id) VALUES (:c, :c, TRUE, :o) RETURNING id",
            c=code.replace("-", "_"), o=org,
        )[0].id  # fmt: skip
        _sql(
            "INSERT INTO nodes (id, network_id, type, geom) VALUES (:n, :r, 'junction', ST_SetSRID(ST_MakePoint(-75, 8), 4326))",
            n=NODE, r=network,
        )  # fmt: skip
        made[code[-1]] = SimpleNamespace(
            id=org,
            network=network,
            admin=token_for(f"{code}-admin"),
            engineer=token_for(f"{code}-ingeniero"),
        )
    yield SimpleNamespace(**made)
    _clean()


@pytest.fixture(autouse=True)
def clear_counters():
    cli = redis_client()
    for pattern in ("aq:servicio:*", "aq:firma:fallos:*"):
        for key in cli.scan_iter(pattern):
            cli.delete(key)


def _create(client, org, name=None, **body):
    data = {"name": name or f"SCADA {secrets.token_hex(4)}", "scopes": [WRITE], "password": PASSWORD, **body}
    return client.post(ACCOUNTS, json=data, headers=_h(org.admin))


def _account(client, org, **body):
    r = _create(client, org, **body)
    assert r.status_code == 201, r.text
    return SimpleNamespace(**r.json())


def _revoke(client, org, account_id, reason="Cambio de proveedor", password=PASSWORD):
    return client.post(
        f"{ACCOUNTS}/{account_id}/revocation", json={"reason": reason, "password": password}, headers=_h(org.admin)
    )


def _reading(network: int, value: float = 21.5) -> list[dict]:
    now = datetime.now(UTC).isoformat()
    return [{"network_id": network, "node_id": NODE, "timestamp": now, "sensor_type": "presion", "value": value}]


def _send(client, key: str, network: int, **kw):
    return client.post(INGESTION, json=_reading(network), headers=_h(key), **kw)


def _logs(org_id: int | None, action: str) -> list[SimpleNamespace]:
    return _sql(
        """SELECT user_id, succeeded, resource, detail FROM access_logs
            WHERE organization_id IS NOT DISTINCT FROM :o AND action = :a ORDER BY id""",
        o=org_id, a=action,
    )  # fmt: skip


# ─── Management ─────────────────────────────────────────────────────────────


def test_the_key_is_shown_once_and_only_its_fingerprint_is_stored(client, orgs):
    r = _create(client, orgs.a)
    assert r.status_code == 201, r.text
    assert r.headers["cache-control"] == "no-store"
    account = r.json()
    key = account["token"]
    assert re.fullmatch(r"aqs_[A-Za-z0-9_-]{43}", key)
    assert account["token_prefix"] == key[:12] and account["status"] == "vigente"

    listed = client.get(ACCOUNTS, headers=_h(orgs.a.admin))
    assert key not in listed.text and fingerprint(key) not in listed.text
    row = next(a for a in listed.json()["accounts"] if a["id"] == account["id"])
    assert "token" not in row and "token_sha256" not in row
    assert row["created_by"] == "e0c-a-admin"

    stored = _sql("SELECT * FROM service_accounts WHERE id = :i", i=account["id"])[0]
    assert stored.token_sha256 == fingerprint(key) and stored.organization_id == orgs.a.id
    assert key not in str(stored)


@pytest.mark.parametrize("role", ["gerencia", "ingeniero", "operador"])
def test_only_an_admin_manages_accounts(client, orgs, role):
    headers = _h(token_for(f"e0c-a-{role}"))
    body = {"name": "Prueba", "scopes": [WRITE], "password": PASSWORD}
    assert client.get(ACCOUNTS, headers=headers).status_code == 403
    assert client.post(ACCOUNTS, json=body, headers=headers).status_code == 403
    revocation = {"reason": "Ya no se usa", "password": PASSWORD}
    assert client.post(f"{ACCOUNTS}/1/revocation", json=revocation, headers=headers).status_code == 403


def test_creating_and_revoking_ask_for_the_password_again(client, orgs):
    wrong = _create(client, orgs.a, name="Sin contraseña", password="otra-clave")
    assert wrong.status_code == 403 and "Contraseña incorrecta" in wrong.json()["detail"]
    assert not _sql("SELECT 1 FROM service_accounts WHERE name = 'Sin contraseña'")
    account = _account(client, orgs.a)
    assert _revoke(client, orgs.a, account.id, password="otra-clave").status_code == 403
    assert _send(client, account.token, orgs.a.network).status_code == 200
    for _ in range(4):  # a right password started the count again
        last = _revoke(client, orgs.a, account.id, password="otra-clave")
    assert last.status_code == 429  # the fifth failure locks, also with the right password
    assert _create(client, orgs.a).status_code == 429


@pytest.mark.parametrize(
    "body",
    [
        {"scopes": []},
        {"scopes": ["todo"]},
        {"name": "  a  "},
        {"expires_at": "2020-01-01T00:00:00Z"},
        {"expires_at": "2099-01-01T00:00:00"},
    ],
)
def test_invalid_accounts_are_refused(client, orgs, body):
    assert _create(client, orgs.a, **body).status_code == 422


def test_the_name_is_free_again_after_revoking(client, orgs):
    account = _account(client, orgs.a, name="Planta norte")
    assert _create(client, orgs.a, name=" planta NORTE ").status_code == 409
    assert _create(client, orgs.b, name="Planta norte").status_code == 201  # another organization
    assert _revoke(client, orgs.a, account.id).status_code == 200
    assert _create(client, orgs.a, name="Planta norte").status_code == 201


def test_revoking_needs_a_reason_and_happens_once(client, orgs):
    account = _account(client, orgs.a)
    assert _revoke(client, orgs.a, account.id, reason="   x      ").status_code == 422
    done = _revoke(client, orgs.a, account.id)
    assert done.status_code == 200
    assert done.json()["status"] == "revocada" and done.json()["revocation_reason"] == "Cambio de proveedor"
    assert _revoke(client, orgs.a, account.id).status_code == 409
    assert _revoke(client, orgs.a, 2_000_000_000).status_code == 404


def test_each_action_is_in_the_chained_log(client, orgs):
    account = _account(client, orgs.a)
    client.get(ACCOUNTS, headers=_h(orgs.a.admin))
    _revoke(client, orgs.a, account.id)
    _create(client, orgs.a, password="otra-clave")
    created, revoked = _logs(orgs.a.id, "cuenta_servicio_creada"), _logs(orgs.a.id, "cuenta_servicio_revocada")
    assert created[-1].succeeded is False and created[-2].detail["cuenta_servicio_id"] == account.id
    assert revoked[-1].detail == {"cuenta_servicio_id": account.id, "motivo": "Cambio de proveedor"}
    assert _logs(orgs.a.id, "cuenta_servicio_listada")
    assert _sql("SELECT * FROM aq_verify_access_logs()") == []


# ─── Two organizations ──────────────────────────────────────────────────────


def test_an_admin_does_not_see_or_revoke_accounts_of_another_organization(client, orgs):
    account = _account(client, orgs.b)
    ids = [a["id"] for a in client.get(ACCOUNTS, headers=_h(orgs.a.admin)).json()["accounts"]]
    assert account.id not in ids
    assert _revoke(client, orgs.a, account.id).status_code == 404
    assert _send(client, account.token, orgs.b.network).status_code == 200


def test_the_role_of_the_application_only_sees_its_accounts_and_cannot_delete(client, orgs):
    account = _account(client, orgs.b)
    with rls.context(rls.for_organization(orgs.a.id)), task_session() as db:
        assert db.execute(text("SELECT count(*) FROM service_accounts WHERE id = :i"), {"i": account.id}).scalar() == 0
        changed = db.execute(text("UPDATE service_accounts SET last_used_at = now() WHERE id = :i"), {"i": account.id})
        assert changed.rowcount == 0
    with (
        rls.context(rls.for_organization(orgs.b.id)),
        pytest.raises(DBAPIError, match="permission denied"),
        task_session() as db,
    ):
        db.execute(text("DELETE FROM service_accounts WHERE id = :i"), {"i": account.id})


@pytest.mark.parametrize(
    "change",
    [
        "DELETE FROM service_accounts WHERE id = :i",
        "UPDATE service_accounts SET scopes = '{herramientas:leer}' WHERE id = :i",
        "UPDATE service_accounts SET token_sha256 = repeat('0', 64) WHERE id = :i",
        "UPDATE service_accounts SET expires_at = NULL WHERE id = :i",
        "UPDATE service_accounts SET revoked_at = NULL, revoked_by = NULL, revocation_reason = NULL WHERE id = :i",
        "UPDATE service_accounts SET revocation_reason = 'otro motivo' WHERE id = :i",
    ],
)
def test_not_even_the_owner_deletes_reactivates_or_changes_an_account(client, orgs, change):
    account = _account(client, orgs.a, expires_at="2099-01-01T00:00:00Z")
    _revoke(client, orgs.a, account.id)
    with pytest.raises(DBAPIError, match="cuenta_servicio_protegida"):
        owner_sql(change, i=account.id)


def test_a_revocation_without_a_reason_does_not_enter(client, orgs):
    account = _account(client, orgs.a)
    with pytest.raises(DBAPIError, match="ck_service_accounts_revocation"):
        _sql("UPDATE service_accounts SET revoked_at = now(), revoked_by = created_by WHERE id = :i", i=account.id)


# ─── Ingestion with a key ───────────────────────────────────────────────────


def test_a_key_writes_telemetry_of_its_organization_only(client, orgs):
    account = _account(client, orgs.a)
    own = _send(client, account.token, orgs.a.network)
    assert own.status_code == 200 and own.json()["received"] == 1
    foreign = _send(client, account.token, orgs.b.network)
    assert foreign.status_code == 200
    assert foreign.json()["received"] == 0 and foreign.json()["errors"][0]["error"] == "nodo_inexistente"
    assert _sql("SELECT count(*) AS n FROM telemetry_raw WHERE network_id = :r", r=orgs.a.network)[0].n >= 1
    used = _sql("SELECT last_used_at FROM service_accounts WHERE id = :i", i=account.id)[0].last_used_at
    assert used is not None
    _send(client, account.token, orgs.a.network)  # within the same minute it is not written again
    assert _sql("SELECT last_used_at FROM service_accounts WHERE id = :i", i=account.id)[0].last_used_at == used


def test_the_session_variables_say_which_account_it_is(client, orgs, monkeypatch):
    from api.services import telemetry_ingestion

    seen = {}

    def ingest(db, _readings):
        seen.update(
            db.execute(
                text("""SELECT current_user AS role, current_setting('app.org_id') AS org,
                               current_setting('app.user_id') AS usr,
                               current_setting('app.service_account_id') AS account""")
            )
            .mappings()
            .one()
        )
        seen["headers"] = rls.current().headers()
        return {}

    monkeypatch.setattr(telemetry_ingestion, "ingest", ingest)
    account = _account(client, orgs.a)
    assert _send(client, account.token, orgs.a.network).status_code == 200
    expected = {"role": "aquality_rls", "org": str(orgs.a.id), "usr": "", "account": str(account.id)}
    assert {k: seen[k] for k in expected} == expected
    assert rls.from_headers(seen["headers"]) == rls.for_organization(orgs.a.id, service_account_id=account.id)
    # The next request reuses the pooled connection: nothing is left from the account
    assert _send(client, orgs.a.engineer, orgs.a.network).status_code == 200
    assert seen["account"] == "" and seen["usr"] != ""


def test_false_expired_revoked_and_inactive_keys_are_401(client, orgs):
    false = _send(client, "aqs_" + secrets.token_urlsafe(32), orgs.a.network)
    assert false.status_code == 401 and "inválida" in false.json()["detail"]
    assert false.headers["www-authenticate"] == "Bearer"

    soon = (datetime.now(UTC) + timedelta(seconds=1)).isoformat()
    expired = _account(client, orgs.a, expires_at=soon)
    _sql("SELECT pg_sleep(1.1)")
    r = _send(client, expired.token, orgs.a.network)
    assert r.status_code == 401 and "venció" in r.json()["detail"]

    revoked = _account(client, orgs.a)
    _revoke(client, orgs.a, revoked.id)
    r = _send(client, revoked.token, orgs.a.network)
    assert r.status_code == 401 and "revocada" in r.json()["detail"]

    of_inactive = _account(client, orgs.b)
    owner_sql("UPDATE organizations SET is_active = FALSE WHERE id = :o", o=orgs.b.id)
    try:
        r = _send(client, of_inactive.token, orgs.b.network)
    finally:
        owner_sql("UPDATE organizations SET is_active = TRUE WHERE id = :o", o=orgs.b.id)
    assert r.status_code == 401 and "desactivada" in r.json()["detail"]

    # The log names the account in its organization, and never what was presented
    reasons = [
        (e.detail["motivo"], e.detail["cuenta_servicio_id"]) for e in _logs(orgs.a.id, "cuenta_servicio_rechazada")
    ]
    assert ("vencida", expired.id) in reasons and ("revocada", revoked.id) in reasons


def test_the_key_is_checked_outside_the_event_loop(monkeypatch):
    """Writing down a rejection can wait 5 s for a lock: in the event loop it stopped the whole process."""
    import asyncio
    import threading

    from api.core import service_accounts

    seen: dict[str, int] = {}

    def authenticate(request, key, scope):
        seen["thread"] = threading.get_ident()
        return {"id": 7, "organization_id": 3}

    monkeypatch.setattr(service_accounts, "authenticate", authenticate)
    request = SimpleNamespace(headers={"Authorization": "Bearer aqs_x"})

    async def call():
        await service_accounts.user_or_service_account(["admin"], service_accounts.WRITE_TELEMETRY)(request)
        return rls.current()

    context = asyncio.run(call())
    assert seen["thread"] != threading.get_ident()
    assert (context.mode, context.organization_id, context.service_account_id) == ("organizacion", 3, 7)


def test_without_the_scope_it_is_403_and_does_not_lock_the_address(client, orgs):
    others = [s for s in SCOPES if s != WRITE]
    account = _account(client, orgs.a, scopes=others)
    before = len(_logs(orgs.a.id, "cuenta_servicio_rechazada"))
    codes = {_send(client, account.token, orgs.a.network).status_code for _ in range(SERVICE_MAX_FAILURES + 2)}
    assert codes == {403}
    assert len(_logs(orgs.a.id, "cuenta_servicio_rechazada")) == before + 1  # once per window


def test_too_many_failures_from_one_address_are_429(client, orgs):
    good = _account(client, orgs.a)
    for _ in range(SERVICE_MAX_FAILURES):
        assert _send(client, "aqs_falsa", orgs.a.network).status_code == 401
    r = _send(client, good.token, orgs.a.network)
    assert r.status_code == 429 and 0 < int(r.headers["retry-after"]) <= 900
    assert _send(client, orgs.a.engineer, orgs.a.network).status_code == 200  # people are not affected
    redis_client().delete("aq:servicio:fallos:ip:testclient")
    assert _send(client, good.token, orgs.a.network).status_code == 200


def test_without_redis_a_key_does_not_enter(client, orgs, monkeypatch):
    import redis

    from api.core import sessions

    account = _account(client, orgs.a)
    monkeypatch.setattr(sessions, "_client", redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2))
    assert _send(client, account.token, orgs.a.network).status_code == 503


@pytest.mark.parametrize("scheme", ["Bearer ", "bearer ", "BEARER   "])
def test_a_key_is_refused_in_every_other_protected_route(client, orgs, scheme):
    """Also with the cookie of a valid session, so that a key never passes for a person."""
    key = _account(client, orgs.a, scopes=list(SCOPES)).token
    opened, reviewed = [], 0
    for method, route in _api_routes():
        if (method, route.path) in PUBLIC_ROUTES or route.path == INGESTION:
            continue
        for cookie in (None, orgs.a.admin):
            if cookie and (method, route.path) in REFRESH_ROUTES:
                continue  # they answer to the cookie of the person, who is who logs out or renews
            client.cookies.clear()
            if cookie:
                client.cookies.set("access_token", cookie)
            r = client.request(method, _concrete_path(route.path), headers={"Authorization": scheme + key})
            reviewed += 1
            if r.status_code != 401:
                opened.append(f"{method} {route.path} → {r.status_code}")
    assert reviewed > 200
    assert not opened, "La clave de servicio abrió rutas:\n" + "\n".join(opened)


def test_a_key_as_a_cookie_opens_nothing(client, orgs):
    client.cookies.set("access_token", _account(client, orgs.a).token)
    assert client.post(INGESTION, json=_reading(orgs.a.network)).status_code == 401
    assert client.get("/api/v1/networks").status_code == 401


def test_users_enter_the_ingestion_as_before(client, orgs):
    assert _send(client, orgs.a.engineer, orgs.a.network).json()["received"] == 1
    assert _send(client, orgs.a.admin, orgs.a.network).json()["received"] == 1
    assert _send(client, token_for("e0c-a-operador"), orgs.a.network).status_code == 403
    assert client.post(INGESTION, json=_reading(orgs.a.network)).status_code == 401


# ─── The key does not stay anywhere ─────────────────────────────────────────


def test_the_key_is_not_in_the_logs_nor_in_the_database(client, orgs, caplog):
    caplog.set_level(logging.DEBUG)
    r = _create(client, orgs.a)
    key, account_id = r.json()["token"], r.json()["id"]
    answers = [
        _send(client, key, orgs.a.network),
        client.get("/api/v1/networks", headers=_h(key)),
        client.post(INGESTION, json=[{"node_id": 1}], headers=_h(key)),
        client.get(ACCOUNTS, headers=_h(orgs.a.admin)),
        _revoke(client, orgs.a, account_id),
        _send(client, key, orgs.a.network),
    ]
    assert [a.status_code for a in answers] == [200, 401, 422, 200, 200, 401]
    secret = key.removeprefix("aqs_")[8:]  # what does not show in the list
    assert not [a for a in answers if secret in a.text or fingerprint(key) in a.text]
    assert secret not in caplog.text and fingerprint(key) not in caplog.text
    with owner_session() as db:  # every table, also the ones the application cannot read
        tables = db.execute(
            text("""SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace
                       AND relkind IN ('r', 'p') AND NOT relispartition ORDER BY 1""")
        ).scalars()
        for table in list(tables):
            found = db.execute(
                text(f'SELECT count(*) FROM "{table}" t WHERE position(:s IN t::text) > 0'),  # noqa: S608
                {"s": secret},
            ).scalar()
            assert found == 0, table
