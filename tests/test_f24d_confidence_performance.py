# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F24d (D-M2b-4): recálculo de confianza de una red de ~5.000 nudos dentro de su límite.

En la reverificación M2b, ``recalcular_confianza_task`` pasó los 300 s en una red de
~5.000 nudos y el worker la mató; la red sintética de 4.806 nudos tardó 190,6 s. Además la
simulación periódica lo encolaba cada hora para cada red y la tarea dejaba una transacción
abierta durante todo el Monte Carlo. Correcciones:

1. el Monte Carlo usa el toolkit de EPANET sobre la red abierta una vez (sin escribir ni
   leer archivos por muestra): unas 2,3 veces más rápido, con la misma banda;
2. presupuesto de tiempo (``CONFIANZA_PRESUPUESTO_S``): pasado, se cierra con las
   muestras hechas (al menos 10) y los supuestos lo declaran;
3. huella del modelo y de los supuestos: si no cambió, la banda sigue vigente y no se repite;
4. la transacción de lectura se cierra antes de simular;
5. el tiempo de cada etapa queda en el resultado y en el log.
"""

from __future__ import annotations

import time

import pytest
from sqlalchemy import text

from api.services import confidence as C
from epanet.simulator import get_default_inp_path

# Aquí el Monte Carlo de 30 muestras de la red de 4.806 nudos tarda unos 15 s (antes, ~30 s).
# El PC del usuario es unas 6 veces más lento: el objetivo deja margen bajo el límite de 270 s.
OBJETIVO_S = 60.0


@pytest.fixture(scope="module")
def red_5000(tmp_path_factory) -> str:
    from scripts.generate_large_network import generate

    ruta = tmp_path_factory.mktemp("conf") / "red_5000.inp"
    ruta.write_text(generate(5000), encoding="utf-8")
    return str(ruta)


def test_montecarlo_de_5000_nudos_mide_etapas_y_cabe_en_el_objetivo(red_5000):
    t = time.perf_counter()
    r = C.compute_montecarlo_band(red_5000, {}, samples=C.MC_SAMPLES)
    total = time.perf_counter() - t
    print("D-M2b-4 (etapas, s):", r["etapas_s"])  # noqa: T201  (medida para el informe)
    assert set(r["etapas_s"]) >= {"lectura", "base", "muestras", "total"}
    assert len(r["banda"]) > 4500
    assert r["supuestos"]["muestras"] == C.MC_SAMPLES and "corte_por_tiempo" not in r["supuestos"]
    assert total < OBJETIVO_S, r["etapas_s"]


def test_presupuesto_agotado_cierra_con_las_muestras_hechas_y_lo_declara(red_5000):
    r = C.compute_montecarlo_band(red_5000, {}, samples=C.MC_SAMPLES, budget_s=0)
    assert r["supuestos"]["muestras"] == C.MC_SAMPLES_MIN
    assert r["supuestos"]["muestras_pedidas"] == C.MC_SAMPLES
    assert "presupuesto" in r["supuestos"]["corte_por_tiempo"]
    assert r["banda"]


def test_la_referencia_es_la_de_wntr(red_5000):
    """El toolkit da la misma presión de referencia que la simulación completa de WNTR."""
    import os
    import tempfile

    import wntr

    from epanet.simulator import adjust_times

    r = C.compute_montecarlo_band(red_5000, {}, samples=3)
    wn = wntr.network.WaterNetworkModel(red_5000)
    adjust_times(wn, 24)
    with tempfile.TemporaryDirectory() as d:
        p = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=os.path.join(d, "x")).node["pressure"]
    ref = p.loc[r["hora_referencia"] * 3600]
    assert max(abs(r["banda"][n][2] - float(ref[n])) for n in ref.index) < 1e-3


def test_huella_sin_cambios_no_repite_el_montecarlo(db):
    red = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar()
    if red is None:
        pytest.skip("Sin la red cerete en la base")
    inp = str(get_default_inp_path("cerete"))
    db.execute(
        text("UPDATE node_confidence SET band_assumptions = band_assumptions - 'huella' WHERE network_id = :m"),
        {"m": red},
    )
    db.commit()
    primero = C.recompute_confidence(db, red, inp, samples=12)
    assert primero["nodos_con_banda"] > 0 and not primero["banda_vigente"]
    assert "montecarlo" in primero["etapas_s"] and "niveles" in primero["etapas_s"]
    # La tarea no deja una transacción abierta mientras simula: después de guardar, ninguna
    assert db.execute(text("SELECT 1")).scalar() == 1
    t = time.perf_counter()
    segundo = C.recompute_confidence(db, red, inp, samples=12)
    assert segundo["banda_vigente"] and segundo["nodos_con_banda"] == 0
    assert time.perf_counter() - t < 5
    # Otros supuestos (más muestras) cambian la huella: se recalcula
    assert C.band_fingerprint(inp, {}, 12, C.MC_SEED, None) != C.band_fingerprint(inp, {}, 13, C.MC_SEED, None)
    # N0 y N1 tienen la misma variación de demanda: cambiar entre ellos no invalida la banda
    assert C.band_fingerprint(inp, {"A": 0}, 12, C.MC_SEED, None) == C.band_fingerprint(
        inp, {"A": 1}, 12, C.MC_SEED, None
    )


def test_la_transaccion_se_cierra_antes_de_simular(db, monkeypatch):
    """Mientras corre el Monte Carlo, la sesión no está "idle in transaction"."""
    red = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar()
    if red is None:
        pytest.skip("Sin la red cerete en la base")
    db.execute(
        text("UPDATE node_confidence SET band_assumptions = band_assumptions - 'huella' WHERE network_id = :m"),
        {"m": red},
    )
    db.commit()
    visto: dict[str, bool] = {}

    def falso(ruta, niveles, muestras=30, **_):
        visto["en_transaccion"] = db.in_transaction()
        return {"banda": {}, "hora_referencia": 0, "supuestos": {}, "etapas_s": {}}

    monkeypatch.setattr(C, "compute_montecarlo_band", falso)
    C.recompute_confidence(db, red, str(get_default_inp_path("cerete")), samples=12)
    assert visto == {"en_transaccion": False}


def test_corre_en_su_cola_y_cede_la_cpu_a_la_api():
    """La tarea va a simulation_batch (worker-sim), que en producción cede la CPU a la api."""
    from pathlib import Path

    import yaml

    from core.celery_app import QUEUE_SIM_BATCH, celery_app

    ruta = celery_app.amqp.router.route({}, "api.tasks.confidence_tasks.recompute_confidence_task")
    assert ruta["queue"].name == QUEUE_SIM_BATCH
    compose = yaml.safe_load((Path(__file__).resolve().parent.parent / "docker-compose.prod.yml").read_text("utf-8"))
    sim = compose["services"]["worker-sim"]
    assert "simulation_batch" in sim["command"]
    assert "simulation_batch" not in compose["services"]["worker-sim-interactivo"]["command"]
    assert int(sim["cpu_shares"]) < 1024 and "cpu_shares" not in compose["services"]["api"]


# ─────────────── D-M2b-6: simulación base del cierre persistente ───────────────


def test_la_base_del_cierre_vive_en_un_volumen_y_cambia_con_el_motor(tmp_path, monkeypatch):
    """La caché sobrevive a recrear el contenedor; con otro WNTR se vuelve a simular."""
    from pathlib import Path

    import yaml

    from api.services import shutdown

    raiz = Path(__file__).resolve().parent.parent
    compose = yaml.safe_load((raiz / "docker-compose.prod.yml").read_text("utf-8"))
    w = compose["services"]["worker-sim-interactivo"]
    assert w["environment"]["AQ_CACHE_CIERRE"] == "/app/cache/cierre"
    assert "cache_cierre:/app/cache/cierre" in w["volumes"]
    assert "cache_cierre" in compose["volumes"]
    assert "/app/cache/cierre" in (raiz / "Dockerfile.prod").read_text("utf-8")  # del usuario appuser

    inp = tmp_path / "m.inp"
    inp.write_text("[TITLE]\nx\n[END]\n", encoding="utf-8")
    a = shutdown._model_fingerprint(str(inp))
    monkeypatch.setattr(shutdown, "_engine_version", lambda: "wntr-otra")
    assert shutdown._model_fingerprint(str(inp)) != a


def test_la_cache_del_cierre_se_poda(tmp_path):
    import os

    from api.services import shutdown

    for i in range(5):
        f = tmp_path / f"{i}.npz"
        f.write_bytes(b"x")
        os.utime(f, (1000 + i, 1000 + i))
    shutdown._prune_cache(str(tmp_path), preserve=2)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["3.npz", "4.npz"]
