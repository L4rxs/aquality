"""Spike ANA (c): calibración de rugosidad Hazen-Williams POR GRUPOS con WNTR 1.5.0.

Red: Net3.inp que viene dentro del paquete wntr (wntr/library/networks/Net3.inp,
licencia Revised BSD del paquete; la red es el ejemplo clásico de EPANET).
"Mediciones de campo" SINTÉTICAS: se perturba la rugosidad real de dos grupos,
se simulan 24 h y se toman presiones horarias en 12 nudos con ruido (semilla
fija). Luego, partiendo del modelo nominal, se recupera un factor por grupo con
scipy.optimize.minimize (Powell, con límites) minimizando el MAE de presión.
8 nudos se usan para ajustar y 4 se reservan para validar.
Simulador: wntr.sim.EpanetSimulator (el mismo que usa la calibración actual).
"""

import os
import sys
import tempfile
import time
from importlib.metadata import version

import numpy as np

SEMILLA = 20261212
RUIDO_M = 0.2  # desviación del "manómetro" sintético, m
LIM_FACTOR = (0.5, 1.3)  # límites del factor por grupo
LIM_C = (40.0, 150.0)  # límites físicos absolutos de C (Hazen-Williams)
VERDAD = {"G1_pequenas": 0.75, "G2_medianas": 0.90, "G3_grandes": 1.00}


def grupo(diam_m):
    pulg = diam_m / 0.0254
    if pulg >= 90:  # tuberías ficticias de 99" del ejemplo: no se calibran
        return None
    if pulg <= 8.5:
        return "G1_pequenas"
    if pulg <= 16.5:
        return "G2_medianas"
    return "G3_grandes"


def main():
    import wntr
    from scipy.optimize import minimize

    print("fecha: 2026-12-12")
    print("comando: python 03_wntr_rugosidad_grupos.py")
    print("python:", sys.version.split()[0])
    for p in ("wntr", "scipy", "numpy", "pandas"):
        print(f"  {p}=={version(p)}")
    inp = os.path.join(wntr.__path__[0], "library", "networks", "Net3.inp")
    print("red:", os.path.relpath(inp, os.path.dirname(wntr.__path__[0])), "(incluida en wntr, Revised BSD)")
    print("MEDICIONES SINTÉTICAS DE PRUEBA (semilla", SEMILLA, ", ruido", RUIDO_M, "m) — no son lecturas de campo reales")

    base = wntr.network.WaterNetworkModel(inp)
    base.options.time.duration = 24 * 3600
    tuberias = {g: [] for g in VERDAD}
    c0 = {}
    for n in base.pipe_name_list:
        p = base.get_link(n)
        g = grupo(p.diameter)
        if g:
            tuberias[g].append(n)
            c0[n] = p.roughness
    print("tuberías por grupo:", {g: len(v) for g, v in tuberias.items()})

    tmp = tempfile.mkdtemp(prefix="spk_ana_")
    n_sims = 0

    def simular(factores):
        nonlocal n_sims
        wn = wntr.network.WaterNetworkModel(inp)
        wn.options.time.duration = 24 * 3600
        for g, f in factores.items():
            for n in tuberias[g]:
                wn.get_link(n).roughness = float(np.clip(c0[n] * f, *LIM_C))
        n_sims += 1
        r = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=os.path.join(tmp, "s"))
        return r.node["pressure"]

    rng = np.random.default_rng(SEMILLA)
    juntas = [n for n in base.junction_name_list if base.get_node(n).base_demand > 0]
    sensores = [str(s) for s in rng.choice(juntas, size=12, replace=False)]
    ajuste, reserva = sensores[:8], sensores[8:]
    p_verdad = simular(VERDAD)[sensores]
    medido = p_verdad + rng.normal(0, RUIDO_M, p_verdad.shape)
    print("sensores de ajuste:", ajuste)
    print("sensores reservados:", reserva)

    def mae(p, cols):
        return float(np.mean(np.abs(p[cols].to_numpy() - medido[cols].to_numpy())))

    t0 = time.perf_counter()
    p_nom = simular({g: 1.0 for g in VERDAD})
    t_una = time.perf_counter() - t0
    print(f"\nuna simulación de 24 h (EpanetSimulator): {t_una:.3f} s")
    print(f"MAE nominal (factores 1,0): ajuste {mae(p_nom, ajuste):.3f} m | reservados {mae(p_nom, reserva):.3f} m")

    # Sensibilidad: cambio medio de presión en los sensores por -10 % de C en cada grupo
    print("\nsensibilidad (|Δp| medio en sensores por factor 0,9 en un grupo):")
    for g in VERDAD:
        f = {k: 1.0 for k in VERDAD}
        f[g] = 0.9
        print(f"  {g}: {float(np.mean(np.abs(simular(f)[sensores] - p_nom[sensores]).to_numpy())):.3f} m")

    grupos = list(VERDAD)

    def objetivo(x):
        return mae(simular(dict(zip(grupos, x, strict=True))), ajuste)

    n_sims_antes = n_sims
    t0 = time.perf_counter()
    res = minimize(objetivo, x0=np.ones(len(grupos)), method="Powell", bounds=[LIM_FACTOR] * len(grupos),
                   options={"xtol": 1e-3, "ftol": 1e-4, "maxfev": 300})
    t_opt = time.perf_counter() - t0
    fx = dict(zip(grupos, res.x, strict=True))
    p_cal = simular(fx)
    print(f"\nscipy.optimize.minimize(Powell, bounds={LIM_FACTOR}): éxito={res.success} ({res.message})")
    print(f"evaluaciones: {n_sims - n_sims_antes} simulaciones en {t_opt:.1f} s")
    print("factor recuperado vs verdad:")
    for g in grupos:
        print(f"  {g}: {fx[g]:.3f} (verdad {VERDAD[g]:.2f}); C nominal 130 -> {130*fx[g]:.1f}")
    print(f"MAE calibrado: ajuste {mae(p_cal, ajuste):.3f} m | reservados {mae(p_cal, reserva):.3f} m")
    print(f"MAE con la rugosidad verdadera (piso por ruido): ajuste {mae(p_verdad, ajuste):.3f} m | reservados {mae(p_verdad, reserva):.3f} m")


if __name__ == "__main__":
    main()
