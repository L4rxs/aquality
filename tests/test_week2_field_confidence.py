"""
Week 2 — N0–N3 hydraulic confidence and field measurements.

Covers: level rules, reproducible Monte Carlo band, /network-elements/nodes with confidence, spot gauge reading (units, GPS,
validations), data-logger CSV, comparison of measured vs simulated of the same hour and global metrics.
"""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from api.services import field_measurements as svc
from api.services.confidence import (
    compute_montecarlo_band,
    recompute_confidence,
    recompute_levels,
)
from api.tasks.calibration import _get_pressure_measurements
from epanet.simulator import get_default_inp_path, simulate_network

NODE = "BQ_BELLA_VISTA"


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def simulated_cerete():
    """Simulation with the current time (like the beat): there is a recent simulated pressure."""
    r = simulate_network("cerete")
    return r["red_id"]


@pytest.fixture
def cerete(db, simulated_cerete):
    mid = simulated_cerete
    db.execute(text("DELETE FROM field_measurements WHERE network_id = :m"), {"m": mid})
    db.commit()
    recompute_levels(db, mid)
    yield mid
    db.rollback()
    db.execute(text("DELETE FROM field_measurements WHERE network_id = :m"), {"m": mid})
    db.commit()
    recompute_levels(db, mid)


def _simulated_hour(db, mid, node=NODE, hours_ago=3):
    """An hour with a stored simulation and its pressure (to measure 'inside' it)."""
    t = db.execute(
        text("""
        SELECT timestamp, pressure FROM simulation_results
        WHERE network_id = :m AND node_id = :n
        ORDER BY timestamp DESC OFFSET :o LIMIT 1
    """),
        {"m": mid, "n": node, "o": hours_ago},
    ).fetchone()
    return t[0], float(t[1])


def _level(db, mid, node=NODE):
    return db.execute(
        text("SELECT level, confidence_level FROM node_confidence WHERE network_id=:m AND node_id=:n"),
        {"m": mid, "n": node},
    ).fetchone()


# ─────────────────────────────── Niveles N0–N3 ───────────────────────────────


class TestLevels:
    def test_n1_simulated_with_a_recent_simulation(self, db, cerete):
        assert tuple(_level(db, cerete)) == (1, "simulado")

    def test_n0_without_a_recent_simulation(self, db):
        mid = db.execute(text("SELECT id FROM networks WHERE code='san_carlos'")).scalar()
        db.execute(text("DELETE FROM simulation_results WHERE network_id=:m"), {"m": mid})
        db.commit()
        count_value = recompute_levels(db, mid)
        total = db.execute(text("SELECT COUNT(*) FROM nodes WHERE network_id=:m AND is_active"), {"m": mid}).scalar()
        assert count_value["topologia"] == total and count_value["simulado"] == 0

    def test_n2_only_with_an_approved_calibration(self, db, cerete):
        cal_id = db.execute(
            text("""
            INSERT INTO calibrations (network_id, period_month, period_year, status)
            VALUES (:m, 1, 2026, 'calibrado_solo_facturacion') RETURNING id
        """),
            {"m": cerete},
        ).scalar()
        db.execute(
            text("""
            INSERT INTO adjusted_nodes (calibration_id, node_id, demand_before, demand_after, applied_factor)
            VALUES (:c, :n, 1, 1.2, 1.2)
        """),
            {"c": cal_id, "n": NODE},
        )
        db.commit()
        try:
            recompute_levels(db, cerete)
            assert _level(db, cerete)[0] == 1, "Un candidato sin aprobar no sube a N2"
            db.execute(text("UPDATE calibrations SET status='aprobado', approved_at=NOW() WHERE id=:c"), {"c": cal_id})
            db.commit()
            recompute_levels(db, cerete)
            # F11: an approval that did not produce the active version of the model does not give N2
            assert _level(db, cerete)[0] == 1
            db.execute(
                text("""
                UPDATE calibrations SET model_version_id = (SELECT model_version_id FROM networks WHERE id = :m)
                 WHERE id = :c
            """),
                {"c": cal_id, "m": cerete},
            )
            db.commit()
            recompute_levels(db, cerete)
            assert tuple(_level(db, cerete)) == (2, "calibrado_facturacion")
        finally:
            db.execute(text("DELETE FROM calibrations WHERE id=:c"), {"c": cal_id})
            db.commit()

    def test_n3_after_a_compared_measurement_and_it_prevails(self, db, cerete):
        ts, sim = _simulated_hour(db, cerete)
        r = svc.record_spot(
            db,
            network_id=cerete,
            pressure=sim + 1.5,
            unit="mca",
            measured_at=ts + timedelta(minutes=20),
            instrument_code="MAN-T01",
            field_worker_id=None,
            node_id=NODE,
        )
        assert r["confidence_before"]["level"] == 1
        assert r["confidence_after"] == {"level": 3, "confidence_level": "validado_campo"}
        row = db.execute(
            text("SELECT delta_mwc, last_validation FROM node_confidence WHERE network_id=:m AND node_id=:n"),
            {"m": cerete, "n": NODE},
        ).fetchone()
        assert float(row[0]) == pytest.approx(1.5, abs=1e-3) and row[1] is not None


class TestMonteCarloBand:
    def test_band_is_reproducible_and_states_its_assumptions(self):
        inp = str(get_default_inp_path("cerete"))
        a = compute_montecarlo_band(inp, {}, samples=10, seed=7)
        b = compute_montecarlo_band(inp, {}, samples=10, seed=7)
        assert a["banda"] == b["banda"], "Misma semilla → misma banda"
        assert a["supuestos"]["metodo"] == "montecarlo" and a["supuestos"]["muestras"] == 10
        pmin, pmax, ref = a["banda"][NODE]
        assert pmin <= pmax
        assert pmax - pmin > 0, "Perturbar C y demanda debe producir dispersión"

    def test_recompute_saves_the_band_in_the_table(self, db, cerete):
        # F24d: without the stored hash, the Monte Carlo is repeated (otherwise, the band is still valid)
        db.execute(
            text("UPDATE node_confidence SET band_assumptions = band_assumptions - 'huella' WHERE network_id = :m"),
            {"m": cerete},
        )
        db.commit()
        out = recompute_confidence(db, cerete, str(get_default_inp_path("cerete")), samples=8)
        assert out["nodos_con_banda"] > 0
        row = db.execute(
            text("""
            SELECT estimated_min_pressure AS presion_min_estimada, estimated_max_pressure AS presion_max_estimada, reference_hour AS hora_referencia, band_assumptions AS supuestos_banda
            FROM node_confidence WHERE network_id=:m AND node_id=:n
        """),
            {"m": cerete, "n": NODE},
        ).fetchone()
        assert row[0] is not None and row[1] is not None and row[0] <= row[1]
        assert row[3]["nota"].startswith("Banda de sensibilidad")


class TestApiConfidence:
    def test_nodes_include_confidence_and_filter_by_level(self, client, admin_token, db, cerete):
        ts, sim = _simulated_hour(db, cerete)
        svc.record_spot(
            db,
            network_id=cerete,
            pressure=sim,
            unit="mca",
            measured_at=ts + timedelta(minutes=5),
            instrument_code="MAN-T02",
            field_worker_id=None,
            node_id=NODE,
        )
        res = client.get(
            "/api/v1/network-elements/nodes", params={"network_id": cerete, "limit": 5000}, headers=_auth(admin_token)
        )
        assert res.status_code == 200
        props = {f["properties"]["id"]: f["properties"] for f in res.json()["features"]}
        assert props[NODE]["level"] == 3 and props[NODE]["confidence_level"] == "validado_campo"
        assert props[NODE]["delta_mwc"] == pytest.approx(0.0, abs=1e-3)
        for k in ("estimated_min_pressure", "estimated_max_pressure", "confidence_computed"):
            assert k in props[NODE]

        only3 = client.get(
            "/api/v1/network-elements/nodes", params={"network_id": cerete, "levels": "3"}, headers=_auth(admin_token)
        ).json()["features"]
        assert [f["properties"]["id"] for f in only3] == [NODE]

        summary = client.get(
            "/api/v1/network-elements/confidence/summary", params={"network_id": cerete}, headers=_auth(admin_token)
        ).json()
        assert summary["count"]["validado_campo"] == 1
        assert summary["total_nodes"] == len(props)

    def test_invalid_levels_400(self, client, admin_token):
        res = client.get("/api/v1/network-elements/nodes", params={"levels": "7"}, headers=_auth(admin_token))
        assert res.status_code == 400


# ─────────────────────────────── Spot gauge reading ──────────────────────────


class TestSpotPressureGauge:
    def _post(self, client, token, **kw):
        return client.post("/api/v1/field-measurements/spot", headers=_auth(token), json=kw)

    def test_compares_with_the_simulation_of_the_same_hour(self, client, admin_token, db, cerete):
        ts, sim = _simulated_hour(db, cerete)
        res = self._post(
            client,
            admin_token,
            network_id=cerete,
            node_id=NODE,
            pressure=sim - 2.0,
            measured_at=(ts + timedelta(minutes=40)).isoformat(),
            instrument_code="MAN-07",
            remarks="Hidrante esquina",
        )
        assert res.status_code == 201, res.text
        d = res.json()
        assert d["compared"] is True
        assert d["simulated_pressure_mwc"] == pytest.approx(sim, abs=1e-3)
        assert d["delta_mwc"] == pytest.approx(-2.0, abs=1e-3)
        assert d["error_pct"] == pytest.approx(-2.0 / sim * 100, abs=1e-2)
        assert d["confidence_after"]["level"] == 3

    def test_converts_psi_to_mwc(self, client, admin_token, db, cerete):
        ts, _ = _simulated_hour(db, cerete)
        res = self._post(
            client,
            admin_token,
            network_id=cerete,
            node_id=NODE,
            pressure=20,
            unit="psi",
            measured_at=ts.isoformat(),
            instrument_code="MAN-PSI",
        )
        assert res.status_code == 201
        assert res.json()["pressure_mwc"] == pytest.approx(20 * 0.70307, abs=1e-3)

    def test_gps_assignment_to_the_nearest_junction(self, client, admin_token, db, cerete):
        lat, lon = db.execute(
            text("SELECT ST_Y(geom), ST_X(geom) FROM nodes WHERE network_id=:m AND id=:n"), {"m": cerete, "n": NODE}
        ).fetchone()
        ts, _ = _simulated_hour(db, cerete)
        res = self._post(
            client,
            admin_token,
            network_id=cerete,
            lat=float(lat) + 0.0001,
            lon=float(lon),
            pressure=15,
            measured_at=ts.isoformat(),
            instrument_code="MAN-GPS",
        )
        assert res.status_code == 201, res.text
        d = res.json()
        assert d["node_id"] == NODE
        assert 5 < d["node_distance_m"] < 20  # ~11 m per 0.0001° of latitude

    def test_gps_far_from_the_network_404(self, client, admin_token, cerete):
        res = self._post(
            client,
            admin_token,
            network_id=cerete,
            lat=4.6,
            lon=-74.08,
            pressure=15,
            measured_at=datetime.now(UTC).isoformat(),
            instrument_code="MAN-X",
        )
        assert res.status_code == 404

    @pytest.mark.parametrize(
        "change,code",
        [
            ({"pressure": 400}, 422),  # out of physical range
            ({"pressure": -3}, 422),
            ({"unit": "atm"}, 422),  # unidad no soportada
            ({"node_id": "NO_EXISTE"}, 404),
            ({"measured_at": "2099-01-01T00:00:00-05:00"}, 422),  # futuro
            ({"measured_at": "2026-01-01T10:00:00"}, 422),  # no time zone
        ],
    )
    def test_validations(self, client, admin_token, cerete, change, code):
        base = dict(
            network_id=cerete,
            node_id=NODE,
            pressure=15,
            measured_at=datetime.now(UTC).isoformat(),
            instrument_code="MAN-V",
        )
        base.update(change)
        assert self._post(client, admin_token, **base).status_code == code

    def test_without_a_simulation_for_that_hour_the_node_is_not_validated(self, client, admin_token, db, cerete):
        ago = datetime.now(UTC) - timedelta(days=200)
        res = self._post(
            client,
            admin_token,
            network_id=cerete,
            node_id=NODE,
            pressure=15,
            measured_at=ago.isoformat(),
            instrument_code="MAN-OLD",
        )
        assert res.status_code == 201
        d = res.json()
        assert d["compared"] is False and d["delta_mwc"] is None
        assert d["not_compared_reason"]
        assert d["confidence_after"]["level"] == 1, "Sin comparación no hay validación de campo"

    def test_management_role_does_not_record(self, client, db, cerete):
        from api.core.security import hash_password
        from tests.auth_util import token_for

        role = db.execute(text("SELECT id FROM roles WHERE name='gerencia'")).scalar()
        db.execute(
            text("""
            INSERT INTO users (role_id, username, email, hashed_password, is_active)
            VALUES (:r, 'gerente_campo', 'gc@test.local', :h, TRUE)
            ON CONFLICT (username) DO UPDATE SET role_id = EXCLUDED.role_id
        """),
            {"r": role, "h": hash_password("x-123456")},
        )
        db.commit()
        res = self._post(
            client,
            token_for("gerente_campo"),
            network_id=cerete,
            node_id=NODE,
            pressure=15,
            measured_at=datetime.now(UTC).isoformat(),
            instrument_code="MAN-G",
        )
        assert res.status_code == 403


# ─────────────────────────────── Data-logger CSV ─────────────────────────────


class TestDatalogger:
    def _upload_file(self, client, token, mid, csv, **form):
        data = {"network_id": str(mid), "instrument_code": "LOG-01", "node_id": NODE, **form}
        return client.post(
            "/api/v1/field-measurements/datalogger",
            headers=_auth(token),
            data=data,
            files={"file": ("logger.csv", csv.encode(), "text/csv")},
        )

    def test_csv_validates_rejects_and_deduplicates(self, client, admin_token, db, cerete):
        ts, sim = _simulated_hour(db, cerete, hours_ago=4)
        ts2, sim2 = _simulated_hour(db, cerete, hours_ago=3)
        local = timezone(timedelta(hours=-5))
        f1 = (ts + timedelta(minutes=15)).astimezone(local).strftime("%Y-%m-%d %H:%M:%S")
        f2 = (ts2 + timedelta(minutes=15)).astimezone(local).strftime("%Y-%m-%d %H:%M:%S")
        csv = f"fecha_hora;presion_mca\n{f1};{sim + 1.0:.4f}\n{f2};{sim2 - 3.0:.4f}\nno-es-fecha;12\n{f1};-4\n"
        res = self._upload_file(client, admin_token, cerete, csv)  # dates without a zone → America/Bogota
        assert res.status_code == 201, res.text
        d = res.json()
        assert d["inserted"] == 2 and d["compared"] == 2
        assert [r["line"] for r in d["rejected"]] == [4, 5]
        assert d["mae_mwc"] == pytest.approx(2.0, abs=1e-3)
        assert d["bias_mwc"] == pytest.approx(-1.0, abs=1e-3)
        assert d["confidence_after"]["level"] == 3

        other = self._upload_file(client, admin_token, cerete, csv).json()
        assert other["inserted"] == 0 and other["duplicates"] == 2

    def test_csv_without_valid_columns_400(self, client, admin_token, cerete):
        res = self._upload_file(client, admin_token, cerete, "a,b\n1,2\n")
        assert res.status_code == 400

    def test_global_metrics(self, client, admin_token, db, cerete):
        ts, sim = _simulated_hour(db, cerete)
        for delta, minute in ((1.0, 5), (-3.0, 25)):
            svc.record_spot(
                db,
                network_id=cerete,
                pressure=sim + delta,
                unit="mca",
                measured_at=ts + timedelta(minutes=minute),
                instrument_code=f"MAN-M{minute}",
                field_worker_id=None,
                node_id=NODE,
            )
        m = client.get(
            "/api/v1/field-measurements/metrics", params={"network_id": cerete}, headers=_auth(admin_token)
        ).json()
        assert m["measurements"] == 2 and m["compared"] == 2
        assert m["mae_mwc"] == pytest.approx(2.0, abs=1e-3)
        assert m["rmse_mca"] == pytest.approx((5.0) ** 0.5, abs=1e-3)
        assert m["bias_mwc"] == pytest.approx(-1.0, abs=1e-3)
        assert m["measured_nodes"] == 1
        hist = client.get(
            "/api/v1/field-measurements", params={"network_id": cerete}, headers=_auth(admin_token)
        ).json()
        assert hist["total"] == 2


def test_calibration_validates_with_field_measurements(db, cerete):
    ts, sim = _simulated_hour(db, cerete)
    svc.record_spot(
        db,
        network_id=cerete,
        pressure=sim,
        unit="mca",
        measured_at=ts,
        instrument_code="MAN-CAL",
        field_worker_id=None,
        node_id=NODE,
    )
    med = _get_pressure_measurements(db, cerete)
    local_hour = ts.astimezone(timezone(timedelta(hours=-5))).hour
    assert med[(NODE, local_hour)] == pytest.approx(sim, abs=1e-3)
