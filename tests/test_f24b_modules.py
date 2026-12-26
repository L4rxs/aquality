# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F24b · modules with charts and real progress.

- Telemetry: cards only with measurements (test fixture), states normal/low/no connection, band and
  "Sin datos de sensores" without simulated series.
- Operations centre: series of the simulation labelled as simulation.
- Progress: ``report`` publishes stage and percentage; ``/tareas/{id}`` returns them.
- Quality: the simulation no longer gives chlorine 0 or age 0 at every node.

What the fixture seeds is deleted at the end (``samples = -1``).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from api.core.database import SessionLocal
from api.services import telemetry_summary
from api.tasks import progress
from api.tasks.quality_tasks import _row_for_hour, _simulate_network
from scripts import seed_test_telemetry as fixture

ROOT = Path(__file__).resolve().parent.parent


def _network(db, code: str) -> int | None:
    return db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": code}).scalar()


@pytest.fixture
def network_with_telemetry():
    """Cereté network with 24 h of test telemetry; deleted at the end."""
    with SessionLocal() as db:
        network_id = _network(db, "cerete")
        if network_id is None:
            pytest.skip("La base de pruebas no tiene la red de Cereté")
        seeded = fixture.seed_rows(db, network_id)
        db.commit()
    yield network_id, seeded
    with SessionLocal() as db:
        fixture.clean(db, network_id)
        db.commit()


class TestTelemetry:
    def test_cards_with_statuses_and_band(self, network_with_telemetry):
        network_id, seeded = network_with_telemetry
        with SessionLocal() as db:
            r = telemetry_summary.summary(db, network_id)
        assert r["sin_datos"] is False
        by_node = {s["nodo_id"]: s for s in r["sensores"]}
        cases = {s["caso"]: s["nodo_id"] for s in seeded["sensores"]}
        assert len(r["horas"]) == 24
        normal = by_node[cases["presion_normal"]]
        assert normal["estado"] == "normal" and normal["unidad"] == "mca"
        assert normal["banda"]["min"] is not None and len(normal["serie"]) == 24
        assert by_node[cases["presion_cae"]]["estado"] == "bajo"
        assert by_node[cases["presion_cortada"]]["estado"] == "sin_conexion"
        flow = by_node[cases["caudal"]]
        assert flow["banda"]["min"] is None and flow["banda"]["max"] is None and flow["unidad"] == "L/s"
        assert by_node[cases["cloro_normal"]]["banda"]["min"] is not None
        # Gaps: the cut-off sensor invents no readings in the last hours
        assert by_node[cases["presion_cortada"]]["serie"][-1] is None
        assert all(s["lon"] is not None for s in r["sensores"])

    def test_network_without_readings_says_no_data_and_brings_no_series(self):
        with SessionLocal() as db:
            network_id = db.execute(text("SELECT id FROM networks ORDER BY id DESC LIMIT 1")).scalar()
            fixture.clean(db, network_id)
            db.commit()
            found_count = db.execute(
                text(
                    "SELECT count(*) FROM telemetry_averages WHERE network_id = :r AND window_start > now() - interval '24 hours'"
                ),
                {"r": network_id},
            ).scalar()
            if found_count:
                pytest.skip("La última red tiene telemetría real")
            r = telemetry_summary.summary(db, network_id)
        assert r["sin_datos"] is True and r["sensores"] == [] and r["horas"] == []
        assert "Sin datos de sensores" in r["mensaje"]

    def test_endpoint_requires_a_session_and_returns_cards(self, client, admin_token, network_with_telemetry):
        network_id, _ = network_with_telemetry
        assert client.get(f"/api/v1/telemetria/sensores?red_id={network_id}").status_code == 401
        resp = client.get(
            f"/api/v1/telemetria/sensores?red_id={network_id}", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert resp.status_code == 200, resp.text
        assert len(resp.json()["sensores"]) == len(fixture.CASES)

    def test_fixture_only_deletes_its_own(self, network_with_telemetry):
        network_id, _ = network_with_telemetry
        with SessionLocal() as db:
            node = db.execute(
                text("SELECT id FROM nodes WHERE network_id = :r ORDER BY id DESC LIMIT 1"), {"r": network_id}
            ).scalar()
            t = datetime.now(UTC) - timedelta(days=400)
            db.execute(
                text("""
                INSERT INTO telemetry_averages (network_id, node_id, window_start, window_end, sensor_type, mean_value, samples)
                VALUES (:r, :n, :t, :t + interval '5 minutes', 'presion', 20, 12)
            """),
                {"r": network_id, "n": node, "t": t},
            )
            fixture.clean(db, network_id)
            remaining = db.execute(
                text(
                    "SELECT count(*) FROM telemetry_averages WHERE network_id = :r AND samples = 12 AND window_start = :t"
                ),
                {"r": network_id, "t": t},
            ).scalar()
            db.rollback()
        assert remaining == 1

    def test_fixture_does_not_run_in_production(self, monkeypatch):
        monkeypatch.setenv("APP_ENV", "production")
        assert fixture.main(["--red", "1"]) == 2


class TestSimulationSeries:
    def test_series_labelled_as_simulation(self, client, admin_token):
        with SessionLocal() as db:
            network_id = _network(db, "cerete")
        if network_id is None:
            pytest.skip("Sin red de Cereté")
        resp = client.get(
            f"/api/v1/overview/series?red_id={network_id}", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["origen"] == "simulacion"
        if not data["sin_datos"]:
            assert {"horas", "demanda_lps", "presion_min_mca", "presion_media_mca"} <= set(data)


class TestProgress:
    def test_report_publishes_stage_and_percentage(self):
        calls = []
        task = SimpleNamespace(request=SimpleNamespace(id="t-1"), update_state=lambda **kw: calls.append(kw))
        progress.report(task, 40, "pdf", "Construyendo el PDF")
        assert calls == [
            {"state": "IN_PROGRESS", "meta": {"progress": 40, "etapa": "pdf", "mensaje": "Construyendo el PDF"}}
        ]

    def test_report_without_task_or_with_error_does_not_break(self):
        progress.report(None, 10, "x", "y")
        progress.report(SimpleNamespace(request=SimpleNamespace(id=None)), 10, "x", "y")

        def fails(**_):
            raise RuntimeError("backend caído")

        progress.report(SimpleNamespace(request=SimpleNamespace(id="t"), update_state=fails), 10, "x", "y")

    def test_tasks_returns_stage_and_message_in_progress(self, client, admin_token, monkeypatch):
        import api.routers.tasks as rt

        class Fake:
            def __init__(self, *_a, **_k):
                self.state, self.result = "IN_PROGRESS", None
                self.info = {"progress": 50, "etapa": "pdf", "mensaje": "Construyendo el PDF"}

            def ready(self):
                return False

            def failed(self):
                return False

        monkeypatch.setattr(rt, "AsyncResult", Fake)
        tid = f"f24b-{uuid.uuid4()}"
        with SessionLocal() as db:
            network_id = db.execute(text("SELECT id FROM networks ORDER BY id LIMIT 1")).scalar()
            org = db.execute(
                text("SELECT organization_id AS organizacion_id FROM networks WHERE id = :r"), {"r": network_id}
            ).scalar()
            db.execute(
                text("""
                INSERT INTO async_tasks (id, task_type, reference_id, network_id, status, organization_id)
                VALUES (:t, 'reporte', :r, :r, 'IN_PROGRESS', :o)
            """),
                {"t": tid, "r": network_id, "o": org},
            )
            db.commit()
        try:
            data = client.get(f"/api/v1/tareas/{tid}", headers={"Authorization": f"Bearer {admin_token}"}).json()
            assert data["progress"] == 50 and data["etapa"] == "pdf" and data["mensaje"] == "Construyendo el PDF"
        finally:
            with SessionLocal() as db:
                db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
                db.commit()


class TestQuality:
    def test_row_for_the_hour_is_from_the_last_day(self):
        index = [h * 3600.0 for h in range(0, 73)]  # 72 h horarias
        assert index[_row_for_hour(index, 0)] == 48 * 3600
        assert index[_row_for_hour(index, 13)] == 61 * 3600

    def test_cerete_simulation_does_not_give_zeros(self):
        inp = ROOT / "epanet" / "modelos" / "cerete" / "red_activa.inp"
        if not inp.exists():
            pytest.skip("Sin modelo de Cereté")
        with SessionLocal() as db:
            if _network(db, "cerete") is None:
                pytest.skip("Sin red de Cereté")
            ts = datetime(2026, 6, 1, 17, 0, tzinfo=UTC)  # noon in Bogotá
            n = _simulate_network(db, "cerete", str(inp), ts)
            rows = db.execute(
                text("""
                SELECT residual_chlorine AS cloro_residual, water_age_hours AS edad_agua_horas FROM quality_results
                 WHERE network_id = (SELECT id FROM networks WHERE code = 'cerete') AND timestamp = :t
            """),
                {"t": ts},
            ).fetchall()
            db.rollback()
        assert n and len(rows) == n
        chlorines = [float(f[0]) for f in rows]
        ages = [float(f[1]) for f in rows]
        assert max(chlorines) > 0.2, "el cloro no puede ser cero en toda la red"
        assert max(chlorines) <= 1.0 + 1e-6, "una fuente en tanque no debe duplicar la dosis"
        assert max(ages) > 0


class TestWatermainWithoutFullGeoJSON:
    """Pending from F24a: /watermain does not download the geometry of the whole network."""

    def test_list_without_geometry_and_geometry_only_for_the_ids(self, client, admin_token):
        with SessionLocal() as db:
            network_id = _network(db, "cerete")
        if network_id is None:
            pytest.skip("Sin red de Cereté")
        h = {"Authorization": f"Bearer {admin_token}"}
        items = client.get(f"/api/v1/escenarios/cierre/tuberias?red_id={network_id}", headers=h).json()
        assert items["count"] > 2 and all(f["geometry"] is None for f in items["features"])
        two = [f["properties"]["id"] for f in items["features"][:2]]
        geo = client.get(
            f"/api/v1/escenarios/cierre/tuberias?red_id={network_id}&geometria=true&ids={','.join(two)}", headers=h
        ).json()
        assert geo["count"] == 2 and sorted(f["properties"]["id"] for f in geo["features"]) == sorted(two)
        assert all(f["geometry"]["type"] == "LineString" for f in geo["features"])

    def test_tile_with_all_brings_the_distribution_pipes_below_z13(self):
        with SessionLocal() as db:
            row = db.execute(
                text("""
                SELECT p.network_id AS red_id, ST_X(c), ST_Y(c) FROM pipes p,
                       LATERAL (SELECT ST_Centroid(ST_Transform(p.geom, 3857)) AS c) g
                 WHERE p.is_active AND p.geom IS NOT NULL AND COALESCE(p.type, 'pipe') = 'pipe'
                   AND COALESCE(p.diameter_mm, 0) < 150
                 ORDER BY p.network_id LIMIT 1
            """)
            ).first()
            if row is None:
                pytest.skip("Sin tuberías de distribución con geometría")
            network_id, mx, my = row
            z = 11
            half = 20037508.342789244
            x = int((mx + half) / (2 * half) * 2**z)
            y = int((half - my) / (2 * half) * 2**z)

            def tile_bytes(query: str) -> bytes:
                return bytes(
                    db.execute(
                        text("SELECT mvt_network_pipes(:z, :x, :y, CAST(:q AS json))"),
                        {"z": z, "x": x, "y": y, "q": query},
                    ).scalar()
                    or b""
                )

            trunk_mains = tile_bytes(f'{{"red": "{network_id}"}}')
            all_rows = tile_bytes(f'{{"red": "{network_id}", "todas": "1"}}')
        assert len(all_rows) > len(trunk_mains), "con todas=1 la tesela debe traer las tuberías de distribución"
