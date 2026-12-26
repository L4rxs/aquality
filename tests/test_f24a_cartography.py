# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F24a · visual system and cartography of the network.

- full ``[TAGS]`` labels (with spaces, with or without quotes) and their warning;
- cartography attributes of the importer (type, status and setting of valves, label);
- average flows per link and their tile version;
- tiles with element, flow and velocity; sector polygons through the API.

Everything written in the database goes in a transaction that is rolled back.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest
from sqlalchemy import text

from api.services.ingestion.import_report import build_report
from api.services.ingestion.reader import read_inp
from api.services.ingestion.sectors import read_tags, sectors_summary, unquoted_tags_notice
from epanet.cartography import mean_flows, network_without_flows, save_flows
from epanet.importer import import_network
from scripts.generate_large_network import CENTER_LONLAT, generate

ROOT = Path(__file__).resolve().parent.parent


def _with_tags(text_value: str, new_item: dict[str, str]) -> str:
    """Changes the label of the nodes of ``generate`` according to their sector (Z1…Z5 → ``new``)."""
    output = []
    for ln in text_value.splitlines():
        if ln.startswith("NODE"):
            parts = ln.split("\t")
            ln = f"{parts[0]}\t{parts[1]}\t{new_item.get(parts[2], parts[2])}"
        output.append(ln)
    return "\n".join(output)


class TestFullTags:
    """Fix of the F24a check: in v9 the sectors came out as "San", "Bella", "20"."""

    def test_unquoted_names_with_spaces_are_read_whole_and_reported(self):
        text_value = _with_tags(generate(300), {"Z1": "San Jose", "Z2": "Bella  Vista", "Z3": "20 de Julio"})
        parsed = read_inp(text_value.encode())
        codes = sectors_summary(parsed.wn)["codigos"]
        assert {"San Jose", "Bella Vista", "20 de Julio"} <= set(codes)
        assert not {"San", "Bella", "20"} & set(codes)
        assert parsed.unquoted_tags and all(" " in x["etiqueta"] for x in parsed.unquoted_tags)
        notice = unquoted_tags_notice(parsed.unquoted_tags)
        assert notice is not None and notice["codigo"] == "ETIQUETAS_CON_ESPACIOS"
        assert notice["severidad"] == "advertencia" and "comillas" in notice["mensaje"]
        assert notice["ejemplos"][0].startswith("línea ")

    def test_quoted_names_are_read_without_quotes_or_notice(self):
        text_value = _with_tags(generate(300), {"Z1": '"San Jose"', "Z2": '"Bella Vista"'})
        parsed = read_inp(text_value.encode())
        codes = sectors_summary(parsed.wn)["codigos"]
        assert {"San Jose", "Bella Vista"} <= set(codes)
        assert not any('"' in c for c in codes)
        assert parsed.unquoted_tags == []
        assert unquoted_tags_notice(parsed.unquoted_tags) is None

    def test_a_single_word_neither_changes_nor_warns(self):
        parsed = read_inp(generate(300).encode())
        assert sectors_summary(parsed.wn)["codigos"] == ["Z1", "Z2", "Z3", "Z4", "Z5"]
        assert parsed.unquoted_tags == []

    def test_read_tags_links_and_odd_lines(self):
        class Sec:
            sections = {
                "[TAGS]": [
                    (10, 'LINK  P1  "Tramo norte"'),
                    (11, "NODE  N1  Hidrante   esquina"),
                    (12, "NODE  N2"),
                    (13, "OTRO  X  y"),
                    (14, 'NODE  N3  "sin cierre'),
                ]
            }

        tags, notices = read_tags(Sec())
        assert tags == {
            ("LINK", "P1"): "Tramo norte",
            ("NODE", "N1"): "Hidrante esquina",
            ("NODE", "N3"): "sin cierre",
        }
        assert [a["linea"] for a in notices] == [11]

    def test_the_import_report_says_so(self):
        text_value = _with_tags(generate(300), {"Z1": "San Jose"})
        report = build_report(text_value.encode(), "red.inp")
        codes = [p["codigo"] for p in report["diagnostico"]["problemas"]]
        assert "ETIQUETAS_CON_ESPACIOS" in codes
        assert "San Jose" in report["sectores"]["codigos"]

    def test_v9_demo_network_has_full_names(self):
        inp = ROOT / "epanet" / "modelos" / "red_cerete_profesional_v9" / "red_activa.inp"
        if not inp.exists():
            pytest.skip("la red v9 no está en este entorno")
        codes = sectors_summary(read_inp(inp.read_bytes()).wn)["codigos"]
        assert {"San Jose", "Bella Vista", "20 de Julio", "Zona Comercial"} <= set(codes)


def _tile(lon: float, lat: float, z: int) -> tuple[int, int, int]:
    n = 2**z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return z, x, y


def _network_with_elements() -> str:
    """Synthetic network with a PRV, a TCV closed in [STATUS] and a hydrant in [TAGS]."""
    text_value = generate(300, hydraulic_step="1:00")
    text_value = text_value.replace(
        " VA00001\tJ0_0\tVN00001\t250\tTCV\t0\t0", " VA00001\tJ0_0\tVN00001\t250\tPRV\t30\t0", 1
    )
    text_value = text_value.replace(
        " VA00003\tJ0_1\tVN00003\t75\tTCV\t0\t0", " VA00003\tJ0_1\tVN00003\t75\tTCV\t4.5\t0", 1
    )
    text_value = text_value.replace("[TAGS]\nNODE\tJ0_0\tZ1\n", "[TAGS]\nNODE\tJ0_0\tHidrante esquina\n", 1)
    return text_value.replace("[TAGS]", "[STATUS]\n VA00002\tClosed\n\n[TAGS]", 1)


@pytest.fixture
def f24a_network(db, tmp_path):
    """The network of ``_network_with_elements`` imported in a transaction that is rolled back."""
    path = tmp_path / "red.inp"
    path.write_text(_network_with_elements(), encoding="utf-8")
    rid = db.execute(
        text("""
        INSERT INTO networks (code, name, is_active, georeference, source_crs)
        VALUES ('red_f24a', 'Red F24a', FALSE, CAST(:g AS JSONB), 'EPSG:9377') RETURNING id
    """),
        {"g": '{"metodo": "epsg", "crs": "EPSG:9377"}'},
    ).scalar_one()
    try:
        import_network(str(path), "red_f24a", recreate=True, db=db)
        yield db, rid
    finally:
        db.rollback()


class TestMigration0017:
    def test_columns_and_table(self, db):
        columns = {
            (t, c)
            for t, c in db.execute(
                text("""
                SELECT table_name, column_name FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name IN ('pipes', 'nodes', 'pipe_flows')
            """)
            )
        }
        assert {
            ("pipes", "valve_type"),
            ("pipes", "initial_status"),
            ("pipes", "setpoint"),
            ("nodes", "tag"),
            ("pipe_flows", "flow_lps"),
            ("pipe_flows", "velocity_ms"),
        } <= columns

    def test_flows_with_rls_by_network(self, db):
        rls = db.execute(text("SELECT relrowsecurity FROM pg_class WHERE relname = 'pipe_flows'")).scalar_one()
        assert rls is True
        policy = db.execute(
            text("SELECT qual FROM pg_policies WHERE tablename = 'pipe_flows' AND policyname = 'aq_isolation'")
        ).scalar_one()
        assert "aq_visible_networks" in policy


class TestImportedAttributes:
    def test_valves_status_and_setpoint(self, f24a_network):
        db, rid = f24a_network
        rows = {
            f.id: f
            for f in db.execute(
                text("""
                SELECT id, valve_type AS tipo_valvula, initial_status AS estado_inicial, setpoint AS consigna FROM pipes
                 WHERE network_id = :r AND id IN ('VA00001', 'VA00002', 'VA00003', 'VA00004')
            """),
                {"r": rid},
            )
        }
        assert rows["VA00001"].tipo_valvula == "PRV" and float(rows["VA00001"].consigna) == pytest.approx(30)
        assert rows["VA00002"].estado_inicial == "cerrada"
        assert rows["VA00003"].tipo_valvula == "TCV" and float(rows["VA00003"].consigna) == pytest.approx(4.5)
        # TCV with setting 0: shut-off valve (the map draws it from z17)
        assert rows["VA00004"].tipo_valvula == "TCV" and float(rows["VA00004"].consigna) == 0

    def test_hydrant_tag_and_it_is_not_a_sector(self, f24a_network):
        db, rid = f24a_network
        tag, sector = db.execute(
            text("SELECT tag AS etiqueta, sector FROM nodes WHERE network_id = :r AND id = 'J0_0'"), {"r": rid}
        ).one()
        assert tag == "Hidrante esquina"
        assert sector is None


class TestFlows:
    def test_mean_flows_with_sign_and_window(self):
        pd = pytest.importorskip("pandas")

        class Results:
            link = {
                "flowrate": pd.DataFrame(
                    {"P1": [0.001, 0.003, 0.010], "P2": [-0.002, -0.002, float("nan")], "P3": [float("nan")] * 3},
                    index=[0, 3600, 7200],
                ),
                "velocity": pd.DataFrame(
                    {"P1": [0.1, -0.3, 1.0], "P2": [-0.2, -0.2, 0.2], "P3": [float("nan")] * 3}, index=[0, 3600, 7200]
                ),
            }

        mean_values = mean_flows(Results(), 0, 7200)
        assert mean_values["P1"] == (pytest.approx(2.0), pytest.approx(0.2))
        assert mean_values["P2"] == (pytest.approx(-2.0), pytest.approx(0.2))
        # A link with no value is not stored (a loose NaN step does not count in the mean)
        assert "P3" not in mean_values
        # Window without steps: the whole simulation
        everything = mean_flows(Results(), 90000, 99000)
        assert everything["P1"][0] == pytest.approx(14 / 3) and everything["P2"][0] == pytest.approx(-2.0)

    def test_saving_changes_the_tiles_version_and_the_tiles_carry_it(self, f24a_network):
        db, rid = f24a_network
        assert network_without_flows(db, rid)
        before = db.execute(
            text("SELECT tiles_version AS teselas_version FROM networks WHERE id = :r"), {"r": rid}
        ).scalar_one()
        n = save_flows(db, rid, None, {"VA00001": (12.5, 0.8), "NO_EXISTE": (1.0, 1.0)})
        assert n == 2
        assert not network_without_flows(db, rid)
        assert db.execute(text("SELECT count(*) FROM pipe_flows WHERE network_id = :r"), {"r": rid}).scalar_one() == 1
        after = db.execute(
            text("SELECT tiles_version AS teselas_version FROM networks WHERE id = :r"), {"r": rid}
        ).scalar_one()
        assert after != before
        pipes = db.execute(
            text("SELECT mvt_network_pipes(:z, :x, :y, json_build_object('red', :r))"),
            dict(zip("zxy", _tile(*CENTER_LONLAT, 14), strict=True), r=rid),
        ).scalar_one()
        for key in (b"caudal_lps", b"velocidad_ms", b"tipo_valvula", b"estado_inicial", b"consigna"):
            assert key in bytes(pipes)

    def test_node_tiles_bring_the_element(self, f24a_network):
        db, rid = f24a_network
        lon, lat = db.execute(
            text("SELECT ST_X(geom), ST_Y(geom) FROM nodes WHERE network_id = :r AND id = 'J0_0'"), {"r": rid}
        ).one()
        nodes = db.execute(
            text("SELECT mvt_network_nodes(:z, :x, :y, json_build_object('red', :r))"),
            dict(zip("zxy", _tile(lon, lat, 16), strict=True), r=rid),
        ).scalar_one()
        assert b"elemento" in bytes(nodes) and b"hidrante" in bytes(nodes)


class TestSectorsApi:
    def _network_with_sectors(self, client, admin_token):
        r = client.get("/api/v1/redes/", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 200
        return r.json()

    def test_sectors_geojson(self, client, admin_token):
        networks = self._network_with_sectors(client, admin_token)
        if not networks:
            pytest.skip("sin redes en la base de pruebas")
        r = client.get(
            f"/api/v1/redes/{networks[0]['id']}/sectores", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert r.status_code == 200
        body = r.json()
        assert body["type"] == "FeatureCollection"
        for f in body["features"]:
            assert set(f["properties"]) == {"codigo", "nombre", "nodos"}
            assert f["geometry"]["type"] in ("Polygon", "MultiPolygon")

    def test_unknown_network_404(self, client, admin_token):
        r = client.get("/api/v1/redes/987654321/sectores", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 404

    def test_without_session_401(self, client):
        assert client.get("/api/v1/redes/1/sectores").status_code == 401

    def test_operator_can_read(self, client, admin_token, operator_token):
        networks = self._network_with_sectors(client, admin_token)
        if not networks:
            pytest.skip("sin redes en la base de pruebas")
        r = client.get(
            f"/api/v1/redes/{networks[0]['id']}/sectores", headers={"Authorization": f"Bearer {operator_token}"}
        )
        assert r.status_code in (200, 404)  # 404 if the operador is from another organization (RLS)
