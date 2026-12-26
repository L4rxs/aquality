"""
F24c, D-M2-7: "Analizar un cierre" in a network of ~5,000 nodes, cold, under 20 s.

In the check before M2 the first shutdown of a freshly started worker took 35–46 s on screen: 26.6 s went
in the "lectura" (importing WNTR, which drags Matplotlib and generated its font cache in each container,
D-M2-2), and the shutdown stage was slower when it reused the base because it was the first EPANET
simulation of the process. The fix: font cache in the image and warm-up of the worker before creating the
children (``core.celery_app.warm_up``).

The performance test runs in a new Python process (really cold: no imported modules) with the synthetic
network of ``scripts/generate_large_network`` (proportions of cerete_demo_v10: ~41 % base nodes, 59 %
valves). The 20 s budget includes importing the libraries; in this container it takes about 6 s.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TARGET_S = 20.0

PROGRAM = textwrap.dedent(
    """
    import json, sys, tempfile, time
    t0 = time.perf_counter()
    from core.celery_app import warm_up
    etapas = {"precalentar": warm_up()}
    from wntr.network import WaterNetworkModel
    from api.services import shutdown
    shutdown.BASE_CACHE_DIR = tempfile.mkdtemp()
    inp = sys.argv[1]
    wn = WaterNetworkModel(inp)
    tubo = wn.pipe_name_list[len(wn.pipe_name_list) // 2]
    r = shutdown.analyze_shutdown(inp, tubo, 15.0, tempfile.mkdtemp(), 2.0)
    etapas["motor_frio"] = r["simulacion"]["segundos"]
    r2 = shutdown.analyze_shutdown(inp, tubo, 15.0, tempfile.mkdtemp(), 2.0)
    etapas["motor_base_reutilizada"] = r2["simulacion"]["segundos"]
    print(json.dumps({
        "total_s": time.perf_counter() - t0,
        "nodos": r["resumen"]["total_nodos"],
        "modo": r["aislamiento"]["modo"],
        "etapas": etapas,
        "mismo_resultado": r["resumen"] == r2["resumen"],
    }))
    """
)


def test_cold_shutdown_of_5000_junctions_under_20_s(tmp_path):
    from scripts.generate_large_network import generate

    path = tmp_path / "red_5000.inp"
    path.write_text(generate(5000), encoding="utf-8")
    environment = {**os.environ, "PYTHONPATH": f"{ROOT / 'src'}{os.pathsep}{ROOT}"}
    output = subprocess.run(
        [sys.executable, "-c", PROGRAM, str(path)],
        capture_output=True,
        text=True,
        timeout=120,
        env=environment,
        cwd=str(tmp_path),
        check=False,
    )
    assert output.returncode == 0, output.stderr[-2000:]
    data = json.loads(output.stdout.strip().splitlines()[-1])
    print("D-M2-7 (etapas, s):", json.dumps(data["etapas"]))  # noqa: T201  (measurement for the report)
    assert data["nodos"] > 4500
    assert data["modo"] == "valvulas_del_modelo"
    assert data["mismo_resultado"]
    # Two shutdowns, the first one cold and with the imports, within the target of a single one
    assert data["total_s"] < TARGET_S, data
    cold, reused = data["etapas"]["motor_frio"], data["etapas"]["motor_base_reutilizada"]
    assert reused["base"] < cold["base"]
    # The shutdown stage no longer pays the first EPANET simulation of the process
    assert reused["cierre"] < cold["cierre"] * 1.5 + 0.5, data["etapas"]


def test_the_image_carries_the_matplotlib_cache_and_start_margin():
    """D-M2-2: without generating the cache in each container and with room for an 8 GB PC."""
    prod = (ROOT / "Dockerfile.prod").read_text(encoding="utf-8")
    assert "MPLCONFIGDIR=/app/.config/matplotlib" in prod
    assert 'python -c "import matplotlib.font_manager"' in prod
    assert "--start-period=180s" in prod
    assert prod.index("USER appuser") < prod.index("import matplotlib.font_manager"), "La caché debe ser de appuser"
    dev = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "MPLCONFIGDIR" in dev and "import matplotlib.font_manager" in dev
    compose = yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))
    assert compose["services"]["api"]["healthcheck"]["start_period"] == "180s"
    assert compose["services"]["worker-sim-interactivo"]["healthcheck"]["start_period"] == "120s"


def test_the_worker_warms_up_before_creating_the_children():
    from celery.signals import worker_init

    from core import celery_app

    receivers = [r[1]() for r in worker_init.receivers]
    assert celery_app._warm_up_worker in receivers
    timings = celery_app.warm_up()
    assert set(timings) == {"importar", "epanet"}
