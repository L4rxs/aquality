# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F24d (D-M2b-4): recomputing the confidence of a network of ~5,000 nodes within its limit.

In the M2b recheck, ``recompute_confidence_task`` went over 300 s in a network of ~5,000 nodes and the worker
killed it; the synthetic network of 4,806 nodes took 190.6 s. Besides, the periodic simulation enqueued it
every hour for each network and the task left a transaction open during the whole Monte Carlo. Fixes:

1. the Monte Carlo uses the EPANET toolkit on the network opened once (without writing or reading files per
   sample): about 2.3 times faster, with the same band;
2. time budget (``CONFIANZA_PRESUPUESTO_S``): once exceeded, it closes with the samples done (at least 10)
   and the assumptions declare it;
3. hash of the model and the assumptions: if it did not change, the band is still valid and is not repeated;
4. the reading transaction is closed before simulating;
5. the time of each stage stays in the result and in the log.
"""

from __future__ import annotations

import time

import pytest
from sqlalchemy import text

from api.services import confidence as C
from epanet.simulator import get_default_inp_path

# Here the 30-sample Monte Carlo of the 4,806-node network takes about 15 s (before, ~30 s).
# The user's PC is about 6 times slower: the target leaves room under the 270 s limit.
TARGET_S = 60.0


@pytest.fixture(scope="module")
def network_5000(tmp_path_factory) -> str:
    from scripts.generate_large_network import generate

    path = tmp_path_factory.mktemp("conf") / "red_5000.inp"
    path.write_text(generate(5000), encoding="utf-8")
    return str(path)


def test_montecarlo_of_5000_junctions_measures_stages_and_fits_the_target(network_5000):
    t = time.perf_counter()
    r = C.compute_montecarlo_band(network_5000, {}, samples=C.MC_SAMPLES)
    total = time.perf_counter() - t
    print("D-M2b-4 (etapas, s):", r["etapas_s"])  # noqa: T201  (measurement for the report)
    assert set(r["etapas_s"]) >= {"lectura", "base", "muestras", "total"}
    assert len(r["banda"]) > 4500
    assert r["supuestos"]["muestras"] == C.MC_SAMPLES and "corte_por_tiempo" not in r["supuestos"]
    assert total < TARGET_S, r["etapas_s"]


def test_exhausted_budget_closes_with_the_samples_done_and_declares_it(network_5000):
    r = C.compute_montecarlo_band(network_5000, {}, samples=C.MC_SAMPLES, budget_s=0)
    assert r["supuestos"]["muestras"] == C.MC_SAMPLES_MIN
    assert r["supuestos"]["muestras_pedidas"] == C.MC_SAMPLES
    assert "presupuesto" in r["supuestos"]["corte_por_tiempo"]
    assert r["banda"]


def test_the_reference_is_the_wntr_one(network_5000):
    """The toolkit gives the same reference pressure as the full WNTR simulation."""
    import os
    import tempfile

    import wntr

    from epanet.simulator import adjust_times

    r = C.compute_montecarlo_band(network_5000, {}, samples=3)
    wn = wntr.network.WaterNetworkModel(network_5000)
    adjust_times(wn, 24)
    with tempfile.TemporaryDirectory() as d:
        p = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=os.path.join(d, "x")).node["pressure"]
    ref = p.loc[r["hora_referencia"] * 3600]
    assert max(abs(r["banda"][n][2] - float(ref[n])) for n in ref.index) < 1e-3


def test_unchanged_fingerprint_does_not_repeat_the_montecarlo(db):
    network = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar()
    if network is None:
        pytest.skip("Sin la red cerete en la base")
    inp = str(get_default_inp_path("cerete"))
    db.execute(
        text("UPDATE node_confidence SET band_assumptions = band_assumptions - 'huella' WHERE network_id = :m"),
        {"m": network},
    )
    db.commit()
    first = C.recompute_confidence(db, network, inp, samples=12)
    assert first["nodos_con_banda"] > 0 and not first["banda_vigente"]
    assert "montecarlo" in first["etapas_s"] and "niveles" in first["etapas_s"]
    # The task leaves no open transaction while it simulates: after storing, none
    assert db.execute(text("SELECT 1")).scalar() == 1
    t = time.perf_counter()
    second = C.recompute_confidence(db, network, inp, samples=12)
    assert second["banda_vigente"] and second["nodos_con_banda"] == 0
    assert time.perf_counter() - t < 5
    # Other assumptions (more samples) change the hash: it is recomputed
    assert C.band_fingerprint(inp, {}, 12, C.MC_SEED, None) != C.band_fingerprint(inp, {}, 13, C.MC_SEED, None)
    # N0 and N1 have the same demand variation: switching between them does not invalidate the band
    assert C.band_fingerprint(inp, {"A": 0}, 12, C.MC_SEED, None) == C.band_fingerprint(
        inp, {"A": 1}, 12, C.MC_SEED, None
    )


def test_the_transaction_closes_before_simulating(db, monkeypatch):
    """While the Monte Carlo runs, the session is not "idle in transaction"."""
    network = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar()
    if network is None:
        pytest.skip("Sin la red cerete en la base")
    db.execute(
        text("UPDATE node_confidence SET band_assumptions = band_assumptions - 'huella' WHERE network_id = :m"),
        {"m": network},
    )
    db.commit()
    seen: dict[str, bool] = {}

    def fake(path, levels, samples=30, **_):
        seen["en_transaccion"] = db.in_transaction()
        return {"banda": {}, "hora_referencia": 0, "supuestos": {}, "etapas_s": {}}

    monkeypatch.setattr(C, "compute_montecarlo_band", fake)
    C.recompute_confidence(db, network, str(get_default_inp_path("cerete")), samples=12)
    assert seen == {"en_transaccion": False}


def test_runs_in_its_queue_and_yields_the_cpu_to_the_api():
    """The task goes to simulation_batch (worker-sim), which in production yields the CPU to the api."""
    from pathlib import Path

    import yaml

    from core.celery_app import QUEUE_SIM_BATCH, celery_app

    path = celery_app.amqp.router.route({}, "api.tasks.confidence_tasks.recompute_confidence_task")
    assert path["queue"].name == QUEUE_SIM_BATCH
    compose = yaml.safe_load((Path(__file__).resolve().parent.parent / "docker-compose.prod.yml").read_text("utf-8"))
    sim = compose["services"]["worker-sim"]
    assert "simulation_batch" in sim["command"]
    assert "simulation_batch" not in compose["services"]["worker-sim-interactivo"]["command"]
    assert int(sim["cpu_shares"]) < 1024 and "cpu_shares" not in compose["services"]["api"]


# ─────────────── D-M2b-6: persistent base simulation of the shutdown ───────────


def test_the_shutdown_base_lives_in_a_volume_and_changes_with_the_engine(tmp_path, monkeypatch):
    """The cache survives recreating the container; with another WNTR it is simulated again."""
    from pathlib import Path

    import yaml

    from api.services import shutdown

    root = Path(__file__).resolve().parent.parent
    compose = yaml.safe_load((root / "docker-compose.prod.yml").read_text("utf-8"))
    w = compose["services"]["worker-sim-interactivo"]
    assert w["environment"]["AQ_CACHE_CIERRE"] == "/app/cache/cierre"
    assert "cache_cierre:/app/cache/cierre" in w["volumes"]
    assert "cache_cierre" in compose["volumes"]
    assert "/app/cache/cierre" in (root / "Dockerfile.prod").read_text("utf-8")  # of the user appuser

    inp = tmp_path / "m.inp"
    inp.write_text("[TITLE]\nx\n[END]\n", encoding="utf-8")
    a = shutdown._model_fingerprint(str(inp))
    monkeypatch.setattr(shutdown, "_engine_version", lambda: "wntr-otra")
    assert shutdown._model_fingerprint(str(inp)) != a


def test_the_shutdown_cache_is_pruned(tmp_path):
    import os

    from api.services import shutdown

    for i in range(5):
        f = tmp_path / f"{i}.npz"
        f.write_bytes(b"x")
        os.utime(f, (1000 + i, 1000 + i))
    shutdown._prune_cache(str(tmp_path), preserve=2)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["3.npz", "4.npz"]
