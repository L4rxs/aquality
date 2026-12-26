# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F25 · Public corpus of EPANET networks: preliminary report, 24 h simulation, import into the database, map
layers and audit.

The networks are downloaded with ``tests/corpus/download.py`` (they are not versioned; see
``tests/corpus/README.md``). Without downloading, these tests are skipped; with ``CORPUS_OBLIGATORIO=1`` (CI)
they fail if any file is missing.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text

from api.services.ingestion import crs
from api.services.ingestion.import_report import build_report, model_points, resolve_georeference
from api.services.ingestion.reader import read_inp
from epanet.simulator import adjust_times, extract_results

HERE = Path(__file__).resolve().parent / "corpus"
ROOT = HERE.parent.parent
MANIFEST = json.loads((HERE / "manifiesto.json").read_text(encoding="utf-8"))
NETWORKS = {e["id"]: e for e in MANIFEST["redes"]}
REQUIRED = os.environ.get("CORPUS_OBLIGATORIO") == "1"


def _content(ident: str) -> bytes:
    p = HERE / "descargas" / NETWORKS[ident]["archivo"]
    if not p.exists():
        if REQUIRED:
            pytest.fail(f"Falta {p.name} del corpus (CORPUS_OBLIGATORIO=1): python tests/corpus/download.py")
        pytest.skip(f"{p.name} no descargado (python tests/corpus/download.py)")
    data = p.read_bytes()
    assert hashlib.sha256(data).hexdigest() == NETWORKS[ident]["sha256"], f"{p.name} no coincide con el manifiesto"
    return data


def _control_points(parsed: Any) -> list[dict[str, float]]:
    """Places the network (local coordinates) in a box in Montería keeping its shape."""
    pts, _ = model_points(parsed)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, x1, y0 = min(xs), max(xs), min(ys)
    if x1 == x0:
        x1 = x0 + 1
    return [
        {"x": x0, "y": y0, "lon": -75.90, "lat": 8.74},
        {"x": x1, "y": y0, "lon": -75.86, "lat": 8.74},
    ]


# ─── Manifest and licences ──────────────────────────────────────────────────


class TestManifest:
    def test_each_entry_has_hash_and_license(self):
        assert len(NETWORKS) >= 28
        for e in MANIFEST["redes"]:
            assert len(e["sha256"]) == 64 and e["licencia"] and e["nota"]
            if not e["licencia_verificada"]:
                assert e["redistribuible"] is False, e["id"]
        for f in MANIFEST["fuentes"].values():
            assert len(f["sha256"]) == 64

    def test_covers_what_the_plan_asks_for(self):
        for ident in ["net1", "net2", "net3", "net6", "ltown", "ctown", *[f"ky{i}" for i in range(1, 16)]]:
            assert ident in NETWORKS
        assert any(e["grupo"] == "Exeter CWS" for e in NETWORKS.values())

    def test_downloads_are_not_versioned(self):
        assert "tests/corpus/descargas/" in (ROOT / ".gitignore").read_text(encoding="utf-8")
        r = subprocess.run(
            ["git", "ls-files", "tests/corpus/descargas"], cwd=ROOT, capture_output=True, text=True, check=True
        )
        assert r.stdout.strip() == ""

    def test_readme_documents_each_group(self):
        readme = (HERE / "README.md").read_text(encoding="utf-8")
        for group in {e["grupo"] for e in NETWORKS.values()}:
            assert group in readme, group
        assert "cerete_demo_v10" in readme


# ─── Report and simulation of each network ──────────────────────────────────


# Networks that EPANET 2.2 halts with their own options within the 48 h the platform simulates: the preliminary report
# must say so and not let them be confirmed.
NOT_SIMULATABLE = {"bwsn2": "UNBALANCED STOP"}


@pytest.mark.parametrize("ident", sorted(NETWORKS))
def test_import_report(ident):
    inf = build_report(_content(ident), NETWORKS[ident]["archivo"])
    if ident in NOT_SIMULATABLE:
        assert not inf["apto"] and not inf["simulacion_prueba"]["ok"]
        assert NOT_SIMULATABLE[ident] in inf["simulacion_prueba"]["mensaje"]
        assert "HALTED" in inf["simulacion_prueba"]["mensaje"]
    else:
        assert inf["apto"], (inf["diagnostico"], inf["simulacion_prueba"])
        assert inf["simulacion_prueba"]["ok"] and inf["simulacion_prueba"]["horas"] == 48
    assert inf["coordenadas"]["estado"] in ("locales", "detectado", "ambiguo", "sin_coordenadas")
    # No untranslated WNTR warning and no temporary paths in the report
    for n in inf["no_soportado"]:
        assert "/tmp/" not in n["detalle"]


@pytest.mark.parametrize("ident", sorted(NETWORKS))
def test_simulation_of_24_h_with_hourly_results(ident, tmp_path):
    import wntr

    wn = read_inp(_content(ident)).wn
    step = wn.options.time.hydraulic_timestep
    adjust_times(wn, 24)
    assert wn.options.time.hydraulic_timestep == min(step or 3600, 3600)
    res = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=str(tmp_path / "sim"))
    for hour in (0, 12, 23):
        assert len(extract_results(res, wn, hour)) == len(wn.node_name_list)


# ─── Import into the database and map ───────────────────────────────────────


@pytest.mark.parametrize("ident", ["net3", "ky10", "ltown", "ctown", "exeter_richmond_standard", "bwsn2"])
def test_georeferenced_import_and_map_layers(ident, db, tmp_path):
    from epanet.importer import import_network

    content = _content(ident)
    parsed = read_inp(content)
    geo = resolve_georeference(parsed, None, _control_points(parsed), False)
    file = tmp_path / "red_activa.inp"
    file.write_text(parsed.wntr_text, encoding="utf-8")
    code = f"corpus_{ident}"
    try:
        network_id = db.execute(
            text("""
            INSERT INTO networks (code, name, is_active, source_crs, georeference)
            VALUES (:c, :n, TRUE, :o, CAST(:g AS JSONB)) RETURNING id
        """),
            {"c": code, "n": f"Corpus {ident}", "o": crs.source_crs(geo), "g": json.dumps(geo)},
        ).scalar_one()
        r = import_network(str(file), code, recreate=True, db=db)
        assert r["nodos"] == len(parsed.wn.node_name_list)
        assert r["tuberias"] == len(parsed.wn.link_name_list)
        box = db.execute(
            text("SELECT ST_XMin(ST_Extent(geom)), ST_YMin(ST_Extent(geom)) FROM nodes WHERE network_id = :m"),
            {"m": network_id},
        ).one()
        assert box[0] == pytest.approx(-75.90, abs=0.01) and box[1] == pytest.approx(8.74, abs=0.05)
        # Martin's vector layers (mvt_nodos / mvt_tuberias) show the whole network
        assert (
            db.execute(text("SELECT count(*) FROM mvt_nodes WHERE network_id = :m"), {"m": network_id}).scalar()
            == r["nodos"]
        )
        assert db.execute(text("SELECT count(*) FROM mvt_pipes WHERE network_id = :m"), {"m": network_id}).scalar()
    finally:
        db.rollback()


def test_audit_of_a_corpus_network(db):
    from api.services.audit import ingestion

    content = _content("ky10")
    parsed = read_inp(content)
    result = ingestion.analyze(db, content, "diseno_nuevo", None, None, 5.0, _control_points(parsed))
    assert result["crs"]["origen"] == "LOCAL"
    assert result["geojson"]["features"]
