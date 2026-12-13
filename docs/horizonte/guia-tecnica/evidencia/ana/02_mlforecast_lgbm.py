"""Spike ANA (b): mlforecast + LightGBM con variable exógena de festivo SINTÉTICO.

Misma familia de serie que 01 (semilla fija), con días festivos sintéticos en
que la demanda baja un 20 %. Uno de los festivos cae dentro del periodo
reservado. Se compara LightGBM con y sin la variable `festivo`, y la línea
base SeasonalNaive(168) en las mismas ventanas.
También se comprueba `holidays.country_holidays("CO")` (festivos reales de
Colombia) solo para mostrar la API; la serie usa festivos sintéticos.
"""

import resource
import sys
import time
from importlib.metadata import version

import numpy as np
import pandas as pd

SEMILLA = 20261212
DIAS = 120
H = 24
N_VENTANAS = 7
FESTIVOS = pd.to_datetime(["2026-01-12", "2026-02-16", "2026-03-23", "2026-04-02", "2026-04-03", "2026-04-29"])


def serie(rng, base_ls, inicio="2026-01-05"):
    idx = pd.date_range(inicio, periods=DIAS * 24, freq="h")
    hora = idx.hour.to_numpy()
    dow = idx.dayofweek.to_numpy()
    festivo = idx.normalize().isin(FESTIVOS).astype(int)
    diaria = 0.35 * np.sin(2 * np.pi * (hora - 6) / 24) + 0.15 * np.sin(4 * np.pi * (hora - 6) / 24)
    semanal = np.where(dow >= 5, -0.08, 0.03)
    y = base_ls * (1 + diaria + semanal - 0.20 * festivo + rng.normal(0, 0.05, len(idx)))
    return pd.DataFrame({"ds": idx, "y": np.clip(y, 0, None), "festivo": festivo})


def main():
    import holidays
    import lightgbm as lgb
    from mlforecast import MLForecast
    from mlforecast.lag_transforms import RollingMean
    from utilsforecast.losses import mae, smape

    print("fecha: 2026-12-12")
    print("comando: python 02_mlforecast_lgbm.py")
    print("python:", sys.version.split()[0])
    for p in ("mlforecast", "lightgbm", "utilsforecast", "coreforecast", "scikit-learn", "holidays", "pandas", "numpy"):
        print(f"  {p}=={version(p)}")
    print("DATOS SINTÉTICOS DE PRUEBA (semilla", SEMILLA, ") — festivos sintéticos:", [d.date().isoformat() for d in FESTIVOS])
    co = holidays.country_holidays("CO", years=2026)
    print(f"holidays.country_holidays('CO', years=2026): {len(co)} festivos; primeros 3:",
          [(d.isoformat(), n) for d, n in sorted(co.items())[:3]])

    rng = np.random.default_rng(SEMILLA)
    df = serie(rng, 40.0).assign(unique_id="org1:sector_A")[["unique_id", "ds", "y", "festivo"]]
    print("filas:", len(df), "festivo en el periodo reservado:",
          int(df[df["ds"] > df["ds"].max() - pd.Timedelta(hours=H * N_VENTANAS)]["festivo"].max()))

    params = dict(n_estimators=300, learning_rate=0.05, num_leaves=31, verbosity=-1, random_state=SEMILLA, n_jobs=1)

    def armar():
        return MLForecast(
            models={"LGBM": lgb.LGBMRegressor(**params)},
            freq="h",
            lags=[24, 48, 168],
            lag_transforms={24: [RollingMean(window_size=24)]},
            date_features=["hour", "dayofweek"],
        )

    resultados = {}
    for nombre, datos in (("LGBM_con_festivo", df), ("LGBM_sin_festivo", df.drop(columns="festivo"))):
        t0 = time.perf_counter()
        cv = armar().cross_validation(df=datos, n_windows=N_VENTANAS, h=H, step_size=H, static_features=[])
        t = time.perf_counter() - t0
        cv = cv.rename(columns={"LGBM": nombre})
        resultados[nombre] = cv
        print(f"{nombre}: cross_validation {t:.2f} s")

    base = resultados["LGBM_con_festivo"][["unique_id", "ds", "cutoff", "y", "LGBM_con_festivo"]].merge(
        resultados["LGBM_sin_festivo"][["unique_id", "ds", "cutoff", "LGBM_sin_festivo"]], on=["unique_id", "ds", "cutoff"])
    # línea base: el mismo valor una semana antes
    hist = df.set_index("ds")["y"]
    base["SNaive168"] = base["ds"].map(lambda t: hist.get(t - pd.Timedelta(hours=168)))
    modelos = ["SNaive168", "LGBM_sin_festivo", "LGBM_con_festivo"]
    print("\nMAE y sMAPE (utilsforecast.losses, sMAPE en escala 0–1) sobre 7 ventanas de 24 h:")
    m = mae(base, models=modelos).drop(columns=["cutoff"]).groupby("unique_id").mean()
    s = smape(base, models=modelos).drop(columns=["cutoff"]).groupby("unique_id").mean()
    print(pd.concat({"mae": m, "smape": s}).round(4).to_string())
    dia_f = base[base["ds"].dt.normalize().isin(FESTIVOS)]
    if len(dia_f):
        print("\nSolo las horas del festivo del periodo reservado:")
        print(mae(dia_f, models=modelos).drop(columns=["cutoff"]).groupby("unique_id").mean().round(4).to_string())

    # pronóstico de producción: el futuro de la variable exógena va en X_df
    mlf = armar()
    t0 = time.perf_counter()
    mlf.fit(df, static_features=[])
    futuro = pd.DataFrame({"unique_id": "org1:sector_A",
                           "ds": pd.date_range(df["ds"].max() + pd.Timedelta(hours=1), periods=H, freq="h")})
    futuro["festivo"] = futuro["ds"].dt.normalize().isin(FESTIVOS).astype(int)
    pred = mlf.predict(h=H, X_df=futuro)
    print(f"\nfit + predict h={H} con X_df: {time.perf_counter()-t0:.2f} s; columnas={list(pred.columns)}")
    print(f"maxrss del proceso: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024:.0f} MB")


if __name__ == "__main__":
    main()
