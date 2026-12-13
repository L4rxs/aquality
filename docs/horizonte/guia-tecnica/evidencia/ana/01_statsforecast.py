"""Spike ANA (a): statsforecast sobre una serie SINTÉTICA horaria de caudal.

Datos: generados aquí con semilla fija (no son de ningún operador).
Estacionalidad diaria (24 h) y semanal (168 h) + ruido. Dos sectores de una
misma organización; cada organización se ajusta en una llamada aparte.
Validación: cross_validation con 7 ventanas de 24 h al final (periodo reservado
= últimos 7 días), comparando AutoETS y MSTL con SeasonalNaive (línea base).
"""

import platform
import resource
import sys
import time
import tracemalloc
from importlib.metadata import version

import numpy as np
import pandas as pd

SEMILLA = 20261212
DIAS = 120
H = 24
N_VENTANAS = 7


def serie_sintetica(rng, base_ls, fase_h, inicio="2026-01-05"):
    idx = pd.date_range(inicio, periods=DIAS * 24, freq="h")
    hora = idx.hour.to_numpy()
    dow = idx.dayofweek.to_numpy()
    diaria = 0.35 * np.sin(2 * np.pi * (hora - 6 + fase_h) / 24) + 0.15 * np.sin(4 * np.pi * (hora - 6) / 24)
    semanal = np.where(dow >= 5, -0.08, 0.03)
    ruido = rng.normal(0, 0.05, len(idx))
    y = base_ls * (1 + diaria + semanal + ruido)
    return pd.DataFrame({"ds": idx, "y": np.clip(y, 0, None)})


def main():
    from statsforecast import StatsForecast
    from statsforecast.models import MSTL, AutoETS, SeasonalNaive
    from utilsforecast.evaluation import evaluate
    from utilsforecast.losses import mae, mase, smape

    print("fecha: 2026-12-12")
    print("comando: python 01_statsforecast.py")
    print("python:", sys.version.split()[0], platform.machine())
    for p in ("statsforecast", "utilsforecast", "coreforecast", "statsmodels", "pandas", "numpy", "scipy"):
        print(f"  {p}=={version(p)}")
    print("DATOS SINTÉTICOS DE PRUEBA (semilla", SEMILLA, ") — no son mediciones de ningún operador")

    rng = np.random.default_rng(SEMILLA)
    # organización 1: dos sectores; organización 2: un sector (se ajusta aparte)
    orgs = {
        1: {"org1:sector_A": serie_sintetica(rng, 40.0, 0), "org1:sector_B": serie_sintetica(rng, 12.0, 1)},
        2: {"org2:sector_X": serie_sintetica(rng, 25.0, -1)},
    }
    modelos = [
        SeasonalNaive(season_length=24, alias="SNaive24"),
        SeasonalNaive(season_length=168, alias="SNaive168"),
        AutoETS(season_length=24, alias="AutoETS"),
        MSTL(season_length=[24, 168], alias="MSTL"),
    ]
    nombres = [m.alias for m in modelos]
    for org, series in orgs.items():
        df = pd.concat([s.assign(unique_id=u) for u, s in series.items()], ignore_index=True)[["unique_id", "ds", "y"]]
        sf = StatsForecast(models=modelos, freq="h", n_jobs=1)
        tracemalloc.start()
        t0 = time.perf_counter()
        cv = sf.cross_validation(df=df, h=H, n_windows=N_VENTANAS, step_size=H)
        t_cv = time.perf_counter() - t0
        _, pico = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        corte = cv["cutoff"].min()
        train = df[df["ds"] <= corte]
        ev = evaluate(cv.drop(columns="cutoff").assign(cutoff=cv["cutoff"]), metrics=[mae, smape, partial_mase()],
                      models=nombres, train_df=train)
        res = ev.drop(columns=["cutoff"], errors="ignore").groupby(["unique_id", "metric"]).mean(numeric_only=True)
        print(f"\n== organización {org}: {df['unique_id'].nunique()} series, {len(df)} filas, ids={sorted(df['unique_id'].unique())}")
        print(f"cross_validation h={H} n_windows={N_VENTANAS} step_size={H}: {t_cv:.2f} s; pico tracemalloc {pico/1e6:.1f} MB")
        print(res.round(4).to_string())
        t0 = time.perf_counter()
        fc = sf.forecast(df=df, h=H)
        print(f"forecast h={H} (ajuste completo): {time.perf_counter()-t0:.2f} s; columnas={list(fc.columns)}")
        assert set(fc["unique_id"]) == set(series), "una organización solo pronostica sus propias series"
    # tiempo de un forecast h=24 por modelo, una serie de 2880 h
    df1 = orgs[1]["org1:sector_A"].assign(unique_id="org1:sector_A")[["unique_id", "ds", "y"]]
    for m in modelos:
        t0 = time.perf_counter()
        StatsForecast(models=[m], freq="h", n_jobs=1).forecast(df=df1, h=H)
        print(f"forecast una serie, modelo {m.alias}: {time.perf_counter()-t0:.2f} s")
    print(f"\nmaxrss del proceso: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024:.0f} MB")


def partial_mase():
    from functools import partial

    from utilsforecast.losses import mase

    f = partial(mase, seasonality=168)
    f.__name__ = "mase168"
    return f


if __name__ == "__main__":
    main()
