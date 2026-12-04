# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F25 · Corpus público de redes EPANET: informe previo, simulación de 24 h,
importación a la base, capas del mapa y auditoría.

Las redes se bajan con ``tests/corpus/descargar.py`` (no se versionan; ver
``tests/corpus/README.md``). Sin descargar, estas pruebas se saltan; con
``CORPUS_OBLIGATORIO=1`` (CI) fallan si falta cualquier archivo.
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

from api.services.ingesta import crs
from api.services.ingesta.informe import construir_informe, puntos_del_modelo, resolver_georreferencia
from api.services.ingesta.lector import leer_inp
from epanet.simulator import ajustar_tiempos, extract_results

AQUI = Path(__file__).resolve().parent / "corpus"
RAIZ = AQUI.parent.parent
MANIFIESTO = json.loads((AQUI / "manifiesto.json").read_text(encoding="utf-8"))
REDES = {e["id"]: e for e in MANIFIESTO["redes"]}
OBLIGATORIO = os.environ.get("CORPUS_OBLIGATORIO") == "1"


def _contenido(ident: str) -> bytes:
    p = AQUI / "descargas" / REDES[ident]["archivo"]
    if not p.exists():
        if OBLIGATORIO:
            pytest.fail(f"Falta {p.name} del corpus (CORPUS_OBLIGATORIO=1): python tests/corpus/descargar.py")
        pytest.skip(f"{p.name} no descargado (python tests/corpus/descargar.py)")
    datos = p.read_bytes()
    assert hashlib.sha256(datos).hexdigest() == REDES[ident]["sha256"], f"{p.name} no coincide con el manifiesto"
    return datos


def _puntos_control(leido: Any) -> list[dict[str, float]]:
    """Ubica la red (coordenadas locales) en un recuadro de Montería conservando su forma."""
    pts, _ = puntos_del_modelo(leido)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, x1, y0 = min(xs), max(xs), min(ys)
    if x1 == x0:
        x1 = x0 + 1
    return [
        {"x": x0, "y": y0, "lon": -75.90, "lat": 8.74},
        {"x": x1, "y": y0, "lon": -75.86, "lat": 8.74},
    ]


# ─── Manifiesto y licencias ─────────────────────────────────────────────────


class TestManifiesto:
    def test_cada_entrada_tiene_hash_y_licencia(self):
        assert len(REDES) >= 28
        for e in MANIFIESTO["redes"]:
            assert len(e["sha256"]) == 64 and e["licencia"] and e["nota"]
            if not e["licencia_verificada"]:
                assert e["redistribuible"] is False, e["id"]
        for f in MANIFIESTO["fuentes"].values():
            assert len(f["sha256"]) == 64

    def test_cubre_lo_que_pide_el_plan(self):
        for ident in ["net1", "net2", "net3", "net6", "ltown", "ctown", *[f"ky{i}" for i in range(1, 16)]]:
            assert ident in REDES
        assert any(e["grupo"] == "Exeter CWS" for e in REDES.values())

    def test_las_descargas_no_se_versionan(self):
        assert "tests/corpus/descargas/" in (RAIZ / ".gitignore").read_text(encoding="utf-8")
        r = subprocess.run(
            ["git", "ls-files", "tests/corpus/descargas"], cwd=RAIZ, capture_output=True, text=True, check=True
        )
        assert r.stdout.strip() == ""

    def test_readme_documenta_cada_grupo(self):
        readme = (AQUI / "README.md").read_text(encoding="utf-8")
        for grupo in {e["grupo"] for e in REDES.values()}:
            assert grupo in readme, grupo
        assert "cerete_demo_v10" in readme


# ─── Informe y simulación de cada red ───────────────────────────────────────


# Redes que EPANET 2.2 detiene con sus propias opciones dentro de las 48 h que
# simula la plataforma: el informe previo debe decirlo y no dejarlas confirmar.
NO_SIMULABLES = {"bwsn2": "UNBALANCED STOP"}


@pytest.mark.parametrize("ident", sorted(REDES))
def test_informe_previo(ident):
    inf = construir_informe(_contenido(ident), REDES[ident]["archivo"])
    if ident in NO_SIMULABLES:
        assert not inf["apto"] and not inf["simulacion_prueba"]["ok"]
        assert NO_SIMULABLES[ident] in inf["simulacion_prueba"]["mensaje"]
        assert "HALTED" in inf["simulacion_prueba"]["mensaje"]
    else:
        assert inf["apto"], (inf["diagnostico"], inf["simulacion_prueba"])
        assert inf["simulacion_prueba"]["ok"] and inf["simulacion_prueba"]["horas"] == 48
    assert inf["coordenadas"]["estado"] in ("locales", "detectado", "ambiguo", "sin_coordenadas")
    # Ningún aviso de WNTR sin traducir ni rutas temporales en el informe
    for n in inf["no_soportado"]:
        assert "/tmp/" not in n["detalle"]


@pytest.mark.parametrize("ident", sorted(REDES))
def test_simulacion_de_24_h_con_resultados_horarios(ident, tmp_path):
    import wntr

    wn = leer_inp(_contenido(ident)).wn
    paso = wn.options.time.hydraulic_timestep
    ajustar_tiempos(wn, 24)
    assert wn.options.time.hydraulic_timestep == min(paso or 3600, 3600)
    res = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=str(tmp_path / "sim"))
    for hora in (0, 12, 23):
        assert len(extract_results(res, wn, hora)) == len(wn.node_name_list)


# ─── Importación a la base y mapa ───────────────────────────────────────────


@pytest.mark.parametrize("ident", ["net3", "ky10", "ltown", "ctown", "exeter_richmond_standard", "bwsn2"])
def test_importacion_georreferenciada_y_capas_del_mapa(ident, db, tmp_path):
    from epanet.importer import importar

    contenido = _contenido(ident)
    leido = leer_inp(contenido)
    geo = resolver_georreferencia(leido, None, _puntos_control(leido), False)
    archivo = tmp_path / "red_activa.inp"
    archivo.write_text(leido.texto_wntr, encoding="utf-8")
    codigo = f"corpus_{ident}"
    try:
        red_id = db.execute(
            text("""
            INSERT INTO municipios (codigo, nombre, activo, crs_origen, georreferencia)
            VALUES (:c, :n, TRUE, :o, CAST(:g AS JSONB)) RETURNING id
        """),
            {"c": codigo, "n": f"Corpus {ident}", "o": crs.crs_origen(geo), "g": json.dumps(geo)},
        ).scalar_one()
        r = importar(str(archivo), codigo, recreate=True, db=db)
        assert r["nodos"] == len(leido.wn.node_name_list)
        assert r["tuberias"] == len(leido.wn.link_name_list)
        caja = db.execute(
            text("SELECT ST_XMin(ST_Extent(geom)), ST_YMin(ST_Extent(geom)) FROM nodos WHERE municipio_id = :m"),
            {"m": red_id},
        ).one()
        assert caja[0] == pytest.approx(-75.90, abs=0.01) and caja[1] == pytest.approx(8.74, abs=0.05)
        # Las capas vectoriales de Martin (mvt_nodos / mvt_tuberias) muestran la red completa
        assert (
            db.execute(text("SELECT count(*) FROM mvt_nodos WHERE municipio_id = :m"), {"m": red_id}).scalar()
            == r["nodos"]
        )
        assert db.execute(text("SELECT count(*) FROM mvt_tuberias WHERE municipio_id = :m"), {"m": red_id}).scalar()
    finally:
        db.rollback()


def test_auditoria_de_una_red_del_corpus(db):
    from api.services.auditoria import ingesta

    contenido = _contenido("ky10")
    leido = leer_inp(contenido)
    resultado = ingesta.analizar(db, contenido, "diseno_nuevo", None, None, 5.0, _puntos_control(leido))
    assert resultado["crs"]["origen"] == "LOCAL"
    assert resultado["geojson"]["features"]
