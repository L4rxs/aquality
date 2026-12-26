# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Red sintética grande para medir tiempos (paso 0 de F27).

Imita la forma de la red de demostración ``cerete_demo_v10`` del usuario, que
no está en el repositorio (ODbL): unos 5.000 nodos en EPSG:9377 sobre
Cereté, tuberías cortadas por válvulas de aislamiento modeladas como enlaces
(cada válvula agrega un nudo), cinco sectores declarados en ``[TAGS]``
(``Z1``…``Z5``), un embalse, un tanque, patrón horario y paso hidráulico de
5 min. Es obra propia y determinista (semilla fija): no contiene datos reales.

Uso::

    PYTHONPATH=src:. python -m scripts.generar_red_grande --nodos 5000 --salida /tmp/red_5000.inp
"""

from __future__ import annotations

import argparse
import math
import random
from pathlib import Path

from pyproj import Transformer

CENTRO_LONLAT = (-75.7924, 8.8842)  # Cereté
PASO_M = 60.0


def generar(nodos_objetivo: int = 5000, semilla: int = 27, paso_hidraulico: str = "0:05") -> str:
    """Texto ``.inp`` de una red malla-árbol con válvulas en serie (≈ 41 % de nudos base, 59 % de válvulas)."""
    rnd = random.Random(semilla)
    a_9377 = Transformer.from_crs(4326, 9377, always_xy=True)
    cx, cy = a_9377.transform(*CENTRO_LONLAT)
    # Proporciones de la red del usuario: 4.981 nodos, 2.753 tuberías, 2.918 válvulas.
    base = max(16, int(nodos_objetivo * 2063 / 4981))
    lado = max(4, int(math.sqrt(base)))
    filas = max(4, base // lado)
    coords: dict[str, tuple[float, float]] = {}
    for f in range(filas):
        for c in range(lado):
            coords[f"J{f}_{c}"] = (cx + (c - lado / 2) * PASO_M, cy + (f - filas / 2) * PASO_M)
    # Árbol de expansión (todas las horizontales de la fila 0 y las verticales) más lazos aleatorios
    aristas: list[tuple[str, str]] = []
    for f in range(filas):
        for c in range(lado):
            if c + 1 < lado and (f == 0 or rnd.random() < 0.35):
                aristas.append((f"J{f}_{c}", f"J{f}_{c + 1}"))
            if f + 1 < filas:
                aristas.append((f"J{f}_{c}", f"J{f + 1}_{c}"))
    valvulas_objetivo = int(nodos_objetivo * 2918 / 4981)
    prob_valvula = min(1.0, valvulas_objetivo / max(1, len(aristas)))
    junctions: list[str] = []
    pipes: list[str] = []
    valves: list[str] = []
    tags: list[str] = []
    for n, (x, y) in coords.items():
        elev = 12.0 + 3.0 * math.sin(x / 900.0) + 2.0 * math.cos(y / 700.0)
        junctions.append(f" {n}\t{elev:.2f}\t{rnd.uniform(0.02, 0.12):.4f}\tP1")
        zona = 1 + min(4, int((x - (cx - lado / 2 * PASO_M)) / (lado * PASO_M) * 5))
        tags.append(f"NODE\t{n}\tZ{zona}")
    vcount = 0
    for i, (a, b) in enumerate(aristas):
        diam = rnd.choice([75, 100, 150]) if i % 9 else rnd.choice([200, 250, 300])
        largo = PASO_M
        if rnd.random() < prob_valvula:
            vcount += 1
            vn = f"VN{vcount:05d}"
            xa, ya = coords[a]
            xb, yb = coords[b]
            coords[vn] = (xa + (xb - xa) * 0.1, ya + (yb - ya) * 0.1)
            elev = 12.0 + 3.0 * math.sin(coords[vn][0] / 900.0) + 2.0 * math.cos(coords[vn][1] / 700.0)
            junctions.append(f" {vn}\t{elev:.2f}\t0\t")
            valves.append(f" VA{vcount:05d}\t{a}\t{vn}\t{diam}\tTCV\t0\t0")
            pipes.append(f" P{i + 1:05d}\t{vn}\t{b}\t{largo * 0.9:.1f}\t{diam}\t130\t0\tOpen")
        else:
            pipes.append(f" P{i + 1:05d}\t{a}\t{b}\t{largo:.1f}\t{diam}\t130\t0\tOpen")
    # Embalse y tanque en los extremos, unidos por tuberías troncales
    rx, ry = cx - (lado / 2 + 3) * PASO_M, cy
    tx, ty = cx + (lado / 2 + 3) * PASO_M, cy
    coords["EMB1"] = (rx, ry)
    coords["TQ1"] = (tx, ty)
    medio = filas // 2
    pipes.append(f" PT1\tEMB1\tJ{medio}_0\t300\t400\t130\t0\tOpen")
    pipes.append(f" PT2\tTQ1\tJ{medio}_{lado - 1}\t300\t300\t130\t0\tOpen")
    patron = " ".join(
        f"{v:.2f}"
        for v in (0.5, 0.45, 0.4, 0.4, 0.5, 0.8, 1.2, 1.5, 1.4, 1.2, 1.1, 1.1)
        + (1.2, 1.1, 1.0, 1.0, 1.1, 1.3, 1.5, 1.4, 1.2, 0.9, 0.7, 0.6)
    )
    lineas = [
        "[TITLE]",
        f"Red sintética grande de demostración ({len(coords)} nodos) — generada por Aquality para medir tiempos",
        "",
        "[JUNCTIONS]",
        ";ID\tElev\tDemand\tPattern",
        *junctions,
        "",
        "[RESERVOIRS]",
        " EMB1\t42",
        "",
        "[TANKS]",
        " TQ1\t30\t4\t2\t8\t20\t0",
        "",
        "[PIPES]",
        *pipes,
        "",
        "[VALVES]",
        *valves,
        "",
        "[TAGS]",
        *tags,
        "",
        "[PATTERNS]",
        f" P1\t{patron}",
        "",
        "[TIMES]",
        " Duration\t24:00",
        f" Hydraulic Timestep\t{paso_hidraulico}",
        " Pattern Timestep\t1:00",
        " Report Timestep\t1:00",
        "",
        "[OPTIONS]",
        " Units\tLPS",
        " Headloss\tH-W",
        " Unbalanced\tContinue 10",
        "",
        "[COORDINATES]",
        *(f" {n}\t{x:.3f}\t{y:.3f}" for n, (x, y) in coords.items()),
        "",
        "[END]",
        "",
    ]
    return "\n".join(lineas)


def main() -> None:
    """Escribe la red en ``--salida``."""
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--nodos", type=int, default=5000)
    p.add_argument("--paso", default="0:05", help="Paso hidráulico (h:mm)")
    p.add_argument("--salida", type=Path, required=True)
    a = p.parse_args()
    a.salida.write_text(generar(a.nodos, paso_hidraulico=a.paso), encoding="utf-8")


if __name__ == "__main__":
    main()
