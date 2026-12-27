"""
Week 1 — endpoints that feed the frontend without mocks:

- GET /alerts filters by red_id (it used to ignore it) and brings the real lat/lon of the node (the frontend
  used invented coordinates).
- GET /quality/chlorine returns null when there is no datum (before, 0.0 = "no chlorine").
- GET /scenarios/{id} includes the real coordinates of each affected node.
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from api.tasks.scenarios import run_scenario_simulation
from tests.auth_util import ADMIN_PASSWORD


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def ids(db):
    rows = dict(db.execute(text("SELECT code, id FROM networks WHERE code IN ('cerete','cienaga_de_oro')")).fetchall())
    return rows["cerete"], rows["cienaga_de_oro"]


class TestAlerts:
    @pytest.fixture
    def alerts(self, db, ids):
        cer, closing = ids
        node_cie = db.execute(text("SELECT id FROM nodes WHERE network_id=:m LIMIT 1"), {"m": closing}).scalar()
        created = []
        for m, n in ((cer, "BQ_BELLA_VISTA"), (closing, node_cie)):
            created.append(
                db.execute(
                    text("""
                INSERT INTO alerts (network_id, node_id, type, severity, description)
                VALUES (:m, :n, 'presion_baja', 'warning', 'test semana1')
                RETURNING id
            """),
                    {"m": m, "n": n},
                ).scalar()
            )
        db.commit()
        yield created
        db.execute(text("DELETE FROM alerts WHERE id = ANY(:i)"), {"i": created})
        db.commit()

    def test_filters_by_network_and_brings_actual_coordinates(self, client, admin_token, db, ids, alerts):
        cer, _ = ids
        res = client.get("/api/v1/alerts/", params={"network_id": cer, "limit": 200}, headers=_auth(admin_token))
        assert res.status_code == 200
        data = res.json()["alerts"]
        assert data and all(a["network_id"] == cer for a in data)
        my_row = next(a for a in data if a["id"] == alerts[0])
        lat, lon = db.execute(
            text("""
            SELECT ST_Y(geom), ST_X(geom) FROM nodes WHERE network_id=:m AND id='BQ_BELLA_VISTA'
        """),
            {"m": cer},
        ).fetchone()
        assert my_row["lat"] == pytest.approx(float(lat))
        assert my_row["lon"] == pytest.approx(float(lon))
        assert alerts[1] not in [a["id"] for a in data]


class TestQuality:
    @pytest.fixture
    def sample_without_chlorine(self, db, ids):
        cer, _ = ids
        rid = db.execute(
            text("""
            INSERT INTO quality_results (network_id, node_id, timestamp, residual_chlorine,
                                            water_age_hours, is_compliant)
            VALUES (:m, 'BQ_BELLA_VISTA', :t, NULL, NULL, NULL) RETURNING id
        """),
            {"m": cer, "t": datetime(2099, 1, 1, tzinfo=UTC)},
        ).scalar()
        db.commit()
        yield rid
        db.execute(text("DELETE FROM quality_results WHERE id=:i"), {"i": rid})
        db.commit()

    def test_no_data_is_null_not_zero(self, client, admin_token, sample_without_chlorine):
        res = client.get("/api/v1/quality/chlorine", params={"network_code": "cerete"}, headers=_auth(admin_token))
        assert res.status_code == 200
        row = res.json()["data"][0]  # DESC order: the 2099 one goes first
        assert row["chlorine_mg"] is None and row["age_h"] is None
        assert row["lat"] is not None and row["lon"] is not None


class TestScenarioCoordinates:
    def test_results_include_node_lat_lon(self, client, admin_token, db, ids):
        cer, _ = ids
        res = client.post(
            "/api/v1/scenarios/",
            headers=_auth(admin_token),
            json={
                "name": "Test semana1 coordenadas",
                "network_code": "cerete",
                "changes": [{"type": "cerrar_bomba", "element_id": "BOMBA_PTAP", "parameters": {}}],
            },
        )
        assert res.status_code == 201, res.text
        esc_id = res.json()["id"]
        try:
            r = run_scenario_simulation(esc_id, cer, "cerete", None)
            assert r.get("estado") in ("completado", None) or r.get("success") is not False
            det = client.get(f"/api/v1/scenarios/{esc_id}", headers=_auth(admin_token)).json()
            assert det["status"] == "completado", det
            assert det["results"], "Cerrar la bomba de la PTAP debe afectar presiones"
            with_geom = [x for x in det["results"] if x["lat"] is not None and x["lon"] is not None]
            assert len(with_geom) == len(det["results"])
        finally:
            client.delete(f"/api/v1/scenarios/{esc_id}", headers=_auth(admin_token))


class TestScadaPriorSimulation:
    """Real remote control flow: command → previous WNTR simulation → approve."""

    def test_cerete_pump_command_simulates_and_is_approved(self, client, admin_token, db):
        from api.tasks.scada_tasks import simulate_before_operating

        res = client.post(
            "/api/v1/scada/control/valves/BOMBA_PTAP",
            headers=_auth(admin_token),
            json={"status": "closed", "confirm": True, "network_code": "cerete"},
        )
        assert res.status_code == 202, res.text
        cmd_id = res.json()["command_id"]
        try:
            mid = db.execute(text("SELECT id FROM networks WHERE code='cerete'")).scalar()
            out = simulate_before_operating(
                command_id=cmd_id,
                valve_id="BOMBA_PTAP",
                new_status="closed",
                network_id=mid,
                network_code="cerete",
                user_id=None,
            )
            assert out["estado"] != "simulacion_fallida", out
            det = client.get(f"/api/v1/scada/control/commands/{cmd_id}", headers=_auth(admin_token)).json()
            assert det["status"] in ("simulacion_exitosa", "rechazado")
            assert det["prior_simulation"] is not None
            if det["status"] == "simulacion_exitosa":
                ok = client.post(
                    f"/api/v1/scada/control/commands/{cmd_id}/approve",
                    headers=_auth(admin_token),
                    json={"password": ADMIN_PASSWORD},
                )
                assert ok.status_code == 200 and ok.json()["status"] == "orden_registrada"
        finally:
            db.execute(text("DELETE FROM scada_commands WHERE id = :i"), {"i": cmd_id})
            db.commit()
