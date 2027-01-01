# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""A network whose tank empties after a shutdown has no service, not a pressure of −30 million mwc.

Found by the evaluation bank (E2c): closing the main feed leaves the tank alone; when it empties EPANET keeps solving
the nodes without a source and returns meaningless values, which the product showed as data.
"""

import shutil
from pathlib import Path

import numpy as np
import pytest
import wntr
from sqlalchemy import text
from wntr.network import LinkStatus, WaterNetworkModel

from api.core.stored_json import to_api
from api.services import shutdown, supply
from api.services.tools.task_status import AnalyzeShutdownSummary
from api.tasks.scada_tasks import simulate_before_operating
from api.tasks.scenarios import run_scenario_simulation
from tests.ai_evaluation import networks
from tests.owner_db import owner_session

ROOT = Path(__file__).resolve().parents[1]
# No pressure of a water network is beyond this; the meaningless values are around 10⁶ or more
ABSURD_MWC = 1000


@pytest.fixture(autouse=True)
def own_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(shutdown, "BASE_CACHE_DIR", str(tmp_path / "cache"))


def _model(tmp_path, source) -> str:
    path = tmp_path / "red.inp"
    if isinstance(source, networks.Layout):
        path.write_bytes(networks.build_inp(source))
    else:  # a copy: red_activa.inp is only read
        shutil.copyfile(ROOT / "epanet" / "modelos" / source / "red_activa.inp", path)
    return str(path)


def _numbers(node):
    if isinstance(node, dict):
        for value in node.values():
            yield from _numbers(value)
    elif isinstance(node, list):
        for value in node:
            yield from _numbers(value)
    elif isinstance(node, int | float) and not isinstance(node, bool):
        yield node


@pytest.mark.parametrize(
    ("source", "pipe", "tank", "hour"),
    [
        (networks.EL_MIRADOR, "P-1", "T-1", 4),
        # EPANET does not converge at the hour in which the tank empties and used to end in an English error
        (networks.LOMA_ALTA, "P-1", "T-1", 5),
        ("san_carlos", "P_IMPULSION", None, 13),
        ("sahagun", "P_CONDUCCION", None, 10),
        ("cienaga_de_oro", "P_IMPULSION_PRINCIPAL", None, 7),
    ],
)
def test_the_tank_empties_and_the_network_is_left_without_service(tmp_path, source, pipe, tank, hour):
    result = shutdown.analyze_shutdown(_model(tmp_path, source), pipe, 15.0, str(tmp_path), 5.0)
    totals = result["resumen"]
    # A junction between the source and the closed pipe keeps its water: the rest lose it
    junctions = [n for n in result["nodos"] if n["motivo_estado"] == "suministro_agotado"]
    others = [n for n in result["nodos"] if n not in junctions and n["tipo_nodo"] == "junction"]
    assert len(junctions) >= 10 and len(others) <= 1
    assert all(n["estado"] == "sin_cambio" and n["presion_cierre_min_mca"] > 0 for n in others)
    assert {n["hora_sin_suministro_h"] for n in junctions} == {float(hour)}
    assert all(n["presion_cierre_min_mca"] is None and n["delta_peor_mca"] is None for n in junctions)
    assert totals["por_estado"]["sin_servicio"] == totals["sin_servicio_por_agotamiento"] == len(junctions)
    assert totals["primera_hora_sin_suministro_h"] == hour
    assert totals["caida_maxima_mca"] is None  # "Sin datos", never an absurd figure
    assert len(totals["tanques_agotados"]) == 1
    if tank:
        assert totals["tanques_agotados"][0]["id"] == tank
    assert all(abs(value) < ABSURD_MWC for value in _numbers(result["nodos"]) if value)
    public = to_api(totals)
    assert public["first_supply_loss_hour_h"] == hour and public["emptied_tanks"][0]["hour_h"] <= hour


def test_a_network_without_a_tank_loses_its_source_from_the_start(tmp_path):
    result = shutdown.analyze_shutdown(_model(tmp_path, networks.BELLAVISTA), "P-1", 15.0, str(tmp_path), 5.0)
    assert {n["motivo_estado"] for n in result["nodos"] if n["tipo_nodo"] == "junction"} == {"sin_fuente"}
    assert result["resumen"]["tanques_agotados"] == []


def test_a_shutdown_that_keeps_the_source_does_not_change(tmp_path):
    """Same pressures as EPANET alone: only the nodes without a source are touched."""
    model = WaterNetworkModel(_model(tmp_path, networks.EL_MIRADOR))
    model.get_link("P-4").initial_status = LinkStatus.Closed
    plain = wntr.sim.EpanetSimulator(model).run_sim(file_prefix=str(tmp_path / "plain")).node["pressure"]
    masked = supply.simulate_pressures(model, str(tmp_path / "masked"))
    assert not masked.isna().any().any()
    np.testing.assert_array_equal(masked.to_numpy(), plain.to_numpy())


def test_an_hour_that_epanet_cannot_solve_with_source_is_not_reported(tmp_path):
    model = WaterNetworkModel(_model(tmp_path, networks.EL_MIRADOR))
    pressure = supply.simulate_pressures(model, str(tmp_path / "ok"))
    supply._require_solved(model, pressure, [])
    with pytest.raises(supply.SimulationNotSolvedError, match="Sin datos"):
        supply._require_solved(model, pressure, [5 * 3600])


def test_the_engine_options_are_restored_after_the_retry(tmp_path):
    model = WaterNetworkModel(_model(tmp_path, networks.LOMA_ALTA))
    model.get_link("P-1").initial_status = LinkStatus.Closed
    before = (model.options.hydraulic.unbalanced, model.options.hydraulic.unbalanced_value)
    pressure = supply.simulate_pressures(model, str(tmp_path / "retry"))
    assert pressure["J-1"].isna().sum() == 20
    assert (model.options.hydraulic.unbalanced, model.options.hydraulic.unbalanced_value) == before


@pytest.fixture
def town(client, admin_token):
    """San Carlos: closing P_IMPULSION leaves it with the tank alone."""
    with owner_session() as db:
        network_id = db.execute(text("SELECT id FROM networks WHERE code = 'san_carlos'")).scalar_one()
    return network_id, {"Authorization": f"Bearer {admin_token}"}


def test_a_scenario_that_empties_the_tank_is_stored_without_pressure(client, town):
    """It used to fail: −18 million mwc does not fit in the column."""
    network_id, headers = town
    created = client.post(
        "/api/v1/scenarios/",
        headers=headers,
        json={
            "name": "Prueba tanque agotado",
            "network_code": "san_carlos",
            "changes": [{"type": "cerrar_valvula", "element_id": "P_IMPULSION", "parameters": {}}],
        },
    )
    assert created.status_code == 201, created.text
    scenario_id = created.json()["id"]
    try:
        assert run_scenario_simulation(scenario_id, network_id, "san_carlos", None)["estado"] == "completado"
        detail = client.get(f"/api/v1/scenarios/{scenario_id}", headers=headers).json()
        assert "se quedan sin suministro" in detail["result_notes"]
        worst = detail["results"][0]  # the nodes without supply go first
        assert worst["modified_pressure_mwc"] is None and worst["pressure_delta_mwc"] is None
        assert worst["alert"] is True and worst["hour"] == 13
        summary = detail["results_summary"]
        assert summary["critical_nodes_red"] >= 11
        groups = ("improved_nodes_green", "mild_nodes_yellow", "critical_nodes_red")
        assert sum(summary[name] for name in groups) == summary["total_nodes"]
        assert abs(summary["min_delta_mwc"]) < ABSURD_MWC
    finally:
        client.delete(f"/api/v1/scenarios/{scenario_id}", headers=headers)


def test_a_manoeuvre_that_empties_the_tank_is_rejected(town):
    """Without a pressure there is no drop to compare: losing the supply is high risk by itself."""
    network_id, _ = town
    with owner_session() as db:
        command_id = db.execute(
            text(
                "INSERT INTO scada_commands (network_id, valve_id, requested_status, user_id) "
                "SELECT id, 'P_IMPULSION', 'closed', (SELECT min(id) FROM users) FROM networks WHERE id = :n RETURNING id"
            ),
            {"n": network_id},
        ).scalar_one()
    try:
        outcome = simulate_before_operating(command_id, "P_IMPULSION", "closed", network_id, "san_carlos", None)
        with owner_session() as db:
            row = db.execute(
                text(
                    "SELECT status, is_high_risk, rejection_reason, prior_simulation FROM scada_commands WHERE id = :i"
                ),
                {"i": command_id},
            ).one()
        assert row.status == "rechazado" and row.is_high_risk, outcome
        assert "nodos se quedan sin suministro desde la hora 13" in row.rejection_reason
        assert abs(row.prior_simulation["delta_min_mca"]) < ABSURD_MWC
    finally:
        with owner_session() as db:
            db.execute(text("DELETE FROM scada_commands WHERE id = :i"), {"i": command_id})


def test_the_tool_says_since_when_there_is_no_supply():
    fields = AnalyzeShutdownSummary.model_json_schema()["$defs"]["ShutdownNodeItem"]["properties"]
    assert "supply_loss_hour" in fields
