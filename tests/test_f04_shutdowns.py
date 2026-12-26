"""
F4: shutdown analysis in the backend (WNTR + networkx) instead of epanet-js.

- The result covers EVERY node of the model, without the 1,000-node cut of the WASM analysis:
  tested with v9 (1,592 nodes), directly and through the API with a real Celery worker on the
  queue `simulation_interactive`.
- The isolation valves come from the topology of the model; if no valves isolate the
  stretch, the result says so and only closes the pipe.
- v9 is only recorded in the test database (if it is not there), reading its red_activa.inp
  without writing it; the session fixture of conftest checks that its hash does not change.
"""

import shutil
import time
from pathlib import Path

import pytest
from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.security import hash_password
from tests.auth_util import token_for

ROOT = Path(__file__).resolve().parents[1]
V9 = "red_cerete_profesional_v9"
INP_V9 = ROOT / "epanet" / "modelos" / V9 / "red_activa.inp"
# Pipe of v9 whose removal leaves the Cor. Martínez sector (72 nodes) without a source
V9_BRIDGE_PIPE = "ACR_COR_MARTINEZ"


def _model(tmp_path, name="m.inp"):
    destination = tmp_path / name
    shutil.copy2(INP_V9, destination)
    return str(destination)


# ── Synthetic network with real valves (only in tmp, never in epanet/modelos) ───


def _network_with_valves(tmp_path, supply_in_segment=False):
    """
    R ─P0─ A ─V1─ B ─P1(target)─ C ─V2─ D ─P3─ A (ring)
    and a branch E hanging from C through P2. With `supply_in_segment`, a tank T is connected to B
    with P4 (inside the segment: the valves no longer isolate it).
    """
    import wntr

    wn = wntr.network.WaterNetworkModel()
    wn.add_reservoir("R", base_head=60, coordinates=(0, 0))
    for i, n in enumerate("ABCDE"):
        wn.add_junction(n, base_demand=0.002, elevation=10, coordinates=(i + 1, 0))
    wn.add_pipe("P0", "R", "A", length=100, diameter=0.3, roughness=120)
    wn.add_valve("V1", "A", "B", diameter=0.3, valve_type="TCV", initial_setting=0)
    wn.add_pipe("P1", "B", "C", length=100, diameter=0.2, roughness=120)
    wn.add_pipe("P2", "C", "E", length=100, diameter=0.15, roughness=120)
    wn.add_valve("V2", "C", "D", diameter=0.2, valve_type="TCV", initial_setting=0)
    wn.add_pipe("P3", "D", "A", length=100, diameter=0.2, roughness=120)
    if supply_in_segment:
        wn.add_tank("T", elevation=30, init_level=5, min_level=0, max_level=10, diameter=10, coordinates=(2, 1))
        wn.add_pipe("P4", "T", "B", length=50, diameter=0.2, roughness=120)
    wn.options.time.duration = 4 * 3600
    path = tmp_path / ("sintetica_t.inp" if supply_in_segment else "sintetica.inp")
    wntr.network.write_inpfile(wn, str(path))
    return str(path)


class TestIsolationValves:
    def test_finds_the_actual_valves_and_isolates_the_segment(self, tmp_path):
        import wntr

        from api.services.shutdown import find_isolation

        wn = wntr.network.WaterNetworkModel(_network_with_valves(tmp_path))
        a = find_isolation(wn, "P1")
        assert a["modo"] == "valvulas_del_modelo"
        assert [e["id"] for e in a["elementos_cerrados"]] == ["V1", "V2"]
        assert all(e["tipo"] == "valvula" for e in a["elementos_cerrados"])
        assert a["segmento"]["nodos"] == ["B", "C", "E"]
        assert a["segmento"]["tuberias"] == ["P1", "P2"]

    def test_if_the_segment_has_a_supply_it_says_so_and_does_not_invent(self, tmp_path):
        import wntr

        from api.services.shutdown import find_isolation

        wn = wntr.network.WaterNetworkModel(_network_with_valves(tmp_path, supply_in_segment=True))
        a = find_isolation(wn, "P1")
        assert a["modo"] == "solo_tuberia"
        # T is reached without going through a valve, but it is not an end of the closed stretch (step 0 of F6: it used
        # to be named as "source of the stretch")
        assert a["fuentes_alcanzables_sin_valvula"] == ["T"]
        assert a["fuentes_en_segmento"] == []
        assert [e["id"] for e in a["elementos_cerrados"]] == ["P1"]
        assert "no aíslan" in a["mensaje"] and "no están en el modelo" in a["mensaje"]

    def test_v9_has_no_valves_and_only_the_pipe_is_closed(self, tmp_path):
        import wntr

        from api.services.shutdown import find_isolation

        wn = wntr.network.WaterNetworkModel(_model(tmp_path))
        assert wn.num_valves == 0
        a = find_isolation(wn, V9_BRIDGE_PIPE)
        assert a["modo"] == "solo_tuberia"
        # Its boundary are pumps (there are no valves) and the sources are reached from the pipe without a valve; none
        # is an end of the closed stretch
        assert a["frontera"] and all(f["tipo"] == "bomba" for f in a["frontera"])
        assert a["fuentes_alcanzables_sin_valvula"]
        assert a["fuentes_en_segmento"] == []
        assert a["elementos_cerrados"] == [
            {
                "id": V9_BRIDGE_PIPE,
                "tipo": "tuberia",
                "nodo_inicio": "PTAP_DESCARGA",
                "nodo_fin": "BOMBEO_COR_MARTINEZ",
                "motivo": "cierre de la tubería sola (no hay válvulas del modelo que la aíslen)",
            }
        ]
        assert a["mensaje"].startswith("El modelo de la red no tiene válvulas")

    def test_rejects_what_is_not_a_pipe(self, tmp_path):
        import wntr

        from api.services.shutdown import find_isolation

        wn = wntr.network.WaterNetworkModel(_network_with_valves(tmp_path))
        with pytest.raises(ValueError, match="no existe"):
            find_isolation(wn, "NO-EXISTE")
        with pytest.raises(ValueError, match="no una tubería"):
            find_isolation(wn, "V1")


class TestAnalysis:
    def test_actual_valves_leave_only_the_segment_unserved(self, tmp_path):
        from api.services.shutdown import analyze_shutdown

        r = analyze_shutdown(_network_with_valves(tmp_path), "P1", 10.0, str(tmp_path))
        statuses = {n["id"]: n["estado"] for n in r["nodos"]}
        assert {k for k, v in statuses.items() if v == "sin_servicio"} == {"B", "C", "E"}
        assert statuses["R"] == "fuente"
        assert statuses["A"] != "sin_servicio" and statuses["D"] != "sin_servicio"
        # No service: no invented pressure (EPANET gives meaningless values there)
        for n in r["nodos"]:
            if n["estado"] == "sin_servicio":
                assert n["presion_cierre_min_mca"] is None and n["delta_peor_mca"] is None
        assert r["resumen"]["demanda_sin_servicio_ls"] == pytest.approx(6.0)

    def test_whole_v9_covers_every_node(self, tmp_path):
        """The "Hecho cuando" of F4: more than 1,000 nodes, all of them in the result."""
        import wntr

        from api.services.shutdown import analyze_shutdown

        model = _model(tmp_path)
        wn = wntr.network.WaterNetworkModel(model)
        assert wn.num_nodes > 1000
        r = analyze_shutdown(model, V9_BRIDGE_PIPE, 15.0, str(tmp_path))
        ids = [n["id"] for n in r["nodos"]]
        assert len(ids) == len(set(ids)) == wn.num_nodes == r["resumen"]["total_nodos"]
        assert set(ids) == set(wn.node_name_list)
        assert sum(r["resumen"]["por_estado"].values()) == wn.num_nodes
        assert r["resumen"]["por_estado"]["sin_servicio"] == 72
        assert r["resumen"]["por_estado"]["fuente"] == wn.num_reservoirs + wn.num_tanks
        assert r["simulacion"]["pasos"] > 1
        drops = [
            n
            for n in r["nodos"]
            if n["delta_peor_mca"] is not None and n["delta_peor_mca"] <= -0.1 and n["estado"] != "fuente"
        ]
        assert r["resumen"]["nodos_con_caida"] == len(drops)

    def test_without_a_min_pressure_it_does_not_classify_against_an_assumed_value(self, tmp_path):
        from api.services.shutdown import analyze_shutdown

        r = analyze_shutdown(_network_with_valves(tmp_path), "P1", None, str(tmp_path))
        assert r["presion_minima_mca"] is None
        assert r["resumen"]["por_estado"]["bajo_minimo"] == 0
        assert r["resumen"]["por_estado"]["ya_bajo_minimo"] == 0


class TestQueueAndLimits:
    def test_goes_to_the_interactive_queue_with_its_limit(self):
        from core.celery_app import LIMITS, celery_app

        name = "api.tasks.scenarios.analyze_shutdown"
        assert name in celery_app.tasks
        path = celery_app.amqp.router.route({}, name)
        assert path["queue"].name == "simulation_interactive"
        assert name in LIMITS

    def test_min_pressure_comes_from_audit_rules(self, db):
        from api.services.regulatory import RegulatoryService

        network_min_pressure = lambda db, population: RegulatoryService(db).min_pressure(population)  # noqa: E731

        rules = {
            r.codigo: float(r.valor_min)
            for r in db.execute(
                text("SELECT code AS codigo, min_value AS valor_min FROM audit_rules WHERE code LIKE 'P_MIN_DIN%'")
            )
        }
        assert network_min_pressure(db, 85000)["valor"] == rules["P_MIN_DIN_MAS_12500"]
        assert network_min_pressure(db, 8000)["valor"] == rules["P_MIN_DIN_HASTA_12500"]
        without = network_min_pressure(db, None)
        assert without["valor"] is None and "población" in without["nota"]


# ── Through the API, with a real worker (like the other Celery tests) ────────


@pytest.fixture(scope="module")
def v9_network():
    """Records v9 in the test database if it is not there (without touching its red_activa.inp)."""
    from epanet.importer import import_network

    created = False
    with SessionLocal() as s:
        row = s.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": V9}).first()
        if not row:
            s.execute(
                text("""
                INSERT INTO networks (code, name, department, is_active)
                VALUES (:c, 'Cereté v9 (pruebas F4)', 'Córdoba', TRUE)
            """),
                {"c": V9},
            )
            s.commit()
            created = True
        network_id = s.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": V9}).scalar()
        nodes = s.execute(text("SELECT count(*) FROM nodes WHERE network_id = :m"), {"m": network_id}).scalar()
    if not nodes:
        import_network(str(INP_V9), V9)
    yield network_id
    if created:
        with SessionLocal() as s:
            s.execute(text("DELETE FROM async_tasks WHERE network_id = :m"), {"m": network_id})
            s.execute(text("DELETE FROM networks WHERE id = :m"), {"m": network_id})
            s.commit()


@pytest.fixture(scope="module")
def engineer_token(client):
    with SessionLocal() as s:
        role = s.execute(text("SELECT id FROM roles WHERE name = 'ingeniero'")).scalar()
        s.execute(
            text("""
            INSERT INTO users (username, email, hashed_password, role_id, is_active)
            VALUES ('test_ingeniero_f04', 'ingeniero_f04@test.local', :h, :r, TRUE)
            ON CONFLICT (username) DO UPDATE SET role_id = EXCLUDED.role_id, is_active = TRUE
        """),
            {"h": hash_password("ClaveIngenieroF04!"), "r": role},
        )
        s.commit()
    return token_for("test_ingeniero_f04")


def _wait(client, token, task_id, limit_s=150):
    end = time.monotonic() + limit_s
    while time.monotonic() < end:
        r = client.get(f"/api/v1/tareas/{task_id}", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        d = r.json()
        if d["estado_db"] in ("COMPLETED", "FAILED"):
            return d
        time.sleep(1)
    pytest.fail(f"La tarea {task_id} no terminó en {limit_s} s (¿worker de simulation_interactive corriendo?)")


class TestEndpoint:
    def test_v9_pipes_without_limit(self, client, v9_network, engineer_token):
        import wntr

        r = client.get(
            "/api/v1/escenarios/cierre/tuberias",
            params={"red_id": v9_network},
            headers={"Authorization": f"Bearer {engineer_token}"},
        )
        assert r.status_code == 200
        wn = wntr.network.WaterNetworkModel(str(INP_V9))
        assert r.json()["count"] == wn.num_pipes > 1000

    def test_analyzes_a_shutdown_on_the_whole_v9(self, client, v9_network, engineer_token):
        r = client.post(
            "/api/v1/escenarios/cierre",
            json={"red_id": v9_network, "tuberia_id": V9_BRIDGE_PIPE},
            headers={"Authorization": f"Bearer {engineer_token}"},
        )
        assert r.status_code == 202, r.text
        d = _wait(client, engineer_token, r.json()["task_id"])
        assert d["estado_db"] == "COMPLETED", d
        res = d["result"]
        assert res["estado"] == "completado"
        assert res["resumen"]["total_nodos"] == 1592 == len(res["nodos"])
        assert res["nodos_sin_ubicacion"] == 0
        assert all(n["lon"] is not None and n["lat"] is not None for n in res["nodos"])
        assert res["aislamiento"]["modo"] == "solo_tuberia"
        assert [e["id"] for e in res["aislamiento"]["elementos_cerrados"]] == [V9_BRIDGE_PIPE]
        assert res["usuarios_afectados"] is None and "Sin datos" in res["nota_usuarios"]
        # Step 0A of F27: the shutdown zone (envelope of the isolated segment) for the map
        zone = res["zona_cierre"]
        assert zone["geometria"]["type"] == "Polygon" and zone["tuberias_con_geometria"] == 1
        assert res["simulacion"]["base_reutilizada"] in (True, False)
        # F24c (D-M2-7): breakdown of the whole task, besides the engine's
        stages = res["simulacion"]["segundos_tarea"]
        assert {"copia_modelo", "motor", "ubicacion", "total_tarea"} <= set(stages)
        assert stages["total_tarea"] == res["duracion_s"]
        with SessionLocal() as s:
            row = s.execute(
                text(
                    "SELECT task_type AS tipo_tarea, task_name AS nombre_tarea, attempts AS intentos FROM async_tasks WHERE id = :i"
                ),
                {"i": r.json()["task_id"]},
            ).first()
        assert row == ("cierre", "api.tasks.scenarios.analyze_shutdown", 1)

    def test_unknown_pipe_404(self, client, v9_network, engineer_token):
        r = client.post(
            "/api/v1/escenarios/cierre",
            json={"red_id": v9_network, "tuberia_id": "NO-EXISTE"},
            headers={"Authorization": f"Bearer {engineer_token}"},
        )
        assert r.status_code == 404

    def test_unknown_network_404(self, client, engineer_token):
        r = client.post(
            "/api/v1/escenarios/cierre",
            json={"red_id": 999999, "tuberia_id": "X"},
            headers={"Authorization": f"Bearer {engineer_token}"},
        )
        assert r.status_code == 404

    def test_without_session_401_and_operator_can(self, client, v9_network, operator_token):
        assert (
            client.post(
                "/api/v1/escenarios/cierre", json={"red_id": v9_network, "tuberia_id": V9_BRIDGE_PIPE}
            ).status_code
            == 401
        )
        r = client.get(
            "/api/v1/escenarios/cierre/tuberias",
            params={"red_id": v9_network},
            headers={"Authorization": f"Bearer {operator_token}"},
        )
        assert r.status_code == 200


class TestNoWasmOrPwa:
    """Product decision (plan §1.2): no WASM engine and no offline mode."""

    FRONT = ROOT / "frontend" / "aquality-web"

    def test_frontend_without_epanet_js(self):
        skip = {"node_modules", ".next", "test-results", "playwright-report"}
        found_items = []
        for path in self.FRONT.rglob("*"):
            if any(p in skip for p in path.relative_to(self.FRONT).parts) or not path.is_file():
                continue
            try:
                if "epanet-js" in path.read_text(encoding="utf-8"):
                    found_items.append(str(path.relative_to(ROOT)))
            except UnicodeDecodeError, OSError:
                continue
        assert found_items == []

    def test_browser_engine_removed(self):
        assert not (self.FRONT / "src" / "lib" / "watermain").exists()
        assert not (self.FRONT / "src" / "lib" / "epanet").exists()
        for file in ("WASM_ENGINE.md", "PWA_OFFLINE.md"):
            assert not (ROOT / "docs" / file).exists()
            assert (ROOT / "docs" / "archive" / "wasm-pwa" / file).exists()
        assert not (ROOT / "scripts" / "validate-wasm-parity.py").exists()
        assert (ROOT / "docs" / "archive" / "wasm-pwa" / "README.md").exists()

    def test_without_pwa(self):
        public_text = self.FRONT / "public"
        assert not any(public_text.rglob("manifest*.json")) and not any(public_text.rglob("*.webmanifest"))
        assert not any(public_text.rglob("sw.js")) and not any(public_text.rglob("workbox-*.js"))
        package = (self.FRONT / "package.json").read_text(encoding="utf-8")
        assert "next-pwa" not in package and "workbox" not in package

    def test_offline_sync_removed(self, client):
        from api.main import app

        routes = {getattr(r, "path", "") for r in app.routes}
        assert not any(r.startswith("/api/v1/sync") for r in routes)
