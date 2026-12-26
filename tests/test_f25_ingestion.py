# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F25 · Single ingestion service: encoding, coordinate systems, fidelity of the model, preliminary report,
time steps and scale.

It uses the versioned synthetic cases of ``tests/corpus/sinteticos`` (own work) and the networks shipped with
WNTR (Revised BSD).
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import wntr
from pyproj import CRS
from sqlalchemy import text

from api.services.ingestion import crs, encoding
from api.services.ingestion.import_report import build_report, resolve_georeference
from api.services.ingestion.reader import ReadError, read_inp
from epanet import importer
from epanet.simulator import RESULT_STEP_S, adjust_times, extract_results

ROOT = Path(__file__).resolve().parent.parent
SYNTHETICS = ROOT / "tests" / "corpus" / "sinteticos"
WNTR_NETWORKS = Path(wntr.__file__).parent / "library" / "networks"
FRONT = ROOT / "frontend" / "aquality-web" / "src"


def _read(name: str) -> bytes:
    return (SYNTHETICS / name).read_bytes()


def _report(name: str) -> dict:
    return build_report(_read(name), name)


# ─── Synthetic corpus ───────────────────────────────────────────────────────


def test_the_versioned_synthetics_are_the_ones_the_script_generates():
    r = subprocess.run(
        [sys.executable, str(ROOT / "tests" / "corpus" / "generate_synthetic.py"), "--revisar"],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr


# ─── Measures the model does not carry ──────────────────────────────────────


def _cerete_with(old: str, new: str) -> bytes:
    text = _read("magna_9377_cerete.inp").decode("utf-8")
    assert text.count(old) == 1
    return text.replace(old, new).encode("utf-8")


class TestMissingMeasures:
    """E0p: valves and pumps were stored with 100 m, 100 mm and C=120 that the .inp does not carry."""

    WITH_VALVE = _cerete_with("[EMITTERS]", " V1  N1  N6  150  TCV  0  0\n\n[EMITTERS]")

    def test_valves_and_pumps_keep_missing_measures_empty(self, tmp_path):
        inp = tmp_path / "con_valvula.inp"
        inp.write_bytes(self.WITH_VALVE)
        links = {e.id: e for e in importer.read_model(inp).links}
        measures = {i: (links[i].length_m, links[i].diameter_mm, links[i].roughness) for i in ("B1", "V1", "T1")}
        assert measures["B1"] == (None, None, None)
        assert measures["V1"] == (None, pytest.approx(150), None)
        assert measures["T1"] == pytest.approx((150, 150, 140))

    def test_empty_measures_are_stored_as_null(self, db, tmp_path):
        inp = tmp_path / "con_valvula.inp"
        inp.write_bytes(self.WITH_VALVE)
        db.execute(text("INSERT INTO networks (name, code) VALUES ('E0p medidas', 'e0p_medidas')"))
        importer.import_network(str(inp), "e0p_medidas", db=db)
        rows = db.execute(
            text("""
            SELECT t.type, count(*), count(length_m), count(diameter_mm), count(diameter_in), count(roughness)
              FROM pipes t JOIN networks r ON r.id = t.network_id
             WHERE r.code = 'e0p_medidas' GROUP BY t.type ORDER BY t.type
        """)
        ).all()
        assert [tuple(r) for r in rows] == [
            ("pipe", 18, 18, 18, 18, 18),
            ("pump", 1, 0, 0, 0, 0),
            ("valve", 1, 0, 1, 1, 0),
        ]

    def test_report_says_which_measures_are_missing(self):
        report = build_report(self.WITH_VALVE, "con_valvula.inp")
        said = [r for r in report["respetado"] if "«Sin datos»" in r]
        assert len(said) == 2 and said[0].startswith("Válvulas (1)") and said[1].startswith("Bombas (1)")

    def test_report_names_the_valve_without_diameter(self):
        contents = self.WITH_VALVE.replace(b" V1  N1  N6  150", b" V1  N1  N6  0")
        problems = {p["codigo"]: p for p in build_report(contents, "v.inp")["diagnostico"]["problemas"]}
        assert problems["VALVULA_SIN_DIAMETRO"]["ejemplos"] == ["V1"]

    def test_pipe_with_zero_length_blocks_the_import(self):
        report = build_report(_cerete_with("T1  N1  N2  150  150  140.0", "T1  N1  N2  0  150  140.0"), "t.inp")
        assert not report["apto"]
        problems = {p["codigo"]: p["ejemplos"] for p in report["diagnostico"]["problemas"]}
        assert problems["LONGITUD_NO_POSITIVA"] == ["T1"]

    @pytest.mark.parametrize("row", ["150  150", "150", "150  0  140.0", "150  150  0"])
    def test_pipe_with_missing_or_zero_diameter_or_roughness_is_not_read(self, row):
        with pytest.raises(ReadError):
            read_inp(_cerete_with("T1  N1  N2  150  150  140.0  0  Open", f"T1  N1  N2  {row}"))


# ─── Encoding ───────────────────────────────────────────────────────────────


class TestEncoding:
    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            (b"[TITLE]\nRed\n", "UTF-8"),
            ("[TITLE]\nCañería\n".encode(), "UTF-8"),
            (b"\xef\xbb\xbf[TITLE]\nRed\n", "UTF-8"),
            ("[TITLE]\nCañería\n".encode("latin-1"), "ISO-8859-1 (Latin-1)"),
            ("[TITLE]\n“Red” – Cali\n".encode("cp1252"), "Windows-1252"),
            ("[TITLE]\nRed\n".encode("utf-16"), "UTF-16"),
        ],
    )
    def test_detects(self, content, expected):
        d = encoding.decode(content)
        assert d.encoding == expected
        assert d.text_value.lstrip("﻿").startswith("[TITLE]")

    def test_exact_latin1_identifiers(self):
        parsed = read_inp(_read("magna_3116_bogota_latin1.inp"))
        assert "Nudo_Ñ1" in parsed.wn.node_name_list and "Cañería2" in parsed.wn.node_name_list

    def test_exact_cp1252_identifiers(self):
        parsed = read_inp(_read("magna_3115_cali_cp1252.inp"))
        assert "N–1" in parsed.wn.node_name_list
        assert parsed.decoded.encoding == "Windows-1252"

    def test_the_saved_model_is_utf8(self):
        # The operational .inp is stored in UTF-8 (WNTR only reads UTF-8) with the same ids
        parsed = read_inp(_read("magna_3116_bogota_latin1.inp"))
        assert "Nudo_Ñ1" in parsed.wntr_text
        read_inp(parsed.wntr_text.encode("utf-8"))


# ─── Coordinate systems ─────────────────────────────────────────────────────


class TestCRSCatalog:
    def test_each_code_matches_pyproj(self):
        cat = crs.catalog()
        assert len(cat) >= 51
        for code, system in cat.items():
            official = CRS.from_user_input(code)
            assert system.name == official.name, code

    def test_all_current_origins_are_present(self):
        cat = crs.catalog()
        for epsg in (9377, 3114, 3115, 3116, 3117, 3118, 4686, 4326, *range(6244, 6276)):
            assert f"EPSG:{epsg}" in cat
        assert "Origen-Nacional" in cat["EPSG:9377"].name

    def test_normalizes_codes(self):
        assert crs.normalize_code("epsg 3116") == "EPSG:3116"
        assert crs.normalize_code("9377") == "EPSG:9377"

    def test_system_outside_the_catalog(self):
        with pytest.raises(crs.CrsError, match="no soportado"):
            crs.validate_chosen("EPSG:2154", [(1e6, 1e6)])

    def test_system_that_places_the_network_outside_colombia(self):
        with pytest.raises(crs.CrsError):
            crs.validate_chosen("EPSG:4326", [(2.35, 48.85), (2.36, 48.86)])


@pytest.mark.parametrize(
    ("file", "status", "code", "lon", "lat"),
    [
        ("magna_9377_cerete.inp", "detectado", "EPSG:9377", -75.7924, 8.8842),
        ("wgs84_monteria_gpm_dw_emisores.inp", "detectado", "EPSG:4326", -75.8814, 8.7479),
        ("magna_3116_bogota_latin1.inp", "ambiguo", "EPSG:3116", -74.0817, 4.6097),
        ("magna_3115_cali_cp1252.inp", "ambiguo", "EPSG:3115", -76.5320, 3.4516),
        ("magna_3117_arauca.inp", "ambiguo", "EPSG:3117", -70.7617, 7.0847),
        ("magna_3118_puerto_carreno.inp", "ambiguo", "EPSG:3118", -67.4859, 6.1890),
        ("magna_3114_tumaco.inp", "ambiguo", "EPSG:3114", -78.7650, 1.8000),
    ],
)
def test_candidates_and_location(file, status, code, lon, lat):
    inf = _report(file)
    c = inf["coordenadas"]
    assert c["estado"] == status
    [cand] = [x for x in c["candidatos"] if x["codigo"] == code]
    # The first node is at the starting point of the case; the centre of the network, a few hundred metres away
    assert cand["centro"]["lon"] == pytest.approx(lon, abs=0.01)
    assert cand["centro"]["lat"] == pytest.approx(lat, abs=0.01)
    parsed = read_inp(_read(file))
    geo = resolve_georeference(parsed, code, None, False)
    to_wgs = crs.transformer(geo)
    assert to_wgs is not None
    x, y = parsed.wn.get_node(next(n for n in parsed.wn.junction_name_list)).coordinates
    lon1, lat1 = to_wgs(x, y)
    assert lon1 == pytest.approx(lon, abs=1e-5) and lat1 == pytest.approx(lat, abs=1e-5)


def test_urban_grid_matches_its_origin():
    # The urban grid of Medellín (EPSG:6257) matches the Bogotá origin to < 10 m in that city: it is offered as
    # equivalent, not as another place.
    c = _report("magna_6257_medellin_urbana.inp")["coordenadas"]
    [bogota] = [x for x in c["candidatos"] if x["codigo"] == "EPSG:3116"]
    assert "EPSG:6257" in bogota["equivalentes"]


def test_control_points():
    parsed = read_inp(_read("coordenadas_locales.inp"))
    points = [
        {"nodo": "N1", "lon": -75.7924, "lat": 8.8842},
        {"nodo": "N4", "lon": -75.788288, "lat": 8.8842},
    ]
    geo = resolve_georeference(parsed, None, points, False)
    assert geo["metodo"] == "puntos_control" and geo["escala"] == pytest.approx(3, rel=0.01)
    with pytest.raises(crs.CrsError):
        resolve_georeference(parsed, None, points[:1], False)


# ─── Preliminary report and fidelity ────────────────────────────────────────


# Factor from each EPANET flow unit to m³/s (EPANET 2.2 manual, unit table)
FACTOR_M3S = {
    "LPS": 1e-3,
    "LPM": 1e-3 / 60,
    "MLD": 1e3 / 86400,
    "CMH": 1 / 3600,
    "CMD": 1 / 86400,
    "CFS": 0.0283168466,
    "GPM": 6.30901964e-5,
    "MGD": 0.0438126364,
    "IMGD": 0.0526167824,
    "AFD": 0.0142764101,
}


@pytest.mark.parametrize("unit", list(FACTOR_M3S))
def test_the_ten_flow_units_are_read_converted_and_simulated(unit):
    """The same model with each unit: the report names it, the demand is converted and it simulates."""
    text_value = _read("magna_9377_cerete.inp").decode("utf-8").replace(" UNITS LPS", f" UNITS {unit}")
    inf = build_report(text_value.encode("utf-8"), f"unidades_{unit}.inp")
    assert inf["modelo"]["unidades_caudal"] == unit
    assert inf["simulacion_prueba"]["ok"], inf["simulacion_prueba"]
    parsed = read_inp(text_value.encode("utf-8"))
    original = read_inp(_read("magna_9377_cerete.inp"))
    for name in original.wn.junction_name_list:
        base_lps = original.wn.get_node(name).demand_timeseries_list[0].base_value / 1e-3
        base = parsed.wn.get_node(name).demand_timeseries_list[0].base_value
        assert base == pytest.approx(base_lps * FACTOR_M3S[unit], rel=1e-4)


class TestFidelity:
    def test_gpm_dw_emitters_valves_rules_age(self):
        inf = _report("wgs84_monteria_gpm_dw_emisores.inp")
        m, e = inf["modelo"], inf["elementos"]
        assert (m["unidades_caudal"], m["formula_perdidas"]) == ("GPM", "D-W")
        assert e["valvulas_por_tipo"] == {"PRV": 1, "PSV": 1, "PBV": 1, "FCV": 1, "TCV": 1, "GPV": 1}
        assert e["emisores"] == 2 and e["reglas"] == 1 and e["controles"] == 2
        assert m["calidad"]["parametro"] == "AGE"
        assert m["tiempos"]["paso_hidraulico_s"] == 900
        assert inf["simulacion_prueba"]["ok"] and inf["apto"]
        assert not [n for n in inf["no_soportado"] if n["elemento"] == "Avisos de lectura"]
        assert [n for n in inf["no_soportado"] if n["elemento"] == "Duración"]  # pide 48 h

    def test_pdd_and_chlorine(self):
        inf = _report("magna_9377_cmh_pdd_cloro.inp")
        assert inf["modelo"]["modelo_demanda"] == "PDA"
        assert inf["modelo"]["pdd"] == {"presion_minima": 2.0, "presion_requerida": 15.0, "exponente": 0.5}
        assert inf["modelo"]["calidad"]["parametro"] == "CHEMICAL"
        assert any("PDA" in r for r in inf["respetado"])
        assert not [n for n in inf["no_soportado"] if n["elemento"] == "Duración"]  # 24 h justas

    def test_leakage_is_declared_and_does_not_prevent_importing(self):
        inf = _report("epanet23_leakage.inp")
        [leak] = [n for n in inf["no_soportado"] if n["elemento"] == "[LEAKAGE]"]
        assert "EPANET 2.3" in leak["detalle"]
        assert inf["apto"]

    def test_blocking(self):
        inf = _report("bloqueante_sin_fuente.inp")
        assert not inf["apto"] and not inf["simulacion_prueba"]["ok"]
        assert inf["diagnostico"]["bloqueantes"] >= 1

    def test_without_coordinates(self):
        inf = _report("sin_coordenadas.inp")
        assert inf["coordenadas"]["estado"] == "sin_coordenadas"
        assert inf["apto"]

    @pytest.mark.parametrize("network", ["Net1.inp", "Net2.inp", "Net3.inp", "Net6.inp", "ky10.inp", "ky4.inp"])
    def test_wntr_networks(self, network):
        inf = build_report((WNTR_NETWORKS / network).read_bytes(), network)
        assert inf["apto"], inf["diagnostico"]
        assert inf["coordenadas"]["estado"] in ("locales", "sin_coordenadas")

    def test_file_that_is_not_a_model(self):
        with pytest.raises(ReadError):
            read_inp(b"[TITLE]\nnada\n")
        with pytest.raises(ReadError):
            read_inp(b"")


# ─── Importer and simulator ─────────────────────────────────────────────────


class TestImporterAndSimulator:
    def test_dw_is_stored_in_mm(self):
        parsed = read_inp(_read("wgs84_monteria_gpm_dw_emisores.inp"))
        model = importer.model_from_wntr(parsed.wn)
        t1 = next(e for e in model.links if e.id == "T1")
        # 5 millifeet (D-W in GPM) = 1.524 mm
        assert t1.roughness == pytest.approx(1.524, rel=1e-3)

    def test_without_coordinates_it_does_not_invent_zero_zero(self):
        parsed = read_inp(_read("sin_coordenadas.inp"))
        model = importer.model_from_wntr(parsed.wn, with_coordinates=set())
        assert model.nodes_without_coordinates == len(model.nodes)
        assert all(n.x is None and n.y is None for n in model.nodes)

    def test_does_not_force_the_hydraulic_step(self):
        wn = read_inp(_read("wgs84_monteria_gpm_dw_emisores.inp")).wn
        adjust_times(wn, 24)
        assert wn.options.time.hydraulic_timestep == 900
        assert wn.options.time.report_timestep == RESULT_STEP_S
        assert wn.options.time.duration == 24 * 3600

    def test_step_over_one_hour_is_reduced(self):
        wn = wntr.network.WaterNetworkModel(str(WNTR_NETWORKS / "Net1.inp"))
        wn.options.time.hydraulic_timestep = 7200
        adjust_times(wn, 24)
        assert wn.options.time.hydraulic_timestep == RESULT_STEP_S

    def test_hourly_results_with_a_15_min_step_and_water_age(self, tmp_path):
        wn = read_inp(_read("wgs84_monteria_gpm_dw_emisores.inp")).wn
        adjust_times(wn, 24)
        res = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=str(tmp_path / "sim"))
        for hour in (0, 1, 12, 23):
            rows = extract_results(res, wn, hour)
            assert len(rows) == len(wn.node_name_list)
        rows = extract_results(res, wn, 12)
        ages = [f["edad_agua"] for f in rows if f["edad_agua"] is not None]
        assert ages and max(ages) > 0
        assert all(f["calidad"] is None for f in rows)

    def test_chlorine_is_stored_as_quality(self, tmp_path):
        wn = read_inp(_read("magna_9377_cmh_pdd_cloro.inp")).wn
        adjust_times(wn, 24)
        rows = extract_results(wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=str(tmp_path / "sim")), wn, 6)
        assert any((f["calidad"] or 0) > 0 for f in rows)
        assert all(f["edad_agua"] is None for f in rows)


# ─── Escala ─────────────────────────────────────────────────────────────────


class TestScale:
    def test_frontend_without_fixed_caps(self):
        nodes = (FRONT / "hooks/useNetworkNodes.ts").read_text(encoding="utf-8")
        tele = (FRONT / "hooks/useRemoteControl.ts").read_text(encoding="utf-8")
        assert "limit: 5000" not in nodes and "traerTodasLasPaginas" in nodes
        assert "limit: 1000" not in tele and "traerTodasLasPaginas" in tele
        # useRemoteControl.ts keeps its CRLF line endings
        assert b"\r\n" in (FRONT / "hooks/useRemoteControl.ts").read_bytes()

    def test_cursor_pagination(self, client, admin_token):
        h = {"Authorization": f"Bearer {admin_token}"}
        seen: list[str] = []
        cursor = None
        for _ in range(100):
            params = {"network_id": 1, "limit": 500, **({"after": cursor} if cursor else {})}
            r = client.get("/api/v1/network-elements/nodes", params=params, headers=h)
            assert r.status_code == 200, r.text
            d = r.json()
            seen += [f["properties"]["id"] for f in d["features"]]
            cursor = d["next"]
            if cursor is None:
                break
        assert len(seen) == len(set(seen))
        total = client.get("/api/v1/network-elements/nodes", params={"network_id": 1, "limit": 10000}, headers=h).json()
        assert total["count"] == len(seen)
        assert total["count"] > 0

    def test_paginated_links(self, client, admin_token):
        h = {"Authorization": f"Bearer {admin_token}"}
        r = client.get("/api/v1/network-elements/pipes", params={"network_id": 1, "limit": 2}, headers=h).json()
        assert r["count"] == 2 and r["next"] == r["features"][-1]["properties"]["id"]
        r2 = client.get(
            "/api/v1/network-elements/pipes", params={"network_id": 1, "limit": 2, "after": r["next"]}, headers=h
        ).json()
        assert not {f["properties"]["id"] for f in r2["features"]} & {f["properties"]["id"] for f in r["features"]}

    def test_the_limit_is_no_longer_5000(self, client, admin_token):
        h = {"Authorization": f"Bearer {admin_token}"}
        assert client.get("/api/v1/network-elements/nodes", params={"limit": 10000}, headers=h).status_code == 200
        assert client.get("/api/v1/network-elements/pipes", params={"limit": 10000}, headers=h).status_code == 200

    def test_martin_serves_the_base_layers(self):
        martin = (ROOT / "martin" / "config.yaml").read_text(encoding="utf-8")
        assert "mvt_nodes" in martin and "mvt_pipes" in martin


# ─── Rules of the plan ──────────────────────────────────────────────────────


def test_networks_router_without_sql():
    source = (ROOT / "src" / "api" / "routers" / "networks.py").read_text(encoding="utf-8")
    assert not re.search(r"\btext\(|execute\(|SELECT |INSERT |UPDATE ", source)
    assert source.count("require_role") >= 7


def test_the_old_endpoint_is_gone():
    for root in (ROOT / "src", FRONT):
        for p in root.rglob("*.py" if root.name == "src" else "*.ts*"):
            assert "upload-inp" not in p.read_text(encoding="utf-8", errors="ignore"), p


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="requiere la base")
def test_migration_0003_marks_cerete_as_demo(db):
    from sqlalchemy import text

    rows = dict(
        db.execute(
            text("SELECT code, is_demo FROM networks WHERE code IN ('cerete', 'red_cerete_profesional_v9')")
        ).all()
    )
    assert rows and all(rows.values())
