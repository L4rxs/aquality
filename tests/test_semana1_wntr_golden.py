"""
Semana 1 — Bloque 3: regresión WNTR 1.2.0 -> 1.5.0 sobre red_cerete_profesional_v9.

Los archivos golden (tests/golden/*_wntr120_*.csv.gz) se generaron con
WNTR 1.2.0 (EpanetSimulator, 24 h, paso 1 h). La versión instalada debe
reproducir presiones y velocidades en todos los nodos/tramos y horas.

Si el .inp de v9 cambia a propósito, regenerar el golden y actualizar
INP_SHA256.
"""
import hashlib
import os
import tempfile
from pathlib import Path

import pandas as pd
import pytest
import wntr

ROOT = Path(__file__).resolve().parent.parent
INP = ROOT / "epanet" / "modelos" / "red_cerete_profesional_v9" / "red_activa.inp"
GOLDEN = ROOT / "tests" / "golden"
INP_SHA256 = "69c842efc58e5c6084e63c9747eca074e0b1b680291b510a4bbd98407c53f562"


@pytest.fixture(scope="module")
def resultados():
    wn = wntr.network.WaterNetworkModel(str(INP))
    wn.options.time.duration = 24 * 3600
    wn.options.time.hydraulic_timestep = 3600
    wn.options.time.report_timestep = 3600
    with tempfile.TemporaryDirectory() as d:
        res = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=os.path.join(d, "g"))
    return wn, res


def _golden(nombre):
    df = pd.read_csv(GOLDEN / nombre, index_col=0, compression="gzip")
    df.columns = df.columns.astype(str)
    return df


def test_modelo_v9_no_cambio():
    assert hashlib.sha256(INP.read_bytes()).hexdigest() == INP_SHA256


def test_version_wntr_esperada():
    assert wntr.__version__ == "1.5.0"


def test_topologia_v9(resultados):
    wn, _ = resultados
    assert len(wn.junction_name_list) == 1585
    assert len(wn.pipe_name_list) == 1583


def test_presiones_iguales_a_wntr_120(resultados):
    _, res = resultados
    gold = _golden("red_cerete_profesional_v9_wntr120_p.csv.gz")
    actual = res.node["pressure"]
    assert list(actual.columns.astype(str)) == list(gold.columns)
    assert list(actual.index) == list(gold.index)
    diff = (actual.values - gold.values)
    assert abs(diff).max() < 1e-3, f"max |Δp| = {abs(diff).max():.4g} mca"


def test_velocidades_iguales_a_wntr_120(resultados):
    _, res = resultados
    gold = _golden("red_cerete_profesional_v9_wntr120_v.csv.gz")
    actual = res.link["velocity"]
    assert list(actual.columns.astype(str)) == list(gold.columns)
    diff = (actual.values - gold.values)
    assert abs(diff).max() < 1e-4, f"max |Δv| = {abs(diff).max():.4g} m/s"


def test_demanda_en_unidades_si(resultados):
    """WNTR expone demandas en m3/s aunque el .inp esté en LPS (base de R2)."""
    wn, _ = resultados
    assert wn.options.hydraulic.inpfile_units == "LPS"
    total_wntr_m3s = sum(
        wn.get_node(n).demand_timeseries_list[0].base_value
        for n in wn.junction_name_list
        if wn.get_node(n).demand_timeseries_list
    )
    # Suma de la columna Demand de [JUNCTIONS] tal como está escrita (L/s)
    total_inp_lps, en_seccion = 0.0, False
    for linea in INP.read_text(encoding="utf-8", errors="ignore").splitlines():
        t = linea.split(";")[0].strip()
        if t.startswith("["):
            en_seccion = t.upper() == "[JUNCTIONS]"
            continue
        partes = t.split()
        if en_seccion and len(partes) >= 3:
            total_inp_lps += float(partes[2])
    assert total_inp_lps > 0
    assert total_wntr_m3s * 1000 == pytest.approx(total_inp_lps, rel=1e-6)
