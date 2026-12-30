# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E1a, E1b and E1c: no series of an organization enters the fit, the detection, the reads or the tasks of another.

Organizations A and B have a sensor **with the same id** and SYNTHETIC flow of very different size
(tests/forecast_data.py), so any mix shows in the numbers.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.core import rls
from api.core.database import SessionLocal, task_session
from api.core.errors import DomainError
from api.core.security import hash_password
from api.services import ai_telemetry
from api.services.analytics import detection, forecast, roughness_runs
from api.services.analytics.cusum import BASELINE_DAYS
from api.tasks import analytics_tasks, calibration
from core.celery_app import celery_app
from core.config import settings
from tests.auth_util import token_for
from tests.detection_data import detection_network, local_midnight, save_measured, save_simulated, synthetic_hours
from tests.forecast_data import save_flow, synthetic_flow, synthetic_network
from tests.owner_db import owner_session, owner_sql
from tests.roughness_data import TRUTH, calibrated_network, measure, save_pressures

SENSOR = "SYN-IGUAL"
FORECAST = "/api/v1/analytics/forecast"


@pytest.fixture(scope="module")
def orgs(client, admin_token):
    from tests.test_f13_organizations import _delete_organization

    code = "sintetico-e1a-b"
    for leftover in owner_sql("SELECT id FROM organizations WHERE code = :c", c=code):
        _delete_organization(leftover.id)
    b = owner_sql("INSERT INTO organizations (code, name) VALUES (:c, 'SINTETICO E1A B') RETURNING id", c=code)[0].id
    try:
        with SessionLocal() as db:
            db.execute(
                text("""
                INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active, organization_id)
                SELECT id, 'sintetico_e1a_b', 'sintetico_e1a_b@prueba.invalid', 'SINTETICO E1A', :h, TRUE, :o
                  FROM roles WHERE name = 'admin'
            """),
                {"h": hash_password(secrets.token_urlsafe(24)), "o": b},
            )
            db.commit()
        with synthetic_network("sintetico_e1a_ra", [SENSOR]) as net_a:
            with synthetic_network("sintetico_e1a_rb", [SENSOR], b) as net_b:
                save_flow(net_a, SENSOR, synthetic_flow(672, level=10))
                save_flow(net_b, SENSOR, synthetic_flow(672, seed=2, level=1000))
                yield SimpleNamespace(
                    a=1, b=b, net_a=net_a, net_b=net_b, token_a=admin_token, token_b=token_for("sintetico_e1a_b")
                )
    finally:
        _delete_organization(b)
        rls.initial_organization.cache_clear()


@pytest.fixture(scope="module")
def fitted(orgs):
    """Both organizations with their forecast, and the series that reached each fit."""
    received = {}
    fit = forecast.forecast_series
    for org, network in ((orgs.a, orgs.net_a), (orgs.b, orgs.net_b)):

        def spy(points, org=org):
            received.setdefault(org, []).append([v for _, v in points])
            return fit(points)

        with pytest.MonkeyPatch.context() as patch, rls.context(rls.for_organization(org)), task_session() as db:
            patch.setattr(forecast, "forecast_series", spy)
            assert forecast.run_network(db, network, f"sintetico-e1a-org-{org}")["forecast_sensors"] == 1
    return received


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(settings, "analytics_enabled", True)


# ─── The fit ────────────────────────────────────────────────────────────────


def test_each_fit_only_receives_its_own_series(orgs, fitted):
    (series_a,), (series_b,) = fitted[orgs.a], fitted[orgs.b]
    assert series_a == [v for _, v in synthetic_flow(672, level=10)]
    assert series_b == [v for _, v in synthetic_flow(672, seed=2, level=1000)]
    assert max(series_a) < 20 and min(series_b) > 500


def test_the_forecast_of_one_is_the_same_with_or_without_the_other(orgs, fitted):
    alone = forecast.forecast_series(synthetic_flow(672, level=10))
    with rls.context(rls.for_organization(orgs.a)), SessionLocal() as db:
        (sensor,) = forecast.latest_forecast(db, orgs.net_a)["sensors"]
    expected = {hour: round(value, 4) for hour, value in alone["hours"]}
    assert sensor["run"]["mae"] == alone["mae"]
    assert {h["timestamp"]: h["demand_ls"] for h in sensor["hours"]}.items() <= expected.items()


# ─── The reads ──────────────────────────────────────────────────────────────


def test_the_telemetry_of_the_other_does_not_exist(orgs):
    with rls.context(rls.for_organization(orgs.a)), SessionLocal() as db:
        assert ai_telemetry.flow_coverage(db, orgs.net_b) == []
        assert ai_telemetry.flow_series(db, orgs.net_b, SENSOR) == []
        assert len(ai_telemetry.flow_series(db, orgs.net_a, SENSOR)) == 672


@pytest.mark.parametrize("path", [FORECAST, f"{FORECAST}/runs"])
def test_the_api_answers_as_if_the_network_did_not_exist(client, orgs, fitted, path):
    for token, own, other in ((orgs.token_a, orgs.net_a, orgs.net_b), (orgs.token_b, orgs.net_b, orgs.net_a)):
        headers = {"Authorization": f"Bearer {token}"}
        assert client.get(path, params={"network_id": own}, headers=headers).status_code == 200
        assert client.get(path, params={"network_id": other}, headers=headers).status_code == 404


def test_the_old_route_neither(client, orgs, fitted):
    headers = {"Authorization": f"Bearer {orgs.token_a}"}
    params = {"nodes": SENSOR, "network_id": orgs.net_b}
    r = client.get("/api/v1/kpis/demand-forecast", params=params, headers=headers)
    assert r.status_code == 404
    own = client.get("/api/v1/kpis/demand-forecast", params={**params, "network_id": orgs.net_a}, headers=headers)
    assert max(h["demand_ls"] for h in own.json()["forecasts"][0]["forecasts"]) < 20


@pytest.mark.parametrize("table", ["forecast_runs", "demand_forecasts"])
def test_without_a_filter_the_database_only_gives_its_rows(orgs, fitted, table):
    query = text(f"SELECT DISTINCT network_id FROM {table} WHERE network_id IN (:a, :b)")
    networks = {"a": orgs.net_a, "b": orgs.net_b}
    for context, expected in (
        (rls.for_organization(orgs.a), {orgs.net_a}),
        (rls.for_organization(orgs.b), {orgs.net_b}),
        (rls.CLOSED, set()),
        (rls.SYSTEM, {orgs.net_a, orgs.net_b}),
    ):
        with rls.context(context), SessionLocal() as db:
            assert set(db.execute(query, networks).scalars()) == expected, context


def test_a_user_with_a_list_of_networks_only_sees_those(orgs, fitted):
    with SessionLocal() as db:
        user = db.execute(text("SELECT id FROM users WHERE username = 'sintetico_e1a_b'")).scalar_one()
    with synthetic_network("sintetico_e1a_rb2", ["SYN-X"], orgs.b) as allowed:
        owner_sql("INSERT INTO user_networks (user_id, network_id) VALUES (:u, :r)", u=user, r=allowed)
        try:
            with rls.context(rls.for_organization(orgs.b, user)), SessionLocal() as db:
                with pytest.raises(DomainError):
                    forecast.latest_forecast(db, orgs.net_b)
                assert db.execute(text("SELECT count(*) FROM forecast_runs")).scalar() == 0
        finally:
            owner_sql("DELETE FROM user_networks WHERE user_id = :u", u=user)


# ─── The writes ─────────────────────────────────────────────────────────────


def test_a_run_cannot_be_written_in_the_network_of_the_other(orgs, fitted):
    copy = text("""
        INSERT INTO forecast_runs (network_id, node_id, model, baseline_model, horizon_hours, validation_windows, mae,
               baseline_mae, beats_baseline, metrics, observation_count, observed_min, observed_max, data_from,
               data_until, random_seed, versions, task_id)
        SELECT :other, node_id, model, baseline_model, horizon_hours, validation_windows, mae, baseline_mae,
               beats_baseline, metrics, observation_count, observed_min, observed_max, data_from, data_until,
               random_seed, versions, 'sintetico-intruso' FROM forecast_runs WHERE network_id = :own
    """)
    with rls.context(rls.for_organization(orgs.a)), SessionLocal() as db:
        with pytest.raises(DBAPIError, match="row-level security"):
            db.execute(copy, {"other": orgs.net_b, "own": orgs.net_a})


def test_a_forecast_cannot_point_to_the_run_of_the_other(orgs, fitted):
    """The key carries the network, so not even the system mode can cross them."""
    with SessionLocal() as db:
        run_b = db.execute(text("SELECT id FROM forecast_runs WHERE network_id = :r"), {"r": orgs.net_b}).scalar_one()
    for context in (rls.for_organization(orgs.a), rls.SYSTEM):
        with rls.context(context), SessionLocal() as db, pytest.raises(DBAPIError, match="fk_demand_forecasts_run"):
            db.execute(
                text("""
                INSERT INTO demand_forecasts (network_id, node_id, "timestamp", forecast_demand, run_id)
                VALUES (:r, :n, now(), 1, :i)
            """),
                {"r": orgs.net_a, "n": SENSOR, "i": run_b},
            )


# ─── The tasks ──────────────────────────────────────────────────────────────


def test_a_task_of_one_does_not_touch_the_network_of_the_other(orgs, fitted, enabled):
    with SessionLocal() as db:
        before = db.execute(text("SELECT count(*) FROM forecast_runs")).scalar()
    with rls.context(rls.CLOSED):
        outcome = analytics_tasks.forecast_network.apply(
            kwargs={"network_id": orgs.net_b}, headers=rls.for_organization(orgs.a).headers()
        )
    assert outcome.failed() and str(outcome.result) == f"Red no encontrada ({orgs.net_b})"
    with SessionLocal() as db:
        assert db.execute(text("SELECT count(*) FROM forecast_runs")).scalar() == before


@pytest.mark.parametrize("context", [rls.SYSTEM, rls.CLOSED])
def test_a_forecast_does_not_run_without_an_organization(orgs, enabled, context):
    """The system mode sees every organization: a fit never uses it."""
    with rls.context(context), pytest.raises(PermissionError, match="contexto de su organización"):
        analytics_tasks.forecast_network(orgs.net_a)


def test_the_schedule_sends_each_network_in_its_organization(orgs, enabled, monkeypatch):
    sent = {}

    def capture(name, args=None, kwargs=None, task_id=None, **_):
        sent[kwargs["network_id"]] = (rls.current(), task_id)

    monkeypatch.setattr(celery_app, "send_task", capture)
    try:
        with rls.context(rls.CLOSED):  # as beat sends it
            outcome = analytics_tasks.schedule_forecasts.apply()
        assert outcome.successful(), outcome.result
        assert {n: c for n, (c, _) in sent.items()} == {
            orgs.net_a: rls.for_organization(orgs.a),
            orgs.net_b: rls.for_organization(orgs.b),
        }
        with rls.context(rls.for_organization(orgs.a)), SessionLocal() as db:
            tasks = {t for _, t in sent.values()}
            visible = db.execute(text("SELECT id FROM async_tasks WHERE id = ANY(:t)"), {"t": list(tasks)}).scalars()
            assert set(visible) == {sent[orgs.net_a][1]}
    finally:
        with owner_session() as db:
            db.execute(text("DELETE FROM async_tasks WHERE id = ANY(:t)"), {"t": [t for _, t in sent.values()]})


def test_one_cannot_run_the_forecast_of_the_other(client, orgs, enabled, monkeypatch):
    monkeypatch.setattr(celery_app, "send_task", lambda *_, **__: pytest.fail("se encoló"))
    headers = {"Authorization": f"Bearer {orgs.token_a}"}
    r = client.post(f"{FORECAST}/execute", params={"network_id": orgs.net_b}, headers=headers)
    assert r.status_code == 404


# ─── E1b: possible leaks ────────────────────────────────────────────────────

DETECTION_TABLES = ("night_flows", "anomaly_detections", "alerts")


@pytest.fixture(scope="module")
def leaks(orgs):
    """Each organization has a source with the same id; only the one of B has a leak."""
    days = BASELINE_DAYS + 12
    first = (datetime.now(UTC) - timedelta(hours=5)).date() - timedelta(days=days)
    start = local_midnight(first)
    with (
        detection_network("sintetico_e1b_ra", [SENSOR]) as net_a,
        detection_network("sintetico_e1b_rb", [SENSOR], organization_id=orgs.b) as net_b,
    ):
        for network, scale, leak in ((net_a, 1, 0.0), (net_b, 100, 20.0)):
            measured, simulated = synthetic_hours(1, days, leak_from_hour=BASELINE_DAYS * 24, leak=leak)
            save_measured(network, SENSOR, start, measured * scale)
            save_simulated(network, SENSOR, start, simulated * scale)
        results = {}
        for org, network in ((orgs.a, net_a), (orgs.b, net_b)):
            with rls.context(rls.for_organization(org)), task_session() as db:
                results[org] = detection.run_network(db, network)
        yield SimpleNamespace(net_a=net_a, net_b=net_b, results=results)


def test_each_detection_only_sees_its_own_sensor(orgs, leaks):
    assert leaks.results[orgs.a]["new_alerts"] == 0 and leaks.results[orgs.b]["new_alerts"] == 2
    for org, network, low, high in ((orgs.a, leaks.net_a, 5, 200), (orgs.b, leaks.net_b, 500, 20000)):
        with rls.context(rls.for_organization(org)), SessionLocal() as db:
            (sensor,) = detection.night_flow(db, network)["sensors"]
            flows = [n["min_flow"] for n in sensor["nights"] if n["min_flow"] is not None]
            assert sensor["node_id"] == SENSOR and low < min(flows) <= max(flows) < high
            assert detection.list_detections(db, network)["total"] == 2


@pytest.mark.parametrize("table", DETECTION_TABLES)
def test_the_database_only_gives_the_detections_of_each_one(orgs, leaks, table):
    query = text(f"SELECT DISTINCT network_id FROM {table} WHERE network_id IN (:a, :b)")
    networks = {"a": leaks.net_a, "b": leaks.net_b}
    own_a = set() if table == "alerts" else {leaks.net_a}
    for context, expected in (
        (rls.for_organization(orgs.a), own_a),
        (rls.for_organization(orgs.b), {leaks.net_b}),
        (rls.CLOSED, set()),
        (rls.SYSTEM, own_a | {leaks.net_b}),
    ):
        with rls.context(context), SessionLocal() as db:
            assert set(db.execute(query, networks).scalars()) == expected, context


def test_the_api_of_the_detections_does_not_cross_organizations(client, orgs, leaks):
    for token, own, other in (
        (orgs.token_a, leaks.net_a, leaks.net_b),
        (orgs.token_b, leaks.net_b, leaks.net_a),
    ):
        headers = {"Authorization": f"Bearer {token}"}
        for path in ("night-flow", "detections"):
            url = f"/api/v1/analytics/{path}"
            assert client.get(url, params={"network_id": own}, headers=headers).status_code == 200
            assert client.get(url, params={"network_id": other}, headers=headers).status_code == 404
    seen = client.get(
        "/api/v1/alerts/", params={"origin": "analitica"}, headers={"Authorization": f"Bearer {orgs.token_a}"}
    ).json()["alerts"]
    assert leaks.net_b not in {a["network_id"] for a in seen}


@pytest.mark.parametrize("table", DETECTION_TABLES)
def test_a_detection_cannot_be_written_in_the_network_of_the_other(orgs, leaks, table):
    statement = {
        "night_flows": """
            INSERT INTO night_flows (network_id, node_id, night, min_flow, min_flow_at, measured_hours, required_hours,
                                     window_start_hour, window_end_hour)
            VALUES (:r, 'SYN-X', '2020-01-01', 1, now(), 3, 2, 2, 5)
        """,
        "anomaly_detections": """
            INSERT INTO anomaly_detections (network_id, node_id, anomaly_score, method, parameters, evidence)
            VALUES (:r, 'SYN-X', 1, 'cusum_mnf', '{}', '{}')
        """,
        "alerts": """
            INSERT INTO alerts (network_id, node_id, type, severity, origin, detail, organization_id)
            VALUES (:r, 'SYN-X', 'caudal_nocturno_alto', 'warning', 'analitica',
                    '{"tipo_sensor": "caudal", "metodo": "cusum_mnf"}', :o)
        """,
    }[table]
    params = {"r": leaks.net_b} | ({"o": orgs.a} if table == "alerts" else {})
    with rls.context(rls.for_organization(orgs.a)), SessionLocal() as db:
        with pytest.raises(DBAPIError, match="row-level security"):
            db.execute(text(statement), params)
    with rls.context(rls.for_organization(orgs.a)), SessionLocal() as db:
        change = {
            "night_flows": "reason = reason",
            "anomaly_detections": "metric = metric",
            "alerts": "is_active = FALSE",
        }
        touched = db.execute(text(f"UPDATE {table} SET {change[table]} WHERE network_id = :r"), {"r": leaks.net_b})
        assert touched.rowcount == 0  # type: ignore[attr-defined]


def test_a_detection_task_of_one_does_not_touch_the_other(orgs, leaks, enabled):
    count = text("SELECT (SELECT count(*) FROM night_flows) + (SELECT count(*) FROM anomaly_detections)")
    with SessionLocal() as db:
        before = db.execute(count).scalar()
    with rls.context(rls.CLOSED):
        outcome = analytics_tasks.detect_network.apply(
            kwargs={"network_id": leaks.net_b}, headers=rls.for_organization(orgs.a).headers()
        )
    assert outcome.failed() and str(outcome.result) == f"Red no encontrada ({leaks.net_b})"
    with SessionLocal() as db:
        assert db.execute(count).scalar() == before
    for context in (rls.SYSTEM, rls.CLOSED):
        with rls.context(context), pytest.raises(PermissionError, match="contexto de su organización"):
            analytics_tasks.detect_network(leaks.net_a)
    with rls.context(rls.CLOSED):
        own = analytics_tasks.detect_network.apply(
            kwargs={"network_id": leaks.net_b}, headers=rls.for_organization(orgs.b).headers()
        )
    assert own.successful() and own.result["evaluated"] == 2 and own.result["new_alerts"] == 0


def test_the_schedule_sends_each_detection_in_its_organization(orgs, leaks, enabled, monkeypatch):
    sent = {}

    def capture(name, args=None, kwargs=None, task_id=None, **_):
        assert name == detection.TASK_NAME
        sent[kwargs["network_id"]] = (rls.current(), task_id)

    monkeypatch.setattr(celery_app, "send_task", capture)
    try:
        with rls.context(rls.CLOSED):  # as beat sends it
            outcome = analytics_tasks.schedule_detections.apply()
        assert outcome.successful(), outcome.result
        assert sent[leaks.net_a][0] == rls.for_organization(orgs.a)
        assert sent[leaks.net_b][0] == rls.for_organization(orgs.b)
    finally:
        with owner_session() as db:
            db.execute(text("DELETE FROM async_tasks WHERE id = ANY(:t)"), {"t": [t for _, t in sent.values()]})


# ─── E1c: roughness ─────────────────────────────────────────────────────────

CALIBRATIONS = "/api/v1/calibrations"


@pytest.fixture
def rough(orgs, isolated_storage, tmp_path, monkeypatch):
    """The two organizations with the same points; only the real pipes of B have another roughness."""
    monkeypatch.setattr(calibration, "CALIBRATION_WORK_DIR", str(tmp_path / "trabajo"))
    sent = []
    monkeypatch.setattr(
        celery_app, "send_task", lambda name, args=None, kwargs=None, task_id=None, **_: sent.append((kwargs, task_id))
    )
    with calibrated_network("sintetico_e1c_ra") as a, calibrated_network("sintetico_e1c_rb", orgs.b) as b:
        save_pressures(a[0], measure(tmp_path, 1, factors={}))
        save_pressures(b[0], measure(tmp_path, 1, factors=TRUTH))
        yield SimpleNamespace(net_a=a[0], base_a=a[1], net_b=b[0], base_b=b[1], sent=sent)


def _request_both(client, orgs, rough) -> tuple[int, int]:
    ids = []
    for token, base in ((orgs.token_a, rough.base_a), (orgs.token_b, rough.base_b)):
        r = client.post(f"{CALIBRATIONS}/{base}/roughness", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 202, r.text
        ids.append(r.json()["calibration_id"])
    return ids[0], ids[1]


def _run(kwargs, task_id, organization: int):
    with rls.context(rls.CLOSED):
        return calibration.run_roughness_pipeline.apply(
            kwargs=kwargs, task_id=task_id, headers=rls.for_organization(organization).headers()
        )


def test_each_roughness_calibration_only_sees_its_own_measurements(client, orgs, rough):
    new_a, new_b = _request_both(client, orgs, rough)
    results = [_run(*sent, org).result for sent, org in zip(rough.sent, (orgs.a, orgs.b), strict=True)]
    # A has nothing to correct, B does: with any mix both would come out the same
    assert [r["estado"] for r in results] == ["pechoso", "pendiente_aprobacion"], results

    for token, own, other, other_base in (
        (orgs.token_a, new_a, new_b, rough.base_b),
        (orgs.token_b, new_b, new_a, rough.base_a),
    ):
        headers = {"Authorization": f"Bearer {token}"}
        assert client.get(f"{CALIBRATIONS}/{own}/groups", headers=headers).status_code == 200
        assert client.get(f"{CALIBRATIONS}/{other}/groups", headers=headers).status_code == 404
        assert client.get(f"{CALIBRATIONS}/history/{other}", headers=headers).status_code == 404
        assert client.post(f"{CALIBRATIONS}/{other_base}/roughness", headers=headers).status_code == 404

    query = text("SELECT DISTINCT network_id FROM calibration_roughness_groups WHERE network_id IN (:a, :b)")
    for context, expected in (
        (rls.for_organization(orgs.a), {rough.net_a}),
        (rls.for_organization(orgs.b), {rough.net_b}),
        (rls.CLOSED, set()),
        (rls.SYSTEM, {rough.net_a, rough.net_b}),
    ):
        with rls.context(context), SessionLocal() as db:
            assert set(db.execute(query, {"a": rough.net_a, "b": rough.net_b}).scalars()) == expected, context


def test_a_roughness_task_of_one_does_not_touch_the_other(client, orgs, rough):
    _, new_b = _request_both(client, orgs, rough)
    outcome = _run(rough.sent[1][0], None, orgs.a)
    assert outcome.failed() and str(outcome.result) == f"Calibración de rugosidad no encontrada ({new_b})"
    with SessionLocal() as db:
        status = db.execute(text("SELECT status FROM calibrations WHERE id = :i"), {"i": new_b}).scalar_one()
        assert status == "ejecutando"
        assert (
            db.execute(
                text("SELECT count(*) FROM calibration_roughness_groups WHERE calibration_id = :i"), {"i": new_b}
            ).scalar_one()
            == 0
        )


@pytest.mark.parametrize("context", [rls.SYSTEM, rls.CLOSED])
def test_a_roughness_calibration_does_not_run_without_an_organization(context):
    with rls.context(context), pytest.raises(PermissionError, match="contexto de su organización"):
        calibration.run_roughness_pipeline(1)


def test_the_groups_and_the_base_of_the_other_cannot_be_used(client, orgs, rough):
    new_a, new_b = _request_both(client, orgs, rough)
    group = text("""
        INSERT INTO calibration_roughness_groups (calibration_id, network_id, name, min_diameter_mm, max_diameter_mm,
               pipe_count, length_m, min_factor, max_factor, factor, is_identifiable, is_at_limit, note)
        VALUES (:c, :r, 'X', 100, 100, 1, 1, 0.5, 1.3, 1, FALSE, FALSE, 'SINTETICO')
    """)
    own = rls.for_organization(orgs.a)
    with rls.context(own), SessionLocal() as db, pytest.raises(DBAPIError, match="row-level security"):
        db.execute(group, {"c": new_b, "r": rough.net_b})
    base = text("""
        INSERT INTO calibrations (network_id, period_month, period_year, status, type, base_calibration_id)
        VALUES (:r, 4, 2026, 'error', 'rugosidad', :b)
    """)
    # The keys carry the network, so not even the system mode can cross them
    for context in (own, rls.SYSTEM):
        with rls.context(context), SessionLocal() as db:
            with pytest.raises(DBAPIError, match="fk_roughness_groups_calibration"):
                db.execute(group, {"c": new_b, "r": rough.net_a})
        with rls.context(context), SessionLocal() as db, pytest.raises(DBAPIError, match="fk_calibrations_base"):
            db.execute(base, {"r": rough.net_a, "b": rough.base_b})
    with rls.context(own), SessionLocal() as db:
        db.execute(group, {"c": new_a, "r": rough.net_a})
        for change in (
            "UPDATE calibration_roughness_groups SET factor = 1",
            "DELETE FROM calibration_roughness_groups",
        ):
            with pytest.raises(DBAPIError, match="permission denied"), db.begin_nested():
                db.execute(text(change))
        with pytest.raises(DomainError):
            roughness_runs.groups_of(db, new_b)
        db.rollback()


# ─── E1c2: IPUF balances ───────────────────────────────────────────────────


def test_ipuf_balances_do_not_cross_organizations(client, orgs):
    url = "/api/v1/analytics/ipuf-balance"
    payload_a = {
        "network_id": orgs.net_a,
        "period_start": "2026-02-01",
        "period_end": "2026-02-28",
        "inflow_m3": 12000,
        "inflow_source": "macromedicion",
        "billed_m3": 9000,
        "billed_subscribers": 400,
    }
    payload_b = {**payload_a, "network_id": orgs.net_b, "inflow_m3": 99000}
    try:
        ra = client.post(url, json=payload_a, headers={"Authorization": f"Bearer {orgs.token_a}"})
        rb = client.post(url, json=payload_b, headers={"Authorization": f"Bearer {orgs.token_b}"})
        assert ra.status_code == 201 and rb.status_code == 201
        id_a, id_b = ra.json()["id"], rb.json()["id"]

        for token, own, other, other_id in (
            (orgs.token_a, orgs.net_a, orgs.net_b, id_b),
            (orgs.token_b, orgs.net_b, orgs.net_a, id_a),
        ):
            headers = {"Authorization": f"Bearer {token}"}
            assert client.get(url, params={"network_id": own}, headers=headers).status_code == 200
            assert client.get(url, params={"network_id": other}, headers=headers).status_code == 404
            assert client.post(url, json={**payload_a, "network_id": other}, headers=headers).status_code == 404
            bad_replace = {
                **payload_a,
                "network_id": own,
                "period_start": "2026-03-01",
                "period_end": "2026-03-31",
                "replaces_id": other_id,
            }
            assert client.post(url, json=bad_replace, headers=headers).status_code == 404

        query = text("SELECT DISTINCT network_id FROM ipuf_balances WHERE network_id IN (:a, :b)")
        for context, expected in (
            (rls.for_organization(orgs.a), {orgs.net_a}),
            (rls.for_organization(orgs.b), {orgs.net_b}),
            (rls.CLOSED, set()),
            (rls.SYSTEM, {orgs.net_a, orgs.net_b}),
        ):
            with rls.context(context), SessionLocal() as db:
                assert set(db.execute(query, {"a": orgs.net_a, "b": orgs.net_b}).scalars()) == expected, context

        # Composite FK prevents cross-network replaces_id even in system mode
        for context in (rls.for_organization(orgs.a), rls.SYSTEM):
            with (
                rls.context(context),
                SessionLocal() as db,
                pytest.raises(DBAPIError, match="fk_ipuf_balances_replaces"),
            ):
                db.execute(
                    text("""
                    INSERT INTO ipuf_balances (network_id, period_start, period_end, inflow_m3, inflow_source,
                                               billed_m3, billed_subscribers, replaces_id, created_by)
                    VALUES (:r, '2026-04-01', '2026-04-30', 1000, 'macromedicion', 700, 10, :other,
                            (SELECT MIN(id) FROM users))
                """),
                    {"r": orgs.net_a, "other": id_b},
                )
    finally:
        with owner_session() as db:
            db.execute(
                text("DELETE FROM ipuf_balances WHERE network_id IN (:a, :b)"),
                {"a": orgs.net_a, "b": orgs.net_b},
            )
