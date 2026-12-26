"""
Week 1 — Block 3: WNTR 1.2.0 -> 1.5.0 regression on red_cerete_profesional_v9.

The golden files (tests/golden/*_wntr120_*.csv.gz) were generated with WNTR 1.2.0 (EpanetSimulator, 24 h, 1 h
step). The installed version must reproduce pressures and velocities at every node/link and hour.

If the .inp of v9 changes on purpose, regenerate the golden files and update INP_SHA256.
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
def results():
    wn = wntr.network.WaterNetworkModel(str(INP))
    wn.options.time.duration = 24 * 3600
    wn.options.time.hydraulic_timestep = 3600
    wn.options.time.report_timestep = 3600
    with tempfile.TemporaryDirectory() as d:
        res = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=os.path.join(d, "g"))
    return wn, res


def _golden(name):
    df = pd.read_csv(GOLDEN / name, index_col=0, compression="gzip")
    df.columns = df.columns.astype(str)
    return df


def test_v9_model_did_not_change():
    assert hashlib.sha256(INP.read_bytes()).hexdigest() == INP_SHA256


def test_expected_wntr_version():
    assert wntr.__version__ == "1.5.0"


def test_v9_topology(results):
    wn, _ = results
    assert len(wn.junction_name_list) == 1585
    assert len(wn.pipe_name_list) == 1583


def test_pressures_equal_to_wntr_120(results):
    _, res = results
    gold = _golden("red_cerete_profesional_v9_wntr120_p.csv.gz")
    current = res.node["pressure"]
    assert list(current.columns.astype(str)) == list(gold.columns)
    assert list(current.index) == list(gold.index)
    diff = current.values - gold.values
    assert abs(diff).max() < 1e-3, f"max |Δp| = {abs(diff).max():.4g} mca"


def test_velocities_equal_to_wntr_120(results):
    _, res = results
    gold = _golden("red_cerete_profesional_v9_wntr120_v.csv.gz")
    current = res.link["velocity"]
    assert list(current.columns.astype(str)) == list(gold.columns)
    diff = current.values - gold.values
    assert abs(diff).max() < 1e-4, f"max |Δv| = {abs(diff).max():.4g} m/s"


def test_demand_in_si_units(results):
    """WNTR exposes demands in m3/s although the .inp is in LPS (basis of R2)."""
    wn, _ = results
    assert wn.options.hydraulic.inpfile_units == "LPS"
    total_wntr_m3s = sum(
        wn.get_node(n).demand_timeseries_list[0].base_value
        for n in wn.junction_name_list
        if wn.get_node(n).demand_timeseries_list
    )
    # Sum of the Demand column of [JUNCTIONS] as it is written (L/s)
    total_inp_lps, in_section = 0.0, False
    for line in INP.read_text(encoding="utf-8", errors="ignore").splitlines():
        t = line.split(";")[0].strip()
        if t.startswith("["):
            in_section = t.upper() == "[JUNCTIONS]"
            continue
        parts = t.split()
        if in_section and len(parts) >= 3:
            total_inp_lps += float(parts[2])
    assert total_inp_lps > 0
    assert total_wntr_m3s * 1000 == pytest.approx(total_inp_lps, rel=1e-6)
