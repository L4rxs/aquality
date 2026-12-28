# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0m: contingency mode against networks whose answer is worked out by hand."""

from __future__ import annotations

import math
import warnings
from types import SimpleNamespace

import pytest

from api.services import contingency as svc

warnings.filterwarnings("ignore", module="wntr")


def _network(tmp_path, *, tank=True, pumps=1, power=False, clock_h=0, controls=False) -> str:
    """
    R ═pumps═ S ─ A (10 L/s, sector Norte) ─ B (5 L/s, sector Sur) ─ Z (no demand), and the tank T at A.

    Tank of 10 m in diameter, level 3 m and minimum 1 m: 2·π·25 = 157.08 useful m³.
    """
    import wntr
    from wntr.network.controls import Control, ControlAction, ValueCondition

    wn = wntr.network.WaterNetworkModel()
    wn.add_reservoir("R", base_head=10, coordinates=(0, 0))
    wn.add_junction("S", base_demand=0, elevation=5, coordinates=(1, 0))
    wn.add_junction("A", base_demand=0.010, elevation=10, coordinates=(2, 0))
    wn.add_junction("B", base_demand=0.005, elevation=10, coordinates=(3, 0))
    wn.add_junction("Z", base_demand=0, elevation=10, coordinates=(4, 0))
    wn.add_curve("C", "HEAD", [(0.02, 45)])
    for i in range(pumps):
        kind = {"pump_type": "POWER", "pump_parameter": 8000} if power else {"pump_type": "HEAD", "pump_parameter": "C"}
        wn.add_pump(f"B{i + 1}", "R", "S", **kind)
    for name, a, b in (("P1", "S", "A"), ("P2", "A", "B"), ("P3", "B", "Z")):
        wn.add_pipe(name, a, b, length=100, diameter=0.3, roughness=120)
    if tank:
        wn.add_tank(
            "T", elevation=40, init_level=3, min_level=1, max_level=6, diameter=10, min_vol=0, coordinates=(2, 1)
        )
        wn.add_pipe("PT", "A", "T", length=100, diameter=0.3, roughness=120)
        if controls:  # the model orders the pump on when the tank goes down
            condition = ValueCondition(wn.get_node("T"), "level", "<", 2.5)
            wn.add_control("on", Control(condition, ControlAction(wn.get_link("B1"), "status", 1)))
    wn.options.time.duration = 24 * 3600
    wn.options.time.start_clocktime = clock_h * 3600
    path = tmp_path / "net.inp"
    wntr.network.write_inpfile(wn, str(path))
    return str(path)


SECTORS = {"A": "Norte", "B": "Sur", "Z": "Sur"}


def _run(tmp_path, path, kind, ids, start=0, hours=12, **kw):
    return svc.analyze_contingency(path, kind, ids, start, hours, str(tmp_path), sector_of=SECTORS, **kw)


def _node(result, node_id):
    return next(n for n in result["nodes"] if n["id"] == node_id)


@pytest.mark.parametrize("controls", [False, True])
def test_single_pump_drains_the_tank(tmp_path, controls):
    """157.08 m³ at 54 m³/h: the tank lasts 2.91 h and service is missing from 02:55, not from the 03:00 reading."""
    r = _run(tmp_path, _network(tmp_path, controls=controls), "pump", ["B1"])
    tank = r["tanks"][0]
    assert tank["outcome"] == "empties"
    assert tank["usable_volume_m3"] == pytest.approx(157.1, abs=0.1)
    assert tank["reserve_h"] == pytest.approx(math.pi * 25 * 2 / 54, abs=0.02)
    assert tank["empty_at_clock"] == "02:55"
    # A and B, and also Z, which consumes nothing: EPANET would give it pressure from an empty tank
    reserve = math.pi * 25 * 2 / 54
    for node_id, m3_h in (("A", 36), ("B", 18), ("Z", 0)):
        node = _node(r, node_id)
        assert (node["state"], node["first_out_clock"], node["hours_out"]) == ("sin_servicio", "02:55", 9.1)
        assert node["undelivered_m3"] == pytest.approx(m3_h * (12 - reserve), abs=0.3)
    # Balance: what would be consumed in 12 h minus what the tank held
    assert r["summary"]["undelivered_m3"] == pytest.approx(54 * 12 - 157.08, abs=0.5)
    assert "Norte: desde las 02:55" in r["notice"]
    # E0e: on a demonstration network the draft starts by saying so
    assert "DEMOSTRACIÓN" not in r["notice"]
    demo = svc.public_notice(r, is_demo=True)
    assert demo.startswith("RED DE DEMOSTRACIÓN") and demo.endswith(r["notice"])
    order = r["restoration"]["order"]
    assert order[0]["name"] == "Norte" and order[0]["undelivered_m3"] == pytest.approx(327.3, abs=0.5)
    assert r["restoration"]["endorsed"] is False


def test_the_model_control_does_not_restart_the_failed_pump(tmp_path):
    """With the pump broken at 02:00, the control that turns it on when the tank goes down does not revive it."""
    r = _run(tmp_path, _network(tmp_path, controls=True), "pump", ["B1"], start=2, hours=20)
    assert r["tanks"][0]["outcome"] == "empties"
    assert _node(r, "A")["state"] == "sin_servicio"
    assert _node(r, "A")["first_out_h"] > 2


def test_constant_power_pump(tmp_path):
    r = _run(tmp_path, _network(tmp_path, tank=False, power=True), "pump", ["B1"], start=3, hours=2)
    assert _node(r, "A")["first_out_h"] == 3 and _node(r, "A")["hours_out"] == 2


def test_parallel_pumps(tmp_path):
    path = _network(tmp_path, tank=False, pumps=2)
    one = _run(tmp_path, path, "pump", ["B1"])
    assert one["summary"]["without_service"] == 0 and one["notice"] is None and one["restoration"]["order"] == []
    both = _run(tmp_path, path, "pump", ["B1", "B2"])  # power cut at the station
    assert both["summary"]["without_service"] == 4 and both["summary"]["first_out_clock"] == "00:00"
    assert both["tanks"] == []


def test_intake_failure_equals_its_only_pump(tmp_path):
    path = _network(tmp_path)
    intake, pump = (_run(tmp_path, path, *f) for f in (("reservoir", ["R"]), ("pump", ["B1"])))
    assert intake["tanks"] == pump["tanks"]
    assert [n["first_out_h"] for n in intake["nodes"] if n["id"] != "S"] == pytest.approx([2.91] * 3)


def test_tank_failure_keeps_the_pump_service(tmp_path):
    r = _run(tmp_path, _network(tmp_path), "tank", ["T"], hours=4)
    assert r["summary"]["without_service"] == 0
    assert r["tanks"] == [{"id": "T", "reserve_h": None, "outcome": "failed"}]


def test_pipe_failure_only_takes_out_what_is_behind(tmp_path):
    r = _run(tmp_path, _network(tmp_path), "pipe", ["P2"], hours=5)
    assert {n["id"] for n in r["nodes"] if n["state"] == "sin_servicio"} == {"B", "Z"}
    assert r["failure"]["isolation_messages"]
    assert r["tanks"][0]["outcome"] == "lasts" and r["tanks"][0]["reserve_h"] is None
    assert "Sur: desde las 00:00" in r["notice"] and "Norte" not in r["notice"]


def test_clock_follows_the_model(tmp_path):
    """A model that starts at 06:00: 05:00 is simulation hour 23."""
    r = _run(tmp_path, _network(tmp_path, tank=False, clock_h=6), "pump", ["B1"], start=5, hours=2)
    assert r["failure"]["start_h"] == 23
    assert r["failure"]["start_clock"] == "05:00 (día 2)"


def test_the_model_file_is_not_touched(tmp_path):
    path = _network(tmp_path)
    with open(path, "rb") as f:
        before = f.read()
    _run(tmp_path, path, "pump", ["B1"], hours=2)
    with open(path, "rb") as f:
        assert f.read() == before


def test_unknown_element(tmp_path):
    with pytest.raises(ValueError, match="no tiene la bomba 'NO'"):
        _run(tmp_path, _network(tmp_path), "pump", ["NO"])


def test_what_already_had_no_service_is_not_blamed_on_the_failure(tmp_path):
    import wntr

    path = _network(tmp_path, tank=False)
    wn = wntr.network.WaterNetworkModel(path)
    wn.get_link("P3").initial_status = "CLOSED"
    wntr.network.write_inpfile(wn, path)
    r = _run(tmp_path, path, "pump", ["B1"], hours=2)
    assert _node(r, "Z")["state"] == "ya_sin_servicio"
    assert r["summary"]["already_without_service"] == 1


def test_tank_without_dimensions_says_no_data():
    tank = SimpleNamespace(vol_curve=None, diameter=0, min_level=0)
    assert svc.tank_reserve(tank, [3.0, 2.0], [-0.01, -0.01], 0)["outcome"] == "no_data"


def test_routing_and_limit():
    from core.celery_app import QUEUE_SIM_INTERACTIVE, TASK_ROUTES, task_limit

    assert TASK_ROUTES["api.tasks.contingency_tasks.*"]["queue"] == QUEUE_SIM_INTERACTIVE
    assert task_limit("api.tasks.contingency_tasks.analyze_contingency") == 180


# ── Through the API, with the real worker ───────────────────────────────────

URL = "/api/v1/contingency"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def pump_network():
    """A network of the database that has a pump and an active model."""
    from sqlalchemy import text

    from api.core.database import SessionLocal

    with SessionLocal() as s:
        row = s.execute(
            text("""
            SELECT t.network_id, t.id FROM pipes t JOIN networks r ON r.id = t.network_id
             WHERE t.type = 'pump' AND t.is_active AND r.code = 'cerete' ORDER BY t.id LIMIT 1
        """)
        ).one()
    return SimpleNamespace(id=row[0], pump=row[1])


def _body(network, **kw):
    return {
        "network_id": network.id,
        "element_type": "pump",
        "element_ids": [network.pump],
        "start_hour": 6,
        "duration_h": 8,
        **kw,
    }


def test_api_runs_the_whole_flow(client, operator_token, pump_network):
    import time

    elements = client.get(f"{URL}/elements", params={"network_id": pump_network.id}, headers=_headers(operator_token))
    assert elements.status_code == 200
    assert {"type": "pump", "id": pump_network.pump} in elements.json()["elements"]

    queued = client.post(URL, json=_body(pump_network), headers=_headers(operator_token))
    assert queued.status_code == 202, queued.text
    limit = time.monotonic() + 100
    while True:
        task = client.get(f"/api/v1/tasks/{queued.json()['task_id']}", headers=_headers(operator_token)).json()
        if task["db_status"] in ("COMPLETED", "FAILED"):
            break
        assert time.monotonic() < limit, "La tarea no terminó (¿trabajador de simulation_interactive corriendo?)"
        time.sleep(0.5)
    r = task["result"]
    assert task["db_status"] == "COMPLETED" and r["status"] == "completado", task
    # Every result says with which model and when it was simulated, and how reliable it is
    assert len(r["model"]["sha256"]) == 64 and r["model"]["simulated_at"]
    assert r["confidence"]["levels"].keys() and r["failure"]["start_clock"] == "06:00"
    assert r["summary"]["nodes"] == len(r["nodes"]) > 0
    assert r["restoration"]["endorsed"] is False


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"element_ids": ["NO_EXISTE"]}, 404),
        ({"element_type": "tank"}, 404),  # it exists, but it is a pump
        ({"network_id": 99_999_999}, 404),
        ({"element_type": "valve"}, 422),
        ({"element_ids": []}, 422),
        ({"start_hour": 24}, 422),
        ({"duration_h": 73}, 422),
    ],
)
def test_api_rejects(client, operator_token, pump_network, change, status):
    r = client.post(URL, json=_body(pump_network, **change), headers=_headers(operator_token))
    assert r.status_code == status, r.text


def test_api_needs_a_session(client, pump_network):
    assert client.post(URL, json=_body(pump_network)).status_code == 401
    assert client.get(f"{URL}/elements", params={"network_id": pump_network.id}).status_code == 401


def test_management_can_look_but_not_run(client, pump_network):
    import secrets

    from sqlalchemy import text

    from api.core.database import SessionLocal
    from api.core.security import hash_password
    from tests.auth_util import token_for

    with SessionLocal() as s:
        s.execute(
            text("""
            INSERT INTO users (username, email, hashed_password, role_id, is_active)
            SELECT 'test_gerencia_e0m', 'gerencia_e0m@test.local', :h, id, TRUE FROM roles WHERE name = 'gerencia'
            ON CONFLICT (username) DO NOTHING
        """),
            {"h": hash_password(secrets.token_urlsafe(24))},
        )
        s.commit()
    headers = _headers(token_for("test_gerencia_e0m"))
    assert client.get(f"{URL}/elements", params={"network_id": pump_network.id}, headers=headers).status_code == 200
    assert client.post(URL, json=_body(pump_network), headers=headers).status_code == 403


def test_a_whole_network_cut_off_still_gives_an_answer(tmp_path):
    """With fixed demand, EPANET halts (error 110) in a large network that loses all its sources."""
    import shutil
    from pathlib import Path

    import wntr

    source = Path(__file__).resolve().parents[1] / "epanet/modelos/red_cerete_profesional_v9/red_activa.inp"
    path = shutil.copy2(source, tmp_path / "v9.inp")
    wn = wntr.network.WaterNetworkModel(str(path))
    r = _run(tmp_path, str(path), "reservoir", wn.reservoir_name_list, start=6, hours=30)
    assert r["simulation"]["demand_model"] == "PDD"
    assert r["summary"]["without_service"] + r["summary"]["already_without_service"] == r["summary"]["nodes"]
