# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E1a: demand forecast. Every series here is SYNTHETIC (tests/forecast_data.py): the errors are not published."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.core import rls
from api.core.database import SessionLocal, task_session
from api.core.errors import DomainError
from api.core.problems import FORECAST_HISTORY_MESSAGE, handle_database
from api.services import ai_telemetry, overview
from api.services.analytics import forecast
from core.config import settings
from tests.forecast_data import last_full_hour, save_flow, synthetic_flow, synthetic_network
from tests.owner_db import owner_session

ROOT = Path(__file__).resolve().parents[1]
GOOD, SHORT, GAP, OLD, SEEDED, SILENT = "SYN-BUENO", "SYN-CORTO", "SYN-HUECO", "SYN-VIEJO", "SYN-PRUEBA", "SYN-MUDO"
FORECAST = "/api/v1/analytics/forecast"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def network(client):
    """One sensor with enough flow and the ways of not having it."""
    with synthetic_network("sintetico_e1a", [GOOD, SHORT, GAP, OLD, SEEDED, SILENT]) as network_id:
        flow = synthetic_flow()
        save_flow(network_id, GOOD, flow)
        save_flow(network_id, SHORT, flow[-600:])
        save_flow(network_id, GAP, flow[:-100] + flow[-99:])
        save_flow(network_id, OLD, synthetic_flow(end=last_full_hour() - timedelta(hours=8)))
        save_flow(network_id, SEEDED, flow, samples=-1)
        yield network_id


@pytest.fixture(scope="module")
def result():
    return forecast.forecast_series(synthetic_flow())


@pytest.fixture(scope="module")
def done(network):
    """The network after a run of its task."""
    with rls.context(rls.for_organization(1)), task_session() as db:
        return forecast.run_network(db, network, "sintetico-e1a-1")


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(settings, "analytics_enabled", True)


# ─── The fit ────────────────────────────────────────────────────────────────


def test_the_result_repeats_to_the_last_decimal(result):
    assert forecast.forecast_series(synthetic_flow()) == result


def test_it_compares_the_four_models_and_publishes_the_best(result):
    assert set(result["metrics"]) == {"seasonal_naive_24", "seasonal_naive_168", "mstl", "gradient_boosting"}
    errors = {name: m["mae"] for name, m in result["metrics"].items()}
    assert result["mae"] == errors[result["model"]] == min(errors.values())
    assert result["baseline_mae"] == errors["seasonal_naive_168"]
    assert result["beats_baseline"] is (result["mae"] < result["baseline_mae"])
    hours = [h for h, _ in result["hours"]]
    first = last_full_hour() + timedelta(hours=1)
    assert hours == [first + timedelta(hours=i) for i in range(24)]


def test_the_error_of_the_baseline_is_the_one_of_the_seven_reserved_days(result):
    """Calculated by hand: each of the last 168 hours against the same one a week before."""
    values = [v for _, v in synthetic_flow()]
    by_hand = sum(abs(values[-168 + i] - values[-336 + i]) for i in range(168)) / 168
    assert result["baseline_mae"] == pytest.approx(by_hand, abs=1e-6)


def test_the_validation_never_sees_the_hours_it_forecasts():
    """Changing the last day cannot change what was forecast for the days before it: only its own error."""
    normal, changed = synthetic_flow(), synthetic_flow()
    changed[-24:] = [(h, v * 3) for h, v in changed[-24:]]
    error = {k: forecast.forecast_series(s)["metrics"] for k, s in (("normal", normal), ("changed", changed))}
    actual, tripled = [v for _, v in normal[-24:]], [v for _, v in changed[-24:]]
    same_hour_before = [v for _, v in normal[-192:-168]]
    difference = sum(abs(t - b) - abs(a - b) for a, t, b in zip(actual, tripled, same_hour_before, strict=True)) / 168
    before, after = (error[k]["seasonal_naive_168"]["mae"] for k in ("normal", "changed"))
    assert after - before == pytest.approx(difference, abs=1e-5)
    for model in ("mstl", "gradient_boosting"):
        # A model that had seen the tripled day would not fail by almost all of it
        assert error["changed"][model]["mae"] > 0.9 * sum(t - a for a, t in zip(actual, tripled, strict=True)) / 168


def test_when_nothing_beats_last_week_it_publishes_it_and_says_so():
    week = [v for _, v in synthetic_flow(168)]
    end = last_full_hour()
    exact = [(end - timedelta(hours=719 - i), week[i % 168]) for i in range(720)]
    r = forecast.forecast_series(exact)
    assert (r["model"], r["beats_baseline"], r["mae"], r["baseline_mae"]) == ("seasonal_naive_168", False, 0.0, 0.0)
    assert [v for _, v in r["hours"]] == pytest.approx([week[(720 + i) % 168] for i in range(24)])
    assert r["metrics"]["seasonal_naive_168"]["mase"] is None  # it would divide by zero


def test_a_sensor_in_zero_gives_zeros_and_no_percentages():
    end = last_full_hour()
    r = forecast.forecast_series([(end - timedelta(hours=671 - i), 0.0) for i in range(672)])
    assert {v for _, v in r["hours"]} == {0.0} and r["beats_baseline"] is False
    assert r["metrics"]["mstl"]["wape"] is None


def test_the_flow_is_only_negative_if_it_was_measured():
    end = last_full_hour()
    spikes = [(end - timedelta(hours=719 - i), 50.0 if i % 24 == 7 else 0.0) for i in range(720)]
    assert min(v for _, v in forecast.forecast_series(spikes)["hours"]) >= 0


def test_a_short_or_broken_series_is_refused():
    flow = synthetic_flow()
    with pytest.raises(ValueError, match="necesita 672 horas y hay 671"):
        forecast.forecast_series(flow[-671:])
    with pytest.raises(ValueError, match="horas faltantes"):
        forecast.forecast_series(flow[:300] + flow[301:])


def test_the_holidays_of_colombia_without_internet(monkeypatch):
    import socket

    import pandas as pd

    def closed(*_, **__):
        raise AssertionError("El calendario de festivos salió a la red")

    monkeypatch.setattr(socket.socket, "connect", closed)
    # Independence; Epiphany moved to Monday (Ley 51 de 1983); Good Friday; and two working days
    days = pd.DatetimeIndex(["2026-07-20", "2026-01-12", "2026-04-03", "2026-01-06", "2026-07-21"])
    assert forecast._holiday(days) == [1, 1, 1, 0, 0]


def test_the_api_starts_without_loading_the_models():
    code = (
        "import api.main, sys; "
        "print(sorted({m.split('.')[0] for m in sys.modules} & {'statsforecast', 'mlforecast', 'sklearn', 'torch'}))"
    )
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True, cwd=ROOT)
    assert out.stdout.strip().splitlines()[-1] == "[]"


# ─── The run of a network ───────────────────────────────────────────────────


def test_only_the_sensor_with_enough_data_has_a_forecast(network, done):
    assert done["forecast_sensors"] == 1
    reasons = {r["node_id"]: r["reason"] for r in done["without_forecast"]}
    assert set(reasons) == {SHORT, GAP, OLD}  # SEEDED is test data and SILENT never measured
    assert reasons[SHORT].endswith("necesita 672 horas seguidas de caudal medido y hay 600")
    assert reasons[GAP].endswith("hay 99")  # a gap is not filled: what counts is what came after it
    assert reasons[OLD].startswith("Sin datos recientes")
    with SessionLocal() as db:
        run = db.execute(text("SELECT * FROM forecast_runs WHERE network_id = :r"), {"r": network}).mappings().one()
        hours = db.execute(
            text("""SELECT "timestamp", horizon_hours, model, network_id, node_id FROM demand_forecasts
                     WHERE run_id = :i ORDER BY "timestamp" """),
            {"i": run["id"]},
        ).all()
    assert (run["node_id"], run["data_source"], run["observation_count"]) == (GOOD, "telemetria", 720)
    assert (run["horizon_hours"], run["validation_windows"], run["random_seed"]) == (24, 7, forecast.RANDOM_SEED)
    assert run["beats_baseline"] is (run["mae"] < run["baseline_mae"])
    assert set(run["versions"]) == set(forecast.LIBRARIES)
    assert run["data_until"] == last_full_hour() + timedelta(hours=1) == hours[0].timestamp
    assert [h.horizon_hours for h in hours] == list(range(1, 25))
    assert {(h.model, h.network_id, h.node_id) for h in hours} == {(run["model"], network, GOOD)}


def test_a_redelivered_task_does_not_repeat_the_work(network, done, monkeypatch):
    monkeypatch.setattr(forecast, "forecast_series", lambda _: pytest.fail("volvió a ajustar"))
    with rls.context(rls.for_organization(1)), task_session() as db:
        assert forecast.run_network(db, network, "sintetico-e1a-1") == done
        assert (
            db.execute(text("SELECT count(*) FROM forecast_runs WHERE network_id = :r"), {"r": network}).scalar() == 1
        )


def test_a_failed_fit_is_told_and_does_not_leave_a_run(network, done, monkeypatch):
    def broken(_):
        raise RuntimeError("no converge")

    monkeypatch.setattr(forecast, "forecast_series", broken)
    with rls.context(rls.for_organization(1)), task_session() as db:
        with pytest.raises(RuntimeError, match="falló en los 1 sensores"):
            forecast.run_network(db, network, "sintetico-e1a-falla")
        assert not db.execute(text("SELECT 1 FROM forecast_runs WHERE task_id = 'sintetico-e1a-falla'")).first()


def test_the_time_limit_is_not_taken_for_a_failed_fit(network, done, monkeypatch):
    def out_of_time(_):
        raise SoftTimeLimitExceeded

    monkeypatch.setattr(forecast, "forecast_series", out_of_time)
    with rls.context(rls.for_organization(1)), task_session() as db, pytest.raises(SoftTimeLimitExceeded):
        forecast.run_network(db, network, "sintetico-e1a-tiempo")


# ─── What the database does not accept ──────────────────────────────────────


@pytest.mark.parametrize(
    "change",
    ["data_source = 'simulacion'", "beats_baseline = NOT beats_baseline", "mae = 'NaN'", "data_until = data_from"],
)
def test_a_run_cannot_be_dishonest(network, done, change):
    """Not even the owner of the tables can store it."""
    with owner_session() as db, pytest.raises(DBAPIError, match="ck_forecast_runs"):
        with db.begin_nested():
            db.execute(text(f"UPDATE forecast_runs SET {change} WHERE network_id = :r"), {"r": network})


@pytest.mark.parametrize("sql", ["UPDATE forecast_runs SET mae = 0", "DELETE FROM forecast_runs"])
@pytest.mark.parametrize("context", [rls.SYSTEM, rls.for_organization(1)])
def test_a_run_is_only_inserted_and_read(done, sql, context):
    with rls.context(context), SessionLocal() as db, pytest.raises(DBAPIError, match="permission denied"):
        db.execute(text(sql))


def test_a_network_with_history_is_not_deleted_and_the_message_is_clear(network, done):
    import asyncio
    import json

    with SessionLocal() as db, pytest.raises(DBAPIError) as failure:
        db.execute(text("DELETE FROM networks WHERE id = :r"), {"r": network})
    response = asyncio.run(handle_database(None, failure.value))  # type: ignore[arg-type]
    assert response.status_code == 409
    assert json.loads(response.body)["detail"] == FORECAST_HISTORY_MESSAGE


def test_another_database_error_is_still_a_500(network):
    import asyncio

    with SessionLocal() as db, pytest.raises(DBAPIError) as failure:
        db.execute(text("SELECT 1 / 0"))
    with pytest.raises(DBAPIError):
        asyncio.run(handle_database(None, failure.value))  # type: ignore[arg-type]


# ─── API ────────────────────────────────────────────────────────────────────


def test_the_forecast_comes_with_its_error_and_the_reasons(client, admin_token, network, done):
    r = client.get(FORECAST, params={"network_id": network}, headers=_headers(admin_token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["is_available"] is True and body["message"] is None
    sensors = {s["node_id"]: s for s in body["sensors"]}
    assert set(sensors) == {GOOD, SHORT, GAP, OLD}
    good = sensors[GOOD]
    assert 23 <= len(good["hours"]) <= 24 and good["run"]["data_source"] == "telemetria"
    assert good["run"]["metrics"]["seasonal_naive_168"]["mae"] == good["run"]["baseline_mae"]
    for node_id in (SHORT, GAP, OLD):
        assert sensors[node_id]["hours"] == [] and sensors[node_id]["run"] is None
        assert sensors[node_id]["message"].startswith("Sin datos")
    only = client.get(FORECAST, params={"network_id": network, "node_id": SILENT}, headers=_headers(admin_token)).json()
    assert only["is_available"] is False and [s["node_id"] for s in only["sensors"]] == [SILENT]
    assert only["sensors"][0]["message"] == ai_telemetry.NO_SENSORS_FORECAST_MESSAGE


def test_the_runs_are_listed_with_every_model(client, admin_token, network, done):
    r = client.get(f"{FORECAST}/runs", params={"network_id": network}, headers=_headers(admin_token))
    assert r.status_code == 200, r.text
    (run,) = r.json()["runs"]
    assert len(run["metrics"]) == 4 and "task_id" not in run
    empty = client.get(
        f"{FORECAST}/runs", params={"network_id": network, "node_id": SHORT}, headers=_headers(admin_token)
    )
    assert empty.json()["runs"] == []


def test_the_old_route_reads_the_table_and_keeps_its_shape(client, admin_token, network, done):
    params = {"nodes": f"{GOOD},{SHORT}", "network_id": network}
    r = client.get("/api/v1/kpis/demand-forecast", params=params, headers=_headers(admin_token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {
        "model_trained", "trained_at", "nodes_requested", "nodes_found", "forecasts", "without_telemetry", "message",
    }  # fmt: skip
    assert (body["model_trained"], body["nodes_requested"], body["nodes_found"]) == (True, 2, 1)
    assert body["without_telemetry"] is False and body["trained_at"]
    (node,) = body["forecasts"]
    assert node["node_id"] == GOOD and node["mae"] <= node["baseline_mae"]
    assert [h["hour"] for h in node["forecasts"]] == list(range(len(node["forecasts"])))
    assert all(h["demand_ls"] >= 0 and -0.5 < h["normalized_demand"] < 1.5 for h in node["forecasts"])


def test_the_old_route_says_why_that_sensor_has_none(client, admin_token, network, done):
    params = {"nodes": SHORT, "network_id": network}
    body = client.get("/api/v1/kpis/demand-forecast", params=params, headers=_headers(admin_token)).json()
    assert body["forecasts"] == [] and body["model_trained"] is False and body["without_telemetry"] is True
    assert body["message"].endswith("hay 600")


def test_an_expired_forecast_is_not_shown_as_current(client, admin_token, network, done):
    from tests.owner_db import owner_sql

    move = 'UPDATE demand_forecasts SET "timestamp" = "timestamp" {} interval \'2 days\' WHERE network_id = :r'
    owner_sql(move.format("-"), r=network)
    try:
        body = client.get(FORECAST, params={"network_id": network}, headers=_headers(admin_token)).json()
        assert body["is_available"] is False and body["message"] == forecast.EXPIRED_MESSAGE
        params = {"nodes": GOOD, "network_id": network}
        old = client.get("/api/v1/kpis/demand-forecast", params=params, headers=_headers(admin_token)).json()
        assert old["forecasts"] == [] and old["message"] == forecast.EXPIRED_MESSAGE
        assert old["without_telemetry"] is False
        with SessionLocal() as db:
            ai = overview.dashboard(db, network)["ai"]
        assert ai["last_forecast"] is None and ai["forecast_error_pct"] is None
    finally:
        owner_sql(move.format("+"), r=network)


def test_the_overview_tells_the_date_of_the_run_and_not_the_one_forecast(client, admin_token, network, done):
    r = client.get("/api/v1/overview/dashboard", params={"network_id": network}, headers=_headers(admin_token))
    assert r.status_code == 200, r.text
    ai = r.json()["ai"]
    assert datetime.fromisoformat(ai["last_forecast"]) <= datetime.now(UTC)
    assert ai["forecast_model"] in forecast._statistical_models() | {"gradient_boosting": None}
    assert ai["forecast_error_pct"] == r.json()["ai_mape"] > 0
    r = client.get("/api/v1/overview/timeline", params={"network_id": network}, headers=_headers(admin_token))
    (event,) = [e for e in r.json()["events"] if e["type"] == "forecast"]
    assert datetime.fromisoformat(event["timestamp"]) <= datetime.now(UTC) and event["metadata"] == "Para 1 sensor"


def test_the_status_agrees_with_the_forecast(client, admin_token, network):
    r = client.get("/api/v1/ai/status", params={"network_id": network}, headers=_headers(admin_token))
    status = r.json()["forecast"]
    assert status["is_available"] is True and status["flow"]["enough_nodes"] == [GOOD]
    assert status["flow"]["required_hours"] == 672 and status["flow"]["sensors"] == 4


def test_the_roles(client, admin_token, operator_token, network, done, enabled):
    params = {"network_id": network}
    assert client.get(FORECAST, params=params).status_code == 401
    assert client.get(FORECAST, params=params, headers=_headers(operator_token)).status_code == 200
    assert client.get(f"{FORECAST}/runs", params=params, headers=_headers(operator_token)).status_code == 403
    assert client.post(f"{FORECAST}/execute", params=params, headers=_headers(operator_token)).status_code == 403


def test_an_unknown_network_is_a_404(client, admin_token, enabled):
    params = {"network_id": 987654}
    for method, path in (("get", FORECAST), ("get", f"{FORECAST}/runs"), ("post", f"{FORECAST}/execute")):
        assert getattr(client, method)(path, params=params, headers=_headers(admin_token)).status_code == 404


# ─── Execute, tasks and the switch ──────────────────────────────────────────


@pytest.fixture
def sent(monkeypatch):
    """What would reach the broker, with the context it would travel with."""
    from core.celery_app import celery_app

    messages = []

    def capture(name, args=None, kwargs=None, task_id=None, **_):
        messages.append((name, kwargs, rls.current().organization_id, task_id))

    monkeypatch.setattr(celery_app, "send_task", capture)
    yield messages
    with owner_session() as db:
        db.execute(text("DELETE FROM async_tasks WHERE id = ANY(:i)"), {"i": [m[3] for m in messages]})


def _execute(client, token, network_id):
    return client.post(f"{FORECAST}/execute", params={"network_id": network_id}, headers=_headers(token))


def test_it_is_off_unless_someone_turns_it_on(client, admin_token, network, sent):
    from api.tasks import analytics_tasks
    from core.config import Settings

    assert Settings.model_fields["analytics_enabled"].default is False
    r = _execute(client, admin_token, network)
    assert r.status_code == 409 and r.json()["detail"] == forecast.DISABLED_MESSAGE
    assert analytics_tasks.schedule_forecasts() == {"message": forecast.DISABLED_MESSAGE, "networks": []}
    with rls.context(rls.for_organization(1)):
        assert analytics_tasks.forecast_network(network)["message"] == forecast.DISABLED_MESSAGE
    assert sent == []


def test_execute_enqueues_once(client, admin_token, network, enabled, sent):
    r = _execute(client, admin_token, network)
    assert r.status_code == 202, r.text
    assert sent == [(forecast.TASK_NAME, {"network_id": network}, 1, r.json()["task_id"])]
    second = _execute(client, admin_token, network)
    assert second.status_code == 409 and second.json()["detail"] == forecast.RUNNING_MESSAGE
    assert len(sent) == 1


def test_execute_without_data_says_why(client, admin_token, enabled, sent):
    with synthetic_network("sintetico_e1a_vacia", ["SYN-X"]) as empty:
        r = _execute(client, admin_token, empty)
        assert r.status_code == 409 and r.json()["detail"] == ai_telemetry.NO_SENSORS_FORECAST_MESSAGE
        save_flow(empty, "SYN-X", synthetic_flow(30))
        assert _execute(client, admin_token, empty).json()["detail"].endswith("hay 30")
    assert sent == []


def test_the_task_runs_from_the_message_to_the_table(network, enabled):
    """With its own network, so the run does not disturb the other tests."""
    from api.tasks.analytics_tasks import forecast_network

    with synthetic_network("sintetico_e1a_tarea", ["SYN-T"]) as other:
        save_flow(other, "SYN-T", synthetic_flow(672))
        headers = rls.for_organization(1, 1).headers()
        with rls.context(rls.CLOSED):  # as in a worker: the context comes in the message
            outcome = forecast_network.apply(kwargs={"network_id": other}, headers=headers)
        assert outcome.successful(), outcome.result
        assert outcome.result["forecast_sensors"] == 1
        with SessionLocal() as db:
            task_id = db.execute(text("SELECT task_id FROM forecast_runs WHERE network_id = :r"), {"r": other}).scalar()
        assert task_id == outcome.id


def test_the_queue_is_never_the_one_of_ml():
    from core.celery_app import ANALYTICS_BEAT_TASKS, LIMITS, ML_BEAT_TASKS, celery_app

    for task in ("schedule_forecasts", "forecast_network", "schedule_detections", "detect_network"):
        name = f"api.tasks.analytics_tasks.{task}"
        assert celery_app.amqp.router.route({}, name)["queue"].name == "simulation_batch"
        assert name in LIMITS
    assert {t["task"] for t in ANALYTICS_BEAT_TASKS.values()} == {
        "api.tasks.analytics_tasks.schedule_forecasts",
        "api.tasks.analytics_tasks.schedule_detections",
    }
    assert list(ML_BEAT_TASKS) == ["detect-stumpy-anomalies"]


def test_a_user_that_cannot_see_the_network_does_not_learn_it_exists(network):
    with rls.context(rls.for_organization(987654)), SessionLocal() as db, pytest.raises(DomainError) as failure:
        forecast.latest_forecast(db, network)
    assert failure.value.status == 404
