# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F27 · step 0A: fixes of the F25 + F26 + F8 check on the user's PC.

- tiles per network and per version (Martin does not serve old tiles after importing);
- level of detail per zoom in the tiles;
- sectors of ``[TAGS]`` imported;
- "red de demostración" suggestion according to the title;
- guide 5.6: Valkey in its own volume and idempotent Grafana provisioning.

Everything inside a transaction that is rolled back: no new network is left.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest
import yaml
from sqlalchemy import text

from api.services.ingestion.import_report import build_report, suggests_demo
from api.services.ingestion.reader import read_inp
from api.services.ingestion.sectors import sectors_from_tags, sectors_summary
from epanet.importer import import_network
from scripts.generate_large_network import CENTER_LONLAT, generate

ROOT = Path(__file__).resolve().parent.parent


def _tile(lon: float, lat: float, z: int) -> tuple[int, int, int]:
    n = 2**z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return z, x, y


@pytest.fixture
def temporary_network(db, tmp_path):
    """A synthetic network of ~300 nodes imported in a transaction that is rolled back."""
    path = tmp_path / "red.inp"
    path.write_text(generate(300, hydraulic_step="1:00"), encoding="utf-8")
    mid = db.execute(
        text("""
        INSERT INTO networks (code, name, is_active, georeference, source_crs)
        VALUES ('red_f27_paso0', 'Red F27 paso 0', FALSE, CAST(:g AS JSONB), 'EPSG:9377') RETURNING id
    """),
        {"g": '{"metodo": "epsg", "crs": "EPSG:9377"}'},
    ).scalar_one()
    try:
        yield db, mid, path
    finally:
        db.rollback()


def _tile_bytes(db, function: str, z: int, x: int, y: int, network: int) -> int:
    return db.execute(
        text(f"SELECT length({function}(:z, :x, :y, json_build_object('red', :r)))"),  # noqa: S608 - nombre fijo
        {"z": z, "x": x, "y": y, "r": network},
    ).scalar_one()


class TestTilesByNetwork:
    def test_the_version_changes_on_every_import(self, temporary_network):
        db, mid, path = temporary_network
        version = lambda: db.execute(  # noqa: E731
            text("SELECT tiles_version AS teselas_version FROM networks WHERE id = :m"), {"m": mid}
        ).scalar_one()
        before = version()
        import_network(str(path), "red_f27_paso0", recreate=True, db=db)
        v1 = version()
        import_network(str(path), "red_f27_paso0", recreate=True, db=db)
        assert before != v1 != version()
        assert len(v1) == 12

    def test_the_tiles_bring_only_the_requested_network(self, temporary_network):
        db, mid, path = temporary_network
        import_network(str(path), "red_f27_paso0", recreate=True, db=db)
        z, x, y = _tile(*CENTER_LONLAT, 15)
        assert _tile_bytes(db, "mvt_network_nodes", z, x, y, mid) > 0
        assert _tile_bytes(db, "mvt_network_pipes", z, x, y, mid) > 0
        assert _tile_bytes(db, "mvt_network_nodes", z, x, y, -1) == 0

    def test_detail_level_by_zoom(self, temporary_network):
        """Below z13 neither the junctions nor the distribution pipes (< 150 mm) go in."""
        db, mid, path = temporary_network
        import_network(str(path), "red_f27_paso0", recreate=True, db=db)
        n13 = db.execute(
            text("""
            SELECT count(*) FROM nodes WHERE network_id = :m AND lower(type) IN ('tank', 'reservoir')
        """),
            {"m": mid},
        ).scalar_one()
        assert n13 == 2
        z, x, y = _tile(*CENTER_LONLAT, 15)
        height = _tile_bytes(db, "mvt_network_nodes", z, x, y, mid)
        z12 = _tile(*CENTER_LONLAT, 12)
        low = _tile_bytes(db, "mvt_network_nodes", *z12, mid)
        assert low < height / 10
        high_pipe = _tile_bytes(db, "mvt_network_pipes", *_tile(*CENTER_LONLAT, 13), mid)
        low_pipe = _tile_bytes(db, "mvt_network_pipes", *z12, mid)
        assert low_pipe < high_pipe

    def test_martin_publishes_the_functions(self):
        config = yaml.safe_load((ROOT / "martin" / "config.yaml").read_text())
        assert set(config["postgres"]["functions"]) == {"mvt_red_nodos", "mvt_red_tuberias"}
        assert not config["postgres"].get("tables")  # F13: without the views of every network

    def test_api_returns_the_version(self, client, admin_token):
        r = client.get("/api/v1/redes/", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 200
        assert all(isinstance(network.get("teselas_version"), str) for network in r.json())


class TestSectors:
    def test_sectors_from_tags_are_imported_with_a_polygon(self, temporary_network):
        db, mid, path = temporary_network
        import_network(str(path), "red_f27_paso0", recreate=True, db=db)
        rows = db.execute(
            text("""
            SELECT code AS codigo, nodes AS nodos, ST_GeometryType(geom), is_active AS activo FROM hydraulic_sectors
             WHERE network_id = :m ORDER BY code
        """),
            {"m": mid},
        ).fetchall()
        assert [f[0] for f in rows] == ["Z1", "Z2", "Z3", "Z4", "Z5"]
        assert all(f[2] == "ST_Polygon" and f[3] for f in rows)
        with_sector = db.execute(
            text("SELECT count(*) FROM nodes WHERE network_id = :m AND sector IS NOT NULL"), {"m": mid}
        ).scalar_one()
        assert with_sector == sum(f[1] for f in rows)

    def test_import_report_counts_the_sectors(self):
        parsed = read_inp(generate(300).encode())
        summary = sectors_summary(parsed.wn)
        assert summary["detectados"] == 5 and summary["codigos"] == ["Z1", "Z2", "Z3", "Z4", "Z5"]
        assert "5 sectores" in summary["mensaje"]

    def test_hydrants_are_not_sectors_and_few_tags_do_not_invent_sectors(self):
        text_value = generate(300)
        only_hydrants = "\n".join(
            ln.replace("\tZ1", "\tHIDRANTE").replace("\tZ2", "\tHIDRANTE") if ln.startswith("NODE") else ln
            for ln in text_value.splitlines()
        )
        wn = read_inp(only_hydrants.encode()).wn
        assert "HIDRANTE" not in set(sectors_from_tags(wn).values())
        one_sector = "\n".join(
            ln.split("\t")[0] + "\t" + ln.split("\t")[1] + "\tZ1" if ln.startswith("NODE") else ln
            for ln in text_value.splitlines()
        )
        assert sectors_from_tags(read_inp(one_sector.encode()).wn) == {}

    def test_sensors_tanks_and_isolated_points_are_not_sectors(self):
        """F27b (D-F11-1): 5 sectors with sensor labels, the treatment plant and loose points are still 5."""
        lines, n = [], 0
        for ln in generate(300).splitlines():
            if ln.startswith("NODE") and n < 22:
                parts = ln.split("\t")
                tag = ["SENSOR_P", "PTAP_", "MP", "TANQUE_"][n % 4] + str(n)
                ln, n = f"{parts[0]}\t{parts[1]}\t{tag}", n + 1
            lines.append(ln)
        summary = sectors_summary(read_inp("\n".join(lines).encode()).wn)
        assert summary["detectados"] == 5 and summary["codigos"] == ["Z1", "Z2", "Z3", "Z4", "Z5"]
        assert len(summary["etiquetas_descartadas"]) == 22
        assert any("un punto, no un sector" in m for m in summary["etiquetas_descartadas"].values())
        assert any("elemento o instrumento" in m for m in summary["etiquetas_descartadas"].values())
        assert "no se toman como sector" in summary["mensaje"]

    def test_model_without_tags_declares_no_sectors(self):
        example = (ROOT / "tests" / "corpus" / "sinteticos" / "magna_9377_cerete.inp").read_bytes()
        assert sectors_summary(read_inp(example).wn)["detectados"] == 0


class TestDemo:
    @pytest.mark.parametrize(
        ("title", "expected"),
        [
            ("Red de demostración de Cereté v10", True),
            ("RED DEMOSTRACION", True),
            ("Demo Cereté", True),
            ("Acueducto municipal de Sahagún", False),
            ("Red democrática", False),
        ],
    )
    def test_title(self, title, expected):
        text_value = generate(60).replace(generate(60).splitlines()[1], title, 1)
        assert suggests_demo(read_inp(text_value.encode())) is expected

    def test_report_proposes_it(self):
        report = build_report(generate(60).encode(), "red.inp")
        assert report["sugerir_demostracion"] is True
        assert report["sectores"]["detectados"] >= 2


class TestImportReportNoticesF27b:
    """F27b: the name is not cut without a warning, and a network without elevations is pointed out clearly."""

    def test_long_name_is_trimmed_with_a_notice(self):
        length = "Acueducto de prueba " + "x" * 120
        text_value = generate(60).replace(generate(60).splitlines()[1], length, 1)
        report = build_report(text_value.encode(), "red.inp")
        assert len(report["nombre_sugerido"]) <= 100
        notice = [p for p in report["diagnostico"]["problemas"] if p["codigo"] == "NOMBRE_RECORTADO"]
        assert notice and notice[0]["severidad"] == "advertencia"
        assert f"{len(length)} caracteres" in notice[0]["mensaje"]
        assert report["apto"]

    def test_short_name_without_notice(self):
        report = build_report(generate(60).encode(), "red.inp")
        assert all(p["codigo"] != "NOMBRE_RECORTADO" for p in report["diagnostico"]["problemas"])

    def test_zero_elevation_in_every_junction(self, tmp_path):
        wn = read_inp(generate(60).encode()).wn
        for j in wn.junction_name_list:
            wn.get_node(j).elevation = 0.0
        import wntr

        path = tmp_path / "cota_cero.inp"
        wntr.network.write_inpfile(wn, str(path))
        report = build_report(path.read_bytes(), "red.inp")
        codes = [p["codigo"] for p in report["diagnostico"]["problemas"]]
        assert "COTA_CERO_EN_TODOS" in codes and "COTA_CERO" not in codes


class TestGuide56:
    """Valkey 9 does not read the RDB v12 of Redis 7.4, and Grafana 12 clashed with the data sources of Grafana 10."""

    def test_valkey_uses_its_own_volume(self):
        prod = yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text())
        assert prod["services"]["redis"]["volumes"] == ["valkey_data:/data"]
        assert "valkey_data" in prod["volumes"] and "redis_data" not in prod["volumes"]

    def test_grafana_uses_its_own_grafana12_volume(self):
        """F27b (G1): following the guide does not migrate the Grafana 10 volume."""
        for file in ("docker-compose.prod.yml", "docker-compose.yml"):
            c = yaml.safe_load((ROOT / file).read_text())
            assert "grafana12_data:/var/lib/grafana" in c["services"]["grafana"]["volumes"], file
            assert "grafana12_data" in c["volumes"] and "grafana_data" not in c["volumes"], file
        guide = (ROOT / "docs" / "operacion" / "GUIA_BACKUP_RESTORE.md").read_text(encoding="utf-8")
        assert "grafana12_data" in guide

    def test_grafana_deletes_the_old_sources_before_creating(self):
        ds = yaml.safe_load((ROOT / "grafana" / "provisioning" / "datasources" / "datasources.yaml").read_text())
        deleted = {d["name"] for d in ds["deleteDatasources"]}
        assert deleted == {"PostgreSQL BlueMetrics", "BlueMetrics PostgreSQL", "BlueMetrics BI (Read-Only)"}
        current_items = {d["name"] for d in ds["datasources"]}
        assert not deleted & current_items
        assert all(d.get("orgId") == 1 for d in ds["deleteDatasources"])

    def test_the_guide_no_longer_says_valkey_reads_redis_data(self):
        guide = (ROOT / "docs" / "operacion" / "GUIA_BACKUP_RESTORE.md").read_text(encoding="utf-8")
        assert "que dejó Redis 7.2 (probado)" not in guide
        assert "valkey_data" in guide and "deleteDatasources" in guide


class TestFastShutdown:
    """Point 4 of step 0A: the shutdown simulates only pressures of the first day and reuses the base."""

    def test_without_quality_24_h_and_reused_base(self, tmp_path, monkeypatch):
        import re

        import wntr

        from api.services import shutdown

        monkeypatch.setattr(shutdown, "BASE_CACHE_DIR", str(tmp_path / "cache"))
        text_value = generate(120, hydraulic_step="0:15")
        text_value = text_value.replace("[OPTIONS]", "[OPTIONS]\n Quality AGE", 1)
        text_value = re.sub(r"(?im)^\s*Duration\s+.*$", " Duration 72:00", text_value)
        path = tmp_path / "red.inp"
        path.write_text(text_value, encoding="utf-8")
        pipe = wntr.network.WaterNetworkModel(str(path)).pipe_name_list[10]
        work = tmp_path / "t"
        work.mkdir()
        first = shutdown.analyze_shutdown(str(path), pipe, 10.0, str(work), 5.0)
        sim = first["simulacion"]
        assert sim["calidad_omitida"] == "AGE" and sim["duracion_modelo_h"] == 72 and sim["duracion_h"] == 24
        assert sim["base_reutilizada"] is False
        second = shutdown.analyze_shutdown(str(path), pipe, 10.0, str(work), 5.0)
        assert second["simulacion"]["base_reutilizada"] is True
        # F27b (D-F11-3): the timing breakdown stays in the result
        assert set(second["simulacion"]["segundos"]) == {"lectura_y_aislamiento", "base", "cierre", "total_motor"}
        assert second["simulacion"]["segundos"]["base"] < sim["segundos"]["base"]
        assert second["resumen"] == first["resumen"], "La base reutilizada da el mismo resultado"
        # Another model (another hash) does not use the base of the previous one
        path.write_text(text_value.replace("Duration 72:00", "Duration 48:00"), encoding="utf-8")
        assert (
            shutdown.analyze_shutdown(str(path), pipe, 10.0, str(work), 5.0)["simulacion"]["base_reutilizada"] is False
        )
