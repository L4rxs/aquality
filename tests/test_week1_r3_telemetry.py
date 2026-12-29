"""
Week 1 — R3: the twin-sensor fusion compares the measurement with the simulated pressure of ITS SAME hour
(date_bin 1 h), not with any simulated hour.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from api.tasks.telemetry_tasks import aggregate_fuse_telemetry

NODE = "BQ_BELLA_VISTA"


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def cerete(db):
    mid = db.execute(text("SELECT id FROM networks WHERE code='cerete'")).scalar()
    yield mid
    db.rollback()
    for t in ("telemetry_averages", "telemetry_raw"):
        db.execute(text(f"DELETE FROM {t} WHERE network_id = :m AND node_id = :n"), {"m": mid, "n": NODE})
    db.execute(
        text("""
        DELETE FROM alerts WHERE network_id = :m AND node_id = :n
          AND type = 'desviacion_telemetria'
    """),
        {"m": mid, "n": NODE},
    )
    db.execute(
        text("""
        DELETE FROM simulation_results
        WHERE network_id = :m AND node_id = :n AND simulation_id IS NULL
    """),
        {"m": mid, "n": NODE},
    )
    db.commit()


def _sim(db, mid, ts, pressure):
    db.execute(
        text("""
        INSERT INTO simulation_results (network_id, node_id, timestamp, pressure, demand)
        VALUES (:m, :n, :t, :p, 0)
        ON CONFLICT (network_id, node_id, timestamp)
        DO UPDATE SET pressure = EXCLUDED.pressure, simulation_id = NULL
    """),
        {"m": mid, "n": NODE, "t": ts, "p": pressure},
    )


def _mean(db, mid, ini, value):
    db.execute(
        text("""
        INSERT INTO telemetry_averages
            (network_id, node_id, window_start, window_end, sensor_type,
             mean_value, min_value, max_value, samples)
        VALUES (:m, :n, :i, :f, 'presion', :v, :v, :v, 1)
    """),
        {"m": mid, "n": NODE, "i": ini, "f": ini + timedelta(minutes=5), "v": value},
    )


class TestFusionEndpoint:
    def test_each_measurement_is_matched_with_its_hour(self, client, admin_token, db, cerete):
        h = datetime(2025, 3, 10, 14, 0, tzinfo=UTC)
        _sim(db, cerete, h - timedelta(hours=1), 99.0)  # hora anterior: NO debe usarse
        _sim(db, cerete, h, 30.0)
        _sim(db, cerete, h + timedelta(hours=1), 50.0)  # hora siguiente: NO debe usarse
        _mean(db, cerete, h + timedelta(minutes=10), 31.0)
        _mean(db, cerete, h + timedelta(minutes=55), 29.0)
        db.commit()

        res = client.get(f"/api/v1/telemetry/fusion/{NODE}", params={"network_id": cerete}, headers=_auth(admin_token))
        assert res.status_code == 200
        data = res.json()["data"]
        # One row per measured window (no cartesian product with the 3 hours)
        assert len(data) == 2
        for d in data:
            assert float(d["simulated"]) == pytest.approx(30.0)
        deltas = sorted(float(d["delta"]) for d in data)
        assert deltas == pytest.approx([-1.0, 1.0])

    def test_measurement_without_a_simulation_for_its_hour_has_no_simulated_value(
        self, client, admin_token, db, cerete
    ):
        h = datetime(2025, 3, 11, 3, 0, tzinfo=UTC)
        _sim(db, cerete, h - timedelta(hours=1), 40.0)
        _mean(db, cerete, h + timedelta(minutes=5), 41.0)
        db.commit()
        data = client.get(
            f"/api/v1/telemetry/fusion/{NODE}", params={"network_id": cerete}, headers=_auth(admin_token)
        ).json()["data"]
        row = [d for d in data if d["time"].startswith("2025-03-11T03:10")]
        assert len(row) == 1 and row[0]["simulated"] is None


class TestIngestionValidatesNodes:
    def test_unknown_node_is_rejected_without_failing_the_batch(self, client, admin_token, cerete):
        ts = datetime.now(UTC).isoformat()
        body = [
            {"network_id": cerete, "node_id": NODE, "timestamp": ts, "sensor_type": "presion", "value": 25.0},
            {
                "network_id": cerete,
                "node_id": "NODO_FANTASMA",
                "timestamp": ts,
                "sensor_type": "presion",
                "value": 25.0,
            },
        ]
        res = client.post("/api/v1/telemetry/ingestion", json=body, headers=_auth(admin_token))
        assert res.status_code == 200
        data = res.json()
        assert data["received"] == 1
        assert data["rejected"] == 1
        assert data["errors"][0]["node_id"] == "NODO_FANTASMA"
        assert data["errors"][0]["error"] == "nodo_inexistente"


class TestFusionTask:
    def test_alert_uses_the_right_hour(self, db, cerete):
        """The deviation is measured against the simulation of the same hour."""
        now = datetime.now(UTC)
        hour = now.replace(minute=0, second=0, microsecond=0)
        _sim(db, cerete, hour, 20.0)  # misma hora -> delta 50 %
        _sim(db, cerete, hour + timedelta(hours=5), 30.0)  # "last row": it must not be used
        db.execute(
            text("""
            INSERT INTO telemetry_raw (network_id, node_id, timestamp, sensor_type, value, data_quality)
            VALUES (:m, :n, :t, 'presion', 30.0, 'valido')
        """),
            # Within the same hour even if the test runs in the first minute
            {"m": cerete, "n": NODE, "t": max(hour, now - timedelta(minutes=1))},
        )
        db.commit()

        r = aggregate_fuse_telemetry()
        assert r["agregados"] == "ok"

        desc = db.execute(
            text("""
            SELECT description FROM alerts
            WHERE network_id = :m AND node_id = :n AND type = 'desviacion_telemetria'
            ORDER BY id DESC LIMIT 1
        """),
            {"m": cerete, "n": NODE},
        ).scalar()
        assert desc is not None, "No se generó alerta por desviación"
        assert "simulado:20.00" in desc


class TestDeviationRule:
    """E1b: the 15 % left the code for `audit_rules`, and an installation that updates keeps alerting the same."""

    @pytest.fixture
    def measure(self, db, cerete):
        """Runs the task with one measured pressure against 20 mwc simulated; returns its new alerts and its result."""
        hour = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)

        def run(measured: float) -> tuple[list[str], dict]:
            own = {"m": cerete, "n": NODE}
            db.execute(text("DELETE FROM telemetry_raw WHERE network_id = :m AND node_id = :n"), own)
            db.execute(text("DELETE FROM telemetry_averages WHERE network_id = :m AND node_id = :n"), own)
            db.execute(text("DELETE FROM alerts WHERE node_id = :n AND type = 'desviacion_telemetria'"), {"n": NODE})
            _sim(db, cerete, hour, 20.0)
            _mean(db, cerete, hour, measured)
            db.commit()
            result = aggregate_fuse_telemetry()
            query = "SELECT description FROM alerts WHERE node_id = :n AND type = 'desviacion_telemetria'"
            found = list(db.execute(text(query), {"n": NODE}).scalars())
            db.rollback()
            return found, result

        yield run
        db.execute(text("DELETE FROM alerts WHERE node_id = :n AND type = 'desviacion_telemetria'"), {"n": NODE})
        db.commit()

    @pytest.fixture
    def change_rule(self, db):
        restore = """UPDATE audit_rules SET max_value = 15, is_active = TRUE WHERE code = 'DESVIACION_TELEMETRIA_PCT'"""

        def change(assignment: str) -> None:
            db.execute(text(f"UPDATE audit_rules SET {assignment} WHERE code = 'DESVIACION_TELEMETRIA_PCT'"))
            db.commit()

        yield change
        db.rollback()
        db.execute(text(restore))
        db.commit()

    def test_after_updating_it_still_alerts_above_15_without_the_analytics(self, db, measure, monkeypatch):
        from core.config import settings

        monkeypatch.setattr(settings, "analytics_enabled", False)
        rule = "SELECT max_value, is_active FROM audit_rules WHERE code = 'DESVIACION_TELEMETRIA_PCT'"
        assert db.execute(text(rule)).one() == (15, True)
        assert measure(23.0) == ([], {"agregados": "ok", "alertas_desviacion": 0})  # exactly 15 %, as before
        found, result = measure(23.2)
        assert found == ["Desviación 16.0% (medido:23.20 simulado:20.00)"]
        assert result["alertas_desviacion"] == 1 and "motivo" not in result
        assert len(measure(16.0)[0]) == 1  # also below the model

    def test_the_percentage_is_the_one_of_the_rule(self, measure, change_rule):
        change_rule("max_value = 40")
        assert measure(27.0)[0] == []
        assert len(measure(29.0)[0]) == 1

    @pytest.mark.parametrize("change", ["is_active = FALSE", "max_value = NULL"])
    def test_without_the_rule_no_percentage_is_assumed(self, measure, change_rule, change):
        change_rule(change)
        found, result = measure(40.0)
        assert found == [] and "DESVIACION_TELEMETRIA_PCT" in result["motivo"]
