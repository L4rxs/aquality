"""
Week 1 — further silent failures found when the mocks of the remote control frontend were removed:

- The importer stored pumps/valves as 'pipe' (WNTR class name PowerPump/HeadPump instead of link_type) and the
  UPSERT did not update 'type'.
- GET /network-elements/pipes did not allow filtering by type or show the real status (OPEN/CLOSED) of valves and pumps.
- The 'agregar_demanda' scenario added L/s to a base_value in m3/s.
"""

import pytest
import wntr
from sqlalchemy import text

from api.tasks.scenarios import _apply_change
from epanet.simulator import get_default_inp_path


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_importer_stores_a_pump_as_pump(db):
    kind = db.execute(
        text("""
        SELECT t.type FROM pipes t JOIN networks m ON m.id = t.network_id
        WHERE m.code = 'cerete' AND t.id = 'BOMBA_PTAP'
    """)
    ).scalar()
    assert kind == "pump"


def test_pipes_filter_by_type_and_expose_the_actual_status(client, admin_token, db):
    mid = db.execute(text("SELECT id FROM networks WHERE code='cerete'")).scalar()
    res = client.get(
        "/api/v1/network-elements/pipes", params={"network_id": mid, "type": "valve,pump"}, headers=_auth(admin_token)
    )
    assert res.status_code == 200
    feats = res.json()["features"]
    assert feats, "Cereté tiene una bomba (BOMBA_PTAP)"
    assert all(f["properties"]["type"] in ("valve", "pump") for f in feats)

    wn = wntr.network.WaterNetworkModel(str(get_default_inp_path("cerete")))
    for f in feats:
        p = f["properties"]
        real = str(wn.get_link(p["id"]).initial_status).lower()
        assert p["initial_status"] == ("closed" if real == "closed" else "open")
        assert p["network_id"] == mid


def test_pipes_invalid_type_400(client, admin_token):
    res = client.get("/api/v1/network-elements/pipes", params={"type": "valvula"}, headers=_auth(admin_token))
    assert res.status_code == 400


def test_add_demand_converts_lps_to_m3s():
    wn = wntr.network.WaterNetworkModel(str(get_default_inp_path("cerete")))
    node = next(n for n in wn.junction_name_list if wn.get_node(n).demand_timeseries_list)
    before = wn.get_node(node).demand_timeseries_list[0].base_value
    _apply_change(wn, "agregar_demanda", node, {"demanda_ls": 2.0})
    after = wn.get_node(node).demand_timeseries_list[0].base_value
    assert (after - before) == pytest.approx(0.002)  # 2 L/s = 0.002 m3/s


def test_node_series_returns_24h_actual(client, admin_token, db):
    from datetime import datetime, timedelta

    from epanet.simulator import COL_TZ, compute_window, simulate_network

    now = datetime(2026, 2, 10, 9, 15, tzinfo=COL_TZ)
    v = compute_window(now, 24)
    mid = db.execute(text("SELECT id FROM networks WHERE code='cerete'")).scalar()
    simulate_network("cerete", now=now)
    try:
        res = client.get(
            "/api/v1/network-elements/nodes/BQ_BELLA_VISTA/series",
            params={"network_id": mid, "hours": 24},
            headers=_auth(admin_token),
        )
        assert res.status_code == 200
        points = res.json()["points"]
        assert len(points) >= 24
        pressures = [p["pressure_mwc"] for p in points[-24:]]
        assert max(pressures) - min(pressures) > 0.1  # curva diaria, no plana
    finally:
        db.execute(
            text("""
            DELETE FROM simulation_results
            WHERE network_id = :m AND timestamp >= :a AND timestamp < :b
        """),
            {"m": mid, "a": v["base"], "b": v["base"] + timedelta(hours=24)},
        )
        db.execute(text("DELETE FROM simulations WHERE network_id = :m AND timestamp = :a"), {"m": mid, "a": v["base"]})
        db.commit()


def test_unknown_node_series_404(client, admin_token):
    res = client.get(
        "/api/v1/network-elements/nodes/NO_EXISTE/series", params={"network_id": 1}, headers=_auth(admin_token)
    )
    assert res.status_code == 404
