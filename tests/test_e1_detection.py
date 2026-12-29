# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E1b: possible leaks by minimum night flow and by the difference with the model, on SYNTHETIC data.

The seeds are declared here and none is chosen by its result: the rates come from seeds 1 to 500, and the tests
with the database use seed 1, the first one.
"""

from __future__ import annotations

import json
import threading
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from api.core import rls
from api.core.database import SessionLocal
from api.core.errors import DomainError
from api.services import overview, visits
from api.services.analytics import detection
from api.services.analytics.cusum import BASELINE_DAYS, evaluate
from api.tasks import analytics_tasks
from core.config import settings
from tests.detection_data import (
    MODEL,
    clean,
    detection_network,
    lasting_errors,
    local_midnight,
    night_points,
    residual_points,
    save_measured,
    save_simulated,
    synthetic_hours,
)

SEED = 1
SEEDS = range(1, 501)
K, H = 0.5, 5.0  # the seeded values of CUSUM_K and CUSUM_H
H_RESIDUAL = 10.0  # and of CUSUM_H_RESIDUO
SOURCE, JUNCTION = "SYN-FUENTE", "SYN-NUDO"
ANALYTICS = "/api/v1/analytics"
FIRST = date(2025, 1, 6)
QUIET_DAYS = BASELINE_DAYS + 14
LEAK_HOUR = QUIET_DAYS * 24 + 14  # 14:00, as in the guide


# ─── The method, without a database ─────────────────────────────────────────


def _first_over(points: list[tuple[date, float]], h: float) -> date | None:
    return next((day for day, total in evaluate(points, K, h).cusum.items() if total > h), None)


def test_the_published_rates_are_the_real_ones():
    """
    Real result of every seed from 1 to 500, with the rules as they are seeded. It is not a goal: if the method
    changes, these figures and those of the report
    (docs/verificaciones/2026-12-29-e1b-posibles-fugas.md) change with it.

    The criterion of the stage (leak of 2 L/s over 40: 5 days by the difference, 25 by the night flow; no false
    alarm in 365 nights) holds for most seeds, not for all. With the limit of the night flow (5), the difference
    would alarm without a leak in almost half of the years: that is why it has its own.
    """
    control = {"night": 0, "residual": 0, "residual_with_5": 0}
    delays: dict[str, list[int | None]] = {"night": [], "residual": []}
    start = BASELINE_DAYS + 30
    for seed in SEEDS:
        measured, simulated = synthetic_hours(seed, BASELINE_DAYS + 365)
        control["night"] += _first_over(night_points(measured, FIRST), H) is not None
        difference = residual_points(measured, simulated, FIRST)
        control["residual"] += _first_over(difference, H_RESIDUAL) is not None
        control["residual_with_5"] += _first_over(difference, H) is not None
        measured, simulated = synthetic_hours(seed + 100_000, start + 61, leak_from_hour=start * 24 + 14)
        for name, points, h in (
            ("night", night_points(measured, FIRST), H),
            ("residual", residual_points(measured, simulated, FIRST), H_RESIDUAL),
        ):
            found = _first_over(points, h)
            delays[name].append((found - FIRST).days - start if found else None)
    on_time = {
        name: sum(d is not None and 0 <= d <= limit for d in delays[name])
        for name, limit in (("night", 25), ("residual", 5))
    }
    before = {name: sum(d is not None and d < 0 for d in found) for name, found in delays.items()}
    assert (control, on_time, before) == (
        {"night": 1, "residual": 35, "residual_with_5": 234},
        {"night": 477, "residual": 500},
        {"night": 0, "residual": 0},
    )


def test_errors_that_last_several_days_give_many_more_false_alarms():
    """
    Real result, not a goal: the other series suppose that the error of a day says nothing about the next one. With
    errors that last, as those of a real network, the limit of 10 is not enough either. The report publishes these
    figures so that nobody turns the method on without measuring it with the data of the operator.
    """
    alarms = {}
    for memory in (0.3, 0.6):
        alarms[memory] = sum(
            _first_over(lasting_errors(seed, BASELINE_DAYS + 365, memory, FIRST), H_RESIDUAL) is not None
            for seed in SEEDS
        )
    assert alarms == {0.3: 148, 0.6: 295}


def test_the_baseline_does_not_include_the_evaluated_days():
    measured, _ = synthetic_hours(SEED, BASELINE_DAYS + 10)
    points = night_points(measured, FIRST)
    before = evaluate(points, K, H)
    altered = [*points[:BASELINE_DAYS], *((day, value + 1000) for day, value in points[BASELINE_DAYS:])]
    after = evaluate(altered, K, H)
    assert before.baseline == after.baseline and before.baseline is not None
    assert before.baseline.until < min(before.cusum)
    assert after.first_day_over == min(after.cusum)
    reference = np.array([round(v, 4) for _, v in points[:BASELINE_DAYS]])
    center = np.median(reference)
    assert before.baseline.median == pytest.approx(center)
    assert before.baseline.sigma == pytest.approx(1.4826 * np.median(np.abs(reference - center)))


def test_a_constant_sensor_neither_divides_by_zero_nor_alarms():
    flat = [(FIRST + timedelta(days=i), 12.5) for i in range(BASELINE_DAYS)]
    # Arithmetic noise is not a variation, and a jump after a flat baseline cannot be compared either
    noisy = [(day, value + 1e-12 * i) for i, (day, value) in enumerate(flat)]
    for baseline in (flat, noisy):
        result = evaluate([*baseline, (FIRST + timedelta(days=99), 90.0)], K, H)
        assert result.reason and "sensor constante" in result.reason
        assert result.first_day_over is None and not result.cusum


def test_only_an_increase_accumulates_and_the_date_is_that_of_the_current_stretch():
    measured, _ = synthetic_hours(SEED, BASELINE_DAYS)
    points = night_points(measured, FIRST)
    base = evaluate([*points, (FIRST + timedelta(days=60), 0.0)], K, H).baseline
    assert base is not None

    def day(i: int, z: float) -> tuple[date, float]:
        return FIRST + timedelta(days=BASELINE_DAYS + i), base.median + z * base.sigma

    assert max(evaluate([*points, *(day(i, -9) for i in range(20))], K, H).cusum.values()) == 0
    # Over the limit, back below it, and over it again: the evidence tells the second time
    result = evaluate([*points, day(0, 7), day(1, -9), day(2, 7), day(3, 1)], K, H)
    assert result.first_day_over == FIRST + timedelta(days=BASELINE_DAYS + 2)
    assert evaluate([*points, day(0, 7), day(1, -9)], K, H).first_day_over is None


def test_days_without_data_are_not_filled():
    measured, _ = synthetic_hours(SEED, BASELINE_DAYS + 9)
    points = night_points(measured, FIRST)
    gone = points[BASELINE_DAYS + 3][0]
    result = evaluate([p for p in points if p[0] != gone], K, H)
    assert gone not in result.cusum and len(result.cusum) == 8
    assert "hay 40" in (evaluate(points[:40], K, H).reason or "")


# ─── The service ────────────────────────────────────────────────────────────


def _today() -> date:
    return (datetime.now(UTC) - timedelta(hours=5)).date()


def _at(day: date, hour: int = 6) -> datetime:
    """That hour of Colombia."""
    return local_midnight(day) + timedelta(hours=hour)


def _run(network: int, now: datetime | None = None) -> dict:
    with SessionLocal() as db:
        return detection.run_network(db, network, now)


def _rows(sql: str, network: int) -> list:
    with SessionLocal() as db:
        return list(db.execute(text(sql), {"r": network}).all())


def _alerts(network: int) -> list:
    return _rows("SELECT * FROM alerts WHERE network_id = :r AND origin = 'analitica' ORDER BY id", network)


def _state(network: int) -> tuple:
    """Everything the detection writes, with the ids and the dates of computation."""
    return tuple(
        _rows(f"SELECT x::text FROM {table} x WHERE network_id = :r ORDER BY id", network)
        for table in ("night_flows", "anomaly_detections", "alerts")
    )


@contextmanager
def _rule(code: str, change: str):
    """Changes a rule and leaves it as it was."""
    with SessionLocal() as db:
        before = db.execute(
            text("SELECT min_value, max_value, is_active, version FROM audit_rules WHERE code = :c"), {"c": code}
        ).one()
        db.execute(text(f"UPDATE audit_rules SET {change} WHERE code = :c"), {"c": code})
        db.commit()
    try:
        yield
    finally:
        with SessionLocal() as db:
            db.execute(
                text("""
                UPDATE audit_rules SET min_value = :min_value, max_value = :max_value, is_active = :is_active,
                       version = :version WHERE code = :c
            """),
                {**before._mapping, "c": code},
            )
            db.commit()


@pytest.fixture(scope="module")
def leaking():
    """A source with 30 days of leak, evaluated every morning as the schedule does."""
    days = QUIET_DAYS + 30
    first = _today() - timedelta(days=days)
    measured, simulated = synthetic_hours(SEED, days, leak_from_hour=LEAK_HOUR)
    with detection_network("sintetico_e1b_fuga", [SOURCE]) as network:
        save_measured(network, SOURCE, local_midnight(first), measured)
        save_simulated(network, SOURCE, local_midnight(first), simulated)
        opened = {}
        for i in range(BASELINE_DAYS + 1, days + 1):
            now = _at(first + timedelta(days=i))
            _run(network, now)
            for alert in _alerts(network):
                opened.setdefault(alert.type, now)
        yield network, first + timedelta(days=QUIET_DAYS), opened


def test_the_leak_opens_one_alert_per_type_within_the_expected_days(leaking):
    network, leak_day, opened = leaking
    started = _at(leak_day, 14)
    assert timedelta(0) < opened["residuo_persistente"] - started <= timedelta(days=5)
    assert timedelta(0) < opened["caudal_nocturno_alto"] - started <= timedelta(days=25)
    assert sorted(a.type for a in _alerts(network)) == ["caudal_nocturno_alto", "residuo_persistente"]


def test_the_alert_carries_all_its_evidence_and_does_not_confirm_a_leak(leaking):
    network, leak_day, _ = leaking
    for alert in _alerts(network):
        detail = alert.detail
        parameters, evidence = detail["parametros"], detail["evidencia"]
        assert detail["tipo_sensor"] == "caudal"
        rules = {r["codigo"]: r for r in parameters["reglas"]}
        is_night = alert.type == "caudal_nocturno_alto"
        limit, other = ("CUSUM_H", "CUSUM_H_RESIDUO")[:: 1 if is_night else -1]
        assert {"CUSUM_K", limit} <= rules.keys() and all(r["version"] >= 1 for r in rules.values())
        assert other not in rules
        assert (parameters["k"], parameters["h"]) == (K, H if is_night else H_RESIDUAL)
        baseline = evidence["linea_base"]
        assert baseline["dias"] == BASELINE_DAYS and baseline["sigma"] > 0 and baseline["mediana"] is not None
        assert baseline["hasta"] < evidence["evaluacion"]["desde"] <= evidence["primera_fecha_sobre_limite"]
        assert evidence["primera_fecha_sobre_limite"] >= leak_day.isoformat()
        assert evidence["cusum"] > parameters["h"] == float(alert.threshold_used)
        assert alert.severity == "warning"
        words = f"{alert.description} {alert.suggested_action}".lower()
        assert "posible fuga" in words and "confirmad" not in words
        if is_night:
            assert detail["metodo"] == "cusum_mnf"
            assert parameters["ventana"] == {"hora_inicio": 2, "hora_fin": 5, "horas_min": 2}
            assert {"MNF_VENTANA", "MNF_HORAS_MIN"} <= rules.keys()
        else:
            assert detail["metodo"] == "cusum_residuo" and evidence["modelo_sha256"] == MODEL


def test_running_twice_changes_nothing(leaking):
    network, _, _ = leaking
    now = _at(_today())
    _run(network, now)
    before = _state(network)
    result = _run(network, now)
    assert _state(network) == before
    assert result["stored_nights"] == 0 and result["new_alerts"] == 0 and result["evaluated"] == 2


def test_a_night_of_control_without_a_leak():
    """365 evaluated nights of seed 1, run once with the whole history."""
    days = BASELINE_DAYS + 365
    first = _today() - timedelta(days=days - 1)
    measured, _ = synthetic_hours(SEED, days)
    with detection_network("sintetico_e1b_control", [SOURCE]) as network:
        save_measured(network, SOURCE, local_midnight(first), measured[: -24 + 6])
        result = _run(network, _at(_today()))
        assert result["evaluated"] == 1 and result["new_alerts"] == 0
        ((evidence,),) = _rows("SELECT evidence FROM anomaly_detections WHERE network_id = :r", network)
        assert evidence["evaluacion"]["dias"] == 365
        # Without results of the model nothing is compared, and it says so
        (residual,) = result["not_evaluated"]
        assert residual["method"] == "cusum_residuo" and "hay 0" in residual["reason"]


def test_two_runs_at_the_same_time_leave_one_alert_and_one_row_per_night():
    days = BASELINE_DAYS + 20
    first = _today() - timedelta(days=days)
    measured, simulated = synthetic_hours(SEED, days, leak_from_hour=BASELINE_DAYS * 24, leak=15.0)
    with detection_network("sintetico_e1b_carrera", [SOURCE]) as network:
        save_measured(network, SOURCE, local_midnight(first), measured)
        save_simulated(network, SOURCE, local_midnight(first), simulated)
        barrier, results, errors = threading.Barrier(4), [], []

        def work() -> None:
            try:
                with rls.context(rls.for_organization(1)):
                    barrier.wait(timeout=10)
                    results.append(_run(network, _at(_today())))
            except Exception as exc:  # noqa: BLE001  (the test reports it)
                errors.append(exc)

        threads = [threading.Thread(target=work) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        assert errors == [] and len(results) == 4
        assert sum(r["new_alerts"] for r in results) == 2 == len(_alerts(network))
        assert _rows("SELECT count(*), count(DISTINCT night) FROM night_flows WHERE network_id = :r", network) == [
            (days + 1, days + 1)  # the night of today, still without readings, says why
        ]
        assert _rows("SELECT count(*) FROM anomaly_detections WHERE network_id = :r", network) == [(2,)]


def test_the_database_itself_refuses_a_second_open_alert_and_one_without_evidence(leaking):
    network, _, _ = leaking
    copy = """
        INSERT INTO alerts (network_id, node_id, type, severity, origin, detail)
        SELECT network_id, node_id, type, severity, origin, {} FROM alerts WHERE network_id = :r AND type = :t
    """
    for detail, constraint in (("detail", "uq_alerts_open_analytics"), ("NULL", "ck_alerts_analytics_evidence")):
        with SessionLocal() as db, pytest.raises(IntegrityError, match=constraint):
            db.execute(text(copy.format(detail)), {"r": network, "t": "caudal_nocturno_alto"})


def test_a_night_with_few_hours_has_no_value_and_says_why(client, admin_token):
    today = _today()
    first = today - timedelta(days=4)
    values = [30.0] * (4 * 24 + 6)
    values[24 + 2 : 24 + 4] = [None, None]  # second night: one hour
    values[48 : 48 + 24] = [None] * 24  # third night: the whole day without readings
    values[72 + 3] = 0.0  # a measured zero is a value
    with detection_network("sintetico_e1b_huecos", [SOURCE]) as network:
        save_measured(network, SOURCE, local_midnight(first), values)
        _run(network, _at(today))
        r = client.get(
            f"{ANALYTICS}/night-flow",
            params={"network_id": network},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r.status_code == 200, r.text
        (sensor,) = r.json()["sensors"]
        nights = sensor["nights"]
        assert [n["measured_hours"] for n in nights] == [3, 1, 0, 3, 3]
        assert [n["min_flow"] for n in nights] == [30.0, None, None, 0.0, 30.0]
        assert [bool(n["reason"]) for n in nights] == [False, True, True, False, False]
        assert nights[1]["reason"] == "Sin datos: la noche tiene 1 de las 2 horas medidas que se necesitan"
        assert "Sin datos suficientes" in sensor["message"] and sensor["is_over_limit"] is None
        # A late reading completes its night
        save_measured(network, SOURCE, local_midnight(first) + timedelta(hours=26), [21.0])
        assert _run(network, _at(today))["stored_nights"] == 1
        assert _rows(
            "SELECT min_flow, reason FROM night_flows WHERE network_id = :r AND measured_hours = 2", network
        ) == [(21.0, None)]


def test_the_night_is_the_one_of_colombia_and_not_of_utc():
    today = _today()
    day = today - timedelta(days=1)
    hours = [40.0] * 48
    hours[21:24] = [1.0] * 3  # 21:00 to 24:00 in Colombia is 2:00 to 5:00 UTC of the next day
    hours[24 + 3] = 25.0  # 3:00 of today in Colombia
    with detection_network("sintetico_e1b_noche", [SOURCE]) as network:
        save_measured(network, SOURCE, local_midnight(day), hours[: 24 + 6])
        _run(network, _at(today))
        rows = _rows(
            "SELECT night, min_flow, min_flow_at FROM night_flows WHERE network_id = :r ORDER BY night", network
        )
        assert [(r.night, r.min_flow) for r in rows] == [(day, 40.0), (today, 25.0)]
        assert rows[1].min_flow_at == _at(today, 3)


def test_the_night_in_progress_is_not_stored():
    today = _today()
    with detection_network("sintetico_e1b_curso", [SOURCE]) as network:
        save_measured(network, SOURCE, local_midnight(today - timedelta(days=1)), [30.0] * 28)
        _run(network, _at(today, 4))
        assert _rows("SELECT night FROM night_flows WHERE network_id = :r", network) == [(today - timedelta(days=1),)]


def test_the_test_readings_do_not_count():
    today = _today()
    with detection_network("sintetico_e1b_siembra", [SOURCE]) as network:
        save_measured(network, SOURCE, local_midnight(today - timedelta(days=3)), [30.0] * 72, samples=-1)
        result = _run(network, _at(today))
        assert result["message"] == detection.NO_SENSORS_MESSAGE
        assert _state(network) == ([], [], [])


def _steady_leak(network: int, *, leak: float = 15.0) -> date:
    """20 days with a leak so large that both methods see it the next day."""
    days = BASELINE_DAYS + 20
    first = _today() - timedelta(days=days)
    measured, simulated = synthetic_hours(SEED, days, leak_from_hour=BASELINE_DAYS * 24, leak=leak)
    save_measured(network, SOURCE, local_midnight(first), measured)
    save_simulated(network, SOURCE, local_midnight(first), simulated)
    return first


@pytest.mark.parametrize(
    ("code", "methods"),
    [
        ("CUSUM_K", {"cusum_mnf", "cusum_residuo"}),
        ("CUSUM_H", {"cusum_mnf"}),
        ("CUSUM_H_RESIDUO", {"cusum_residuo"}),
        ("MNF_VENTANA", {"cusum_mnf"}),
        ("MNF_HORAS_MIN", {"cusum_mnf"}),
    ],
)
def test_without_a_rule_its_method_is_not_evaluated_and_says_why(code, methods):
    with detection_network(f"sintetico_e1b_{code.lower()}", [SOURCE]) as network:
        _steady_leak(network)
        for change in ("is_active = FALSE", "min_value = NULL, max_value = NULL"):
            with _rule(code, change):
                result = _run(network, _at(_today()))
                with SessionLocal() as db:
                    read = detection.night_flow(db, network, now=_at(_today()))
            assert {s["method"] for s in result["not_evaluated"]} == methods
            assert all(code in s["reason"] for s in result["not_evaluated"])
            # The other method goes on: each one can be turned off by its own rule
            assert {a.detail["metodo"] for a in _alerts(network)} == set(detection.METHODS) - methods
            if "cusum_mnf" in methods:
                assert all(s["baseline"] is None and code in s["message"] for s in read["sensors"])
            else:
                (sensor,) = read["sensors"]
                assert sensor["baseline"] is not None and sensor["message"] is None
            clean_alerts = "DELETE FROM alerts WHERE network_id = :r"
            with SessionLocal() as db:
                db.execute(text(clean_alerts), {"r": network})
                db.commit()


def test_the_values_come_from_the_rules():
    with detection_network("sintetico_e1b_valores", [SOURCE]) as network:
        _steady_leak(network)
        with (
            _rule("CUSUM_H", "max_value = 99999, version = version + 1"),
            _rule("CUSUM_H_RESIDUO", "max_value = 88888"),
        ):
            assert _run(network, _at(_today()))["new_alerts"] == 0
            rows = _rows("SELECT method, threshold, parameters FROM anomaly_detections WHERE network_id = :r", network)
            limits = {r.method: float(r.threshold) for r in rows}
            assert limits == {"cusum_mnf": 99999.0, "cusum_residuo": 88888.0}
            version = {r["version"] for row in rows for r in row.parameters["reglas"] if r["codigo"] == "CUSUM_H"}
        with _rule("MNF_VENTANA", "min_value = 22, max_value = 24"):
            _run(network, _at(_today()))
            # The night of today keeps the old window until its own ends: it is not mixed with the others
            old = _rows("SELECT night FROM night_flows WHERE network_id = :r AND window_start_hour = 2", network)
            assert old == [(_today(),)]
        for wrong in ("min_value = 5, max_value = 2", "min_value = 2.5"):
            with _rule("MNF_VENTANA", wrong):
                assert "horas enteras" in _run(network, _at(_today()))["not_evaluated"][0]["reason"]
        _run(network, _at(_today()))
        (row, *_) = _rows(
            "SELECT parameters FROM anomaly_detections WHERE network_id = :r AND method = 'cusum_mnf'", network
        )
        assert {r["version"] for r in row.parameters["reglas"] if r["codigo"] == "CUSUM_H"} == {min(version) - 1}


def test_after_attending_the_alert_the_sum_starts_again(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    with detection_network("sintetico_e1b_atendida", [SOURCE]) as network:
        first = _steady_leak(network)
        attended_day = first + timedelta(days=BASELINE_DAYS + 10)
        _run(network, _at(attended_day))
        old = _alerts(network)
        assert len(old) == 2
        for alert in old:
            r = client.patch(
                f"/api/v1/alerts/{alert.id}/acknowledge",
                json={"acknowledged_at": _at(attended_day, 7).isoformat()},
                headers=headers,
            )
            assert r.status_code == 200, r.text
        assert not any(a.is_active for a in _alerts(network))
        # The same morning nothing new has been measured: it does not come back at once
        assert _run(network, _at(attended_day, 8))["new_alerts"] == 0
        # The leak goes on: there is another alert, whose first day is after the previous one was attended
        assert _run(network, _at(_today()))["new_alerts"] == 2
        new = _alerts(network)[2:]
        assert all(a.is_active for a in new)
        assert all(a.detail["evidencia"]["primera_fecha_sobre_limite"] > attended_day.isoformat() for a in new)


def test_only_what_the_model_can_answer_is_compared():
    """Pressure at any node, flow only at the sources, whole days and one model."""
    days = BASELINE_DAYS + 12
    first = _today() - timedelta(days=days)
    start = local_midnight(first)
    measured, simulated = synthetic_hours(SEED, days)
    # The pressure falls 3 mwc below the model in the last days: the opposite sign to that of the flow
    pressure = 30 + (measured - simulated) / 10 - np.where(np.arange(days * 24) >= (days - 8) * 24, 3.0, 0.0)
    with detection_network("sintetico_e1b_modelo", [SOURCE], (JUNCTION,)) as network:
        save_measured(network, JUNCTION, start, measured)
        save_measured(network, JUNCTION, start, pressure, sensor_type="presion")
        save_measured(network, SOURCE, start, measured)
        save_simulated(network, JUNCTION, start, [30.0] * len(measured), column="pressure")
        split = 20 * 24  # the network changed its model after 20 days
        save_simulated(network, SOURCE, start, simulated[:split], model="sintetico-modelo-0")
        save_simulated(network, SOURCE, start + timedelta(hours=split), simulated[split:])
        result = _run(network, _at(_today()))
        reasons = {
            (s["node_id"], s["sensor_type"]): s["reason"]
            for s in result["not_evaluated"]
            if s["method"] == "cusum_residuo"
        }
        assert reasons[(JUNCTION, "caudal")] == detection.NO_HOURLY_MODEL
        assert f"hay {days - 20}" in reasons[(SOURCE, "caudal")]
        (alert,) = [a for a in _alerts(network) if a.type == "residuo_persistente" and a.node_id == JUNCTION]
        assert alert.detail["tipo_sensor"] == "presion" and alert.detail["evidencia"]["unidad"] == "mca"
        with SessionLocal() as db:
            source = next(s for s in detection._residual_series(db, network, _at(_today())) if s.node_id == SOURCE)
        assert len(source.points) == days - 20 and source.model_sha256 == MODEL
        # A day with 23 hours does not count
        with SessionLocal() as db:
            db.execute(
                text("DELETE FROM telemetry_averages WHERE network_id = :r AND node_id = :n AND window_start = :h"),
                {"r": network, "n": SOURCE, "h": start + timedelta(days=30, hours=9)},
            )
            db.commit()
            series = {(s.node_id, s.sensor_type): s for s in detection._residual_series(db, network, _at(_today()))}
        assert len(series[(SOURCE, "caudal")].points) == days - 21


def test_an_old_sensor_does_not_open_an_alert():
    with detection_network("sintetico_e1b_viejo", [SOURCE]) as network:
        _steady_leak(network)
        later = _at(_today() + timedelta(days=30))
        result = _run(network, later)
        assert result["new_alerts"] == 0
        assert all("Sin datos recientes" in s["reason"] for s in result["not_evaluated"])


# ─── Tasks ──────────────────────────────────────────────────────────────────


def test_off_by_default_and_nothing_is_written(leaking, monkeypatch):
    network, _, _ = leaking
    assert type(settings).model_fields["analytics_enabled"].default is False
    monkeypatch.setattr(settings, "analytics_enabled", False)
    before = _state(network)
    with rls.context(rls.for_organization(1)):
        assert analytics_tasks.detect_network(network)["message"] == detection.DISABLED_MESSAGE
    assert analytics_tasks.schedule_detections() == {"message": detection.DISABLED_MESSAGE, "networks": []}
    with SessionLocal() as db, pytest.raises(DomainError, match="apagada"):
        detection.request_run(db, network)
    assert _state(network) == before


def test_one_request_at_a_time(leaking, monkeypatch):
    from core.celery_app import celery_app

    network, _, _ = leaking
    monkeypatch.setattr(settings, "analytics_enabled", True)
    monkeypatch.setattr(celery_app, "send_task", lambda *_, **__: None)
    with SessionLocal() as db:
        detection.request_run(db, network)
        with pytest.raises(DomainError) as failure:
            detection.request_run(db, network)
        assert (failure.value.status, failure.value.detail) == (409, detection.RUNNING_MESSAGE)
        db.execute(text("DELETE FROM async_tasks WHERE network_id = :r"), {"r": network})
        db.commit()


# ─── Reads ──────────────────────────────────────────────────────────────────


def test_the_api_reads_nights_and_detections(client, leaking, admin_token, operator_token):
    network, leak_day, _ = leaking
    _run(network, _at(_today()))
    for token in (admin_token, operator_token):
        headers = {"Authorization": f"Bearer {token}"}
        r = client.get(f"{ANALYTICS}/night-flow", params={"network_id": network, "days": 10}, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        (sensor,) = body["sensors"]
        assert (body["cusum_k"], body["cusum_h"], body["unit"]) == (K, H, "L/s")
        assert sensor["is_over_limit"] is True and sensor["first_day_over_limit"] >= leak_day.isoformat()
        *measured, today = sensor["nights"]
        assert len(measured) == 9 and measured[-1]["cusum"] > H
        assert (today["min_flow"], today["cusum"], today["measured_hours"]) == (None, None, 0) and today["reason"]

        r = client.get(f"{ANALYTICS}/detections", params={"network_id": network, "limit": 5}, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert len(body["detections"]) == 5 < body["total"]
        for item in body["detections"]:
            limit = "CUSUM_H" if item["method"] == "cusum_mnf" else "CUSUM_H_RESIDUO"
            assert {rule["code"] for rule in item["parameters"]["rules"]} >= {"CUSUM_K", limit}
            assert item["evidence"]["baseline"]["days"] == BASELINE_DAYS
        only = client.get(
            f"{ANALYTICS}/detections",
            params={"network_id": network, "method": "cusum_mnf", "is_anomaly": True},
            headers=headers,
        ).json()["detections"]
        assert only and all(d["method"] == "cusum_mnf" and d["is_anomaly"] for d in only)
        wrong = client.get(f"{ANALYTICS}/detections", params={"network_id": network, "method": "x"}, headers=headers)
        assert wrong.status_code == 422


def test_the_api_requires_a_session_and_an_existing_network(client, admin_token):
    for path in ("night-flow", "detections"):
        assert client.get(f"{ANALYTICS}/{path}", params={"network_id": 1}).status_code == 401
        r = client.get(
            f"{ANALYTICS}/{path}", params={"network_id": 987654}, headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert r.status_code == 404


def test_the_detections_say_what_the_last_run_could_not_evaluate(client, admin_token):
    with detection_network("sintetico_e1b_motivos", [SOURCE]) as network:
        url, headers = f"{ANALYTICS}/detections", {"Authorization": f"Bearer {admin_token}"}
        body = client.get(url, params={"network_id": network}, headers=headers).json()
        assert body["message"] and body["last_run_at"] is None and body["detections"] == []
        save_measured(network, SOURCE, local_midnight(_today() - timedelta(days=5)), [30.0] * 120)
        result = _run(network)
        with SessionLocal() as db:
            db.execute(
                text("""
                INSERT INTO async_tasks (id, task_type, reference_id, network_id, status, result, updated_at)
                VALUES ('sintetico-e1b-motivos', :kind, :r, :r, 'COMPLETED', CAST(:result AS jsonb), now())
            """),
                {"kind": detection.TASK_KIND, "r": network, "result": json.dumps(result)},
            )
            db.commit()
        body = client.get(url, params={"network_id": network, "method": "cusum_mnf"}, headers=headers).json()
        assert body["last_run_at"] and [s["method"] for s in body["not_evaluated"]] == ["cusum_mnf"]
        assert "Sin datos suficientes" in body["not_evaluated"][0]["reason"]


def test_the_alerts_api_and_the_timeline_read_well(client, leaking, admin_token):
    network, _, _ = leaking
    r = client.get(
        "/api/v1/alerts/",
        params={"network_id": network, "origin": "analitica"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 2
    assert {a["detail"]["method"] for a in body["alerts"]} == {"cusum_mnf", "cusum_residuo"}
    assert all(a["detail"]["evidence"]["baseline"]["median"] for a in body["alerts"])
    with SessionLocal() as db:
        events = [e["message"] for e in overview.timeline(db, network, 10)["events"] if e["type"] == "stumpy"]
    assert events and all("Caudal nocturno alto" in m or "Posible fuga" in m for m in events)


def test_the_alerts_can_be_chosen_for_a_visit_and_create_none(leaking):
    network, _, _ = leaking
    with SessionLocal() as db:
        (point,) = visits.suggest(db, network)["suggestions"]
        reasons = sorted(m["texto"] for m in point["reasons"] if m["tipo"] == "alerta")
        assert len(reasons) == 2 and point["node_id"] == SOURCE
        assert reasons[0].startswith("Caudal nocturno alto: alerta vigente por analítica #")
        assert reasons[1].startswith("Posible fuga por diferencia con el modelo: alerta vigente por analítica #")
        assert all(m.endswith("; posible fuga por verificar.") for m in reasons)
        for table in ("visit_plans", "field_orders"):
            assert db.execute(text(f"SELECT count(*) FROM {table} WHERE network_id = :r"), {"r": network}).scalar() == 0


def test_cleaning_leaves_nothing(leaking):
    """Last on purpose: the synthetic rows do not stay in the database of the other tests."""
    network, _, _ = leaking
    clean(network)
    assert _state(network) == ([], [], [])
