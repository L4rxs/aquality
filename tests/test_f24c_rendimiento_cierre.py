"""
F24c, D-M2-7: "Analizar un cierre" en una red de ~5.000 nudos, en frío, por debajo de 20 s.

En la verificación previa a M2 el primer cierre de un worker recién arrancado tardó
35–46 s en pantalla: 26,6 s se iban en la "lectura" (importar WNTR, que arrastra
Matplotlib y generaba su caché de fuentes en cada contenedor, D-M2-2) y la fase de
cierre era más lenta cuando reutilizaba la base porque era la primera simulación de
EPANET del proceso. La corrección: caché de fuentes en la imagen y precalentamiento del
worker antes de crear los hijos (``core.celery_app.precalentar``).

La prueba de rendimiento corre en un proceso de Python nuevo (frío de verdad: sin
módulos importados) con la red sintética de ``scripts/generar_red_grande`` (proporciones
de cerete_demo_v10: ~41 % nudos base, 59 % válvulas). El presupuesto de 20 s incluye
importar las bibliotecas; en este contenedor tarda unos 6 s.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
OBJETIVO_S = 20.0

PROGRAMA = textwrap.dedent(
    """
    import json, sys, tempfile, time
    t0 = time.perf_counter()
    from core.celery_app import precalentar
    etapas = {"precalentar": precalentar()}
    from wntr.network import WaterNetworkModel
    from api.services import cierre
    cierre.DIR_CACHE_BASE = tempfile.mkdtemp()
    inp = sys.argv[1]
    wn = WaterNetworkModel(inp)
    tubo = wn.pipe_name_list[len(wn.pipe_name_list) // 2]
    r = cierre.analizar_cierre(inp, tubo, 15.0, tempfile.mkdtemp(), 2.0)
    etapas["motor_frio"] = r["simulacion"]["segundos"]
    r2 = cierre.analizar_cierre(inp, tubo, 15.0, tempfile.mkdtemp(), 2.0)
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


def test_cierre_en_frio_de_5000_nudos_bajo_20_s(tmp_path):
    from scripts.generar_red_grande import generar

    ruta = tmp_path / "red_5000.inp"
    ruta.write_text(generar(5000), encoding="utf-8")
    entorno = {**os.environ, "PYTHONPATH": f"{RAIZ / 'src'}{os.pathsep}{RAIZ}"}
    salida = subprocess.run(
        [sys.executable, "-c", PROGRAMA, str(ruta)],
        capture_output=True,
        text=True,
        timeout=120,
        env=entorno,
        cwd=str(tmp_path),
        check=False,
    )
    assert salida.returncode == 0, salida.stderr[-2000:]
    datos = json.loads(salida.stdout.strip().splitlines()[-1])
    print("D-M2-7 (etapas, s):", json.dumps(datos["etapas"]))  # noqa: T201  (medida para el informe)
    assert datos["nodos"] > 4500
    assert datos["modo"] == "valvulas_del_modelo"
    assert datos["mismo_resultado"]
    # Dos cierres, el primero en frío y con las importaciones, dentro del objetivo de uno solo
    assert datos["total_s"] < OBJETIVO_S, datos
    frio, reutilizada = datos["etapas"]["motor_frio"], datos["etapas"]["motor_base_reutilizada"]
    assert reutilizada["base"] < frio["base"]
    # La fase de cierre ya no paga la primera simulación de EPANET del proceso
    assert reutilizada["cierre"] < frio["cierre"] * 1.5 + 0.5, datos["etapas"]


def test_la_imagen_trae_la_cache_de_matplotlib_y_margen_de_arranque():
    """D-M2-2: sin generar la caché en cada contenedor y con margen para un PC de 8 GB."""
    prod = (RAIZ / "Dockerfile.prod").read_text(encoding="utf-8")
    assert "MPLCONFIGDIR=/app/.config/matplotlib" in prod
    assert 'python -c "import matplotlib.font_manager"' in prod
    assert "--start-period=180s" in prod
    assert prod.index("USER appuser") < prod.index("import matplotlib.font_manager"), "La caché debe ser de appuser"
    dev = (RAIZ / "Dockerfile").read_text(encoding="utf-8")
    assert "MPLCONFIGDIR" in dev and "import matplotlib.font_manager" in dev
    compose = yaml.safe_load((RAIZ / "docker-compose.prod.yml").read_text(encoding="utf-8"))
    assert compose["services"]["api"]["healthcheck"]["start_period"] == "180s"
    assert compose["services"]["worker-sim-interactivo"]["healthcheck"]["start_period"] == "120s"


def test_el_worker_se_precalienta_antes_de_crear_los_hijos():
    from celery.signals import worker_init

    from core import celery_app

    receptores = [r[1]() for r in worker_init.receivers]
    assert celery_app._precalentar_worker in receptores
    tiempos = celery_app.precalentar()
    assert set(tiempos) == {"importar", "epanet"}
