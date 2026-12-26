# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Compares the simulation results before and after changing versions (F26).

It simulates each network along the same path as the platform (the single F25 reader and
``epanet.simulator.run_epanet``) with water age on, and stores pressures, flows and
age per element and per report step.

1. Before the change (old images and dependencies)::

       python scripts/compare_simulations.py capturar /ruta/antes

2. After the change::

       python scripts/compare_simulations.py capturar /ruta/despues
       python scripts/compare_simulations.py comparar /ruta/antes /ruta/despues

Networks: the 5 of ``epanet/modelos/*/red_activa.inp`` (demo and pilot), the 13
synthetic cases of ``tests/corpus/sinteticos`` and the 28 public ones of
``tests/corpus/descargas`` (``python tests/corpus/descargar.py``).

**Tolerance** (``TOLERANCES``): a value matches if
``|after − before| ≤ atol + rtol·|before|``, with ``rtol = 1e-6`` and

- pressure: ``atol = 0.001 m`` (1 mm of water column);
- flow: ``atol = 0.001 L/s``;
- water age: ``atol = 0.001 h`` (3.6 s).

They are rounding tolerances: EPANET 2.2 is the same C library (shipped by WNTR) and
deterministic; a larger difference shows a change of behaviour that must be explained. A
network that EPANET halts (e.g. ``UNBALANCED STOP``) must halt the same way before and
after.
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

ROOT = Path(__file__).resolve().parent.parent
TOLERANCES: dict[str, dict[str, float]] = {
    "presion_m": {"atol": 1e-3, "rtol": 1e-6},
    "caudal_lps": {"atol": 1e-3, "rtol": 1e-6},
    "edad_h": {"atol": 1e-3, "rtol": 1e-6},
}
MAX_HOURS = 72

logger = logging.getLogger("comparar_simulaciones")


def networks() -> dict[str, Path]:
    """Name → path of each available network."""
    out: dict[str, Path] = {}
    for p in sorted((ROOT / "epanet" / "modelos").glob("*/red_activa.inp")):
        out[f"modelos/{p.parent.name}"] = p
    for folder in ("sinteticos", "descargas"):
        for p in sorted((ROOT / "tests" / "corpus" / folder).glob("*.inp")):
            out[f"{folder}/{p.stem}"] = p
    return out


def simulate(path: Path) -> dict[str, Any]:
    """Results of a network (or the EPANET error if it halts)."""
    from api.services.ingestion.reader import ReadError, read_inp
    from epanet.simulator import run_epanet

    try:
        parsed = read_inp(path.read_bytes())
    except ReadError as exc:
        return {"error": f"lectura: {exc}"}
    wn = parsed.wn
    if wn.options.time.duration > MAX_HOURS * 3600:
        wn.options.time.duration = MAX_HOURS * 3600
    wn.options.quality.parameter = "AGE"
    with tempfile.TemporaryDirectory(prefix="aq_cmp_") as d:
        try:
            r, not_converged = run_epanet(wn, d)
        except Exception as exc:  # noqa: BLE001 - the reason is compared, not hidden
            return {"error": f"simulación: {str(exc).splitlines()[0]}"}
    return {
        "presion_m": r.node["pressure"],
        "caudal_lps": r.link["flowrate"] * 1000.0,
        "edad_h": r.node["quality"] / 3600.0,
        "sin_convergencia": not_converged,
    }


def capture(destination: Path) -> None:
    """Simulates every network and stores the results in ``target``."""
    import numpy as np
    import pandas as pd
    import wntr

    destination.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {
        "python": platform.python_version(),
        "wntr": wntr.__version__,
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "redes": {},
    }
    for name, path in networks().items():
        res = simulate(path)
        file = destination / (name.replace("/", "__") + ".npz")
        if "error" in res:
            summary["redes"][name] = {"error": res["error"]}
        else:
            data: dict[str, Any] = {}
            for k in TOLERANCES:
                df = res[k]
                data[f"{k}__valores"] = df.to_numpy(dtype="float64")
                data[f"{k}__filas"] = np.asarray(df.index, dtype="float64")
                data[f"{k}__columnas"] = np.asarray([str(c) for c in df.columns])
            np.savez_compressed(file, **data)
            summary["redes"][name] = {
                "pasos": int(res["presion_m"].shape[0]),
                "nudos": int(res["presion_m"].shape[1]),
                "enlaces": int(res["caudal_lps"].shape[1]),
                "sin_convergencia": len(res["sin_convergencia"]),
            }
        print(f"{name}: {summary['redes'][name]}")
    (destination / "resumen.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))


def compare(before: Path, after: Path) -> int:
    """Compares two captures; returns 0 if everything matches within the tolerance."""
    import numpy as np

    ra = json.loads((before / "resumen.json").read_text())
    rd = json.loads((after / "resumen.json").read_text())
    print(f"Antes:   Python {ra['python']}, WNTR {ra['wntr']}, pandas {ra['pandas']}, NumPy {ra['numpy']}")
    print(f"Después: Python {rd['python']}, WNTR {rd['wntr']}, pandas {rd['pandas']}, NumPy {rd['numpy']}")
    failures = 0
    maximums = {k: 0.0 for k in TOLERANCES}
    for name, info in ra["redes"].items():
        other = rd["redes"].get(name)
        if other is None:
            print(f"FALTA   {name}: no está en la captura de después")
            failures += 1
            continue
        if "error" in info or "error" in other:
            equal = info.get("error") == other.get("error")
            print(f"{'OK' if equal else 'DIFIERE'}      {name}: {info.get('error')} | {other.get('error')}")
            failures += 0 if equal else 1
            continue
        file = name.replace("/", "__") + ".npz"
        a, d = np.load(before / file), np.load(after / file)
        line = []
        ok = True
        for k, tol in TOLERANCES.items():
            if not (
                np.array_equal(a[f"{k}__columnas"], d[f"{k}__columnas"])
                and np.array_equal(a[f"{k}__filas"], d[f"{k}__filas"])
            ):
                ok = False
                line.append(f"{k}: elementos o pasos distintos")
                continue
            goes, vd = a[f"{k}__valores"], d[f"{k}__valores"]
            diff = np.abs(vd - goes)
            diff = np.where(np.isnan(goes) & np.isnan(vd), 0.0, diff)
            limit = tol["atol"] + tol["rtol"] * np.abs(goes)
            worst = float(np.nanmax(diff)) if diff.size else 0.0
            maximums[k] = max(maximums[k], worst)
            if not bool(np.all(diff <= limit)):
                ok = False
            line.append(f"{k} máx {worst:.2e}")
        print(f"{'OK' if ok else 'DIFIERE'}      {name}: " + ", ".join(line))
        failures += 0 if ok else 1
    print(
        f"\n{len(ra['redes']) - failures} de {len(ra['redes'])} redes coinciden. Diferencia máxima: "
        + ", ".join(f"{k} {v:.2e}" for k, v in maximums.items())
    )
    return 1 if failures else 0


def main() -> int:
    """Command line entry point."""
    logging.basicConfig(level=logging.ERROR)
    # The simulator imports the platform configuration, which requires a database URL; it does not connect to any here.
    os.environ.setdefault("DATABASE_URL", "postgresql://sin-base@localhost/sin-base")
    sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
    ap = argparse.ArgumentParser(
        description="Compara los resultados de simulación antes y después de cambiar versiones (F26)."
    )
    sub = ap.add_subparsers(dest="orden", required=True)
    c = sub.add_parser("capturar", help="simula todas las redes y guarda los resultados")
    c.add_argument("destino", type=Path)
    k = sub.add_parser("comparar", help="compara dos capturas con la tolerancia documentada")
    k.add_argument("antes", type=Path)
    k.add_argument("despues", type=Path)
    args = ap.parse_args()
    if args.orden == "capturar":
        capture(args.destino)
        return 0
    return compare(args.antes, args.despues)


if __name__ == "__main__":
    raise SystemExit(main())
