"""Spike ANA (d): caudal mínimo nocturno (MNF) + CUSUM sobre una serie SINTÉTICA.

Serie horaria de caudal de entrada a un sector (semilla fija), 120 días.
Se inyecta una fuga constante de FUGA_LS a partir de INICIO_FUGA (fecha conocida).
1) MNF por noche = mínimo de las medias horarias entre 02:00 y 05:00 (hora local).
2) CUSUM unilateral superior sobre el MNF estandarizado con la línea base de
   las primeras 28 noches (mediana y MAD): S_t = max(0, S_{t-1} + z_t - k),
   alarma si S_t > h, con k = 0,5 y h = 5 (en desviaciones estándar).
3) CUSUM sobre el residuo horario medición − modelo (el "modelo" es la demanda
   sin fuga con un error propio de ±3 %, como haría el gemelo), estandarizado
   con las primeras 28 días.
Se mide el retraso de detección y las falsas alarmas en una serie de control
sin fuga de 365 días.
"""

import sys
from importlib.metadata import version

import numpy as np
import pandas as pd

SEMILLA = 20261212
INICIO_FUGA = pd.Timestamp("2026-03-15 14:00")
FUGA_LS = 2.0
K, H_CUSUM = 0.5, 5.0
NOCHE = (2, 5)  # [02:00, 05:00)
BASE_NOCHES = 28


def demanda(rng, dias, inicio="2026-01-05"):
    idx = pd.date_range(inicio, periods=dias * 24, freq="h")
    hora = idx.hour.to_numpy()
    diaria = 0.35 * np.sin(2 * np.pi * (hora - 6) / 24) + 0.15 * np.sin(4 * np.pi * (hora - 6) / 24)
    semanal = np.where(idx.dayofweek.to_numpy() >= 5, -0.08, 0.03)
    verdad = 40.0 * (1 + diaria + semanal)
    medida = verdad * (1 + rng.normal(0, 0.04, len(idx)))
    return pd.Series(medida, idx), pd.Series(verdad, idx)


def mnf(serie):
    noche = serie[(serie.index.hour >= NOCHE[0]) & (serie.index.hour < NOCHE[1])]
    return noche.groupby(noche.index.normalize()).min()


def robusto(x):
    med = float(np.median(x))
    sigma = 1.4826 * float(np.median(np.abs(x - med)))
    return med, sigma


def cusum(z, k=K, h=H_CUSUM):
    s, alarmas, tray = 0.0, [], []
    for t, v in z.items():
        s = max(0.0, s + v - k)
        tray.append(s)
        if s > h:
            alarmas.append(t)
            s = 0.0  # se reinicia tras alarmar
    return pd.Series(tray, z.index), alarmas


def main():
    print("fecha: 2026-12-12")
    print("comando: python 04_mnf_cusum.py")
    print("python:", sys.version.split()[0], "| numpy", version("numpy"), "| pandas", version("pandas"))
    print("DATOS SINTÉTICOS DE PRUEBA (semilla", SEMILLA, ") — fuga inyectada de", FUGA_LS, "L/s desde", INICIO_FUGA)
    rng = np.random.default_rng(SEMILLA)
    medida, verdad = demanda(rng, 120)
    medida = medida + np.where(medida.index >= INICIO_FUGA, FUGA_LS, 0.0)

    # 1) MNF + CUSUM
    m = mnf(medida)
    med, sig = robusto(m.iloc[:BASE_NOCHES].to_numpy())
    print(f"\nMNF base (primeras {BASE_NOCHES} noches): mediana {med:.2f} L/s, sigma robusta {sig:.2f} L/s")
    print(f"MNF medio antes de la fuga {m[m.index < INICIO_FUGA.normalize()].mean():.2f} L/s; después {m[m.index > INICIO_FUGA.normalize()].mean():.2f} L/s")
    tray, alarmas = cusum((m - med) / sig)
    antes = [a for a in alarmas if a < INICIO_FUGA]
    despues = [a for a in alarmas if a >= INICIO_FUGA]
    print(f"CUSUM MNF (k={K}, h={H_CUSUM}): falsas alarmas antes de la fuga = {len(antes)}")
    if despues:
        retraso = despues[0] - INICIO_FUGA
        print(f"  primera alarma tras la fuga: noche del {despues[0].date()} (retraso {retraso}, {retraso.total_seconds()/86400:.1f} días)")

    # 3) residuo horario medición − modelo
    modelo = verdad * (1 + rng.normal(0, 0.03, len(verdad)))  # error propio del modelo
    r = medida - modelo
    base = r[r.index < r.index[0] + pd.Timedelta(days=BASE_NOCHES)]
    mu, sd = robusto(base.to_numpy())
    # se agrega por día (media diaria del residuo) para no alarmar por ruido horario
    rd = r.groupby(r.index.normalize()).mean()
    bd = rd.iloc[:BASE_NOCHES]
    mu_d, sd_d = robusto(bd.to_numpy())
    print(f"\nresiduo horario base: media {mu:.2f} L/s, sigma {sd:.2f}; residuo diario base: media {mu_d:.2f}, sigma {sd_d:.2f}")
    tray_r, al_r = cusum((rd - mu_d) / sd_d)
    antes_r = [a for a in al_r if a < INICIO_FUGA.normalize()]
    desp_r = [a for a in al_r if a >= INICIO_FUGA.normalize()]
    print(f"CUSUM residuo diario (k={K}, h={H_CUSUM}): falsas alarmas antes = {len(antes_r)}")
    if desp_r:
        print(f"  primera alarma tras la fuga: {desp_r[0].date()} (retraso {(desp_r[0] + pd.Timedelta(hours=23) - INICIO_FUGA)} hasta el cierre del día)")

    # control sin fuga: tasa de falsas alarmas
    rng2 = np.random.default_rng(SEMILLA + 1)
    ctrl, _ = demanda(rng2, 365)
    mc = mnf(ctrl)
    medc, sigc = robusto(mc.iloc[:BASE_NOCHES].to_numpy())
    _, alc = cusum((mc - medc) / sigc)
    print(f"\ncontrol sin fuga, 365 noches: {len(alc)} falsas alarmas del CUSUM MNF ({len(alc)/365*30:.2f} por mes)")
    for f in (1.0, 0.5):
        rng3 = np.random.default_rng(SEMILLA + 2)
        s, v = demanda(rng3, 120)
        s = s + np.where(s.index >= INICIO_FUGA, f, 0.0)
        mm = mnf(s)
        a, b = robusto(mm.iloc[:BASE_NOCHES].to_numpy())
        _, al = cusum((mm - a) / b)
        d = [x for x in al if x >= INICIO_FUGA.normalize()]
        print(f"fuga de {f} L/s: sigma MNF {b:.2f}; primera alarma {d[0].date() if d else 'ninguna en la ventana'};"
              f" falsas antes {len([x for x in al if x < INICIO_FUGA.normalize()])}")


if __name__ == "__main__":
    main()
