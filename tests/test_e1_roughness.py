# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E1c: calibration of the roughness by groups, over a SYNTHETIC network with known roughness (tests/roughness_data.py).

Nothing here touches ``epanet/modelos/*/red_activa.inp``: each test works on its own copy and storage.
"""

from __future__ import annotations

import json
import threading
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import wntr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.core import rls
from api.core.database import SessionLocal, task_session
from api.core.errors import DomainError
from api.services import documents
from api.services.analytics import roughness, roughness_runs, rules
from api.services.model_versions import ModelStore
from api.tasks import maintenance_tasks
from api.tasks.calibration import file_sha256, run_roughness_pipeline
from core.celery_app import LIMITS, celery_app
from tests.auth_util import ADMIN_PASSWORD, token_for
from tests.owner_db import owner_sql
from tests.roughness_data import LIMITS as C_LIMITS
from tests.roughness_data import (
    NAMES,
    NOISE,
    TRUTH,
    build,
    calibrated_network,
    measure,
    pressures,
    save_pressures,
    write,
)

URL = "/api/v1/calibrations"
ORG = rls.for_organization(1)
IDENTIFIABLE = (100, 200, 300, 450)


def _calibrate(tmp_path, measurements, wn=None, **options):
    """Result of the calculation, and the errors of the base and of the candidate at the fit and holdout points."""
    wn = wn or build()
    base = write(wn, tmp_path / "base.inp")
    split = roughness.split_points(node for node, _ in measurements)
    fit, holdout = (roughness.only(measurements, side) for side in (split.fit, split.holdout))
    groups = roughness.group_pipes(wn, {}, C_LIMITS)
    result = roughness.calibrate(base, groups, fit, C_LIMITS, NOISE, **options)
    roughness.apply_factors(wn, result.groups, C_LIMITS)
    candidate = write(wn, tmp_path / "candidato.inp")
    return result, roughness.mean_errors(base, fit, holdout), roughness.mean_errors(candidate, fit, holdout)


def _by_diameter(result):
    names = {name: diameter for diameter, name in NAMES.items()}
    return {names[g.name]: g for g in result.groups}


# ─── Known roughness ────────────────────────────────────────────────────────


def test_the_known_factors_are_recovered_with_every_seed(tmp_path, record_property):
    """Ten seeds in a row, none chosen, with 0.2 mwc of noise per reading. The errors are reported, not only passed."""
    worst = dict.fromkeys(IDENTIFIABLE, 0.0)
    for seed in range(1, 11):
        result, before, after = _calibrate(tmp_path, measure(tmp_path, seed))
        found = _by_diameter(result)
        assert {d for d, g in found.items() if g.is_identifiable} == set(IDENTIFIABLE), seed
        for diameter in IDENTIFIABLE:
            worst[diameter] = max(worst[diameter], abs(found[diameter].factor - TRUTH[diameter]))
        assert before[1] > 4 and after[1] < 0.3, (seed, before, after)
    record_property("error_maximo_por_diametro", json.dumps(worst))
    assert max(worst.values()) < 0.03, worst


def test_a_group_that_nobody_notices_is_not_calibrated(tmp_path):
    """The real C of the 700 mm pipe is 40 % lower, but its effect is below the noise: it stays at 1 and says so."""
    result, _, _ = _calibrate(tmp_path, measure(tmp_path, 1))
    group = _by_diameter(result)[700]
    assert (group.factor, group.is_identifiable, group.is_at_limit) == (1.0, False, False)
    assert 0 < group.sensitivity_mwc < NOISE and "ruido del manómetro" in group.note


def test_groups_that_cannot_be_told_apart_are_not_all_calibrated(tmp_path):
    """Two groups with the same effect at every point: one factor could go to either, so only one is adjusted."""
    effect = np.array([1.0, 2.0, 3.0, 4.0])
    group = roughness.group_pipes(build(), {}, C_LIMITS)[0]
    marked = roughness._identify(
        [group, replace(group, name="otro")], {0: effect, 1: effect * 1.05}, np.array([0, 1, 2, 3]), NOISE
    )
    assert [g.is_identifiable for g in marked].count(True) == 1
    assert "no se distingue" in next(g.note for g in marked if not g.is_identifiable)


def test_a_factor_at_the_limit_is_warned(tmp_path):
    """What a half-closed valve looks like: the 300 mm pipes seem to have a C of 30 %, below what the rule allows."""
    result, _, _ = _calibrate(tmp_path, measure(tmp_path, 1, factors={300: 0.3}))
    group = _by_diameter(result)[300]
    assert group.is_at_limit and group.factor == pytest.approx(0.5, abs=0.01)
    assert "válvula cerrada" in group.note


def test_a_broken_gauge_does_not_drag_the_factors(tmp_path):
    measurements = measure(tmp_path, 1)
    broken = roughness.split_points(n for n, _ in measurements).fit[0]
    wrong = {pair: value + (6 if pair[0] == broken else 0) for pair, value in measurements.items()}
    result, _, _ = _calibrate(tmp_path, wrong)
    assert max(abs(g.factor - TRUTH[d]) for d, g in _by_diameter(result).items() if g.is_identifiable) < 0.12


def test_c_never_leaves_the_allowed_range():
    wn = build(c=145)
    wn.get_link("P-A1").roughness = 30  # already below the limit: it does not go further away, nor is it "fixed"
    groups = roughness.group_pipes(wn, {}, C_LIMITS)
    assert all(g.min_factor <= 1 <= g.max_factor for g in groups)
    before = {n: wn.get_link(n).roughness for n in wn.pipe_name_list}
    roughness.apply_factors(wn, [replace(g, factor=1.3) for g in groups], C_LIMITS)
    after = {n: wn.get_link(n).roughness for n in wn.pipe_name_list}
    assert max(after.values()) == 150 and after["P-A1"] == pytest.approx(39)
    roughness.apply_factors(wn, [replace(g, factor=0.5) for g in groups], C_LIMITS)
    assert all(wn.get_link(n).roughness >= min(before[n], 40) for n in after)


# ─── Groups and split ───────────────────────────────────────────────────────


def test_material_decade_and_diameter_or_only_diameter():
    attributes = {"P-A1": ("pvc", 1998), "P-A2": ("PVC ", 1991), "P-B1": ("PVC", None), "P-B2": (None, 1995)}
    groups = {g.name: g for g in roughness.group_pipes(build(), attributes, C_LIMITS)}
    known = groups["PVC · 1990 a 1999 · 225 a 350 mm"]
    assert (known.material, known.decade, set(known.pipes)) == ("PVC", 1990, {"P-A1", "P-A2"})
    only_diameter = groups[NAMES[300]]
    assert (only_diameter.material, only_diameter.decade) == (None, None)
    assert set(only_diameter.pipes) == {"P-B1", "P-B2", "P-C1", "P-C2"}


def test_valves_pumps_and_connectors_are_in_no_group():
    wn = build()
    wn.add_valve("V", "A6", "B6", diameter=0.1, valve_type="TCV", initial_setting=1)
    wn.add_pump("B", "A6", "C6", pump_type="POWER", pump_parameter=100)
    wn.add_pipe("CONECTOR", "B6", "C6", length=0.5, diameter=0.1, roughness=100)
    wn.add_pipe("FICTICIA", "A5", "B5", length=100, diameter=9.999, roughness=100)
    grouped = [p for g in roughness.group_pipes(wn, {}, C_LIMITS) for p in g.pipes]
    assert sorted(grouped) == sorted(build().pipe_name_list)


def test_the_split_is_repeatable_and_no_gauge_is_on_both_sides():
    points = [f"N{i}" for i in range(30)]
    split = roughness.split_points(points)
    assert split == roughness.split_points(reversed(points)) == roughness.split_points(points * 3)
    assert not set(split.fit) & set(split.holdout) and set(split.fit) | set(split.holdout) == set(points)
    assert (len(split.fit), len(split.holdout)) == (20, 10)
    assert split != roughness.split_points(points, seed=1)


@pytest.mark.parametrize("count", [0, 1, 8])
def test_with_few_points_it_says_how_many_are_missing(count):
    with pytest.raises(roughness.RoughnessUnavailable, match=f"hay {count} puntos .* al menos 9"):
        roughness.split_points(f"N{i}" for i in range(count))


# ─── EPANET that cannot solve ───────────────────────────────────────────────


def _unsolvable() -> wntr.network.WaterNetworkModel:
    """One iteration is not enough, and EPANET is told to stop."""
    wn = build()
    wn.options.hydraulic.trials = 1
    wn.options.hydraulic.accuracy = 1e-5
    wn.options.hydraulic.unbalanced = "STOP"
    return wn


def test_a_model_that_does_not_converge_is_not_calibrated(tmp_path):
    with pytest.raises(roughness.RoughnessUnavailable, match="EPANET no logra resolver"):
        _calibrate(tmp_path, measure(tmp_path, 1), _unsolvable())
    path = write(_unsolvable(), tmp_path / "no_converge.inp")
    assert roughness.mean_errors(path, measure(tmp_path, 1)) is None


def test_a_combination_that_does_not_converge_is_discarded(tmp_path, monkeypatch):
    """If EPANET cannot solve the strong changes, the search goes on with the rest and counts the failures."""
    original = roughness._Simulator.pressures

    def fragile(self, factors):
        if min(factors, default=1) < 0.7:
            self.runs += 1
            self.failed += 1
            return None
        return original(self, factors)

    monkeypatch.setattr(roughness._Simulator, "pressures", fragile)
    result, before, after = _calibrate(tmp_path, measure(tmp_path, 1))
    assert result.failed_runs > 0 and after[1] < before[1]
    assert all(g.factor >= 0.7 for g in result.groups)


def test_without_time_it_keeps_the_best_it_found_and_says_so(tmp_path, monkeypatch):
    clock = iter(range(10_000))
    monkeypatch.setattr(roughness.time, "perf_counter", lambda: float(next(clock)))
    result, before, after = _calibrate(tmp_path, measure(tmp_path, 1), budget_s=60)
    assert result.stopped_by_budget and result.runs < 80
    assert after[0] < before[0]


# ─── Judgement ──────────────────────────────────────────────────────────────


def _judge(tmp_path, active: float, demand: float, candidate: float, **group):
    result, _, _ = _calibrate(tmp_path, measure(tmp_path, 1))
    groups = [replace(g, **group) for g in result.groups] if group else result.groups
    split = roughness.Split(tuple("abcdef"), tuple("wxyz"))  # 4 holdout points: noise / sqrt(4) = 0.25
    # The fit improves in every case: it must not count
    errors = {
        m: {"fit": f, "holdout": h}
        for m, f, h in (("active", 9, active), ("demand", 8, demand), ("roughness", 0.1, candidate))
    }
    used = rules.RoughnessRules(C_LIMITS, NOISE, [])
    return roughness_runs.judge(errors, replace(result, groups=groups), used, split)


@pytest.mark.parametrize(
    "active, demand, candidate, status, reason",
    [
        (3.0, 2.0, 1.0, "pendiente_aprobacion", None),
        (3.0, 2.0, 2.5, "pechoso", "No mejora"),  # better than the active model, worse than the demand one
        (2.0, 3.0, 2.5, "pechoso", "No mejora"),  # the other way around
        (2.0, 2.0, 1.8, "pechoso", "ruido de los manómetros"),
        (9.0, 9.0, 6.0, "pechoso", "criterio pide menos de 5,00"),
    ],
)
def test_only_the_holdout_decides(tmp_path, active, demand, candidate, status, reason):
    found, warning = _judge(tmp_path, active, demand, candidate)
    assert found == status
    assert (reason in warning) if reason else warning is None


def test_without_identifiable_groups_it_cannot_be_approved(tmp_path):
    status, warning = _judge(tmp_path, 3.0, 2.0, 1.0, is_identifiable=False)
    assert status == "pechoso" and "ningún grupo" in warning


# ─── Roughness or water that is not in the demands ──────────────────────────


def _consumption(tmp_path, measurements, base=None):
    base = base or write(build(), tmp_path / "base.inp")
    split = roughness.split_points(node for node, _ in measurements)
    sides = [roughness.only(measurements, side) for side in (split.fit, split.holdout)]
    return roughness.fit_consumption(base, *sides, NOISE), split, base, sides


def _notice(tmp_path, measurements) -> str | None:
    consumption, split, base, sides = _consumption(tmp_path, measurements)
    _, before, after = _calibrate(tmp_path, measurements)
    errors = {
        m: {"fit": e[0], "holdout": e[1]} for m, e in (("active", before), ("demand", before), ("roughness", after))
    }
    return roughness_runs.consumption_notice(errors, consumption, rules.RoughnessRules(C_LIMITS, NOISE, []), split)


@pytest.mark.parametrize("seed", range(1, 6))
def test_leaks_are_not_passed_off_as_roughness(tmp_path, seed):
    """The pipes are right and 25 % of the water is lost: it calibrates "well", so the engineer has to be told."""
    notice = _notice(tmp_path, measure(tmp_path, seed, factors={}, consumption=1 / 0.75))
    assert "33 % mayor" in notice and "balance de agua" in notice


@pytest.mark.parametrize("seed", range(1, 6))
def test_roughness_that_the_consumption_does_not_explain_has_no_notice(tmp_path, seed):
    assert _notice(tmp_path, measure(tmp_path, seed)) is None


def test_a_consumption_below_the_model_is_told_too(tmp_path):
    notice = _notice(tmp_path, measure(tmp_path, 1, factors={}, consumption=0.85))
    assert "15 % menor" in notice and "fugas" not in notice


def test_the_consumption_multiplies_the_one_of_the_file(tmp_path):
    wn = build()
    for name in wn.junction_name_list:
        wn.get_node(name).demand_timeseries_list[0].base_value /= 2
    wn.options.hydraulic.demand_multiplier = 2
    base = write(wn, tmp_path / "doble.inp")
    consumption, *_ = _consumption(tmp_path, measure(tmp_path, 1, factors={}, consumption=1.25), base)
    assert consumption.factor == pytest.approx(1.25, abs=0.02)


def test_the_consumption_is_found_where_pumps_and_tanks_change_state(tmp_path):
    """Net3 (public, of the EPA) has several false valleys: going only downhill stopped at 1.25."""
    source = Path(wntr.__file__).parent / "library" / "networks" / "Net3.inp"
    base = write(wntr.network.WaterNetworkModel(str(source)), tmp_path / "net3.inp")
    leaking = wntr.network.WaterNetworkModel(str(source))
    leaking.options.hydraulic.demand_multiplier = 4 / 3
    real = pressures(leaking, tmp_path)
    nodes = [n for n in leaking.junction_name_list if leaking.get_node(n).base_demand > 0][::4]
    consumption, *_ = _consumption(tmp_path, {(n, h): float(real[n][h]) for n in nodes for h in range(1, 24)}, base)
    assert consumption.factor == pytest.approx(4 / 3, abs=0.01) and consumption.holdout_mae < 0.2


def test_without_time_to_look_at_the_consumption_it_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(roughness, "CONSUMPTION_BUDGET_S", -1.0)
    assert "No se pudo comprobar" in _notice(tmp_path, measure(tmp_path, 1))


# ─── In the database ────────────────────────────────────────────────────────


@pytest.fixture
def network(isolated_storage, tmp_path, monkeypatch):
    import api.tasks.calibration as calibration

    monkeypatch.setattr(calibration, "CALIBRATION_WORK_DIR", str(tmp_path / "trabajo"))
    with calibrated_network("sintetico_e1c") as (network_id, base_id):
        yield network_id, base_id


@pytest.fixture
def queued(monkeypatch):
    """What would be sent to the worker, which does not see the temporary storage."""
    sent = []

    def capture(name, args=None, kwargs=None, task_id=None, **_):
        sent.append((name, kwargs, task_id))

    monkeypatch.setattr(celery_app, "send_task", capture)
    return sent


@pytest.fixture
def headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


def _work(sent):
    """Runs the last task as the worker does, with its id and its organization."""
    _, kwargs, task_id = sent[-1]
    outcome = run_roughness_pipeline.apply(kwargs=kwargs, task_id=task_id, headers=ORG.headers())
    assert outcome.successful(), outcome.result
    return outcome.result


def _row(calibration_id: int):
    with SessionLocal() as db:
        return db.execute(text("SELECT * FROM calibrations WHERE id = :i"), {"i": calibration_id}).mappings().one()


def test_from_the_request_to_the_approval(client, network, queued, headers, tmp_path):
    network_id, base_id = network
    save_pressures(network_id, measure(tmp_path, 1))
    base_before = dict(_row(base_id))
    detail = client.get(f"{URL}/history/{base_id}", headers=headers).json()
    assert (detail["type"], detail["can_calibrate_roughness"], detail["roughness_message"]) == ("demanda", True, None)

    r = client.post(f"{URL}/{base_id}/roughness", headers=headers)
    assert r.status_code == 202, r.text
    new_id = r.json()["calibration_id"]
    assert queued[0][0] == roughness_runs.TASK_NAME and queued[0][2] == r.json()["task_id"]
    with SessionLocal() as db:
        active = ModelStore(db).active_version(network_id).sha256

    assert _work(queued)["estado"] == "pendiente_aprobacion"
    row = _row(new_id)
    assert (row["type"], row["base_calibration_id"], row["network_id"]) == ("rugosidad", base_id, network_id)
    assert dict(_row(base_id)) == base_before
    with SessionLocal() as db:
        assert ModelStore(db).active_version(network_id).sha256 == active, "calibrar no cambia el modelo activo"

    body = client.get(f"{URL}/{new_id}/groups", headers=headers).json()
    factors = {g["name"]: (g["factor"], g["is_identifiable"]) for g in body["groups"]}
    for diameter in IDENTIFIABLE:
        assert factors[NAMES[diameter]] == (pytest.approx(TRUTH[diameter], abs=0.03), True)
    assert factors[NAMES[700]] == (1.0, False)
    for side, points in (("fit", 15), ("holdout", 7)):
        errors = body[side]
        assert (errors["points"], errors["pairs"]) == (points, points * 23)
        assert errors["roughness_mae_mwc"] < 0.3 < 3 < errors["active_mae_mwc"]
    assert len(body["holdout_points"]) == 7 and body["seed"] == roughness.SPLIT_SEED
    evaluation = row["evaluation"]
    assert not set(evaluation["fit_points"]) & set(evaluation["holdout_points"])
    assert {u["codigo"] for u in evaluation["rules"]} == {"RUGOSIDAD_FACTOR", "RUGOSIDAD_C_HW", "RUIDO_MANOMETRO"}

    # The demands are those of the base: only C changes
    candidate = _model(tmp_path, documents.read(row["candidate_inp_file"]))
    base = _model(tmp_path, documents.read(base_before["candidate_inp_file"]))
    for name in base.junction_name_list:
        assert candidate.get_node(name).base_demand == pytest.approx(base.get_node(name).base_demand, abs=1e-6)
    assert candidate.get_link("P-R" if "P-R" in base.pipe_name_list else "P-T0").roughness == pytest.approx(110)

    # The history shows the error that judged it, not the one of the fit
    (listed,) = [
        c
        for c in client.get(f"{URL}/history", params={"network_id": network_id}, headers=headers).json()["calibrations"]
        if c["id"] == new_id
    ]
    assert listed["type"] == "rugosidad" and listed["mae_after"] == body["holdout"]["roughness_mae_mwc"]

    wrong = client.post(f"{URL}/{new_id}/approve", json={"password": "otra-clave-cualquiera"}, headers=headers)
    assert wrong.status_code in (401, 403)
    ok = client.post(f"{URL}/{new_id}/approve", json={"password": ADMIN_PASSWORD}, headers=headers)
    assert ok.status_code == 200, ok.text
    with SessionLocal() as db:
        version = ModelStore(db).active_version(network_id)
    assert version.sha256 == row["candidate_sha256"] and version.calibration_id == new_id
    assert version.metrics["mae_despues"] == pytest.approx(body["holdout"]["roughness_mae_mwc"])
    # The base was built on the model that is no longer active
    r = client.post(f"{URL}/{base_id}/roughness", headers=headers)
    assert r.status_code == 409 and "modelo activo cambió" in r.json()["detail"]


def _model(tmp_path, content: bytes) -> wntr.network.WaterNetworkModel:
    path = tmp_path / "leido.inp"
    path.write_bytes(content)
    return wntr.network.WaterNetworkModel(str(path))


def test_the_notice_of_the_leaks_reaches_who_approves(client, network, queued, headers, tmp_path):
    network_id, base_id = network
    save_pressures(network_id, measure(tmp_path, 1, factors={}, consumption=1 / 0.75))
    new_id = client.post(f"{URL}/{base_id}/roughness", headers=headers).json()["calibration_id"]
    assert _work(queued)["estado"] == "pendiente_aprobacion", "avisa, no decide por el ingeniero"
    assert "33 % mayor" in client.get(f"{URL}/{new_id}/groups", headers=headers).json()["warning"]
    assert "33 % mayor" in client.get(f"{URL}/history/{new_id}", headers=headers).json()["warning"]
    assert _row(new_id)["evaluation"]["consumption"]["factor"] == pytest.approx(4 / 3, abs=0.02)


def test_a_candidate_that_does_not_improve_is_stored_shown_and_not_approved(client, network, queued, headers, tmp_path):
    """The gauges read what the model already says: any change only follows the noise."""
    network_id, base_id = network
    save_pressures(network_id, measure(tmp_path, 1, factors={}))
    new_id = client.post(f"{URL}/{base_id}/roughness", headers=headers).json()["calibration_id"]
    assert _work(queued)["estado"] == "pechoso"
    body = client.get(f"{URL}/{new_id}/groups", headers=headers).json()
    assert body["status"] == "pechoso" and body["warning"] and len(body["groups"]) == 5
    assert body["holdout"]["roughness_mae_mwc"] is not None and body["fit"]["demand_mae_mwc"] is not None
    detail = client.get(f"{URL}/history/{new_id}", headers=headers).json()
    assert detail["can_approve"] is False
    r = client.post(f"{URL}/{new_id}/approve", json={"password": ADMIN_PASSWORD}, headers=headers)
    assert r.status_code == 409


@pytest.mark.parametrize("case", ["few", "test_readings", "headloss", "not_converging", "no_rule"])
def test_when_it_cannot_calibrate_it_says_why_and_leaves_no_candidate(
    client, isolated_storage, queued, headers, tmp_path, monkeypatch, case
):
    import api.tasks.calibration as calibration

    monkeypatch.setattr(calibration, "CALIBRATION_WORK_DIR", str(tmp_path / "trabajo"))
    expected = {
        "few": "hay 5 puntos",
        "test_readings": "hay 0 puntos",  # samples = -1: seeded for tests, never measured
        "headloss": "Darcy-Weisbach",
        "not_converging": "EPANET no logra resolver",
        "no_rule": "RUIDO_MANOMETRO",
    }[case]
    if case == "not_converging":
        monkeypatch.setattr("tests.roughness_data.build", lambda *_, **__: _unsolvable())
    points = ["A1", "A2", "A3", "B1", "B2"] if case == "few" else None
    measurements = {(node, hour): 50.0 for node in points or build().junction_name_list for hour in range(1, 24)}
    with calibrated_network("sintetico_e1c_x", headloss="D-W" if case == "headloss" else "H-W") as (
        network_id,
        base_id,
    ):
        save_pressures(network_id, measurements, samples=-1 if case == "test_readings" else 1)
        new_id = client.post(f"{URL}/{base_id}/roughness", headers=headers).json()["calibration_id"]
        if case == "no_rule":
            owner_sql("UPDATE audit_rules SET is_active = FALSE WHERE code = 'RUIDO_MANOMETRO'")
        try:
            result = _work(queued)
        finally:
            owner_sql("UPDATE audit_rules SET is_active = TRUE WHERE code = 'RUIDO_MANOMETRO'")
        assert result["estado"] == "error" and expected in result["mensaje"]
        row = _row(new_id)
        assert row["status"] == "error" and expected in row["warning"]
        assert row["candidate_inp_file"] is None and row["holdout_mae"] is None
        body = client.get(f"{URL}/{new_id}/groups", headers=headers).json()
        assert (body["groups"], body["fit"], body["holdout"]) == ([], None, None) and expected in body["warning"]
        # It does not block the next one
        assert client.post(f"{URL}/{base_id}/roughness", headers=headers).status_code == 202


def test_the_base_must_be_a_finished_demand_calibration_of_the_active_model(client, network, queued, headers):
    network_id, base_id = network
    for status in ("pechoso", "ejecutando", "error"):
        owner_sql("UPDATE calibrations SET status = :s WHERE id = :i", s=status, i=base_id)
        r = client.post(f"{URL}/{base_id}/roughness", headers=headers)
        assert r.status_code == 409 and r.json()["error_code"] == "ROUGHNESS_BASE_NOT_USABLE", (status, r.text)
    owner_sql("UPDATE calibrations SET status = 'calibrado_solo_facturacion' WHERE id = :i", i=base_id)
    r = client.post(f"{URL}/{base_id}/roughness", headers=headers)
    assert r.status_code == 202
    # Neither on another roughness one
    r = client.post(f"{URL}/{r.json()['calibration_id']}/roughness", headers=headers)
    assert r.status_code == 409 and "no sobre otra de rugosidad" in r.json()["detail"]
    assert client.post(f"{URL}/999999999/roughness", headers=headers).status_code == 404
    assert client.get(f"{URL}/999999999/groups", headers=headers).status_code == 404
    assert client.get(f"{URL}/{base_id}/groups", headers=headers).status_code == 404
    assert len(queued) == 1


def test_if_the_active_model_changes_it_neither_calibrates_nor_approves(client, network, queued, headers, tmp_path):
    network_id, base_id = network
    save_pressures(network_id, measure(tmp_path, 1))
    first = client.post(f"{URL}/{base_id}/roughness", headers=headers).json()["calibration_id"]
    assert _work(queued)["estado"] == "pendiente_aprobacion"
    client.post(f"{URL}/{base_id}/roughness", headers=headers)  # requested before the change, run after it
    with rls.context(ORG), SessionLocal() as db:
        content = ModelStore(db).read(ModelStore(db).active_version(network_id).sha256)
        ModelStore(db).promote(network_id, content + b"\n; otro\n", source="reemplazo")
        db.commit()
    result = _work(queued)
    assert result["estado"] == "error" and "modelo activo cambió" in result["mensaje"]
    r = client.post(f"{URL}/{base_id}/roughness", headers=headers)
    assert r.status_code == 409 and "modelo activo cambió" in r.json()["detail"]
    r = client.post(f"{URL}/{first}/approve", json={"password": ADMIN_PASSWORD}, headers=headers)
    assert r.status_code == 409
    assert _row(first)["status"] == "pendiente_aprobacion"


def test_two_requests_at_the_same_time_leave_one(network, queued):
    _, base_id = network
    barrier, answers = threading.Barrier(2), []

    def ask() -> None:
        with rls.context(ORG), SessionLocal() as db:
            user = db.execute(text("SELECT min(id) FROM users")).scalar_one()
            barrier.wait()
            try:
                answers.append(roughness_runs.request_run(db, base_id, user)["calibration_id"])
            except DomainError as exc:
                answers.append((exc.status, exc.detail))

    threads = [threading.Thread(target=ask) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(map(type, answers), key=str) == [int, tuple], answers
    assert (409, roughness_runs.RUNNING_MESSAGE) in answers and len(queued) == 1


def test_the_database_itself_refuses_a_second_one_running(network):
    network_id, base_id = network
    insert = """
        INSERT INTO calibrations (network_id, period_month, period_year, status, type, base_calibration_id)
        VALUES (:r, 4, 2026, 'ejecutando', 'rugosidad', :b) RETURNING id
    """
    owner_sql(insert, r=network_id, b=base_id)
    with pytest.raises(DBAPIError, match="uq_calibrations_roughness_running"):
        owner_sql(insert, r=network_id, b=base_id)


def test_a_repeated_task_changes_nothing(client, network, queued, headers, tmp_path):
    network_id, base_id = network
    save_pressures(network_id, measure(tmp_path, 1))
    new_id = client.post(f"{URL}/{base_id}/roughness", headers=headers).json()["calibration_id"]
    first = _work(queued)
    row = dict(_row(new_id))
    assert _work(queued) == first  # redelivered: the registered result
    with rls.context(ORG):  # and even if its record were lost
        again = roughness_runs.run(new_id, task_session, lambda *_: None)
    assert again["estado"] == first["estado"] and dict(_row(new_id)) == row
    count = owner_sql("SELECT count(*) AS n FROM calibration_roughness_groups WHERE calibration_id = :i", i=new_id)
    assert count[0].n == 5


def test_two_workers_with_the_same_task_store_it_once(client, network, queued, headers, tmp_path):
    network_id, base_id = network
    save_pressures(network_id, measure(tmp_path, 1))
    new_id = client.post(f"{URL}/{base_id}/roughness", headers=headers).json()["calibration_id"]
    barrier, results = threading.Barrier(2), []
    # Each worker is its own process; here they are threads, and WNTR/EPANET is not thread-safe: they calculate in turns
    epanet = threading.Lock()

    def work() -> None:
        holds = False

        def progress(percent: int, *_) -> None:
            nonlocal holds
            if percent == 5:  # it has already read that the calibration is running
                holds = epanet.acquire(timeout=60)
            elif percent == 95:
                epanet.release()
                holds = False
                barrier.wait(60)  # both save at the same time

        try:
            with rls.context(ORG):
                results.append(roughness_runs.run(new_id, task_session, progress)["estado"])
        finally:
            if holds:
                epanet.release()

    threads = [threading.Thread(target=work) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results == ["pendiente_aprobacion"] * 2
    count = owner_sql("SELECT count(*) AS n FROM calibration_roughness_groups WHERE calibration_id = :i", i=new_id)
    assert count[0].n == 5
    assert _row(new_id)["candidate_sha256"] == documents.sha256_bytes(
        documents.read(_row(new_id)["candidate_inp_file"])
    )


def test_an_unexpected_failure_ends_as_an_error(client, network, queued, headers, tmp_path, monkeypatch):
    network_id, base_id = network
    save_pressures(network_id, measure(tmp_path, 1))
    new_id = client.post(f"{URL}/{base_id}/roughness", headers=headers).json()["calibration_id"]
    monkeypatch.setattr(roughness_runs, "calibrate", lambda *_, **__: 1 / 0)
    assert "ZeroDivisionError" in _work(queued)["mensaje"]
    assert _row(new_id)["status"] == "error"


def test_the_limits_of_the_task_fit_the_search():
    soft, hard = LIMITS[roughness_runs.TASK_NAME]
    assert roughness.SEARCH_BUDGET_S + roughness.CONSUMPTION_BUDGET_S + 60 < soft < hard


def test_the_cleanup_does_not_close_one_that_is_still_working(client, network, queued, headers):
    """A demand calibration expires at 10 minutes; a roughness one may wait in the queue and take almost that."""
    network_id, base_id = network
    new_id = client.post(f"{URL}/{base_id}/roughness", headers=headers).json()["calibration_id"]
    owner_sql("UPDATE calibrations SET created_at = now() - interval '11 minutes' WHERE id = :i", i=new_id)
    scope = {"calibraciones": [new_id], "tareas": [], "proyectos": [], "simulaciones": []}
    maintenance_tasks.clean(scope=scope)
    assert _row(new_id)["status"] == "ejecutando"
    owner_sql("UPDATE async_tasks SET status = 'FAILED' WHERE id = :t", t=queued[-1][2])
    maintenance_tasks.clean(scope=scope)
    assert _row(new_id)["status"] == "error"


def test_roles(client, network, queued, headers, operator_token):
    _, base_id = network
    paths = (("post", "roughness"), ("get", "groups"))
    for method, path in paths:
        assert client.request(method, f"{URL}/{base_id}/{path}").status_code == 401
        r = client.request(method, f"{URL}/{base_id}/{path}", headers={"Authorization": f"Bearer {operator_token}"})
        assert r.status_code == 403, path
    with SessionLocal() as db:
        db.execute(
            text("""
            INSERT INTO users (username, email, hashed_password, role_id, is_active)
            SELECT 'sintetico_e1c_' || name, name || '_e1c@prueba.invalid', 'x', id, TRUE FROM roles
             WHERE name IN ('gerencia', 'ingeniero')
            ON CONFLICT (username) DO UPDATE SET is_active = TRUE
        """)
        )
        db.commit()
    try:
        management, engineer = (
            {"Authorization": f"Bearer {token_for(f'sintetico_e1c_{role}')}"} for role in ("gerencia", "ingeniero")
        )
        assert client.post(f"{URL}/{base_id}/roughness", headers=management).status_code == 403
        r = client.post(f"{URL}/{base_id}/roughness", headers=engineer)
        assert r.status_code == 202, r.text
        for allowed in (management, engineer, headers):
            assert client.get(f"{URL}/{r.json()['calibration_id']}/groups", headers=allowed).status_code == 200
    finally:
        owner_sql("UPDATE calibrations SET executed_by = NULL WHERE base_calibration_id = :b", b=base_id)
        owner_sql("UPDATE users SET is_active = FALSE WHERE username LIKE 'sintetico_e1c_%'")


def test_the_file_of_the_active_model_is_only_read(network, tmp_path):
    """The calculation opens the model by its path; the file has to be the same afterwards."""
    path = write(build(), tmp_path / "activo.inp")
    before = file_sha256(path)
    measurements = measure(tmp_path, 1)
    roughness.mean_errors(path, measurements)
    roughness.calibrate(path, roughness.group_pipes(build(), {}, C_LIMITS), measurements, C_LIMITS, NOISE)
    assert file_sha256(path) == before
