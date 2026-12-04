# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Compara los resultados de simulación antes y después de cambiar versiones (F26).

Simula cada red con el mismo camino que la plataforma (lector único de F25 y
``epanet.simulator.correr_epanet``) y la edad del agua activada, y guarda
presiones, caudales y edad por elemento y por paso de reporte.

1. Antes del cambio (imágenes y dependencias viejas)::

       python scripts/comparar_simulaciones.py capturar /ruta/antes

2. Después del cambio::

       python scripts/comparar_simulaciones.py capturar /ruta/despues
       python scripts/comparar_simulaciones.py comparar /ruta/antes /ruta/despues

Redes: las 5 de ``epanet/modelos/*/red_activa.inp`` (demostración y piloto),
los 13 casos sintéticos de ``tests/corpus/sinteticos`` y las 28 públicas de
``tests/corpus/descargas`` (``python tests/corpus/descargar.py``).

**Tolerancia** (``TOLERANCIAS``): un valor coincide si
``|después − antes| ≤ atol + rtol·|antes|``, con ``rtol = 1e-6`` y

- presión: ``atol = 0,001 m`` (1 mm de columna de agua);
- caudal: ``atol = 0,001 L/s``;
- edad del agua: ``atol = 0,001 h`` (3,6 s).

Son tolerancias de redondeo: EPANET 2.2 es la misma biblioteca en C (la trae
WNTR) y es determinista; una diferencia mayor indica un cambio de
comportamiento que hay que explicar. Una red que EPANET detiene (p. ej.
``UNBALANCED STOP``) debe detenerse igual antes y después.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import platform
import sys
import tempfile
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
TOLERANCIAS: dict[str, dict[str, float]] = {
    "presion_m": {"atol": 1e-3, "rtol": 1e-6},
    "caudal_lps": {"atol": 1e-3, "rtol": 1e-6},
    "edad_h": {"atol": 1e-3, "rtol": 1e-6},
}
MAX_HORAS = 72

logger = logging.getLogger("comparar_simulaciones")


def redes() -> dict[str, Path]:
    """Nombre → ruta de cada red disponible."""
    out: dict[str, Path] = {}
    for p in sorted((RAIZ / "epanet" / "modelos").glob("*/red_activa.inp")):
        out[f"modelos/{p.parent.name}"] = p
    for carpeta in ("sinteticos", "descargas"):
        for p in sorted((RAIZ / "tests" / "corpus" / carpeta).glob("*.inp")):
            out[f"{carpeta}/{p.stem}"] = p
    return out


def simular(ruta: Path) -> dict[str, Any]:
    """Resultados de una red (o el error de EPANET si se detiene)."""
    from api.services.ingesta.lector import ErrorLectura, leer_inp
    from epanet.simulator import correr_epanet

    try:
        leido = leer_inp(ruta.read_bytes())
    except ErrorLectura as exc:
        return {"error": f"lectura: {exc}"}
    wn = leido.wn
    if wn.options.time.duration > MAX_HORAS * 3600:
        wn.options.time.duration = MAX_HORAS * 3600
    wn.options.quality.parameter = "AGE"
    with tempfile.TemporaryDirectory(prefix="aq_cmp_") as d:
        try:
            r, sin_convergencia = correr_epanet(wn, d)
        except Exception as exc:  # noqa: BLE001 - se compara el motivo, no se oculta
            return {"error": f"simulación: {str(exc).splitlines()[0]}"}
    return {
        "presion_m": r.node["pressure"],
        "caudal_lps": r.link["flowrate"] * 1000.0,
        "edad_h": r.node["quality"] / 3600.0,
        "sin_convergencia": sin_convergencia,
    }


def capturar(destino: Path) -> None:
    """Simula todas las redes y guarda los resultados en ``destino``."""
    import numpy as np
    import pandas as pd
    import wntr

    destino.mkdir(parents=True, exist_ok=True)
    resumen: dict[str, Any] = {
        "python": platform.python_version(),
        "wntr": wntr.__version__,
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "redes": {},
    }
    for nombre, ruta in redes().items():
        res = simular(ruta)
        archivo = destino / (nombre.replace("/", "__") + ".npz")
        if "error" in res:
            resumen["redes"][nombre] = {"error": res["error"]}
        else:
            datos: dict[str, Any] = {}
            for k in TOLERANCIAS:
                df = res[k]
                datos[f"{k}__valores"] = df.to_numpy(dtype="float64")
                datos[f"{k}__filas"] = np.asarray(df.index, dtype="float64")
                datos[f"{k}__columnas"] = np.asarray([str(c) for c in df.columns])
            np.savez_compressed(archivo, **datos)
            resumen["redes"][nombre] = {
                "pasos": int(res["presion_m"].shape[0]),
                "nudos": int(res["presion_m"].shape[1]),
                "enlaces": int(res["caudal_lps"].shape[1]),
                "sin_convergencia": len(res["sin_convergencia"]),
            }
        print(f"{nombre}: {resumen['redes'][nombre]}")
    (destino / "resumen.json").write_text(json.dumps(resumen, indent=2, ensure_ascii=False))


def comparar(antes: Path, despues: Path) -> int:
    """Compara dos capturas; devuelve 0 si todo coincide dentro de la tolerancia."""
    import numpy as np

    ra = json.loads((antes / "resumen.json").read_text())
    rd = json.loads((despues / "resumen.json").read_text())
    print(f"Antes:   Python {ra['python']}, WNTR {ra['wntr']}, pandas {ra['pandas']}, NumPy {ra['numpy']}")
    print(f"Después: Python {rd['python']}, WNTR {rd['wntr']}, pandas {rd['pandas']}, NumPy {rd['numpy']}")
    fallas = 0
    maximos = {k: 0.0 for k in TOLERANCIAS}
    for nombre, info in ra["redes"].items():
        otra = rd["redes"].get(nombre)
        if otra is None:
            print(f"FALTA   {nombre}: no está en la captura de después")
            fallas += 1
            continue
        if "error" in info or "error" in otra:
            igual = info.get("error") == otra.get("error")
            print(f"{'OK' if igual else 'DIFIERE'}      {nombre}: {info.get('error')} | {otra.get('error')}")
            fallas += 0 if igual else 1
            continue
        archivo = nombre.replace("/", "__") + ".npz"
        a, d = np.load(antes / archivo), np.load(despues / archivo)
        linea = []
        ok = True
        for k, tol in TOLERANCIAS.items():
            if not (
                np.array_equal(a[f"{k}__columnas"], d[f"{k}__columnas"])
                and np.array_equal(a[f"{k}__filas"], d[f"{k}__filas"])
            ):
                ok = False
                linea.append(f"{k}: elementos o pasos distintos")
                continue
            va, vd = a[f"{k}__valores"], d[f"{k}__valores"]
            dif = np.abs(vd - va)
            dif = np.where(np.isnan(va) & np.isnan(vd), 0.0, dif)
            limite = tol["atol"] + tol["rtol"] * np.abs(va)
            peor = float(np.nanmax(dif)) if dif.size else 0.0
            maximos[k] = max(maximos[k], peor)
            if not bool(np.all(dif <= limite)):
                ok = False
            linea.append(f"{k} máx {peor:.2e}")
        print(f"{'OK' if ok else 'DIFIERE'}      {nombre}: " + ", ".join(linea))
        fallas += 0 if ok else 1
    print(
        f"\n{len(ra['redes']) - fallas} de {len(ra['redes'])} redes coinciden. Diferencia máxima: "
        + ", ".join(f"{k} {v:.2e}" for k, v in maximos.items())
    )
    return 1 if fallas else 0


def main() -> int:
    """Punto de entrada de la línea de comandos."""
    logging.basicConfig(level=logging.ERROR)
    # El simulador importa la configuración de la plataforma, que exige una URL
    # de base de datos; aquí no se conecta a ninguna.
    os.environ.setdefault("DATABASE_URL", "postgresql://sin-base@localhost/sin-base")
    sys.path[:0] = [str(RAIZ / "src"), str(RAIZ)]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    c = sub.add_parser("capturar", help="simula todas las redes y guarda los resultados")
    c.add_argument("destino", type=Path)
    k = sub.add_parser("comparar", help="compara dos capturas con la tolerancia documentada")
    k.add_argument("antes", type=Path)
    k.add_argument("despues", type=Path)
    args = ap.parse_args()
    if args.orden == "capturar":
        capturar(args.destino)
        return 0
    return comparar(args.antes, args.despues)


if __name__ == "__main__":
    raise SystemExit(main())
