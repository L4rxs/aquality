"""
F6, step 0: fixes of the F4 check on the user's PC.

1. HIGH — classification of the shutdown. When `P_MATRIZ_02` was closed in Cereté, 17 nodes
   dropped to −18 mwc and the result said "0 sin servicio, 0 bajo el mínimo" because they were
   already below 15 mwc before the shutdown. Now:
   - pressure ≤ 0 with the shutdown (or no source) → `sin_servicio`, whatever the base pressure;
   - already below the minimum and worse by more than `CAIDA_CRITICA_OPERACION` →
     `empeora_bajo_minimo` (affected, ▲ on the map and in the panel).
2. MEDIUM — the restore scripts say which compose project they touch and the guide documents
   `COMPOSE_PROJECT_NAME`.
3. LOW — `fuentes_en_segmento` no longer names a tank that is not of the stretch
   (`TORRE_DIST`), and `/watermain` requires and shows the network.

It works on COPIES of the model in tmp; `red_activa.inp` is not written.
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
INP_CERETE = ROOT / "epanet" / "modelos" / "cerete" / "red_activa.inp"
PIPE = "P_MATRIZ_02"
FRONT = ROOT / "frontend" / "aquality-web" / "src"


def _copy(tmp_path):
    destination = tmp_path / "cerete.inp"
    shutil.copy2(INP_CERETE, destination)
    return str(destination)


def _rules(db):
    from api.services.regulatory import RegulatoryService

    s = RegulatoryService(db)
    return s.min_pressure(85000)["valor"], s.critical_drop()["valor"]


class TestPureClassification:
    def test_zero_pressure_is_unserved_even_if_it_was_already_below_the_minimum(self):
        from api.services.shutdown import classify_node

        assert classify_node(10.6, -4.7, -18.3, 15.0, 5.0) == ("sin_servicio", "presion_nula")
        assert classify_node(30.0, 0.0, -30.0, 15.0, 5.0) == ("sin_servicio", "presion_nula")
        # Without a minimum pressure rule, pressure ≤ 0 is still no service
        assert classify_node(10.6, -4.7, -18.3, None, None) == ("sin_servicio", "presion_nula")

    def test_already_without_pressure_and_unchanged_is_not_attributed_to_the_shutdown(self):
        from api.services.shutdown import classify_node

        assert classify_node(-1.0, -1.0, 0.0, 15.0, 5.0)[0] == "ya_bajo_minimo"

    def test_worsens_below_minimum_by_the_audit_rules_threshold(self):
        from api.services.shutdown import classify_node

        assert classify_node(12.1, 6.0, -5.8, 15.0, 5.0)[0] == "empeora_bajo_minimo"
        assert classify_node(11.1, 7.8, -3.8, 15.0, 5.0)[0] == "ya_bajo_minimo"
        # Without a rule value: any drop above the tolerance
        assert classify_node(11.1, 7.8, -3.8, 15.0, None)[0] == "empeora_bajo_minimo"
        assert classify_node(11.1, 11.05, -0.05, 15.0, None)[0] == "ya_bajo_minimo"

    def test_the_other_statuses_do_not_change(self):
        from api.services.shutdown import classify_node

        assert classify_node(20.0, 12.0, -8.0, 15.0, 5.0)[0] == "bajo_minimo"
        assert classify_node(30.0, 25.0, -5.0, 15.0, 5.0)[0] == "con_caida"
        assert classify_node(30.0, 30.0, 0.0, 15.0, 5.0)[0] == "sin_cambio"


class TestCereteMatriz02:
    """The case of the check: P_MATRIZ_02 in Cereté (copy of the model)."""

    def test_reproduces_the_case_and_no_longer_says_zero_affected(self, tmp_path, db):
        from api.services.shutdown import analyze_shutdown

        minimum, drop = _rules(db)
        assert minimum == 15.0 and drop is not None
        r = analyze_shutdown(_copy(tmp_path), PIPE, minimum, str(tmp_path), drop)
        by = r["resumen"]["por_estado"]
        nodes = {n["id"]: n for n in r["nodos"]}

        # Before: 0 without service, 0 below the minimum, 17 "already below the minimum"
        assert by["sin_servicio"] > 0
        assert r["resumen"]["afectados"] == by["sin_servicio"] + by["bajo_minimo"] + by["empeora_bajo_minimo"]
        assert r["resumen"]["afectados"] >= 16

        # Every node with pressure ≤ 0 with the shutdown is without service (reason presion_nula)
        for n in r["nodos"]:
            if n["estado"] != "fuente" and n["presion_cierre_min_mca"] is not None and n["presion_cierre_min_mca"] <= 0:
                assert n["estado"] == "sin_servicio" and n["motivo_estado"] == "presion_nula", n
        assert nodes["BQ_SAN_JOSE_1"]["estado"] == "sin_servicio"
        assert nodes["BQ_SAN_JOSE_1"]["delta_peor_mca"] == pytest.approx(-18.34, abs=0.05)
        assert r["resumen"]["sin_servicio_por_presion_nula"] == by["sin_servicio"]

        # Already below the minimum and worse by more than CAIDA_CRITICA_OPERACION → affected
        for n in r["nodos"]:
            if n["estado"] == "empeora_bajo_minimo":
                assert n["presion_base_min_mca"] < minimum and -n["delta_peor_mca"] > drop
            if n["estado"] == "ya_bajo_minimo":
                assert n["presion_base_min_mca"] < minimum and -(n["delta_peor_mca"] or 0) <= drop
        assert nodes["PTAP_DESCARGA"]["estado"] == "empeora_bajo_minimo"
        assert nodes["BQ_BELLA_VISTA"]["estado"] == "ya_bajo_minimo"  # baja 3,8 mca < 5
        assert r["caida_umbral_mca"] == drop
        # The demand without service includes the nodes with zero pressure
        assert r["resumen"]["demanda_sin_servicio_ls"] > 0

    def test_torre_dist_is_not_the_supply_of_the_stretch(self, tmp_path):
        from api.services.shutdown import analyze_shutdown

        r = analyze_shutdown(_copy(tmp_path), PIPE, 15.0, str(tmp_path), 5.0)
        a = r["aislamiento"]
        assert a["modo"] == "solo_tuberia"
        assert a["segmento"]["nodos"] == ["BQ_SAN_JOSE_1", "PTAP_DESCARGA"]
        assert a["fuentes_en_segmento"] == []
        assert "TORRE_DIST" in a["fuentes_alcanzables_sin_valvula"]
        assert "TORRE_DIST" not in a["mensaje"]


# ── Through the API, with the real worker ────────────────────────────────────


@pytest.fixture(scope="module")
def engineer_token(client):
    user = "test_ingeniero_f06_paso0"
    with SessionLocal() as s:
        role = s.execute(text("SELECT id FROM roles WHERE name = 'ingeniero'")).scalar()
        s.execute(
            text("""
            INSERT INTO users (username, email, hashed_password, role_id, is_active)
            VALUES (:u, :u || '@test.local', :h, :r, TRUE)
            ON CONFLICT (username) DO UPDATE SET role_id = EXCLUDED.role_id, is_active = TRUE
        """),
            {"u": user, "h": hash_password("ClaveIngenieroF06!"), "r": role},
        )
        s.commit()
    return token_for(user)


def test_api_cerete_shutdown_marks_the_affected(client, engineer_token):
    with SessionLocal() as s:
        network_id = s.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar()
    if network_id is None:
        pytest.skip("la base de pruebas no tiene la red cerete")
    h = {"Authorization": f"Bearer {engineer_token}"}
    r = client.post("/api/v1/scenarios/shutdown", json={"network_id": network_id, "pipe_id": PIPE}, headers=h)
    assert r.status_code == 202, r.text
    tid = r.json()["task_id"]
    end = time.monotonic() + 120
    while time.monotonic() < end:
        d = client.get(f"/api/v1/tasks/{tid}", headers=h).json()
        if d.get("db_status") in ("COMPLETED", "FAILED"):
            break
        time.sleep(0.5)
    assert d["db_status"] == "COMPLETED", d
    res = d["result"]
    assert res["drop_rule"]["rule"] == "CAIDA_CRITICA_OPERACION"
    assert res["summary"]["by_status"]["sin_servicio"] > 0
    assert res["summary"]["by_status"]["empeora_bajo_minimo"] > 0
    assert res["isolation"]["sources_in_segment"] == []


# ── Restore: explicit compose project ────────────────────────────────────────


class TestProjectRestore:
    def test_restore_describes_the_project_before_confirming(self):
        s = (ROOT / "scripts" / "restore.sh").read_text(encoding="utf-8")
        i_desc, i_conf = s.index("describir_proyecto"), s.index("Escriba RESTAURAR")
        assert i_desc < i_conf
        lib = (ROOT / "scripts" / "lib_respaldo.sh").read_text(encoding="utf-8")
        assert "describir_proyecto()" in lib and "COMPOSE_PROJECT_NAME=<nombre>" in lib

    def test_backup_also_says_the_project(self):
        s = (ROOT / "scripts" / "respaldo.sh").read_text(encoding="utf-8")
        assert "describir_proyecto" in s

    def test_guide_documents_compose_project_name_in_5_1(self):
        g = (ROOT / "docs" / "operacion" / "GUIA_BACKUP_RESTORE.md").read_text(encoding="utf-8")
        sec = g[g.index("### 5.1") : g.index("### 5.2")]
        assert "COMPOSE_PROJECT_NAME" in sec
        assert "docker compose ls" in sec


# ── /watermain requires and shows the network ────────────────────────────────


class TestWatermainNetwork:
    def test_bar_does_not_offer_all_networks_in_watermain(self):
        tb = (FRONT / "components" / "layout" / "TopBar.tsx").read_text(encoding="utf-8")
        assert 'NETWORK_ROUTES = ["/watermain"' in tb

    def test_panel_shows_the_network_and_the_hook_does_not_assume_an_id(self):
        hook = (FRONT / "hooks" / "useShutdownAnalysis.ts").read_text(encoding="utf-8")
        assert "useActiveNetworkId" not in hook
        assert "networkId: number | null" in hook
        panel = (FRONT / "features" / "watermain" / "ShutdownPanel.tsx").read_text(encoding="utf-8")
        assert 'data-testid="cierre-red"' in panel
        res = (FRONT / "features" / "watermain" / "ShutdownResults.tsx").read_text(encoding="utf-8")
        assert "empeora_bajo_minimo" in res and "no atribuibles" not in res
