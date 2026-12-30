# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E1c2: aggregate IPUF balance, dynamic NRW thresholds (incl. Net3), legacy JSON and BattLeDIM workflow."""

from __future__ import annotations

import re
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import wntr
import yaml
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.core import rls, stored_json
from api.core.database import SessionLocal, task_session
from api.core.security import hash_password
from api.services import overview, water_balance
from api.services.analytics import ipuf_balance
from api.tasks import balance_tasks
from tests.auth_util import token_for
from tests.owner_db import owner_session, owner_sql

ROOT = Path(__file__).resolve().parent.parent
URL = "/api/v1/analytics/ipuf-balance"
PENDING_MESSAGE = "IPUF: fórmula pendiente de confirmar contra el texto oficial"
RULE_CODES = ("IANC_TECNICO_CRITICO", "IANC_TECNICO_ELEVADO", "PERDIDAS_REALES_TECNICO")


@pytest.fixture
def network_id():
    return owner_sql("SELECT id FROM networks WHERE code = 'cerete'")[0].id


@pytest.fixture
def role_tokens(client, admin_token):
    """Real tokens for all four valid roles (admin, gerencia, ingeniero, operador)."""
    created = []
    tokens = {"admin": admin_token}
    for role in ("gerencia", "ingeniero", "operador"):
        username = f"sintetico_e1c2_{role}"
        if not owner_sql("SELECT 1 FROM users WHERE username = :u", u=username):
            owner_sql(
                """
                INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active, organization_id)
                SELECT id, :u, :e, 'SINTETICO E1C2', :h, TRUE, 1 FROM roles WHERE name = :r
                """,
                u=username,
                e=f"{username}@prueba.invalid",
                h=hash_password(secrets.token_urlsafe(24)),
                r=role,
            )
            created.append(username)
        tokens[role] = token_for(username)
    try:
        yield tokens
    finally:
        if created:
            with owner_session() as db:
                db.execute(
                    text(
                        "DELETE FROM ipuf_balances WHERE created_by IN (SELECT id FROM users WHERE username = ANY(:u))"
                    ),
                    {"u": created},
                )
                db.execute(text("DELETE FROM users WHERE username = ANY(:u)"), {"u": created})


@pytest.fixture
def clean_ipuf(network_id):
    yield
    with owner_session() as db:
        db.execute(
            text("DELETE FROM ipuf_balances WHERE network_id = :r AND note LIKE 'SINTETICO-E1C2%'"), {"r": network_id}
        )


@pytest.fixture
def restore_rules():
    with owner_session() as db:
        snapshot = [
            dict(r)
            for r in db.execute(
                text("SELECT code, max_value, is_active FROM audit_rules WHERE code = ANY(:c)"),
                {"c": list(RULE_CODES)},
            ).mappings()
        ]
    try:
        yield
    finally:
        with owner_session() as db:
            for row in snapshot:
                db.execute(
                    text("UPDATE audit_rules SET max_value = :v, is_active = :a WHERE code = :c"),
                    {"c": row["code"], "v": row["max_value"], "a": row["is_active"]},
                )


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _payload(network_id: int, **overrides):
    data = {
        "network_id": network_id,
        "period_start": "2026-05-01",
        "period_end": "2026-05-31",
        "inflow_m3": 15000.0,
        "inflow_source": "macromedicion",
        "billed_m3": 10500.0,
        "billed_subscribers": 500,
        "note": "SINTETICO-E1C2 prueba",
    }
    data.update(overrides)
    return data


# ─── Schema hygiene & constraints ───────────────────────────────────────────


def test_ipuf_table_has_no_personal_or_subscriber_columns():
    forbidden = (
        "suscriptor",
        "cedula",
        "nit",
        "nombre",
        "direccion",
        "telefono",
        "correo",
        "email",
        "medidor_serie",
        "estrato",
        "tarifa",
        "cuenta",
    )
    with owner_session() as db:
        columns = set(
            db.execute(
                text("""
                SELECT column_name FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'ipuf_balances'
                """)
            ).scalars()
        )
    assert columns
    for col in columns:
        for word in forbidden:
            assert word not in col.lower(), f"Columna no permitida en ipuf_balances: {col}"


def test_extra_fields_and_invalid_inflow_source_are_rejected(client, admin_token, network_id):
    headers = _headers(admin_token)
    assert client.post(URL, json=_payload(network_id, subscriber_name="No"), headers=headers).status_code == 422
    assert client.post(URL, json=_payload(network_id, inflow_source="estimado"), headers=headers).status_code == 422
    with owner_session() as db:
        with pytest.raises(DBAPIError, match="ck_ipuf_balances_inflow_source"), db.begin_nested():
            db.execute(
                text("""
                INSERT INTO ipuf_balances (network_id, period_start, period_end, inflow_m3, inflow_source,
                                           billed_m3, billed_subscribers, created_by)
                VALUES (:r, '2026-06-01', '2026-06-30', 100, 'estimado', 50, 10, (SELECT MIN(id) FROM users))
                """),
                {"r": network_id},
            )


@pytest.mark.parametrize(
    ("ipuf", "formula_version"),
    [(12.5, None), (12.5, "   "), (None, "CRA-1032-v1")],
)
def test_database_rejects_ipuf_without_matching_formula_version(network_id, ipuf, formula_version):
    with owner_session() as db, pytest.raises(DBAPIError, match="ck_ipuf_balances_formula"), db.begin_nested():
        db.execute(
            text("""
            INSERT INTO ipuf_balances (network_id, period_start, period_end, inflow_m3, inflow_source,
                                       billed_m3, billed_subscribers, ipuf, formula_version, created_by)
            VALUES (:r, '2026-07-01', '2026-07-31', 100, 'macromedicion', 50, 10, :ipuf, :fv,
                    (SELECT MIN(id) FROM users))
            """),
            {"r": network_id, "ipuf": ipuf, "fv": formula_version},
        )


@pytest.mark.parametrize(
    "bad_fields",
    [
        {"period_start": "2026-05-31", "period_end": "2026-05-31"},
        {"period_start": "2026-06-01", "period_end": "2026-05-01"},
        {"period_start": "1989-12-31", "period_end": "1990-01-15"},
        {"period_start": "2100-12-01", "period_end": "2101-01-01"},
        {"inflow_m3": 0},
        {"inflow_m3": -10},
        {"billed_m3": -1},
        {"billed_subscribers": 0},
    ],
)
def test_invalid_periods_and_aggregates_return_422(client, admin_token, network_id, bad_fields):
    r = client.post(URL, json=_payload(network_id, **bad_fields), headers=_headers(admin_token))
    assert r.status_code == 422, (bad_fields, r.text)


# ─── Append-only permissions before and after aq_grant_rls() ────────────────


def test_update_and_delete_denied_before_and_after_aq_grant_rls(network_id, admin_token, client, clean_ipuf):
    r = client.post(
        URL,
        json=_payload(network_id, period_start="2025-01-01", period_end="2025-01-31"),
        headers=_headers(admin_token),
    )
    assert r.status_code == 201
    row_id = r.json()["id"]

    def assert_denied():
        for ctx in (rls.for_organization(1), rls.SYSTEM):
            with rls.context(ctx), SessionLocal() as db:
                for sql in (
                    "UPDATE ipuf_balances SET note = 'x' WHERE id = :id",
                    "DELETE FROM ipuf_balances WHERE id = :id",
                ):
                    with pytest.raises(DBAPIError, match="permission denied"), db.begin_nested():
                        db.execute(text(sql), {"id": row_id})

    assert_denied()
    with owner_session() as db:
        db.execute(text("SELECT aq_grant_rls()"))
    assert_denied()


# ─── API workflow, RBAC & corrections ───────────────────────────────────────


def test_ipuf_api_stores_null_formula_and_handles_corrections(client, role_tokens, network_id, clean_ipuf):
    # Unauthenticated
    assert client.get(URL, params={"network_id": network_id}).status_code == 401
    assert client.post(URL, json=_payload(network_id)).status_code == 401

    # Role permissions
    assert client.post(URL, json=_payload(network_id), headers=_headers(role_tokens["gerencia"])).status_code == 403
    assert client.post(URL, json=_payload(network_id), headers=_headers(role_tokens["operador"])).status_code == 403
    assert (
        client.get(URL, params={"network_id": network_id}, headers=_headers(role_tokens["operador"])).status_code == 403
    )

    # Create as ingeniero
    eng_headers = _headers(role_tokens["ingeniero"])
    created = client.post(
        URL,
        json=_payload(network_id, period_start="2025-02-01", period_end="2025-02-28"),
        headers=eng_headers,
    )
    assert created.status_code == 201, created.text
    first = created.json()
    assert first["ipuf"] is None and first["formula_version"] is None
    assert first["is_current"] is True and first["message"] == PENDING_MESSAGE
    assert ipuf_balance.compute_ipuf(15000, 10500, 500, first["period_start"], first["period_end"]) == (None, None)

    # Read as gerencia
    ger = client.get(URL, params={"network_id": network_id}, headers=_headers(role_tokens["gerencia"]))
    assert ger.status_code == 200
    body = ger.json()
    assert body["formula_available"] is False
    assert body["analytics_enabled"] is False
    assert body["message"] == PENDING_MESSAGE
    assert any(row["id"] == first["id"] for row in body["balances"])

    # Repeated identical period -> 409 naming replaces_id
    dup = client.post(
        URL,
        json=_payload(network_id, period_start="2025-02-01", period_end="2025-02-28"),
        headers=eng_headers,
    )
    assert dup.status_code == 409 and f"replaces_id={first['id']}" in dup.text

    # Non-existent replaces_id or sector -> 404
    assert (
        client.post(
            URL,
            json=_payload(network_id, period_start="2025-03-01", period_end="2025-03-31", replaces_id=99999999),
            headers=eng_headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            URL,
            json=_payload(network_id, period_start="2025-03-01", period_end="2025-03-31", sector_id=99999999),
            headers=eng_headers,
        ).status_code
        == 404
    )

    # Correction with replaces_id preserves history
    corrected = client.post(
        URL,
        json=_payload(
            network_id,
            period_start="2025-02-01",
            period_end="2025-02-28",
            billed_m3=11000.0,
            replaces_id=first["id"],
        ),
        headers=eng_headers,
    )
    assert corrected.status_code == 201, corrected.text
    second = corrected.json()
    assert second["replaces_id"] == first["id"] and second["is_current"] is True

    # Double replace on the original row -> 409
    assert (
        client.post(
            URL,
            json=_payload(network_id, period_start="2025-02-01", period_end="2025-02-28", replaces_id=first["id"]),
            headers=eng_headers,
        ).status_code
        == 409
    )

    current_only = client.get(URL, params={"network_id": network_id}, headers=eng_headers).json()["balances"]
    ids_current = {b["id"] for b in current_only}
    assert second["id"] in ids_current and first["id"] not in ids_current

    with_history = client.get(
        URL,
        params={"network_id": network_id, "include_replaced": True},
        headers=eng_headers,
    ).json()["balances"]
    by_id = {b["id"]: b for b in with_history}
    assert by_id[first["id"]]["is_current"] is False
    assert by_id[first["id"]]["replaced_by_id"] == second["id"]
    assert by_id[second["id"]]["replaces_id"] == first["id"]


def _create(client, headers, network_id, start, end, **overrides):
    return client.post(URL, json=_payload(network_id, period_start=start, period_end=end, **overrides), headers=headers)


def test_a_correction_never_leaves_two_current_balances_of_a_period(client, admin_token, network_id, clean_ipuf):
    headers = _headers(admin_token)
    january, february = ("2024-01-01", "2024-01-31"), ("2024-02-01", "2024-02-29")
    march = ("2024-03-01", "2024-03-31")
    first = _create(client, headers, network_id, *january).json()["id"]
    second = _create(client, headers, network_id, *february).json()["id"]

    taken = _create(client, headers, network_id, *february, replaces_id=first)
    assert taken.status_code == 409 and f"#{second}" in taken.json()["detail"]

    # It was really of March: January is free again and can be registered
    moved = _create(client, headers, network_id, *march, replaces_id=first)
    assert moved.status_code == 201, moved.text
    again = _create(client, headers, network_id, *january)
    assert again.status_code == 201, again.text
    assert _create(client, headers, network_id, *january).status_code == 409

    rows = client.get(
        URL,
        params={"network_id": network_id, "period_start": "2024-01-01", "period_end": "2024-03-31"},
        headers=headers,
    ).json()["balances"]
    assert sorted(r["period_start"] for r in rows) == ["2024-01-01", "2024-02-01", "2024-03-01"]


def test_simultaneous_requests_leave_one_balance(client, admin_token, network_id, clean_ipuf):
    with ThreadPoolExecutor(4) as pool:
        answers = list(
            pool.map(
                lambda _: _create(client, _headers(admin_token), network_id, "2023-01-01", "2023-01-31").status_code,
                range(4),
            )
        )
    assert sorted(answers) == [201, 409, 409, 409]


@pytest.mark.parametrize(
    "field, value",
    [
        ("inflow_m3", 1e20),
        ("inflow_m3", 0.0001),
        ("billed_m3", 1e13),
        ("billed_subscribers", 3_000_000_000),
        ("replaces_id", 10**20),
        ("sector_id", 10**12),
        ("network_id", 10**12),
    ],
)
def test_figures_that_do_not_fit_are_a_clear_error(client, admin_token, network_id, field, value):
    r = client.post(URL, json={**_payload(network_id), field: value}, headers=_headers(admin_token))
    assert r.status_code == 422, r.text


# ─── Dynamic thresholds & Net3 tank-filling mass balance ────────────────────


def test_dynamic_thresholds_and_net3_balance_without_fake_nrw(restore_rules, tmp_path):
    code = "sintetico_e1c2_net3"
    src = Path(wntr.__file__).parent / "library" / "networks" / "Net3.inp"
    wn = wntr.network.WaterNetworkModel(str(src))
    sim = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=str(tmp_path / "net3"))
    demand_df = sim.node["demand"]
    last_step = demand_df.index[-1]
    base_ts = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)

    with owner_session() as db:
        max_wb_id = db.execute(text("SELECT COALESCE(MAX(id), 0) FROM water_balance")).scalar_one()
        old = db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": code}).scalar()
        if old:
            db.execute(text("DELETE FROM water_balance WHERE network_id = :r"), {"r": old})
            db.execute(text("DELETE FROM simulation_results WHERE network_id = :r"), {"r": old})
            db.execute(text("DELETE FROM nodes WHERE network_id = :r"), {"r": old})
            db.execute(text("DELETE FROM networks WHERE id = :r"), {"r": old})
        net3_id = db.execute(
            text(
                "INSERT INTO networks (code, name, is_active, organization_id) VALUES (:c, 'SINTETICO NET3', TRUE, 1) RETURNING id"
            ),
            {"c": code},
        ).scalar_one()
        cerete_id = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar_one()
        node_types = (
            [(n, "junction") for n in wn.junction_name_list]
            + [(n, "reservoir") for n in wn.reservoir_name_list]
            + [(n, "tank") for n in wn.tank_name_list]
        )
        db.execute(
            text("""
            INSERT INTO nodes (id, network_id, type, is_active, geom)
            VALUES (:n, :r, :t, TRUE, ST_SetSRID(ST_MakePoint(-75.8, 8.9), 4326))
            """),
            [{"n": n, "r": net3_id, "t": t} for n, t in node_types],
        )
        db.execute(
            text("""
            INSERT INTO simulation_results (network_id, node_id, timestamp, pressure, demand)
            VALUES (:r, :n, :ts, 30.0, :d)
            """),
            [
                {"r": net3_id, "n": n, "ts": base_ts, "d": float(demand_df.loc[last_step, n]) * 1000.0}
                for n, _ in node_types
            ],
        )

    try:
        # Net3 has pumps and filling tanks. The model conserves mass: it can never tell a loss, so there is no NRW (not 0 %)
        with rls.context(rls.for_organization(1)):
            result = balance_tasks.compute_water_balance()
        net3_entry = next(d for d in result["detalle"] if d["codigo"] == code)
        assert net3_entry["entrada_ls"] == pytest.approx(net3_entry["consumido_ls"], rel=1e-3)
        assert net3_entry["ianc_pct"] is None and net3_entry["alerta_tecnica"] is False
        with owner_session() as db:
            # What the calculation of before E1c2 left: it is kept, and never shown as a measurement
            db.execute(
                text("""
                INSERT INTO water_balance (network_id, timestamp, inflow_ls, billed_flow_ls, lost_flow_ls, nrw_pct,
                                           real_losses_pct, authorized_consumption_pct)
                VALUES (:r, NOW() - INTERVAL '1 minute', 990.06, 680.14, 309.92, 31.3, 0, 68.7)
                """),
                {"r": net3_id},
            )
        with rls.context(rls.for_organization(1)), task_session() as db:
            shown = water_balance.nrw_history(db, code)["data"]
            assert len(shown) == 2
            assert {(d["nrw_pct"], d["lost_ls"], d["technical_alert"]) for d in shown} == {(None, None, False)}
            dash = overview.dashboard(db, net3_id)
            assert dash["nrw_pct"] is None and dash["balance"]["history_7d"] == []
            assert dash["balance"]["real_losses_pct"] is None and dash["balance"]["authorized_consumption_pct"] is None
            assert "el modelo no puede medirlas" in dash["balance"]["recommendations"][0]
            metadata = {e["metadata"] for e in overview.timeline(db, net3_id, 10)["events"] if e["type"] == "balance"}
            assert metadata == {"IANC: Sin datos"}

        # Insert synthetic balance rows across BOTH cerete and Net3 to test dynamic rule thresholds
        with owner_session() as db:
            db.execute(
                text("""
                INSERT INTO water_balance (network_id, timestamp, inflow_ls, billed_flow_ls, lost_flow_ls,
                                           nrw_pct, real_losses_pct, apparent_losses_pct,
                                           authorized_consumption_pct, min_night_flow_l_conn_day, nrw_source)
                VALUES (:r, NOW(), 100, 75, 25, 25.0, 12.0, 13.0, 75.0, 5000.0, 'macromedicion')
                """),
                [{"r": cerete_id}, {"r": net3_id}],
            )

        with rls.context(rls.for_organization(1)), task_session() as db:
            # Default rules (30 / 20 / 15): 25% > 20% elevated, <= 30% critical; 12% <= 15% real losses; 5000 triggers no 1500 rule
            for net_code, net_id in (("cerete", cerete_id), (code, net3_id)):
                hist = water_balance.nrw_history(db, net_code)
                dash = overview.dashboard(db, net_id)
                assert hist["nrw_limit_pct"] == 30.0
                assert hist["data"][0]["technical_alert"] is False
                assert dash["nrw_limit_pct"] == 30.0
                rec_text = " ".join(dash["balance"]["recommendations"])
                assert "elevado" in rec_text.lower()
                assert "1500" not in rec_text and "nocturno" not in rec_text.lower()
                assert "sspd" not in rec_text.lower() and "estándares" not in rec_text.lower()

        # Tighten rules (20 / 12 / 8): 25% > 20% critical alert, 12% > 8% real losses
        with owner_session() as db:
            db.execute(text("UPDATE audit_rules SET max_value = 20 WHERE code = 'IANC_TECNICO_CRITICO'"))
            db.execute(text("UPDATE audit_rules SET max_value = 12 WHERE code = 'IANC_TECNICO_ELEVADO'"))
            db.execute(text("UPDATE audit_rules SET max_value = 8 WHERE code = 'PERDIDAS_REALES_TECNICO'"))

        with rls.context(rls.for_organization(1)), task_session() as db:
            for net_code, net_id in (("cerete", cerete_id), (code, net3_id)):
                hist = water_balance.nrw_history(db, net_code)
                dash = overview.dashboard(db, net_id)
                assert hist["nrw_limit_pct"] == 20.0
                assert hist["data"][0]["technical_alert"] is True
                rec_text = " ".join(dash["balance"]["recommendations"]).lower()
                assert "crítico" in rec_text and "pérdidas reales" in rec_text

        # Deactivate rules: nrw_limit_pct becomes None and alerts stay False (no hardcoded fallback)
        with owner_session() as db:
            db.execute(text("UPDATE audit_rules SET is_active = FALSE WHERE code = ANY(:c)"), {"c": list(RULE_CODES)})

        with rls.context(rls.for_organization(1)), task_session() as db:
            hist = water_balance.nrw_history(db, code)
            dash = overview.dashboard(db, net3_id)
            assert hist["nrw_limit_pct"] is None
            assert hist["data"][0]["technical_alert"] is False
            assert dash["nrw_limit_pct"] is None
            assert "sin umbral técnico activo" in " ".join(dash["balance"]["recommendations"]).lower()
    finally:
        with owner_session() as db:
            db.execute(text("DELETE FROM water_balance WHERE id > :max_id"), {"max_id": max_wb_id})
            db.execute(text("DELETE FROM water_balance WHERE network_id = :r"), {"r": net3_id})
            db.execute(text("DELETE FROM simulation_results WHERE network_id = :r"), {"r": net3_id})
            db.execute(text("DELETE FROM nodes WHERE network_id = :r"), {"r": net3_id})
            db.execute(text("DELETE FROM networks WHERE id = :r"), {"r": net3_id})


def test_network_with_ipuf_history_is_not_deleted_and_message_is_clear(client, admin_token):
    import asyncio
    import json

    from api.core.problems import NETWORK_HISTORY_MESSAGE, handle_database

    code = "sintetico_e1c2_del"
    with owner_session() as db:
        old = db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": code}).scalar()
        if old:
            db.execute(text("DELETE FROM ipuf_balances WHERE network_id = :r"), {"r": old})
            db.execute(text("DELETE FROM networks WHERE id = :r"), {"r": old})
        temp_network_id = db.execute(
            text(
                "INSERT INTO networks (code, name, is_active, organization_id) VALUES (:c, 'SINTETICO E1C2 DEL', TRUE, 1) RETURNING id"
            ),
            {"c": code},
        ).scalar_one()

    try:
        created = client.post(
            URL,
            json=_payload(temp_network_id, period_start="2025-04-01", period_end="2025-04-30"),
            headers=_headers(admin_token),
        )
        assert created.status_code == 201, created.text
        with SessionLocal() as db, pytest.raises(DBAPIError) as failure:
            db.execute(text("DELETE FROM networks WHERE id = :r"), {"r": temp_network_id})
        response = asyncio.run(handle_database(None, failure.value))  # type: ignore[arg-type]
        assert response.status_code == 409
        assert json.loads(response.body)["detail"] == NETWORK_HISTORY_MESSAGE
    finally:
        with owner_session() as db:
            db.execute(text("DELETE FROM ipuf_balances WHERE network_id = :r"), {"r": temp_network_id})
            db.execute(text("DELETE FROM networks WHERE id = :r"), {"r": temp_network_id})


# ─── Legacy stored JSON & BattLeDIM workflow ────────────────────────────────


def test_stored_json_translates_legacy_and_technical_alert_keys():
    legacy = {"ianc_pct": 31.2, "alerta_sspd": True}
    modern = {"ianc_pct": 21.0, "alerta_tecnica": False}
    assert stored_json.to_api(legacy) == {"nrw_pct": 31.2, "technical_alert": True}
    assert stored_json.to_api(modern) == {"nrw_pct": 21.0, "technical_alert": False}
    # Idempotent and does not mutate original stored dict
    assert "alerta_sspd" in legacy
    assert stored_json.to_api(stored_json.to_api(legacy)) == {"nrw_pct": 31.2, "technical_alert": True}


def test_battledim_workflow_is_manual_disabled_and_pinned():
    path = ROOT / ".github" / "workflows" / "battledim-benchmark.yml"
    raw = path.read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    # PyYAML parses top-level key `on` as boolean True
    triggers = data.get("on", data.get(True))
    assert list(triggers.keys()) == ["workflow_dispatch"]
    assert data["env"]["ZENODO_VERIFIED"] == "false"
    for job in data["jobs"].values():
        for step in job["steps"]:
            if "uses" in step:
                assert re.search(r"@[0-9a-f]{40}$", step["uses"]), step["uses"]
    assert not re.search(r"curl\s+-|wget\s+", raw)
