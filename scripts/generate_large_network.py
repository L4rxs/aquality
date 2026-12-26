# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Large synthetic network for timing (step 0 of F27).

It imitates the shape of the user's demo network ``cerete_demo_v10``, which is not in the
repository (ODbL): about 5,000 nodes in EPSG:9377 over Cereté, pipes split by isolation
valves modelled as links (each valve adds a node), five sectors declared in ``[TAGS]``
(``Z1``…``Z5``), a reservoir, a tank, an hourly pattern and a 5 min hydraulic step. It is
our own, deterministic work (fixed seed): it holds no real data.

Usage::

    PYTHONPATH=src:. python -m scripts.generate_large_network --nodos 5000 --salida /tmp/red_5000.inp
"""

from __future__ import annotations

import argparse
import math
import random
from pathlib import Path

from pyproj import Transformer

CENTER_LONLAT = (-75.7924, 8.8842)  # Cereté
STEP_M = 60.0


def generate(target_nodes: int = 5000, seed: int = 27, hydraulic_step: str = "0:05") -> str:
    """``.inp`` text of a mesh-tree network with valves in series (≈ 41 % base nodes, 59 % from valves)."""
    rnd = random.Random(seed)
    a_9377 = Transformer.from_crs(4326, 9377, always_xy=True)
    cx, cy = a_9377.transform(*CENTER_LONLAT)
    # Proportions of the user's network: 4,981 nodes, 2,753 pipes, 2,918 valves.
    base = max(16, int(target_nodes * 2063 / 4981))
    side = max(4, int(math.sqrt(base)))
    rows = max(4, base // side)
    coords: dict[str, tuple[float, float]] = {}
    for f in range(rows):
        for c in range(side):
            coords[f"J{f}_{c}"] = (cx + (c - side / 2) * STEP_M, cy + (f - rows / 2) * STEP_M)
    # Spanning tree (every horizontal of row 0 and the verticals) plus random loops
    edges: list[tuple[str, str]] = []
    for f in range(rows):
        for c in range(side):
            if c + 1 < side and (f == 0 or rnd.random() < 0.35):
                edges.append((f"J{f}_{c}", f"J{f}_{c + 1}"))
            if f + 1 < rows:
                edges.append((f"J{f}_{c}", f"J{f + 1}_{c}"))
    target_valves = int(target_nodes * 2918 / 4981)
    valve_prob = min(1.0, target_valves / max(1, len(edges)))
    junctions: list[str] = []
    pipes: list[str] = []
    valves: list[str] = []
    tags: list[str] = []
    for n, (x, y) in coords.items():
        elev = 12.0 + 3.0 * math.sin(x / 900.0) + 2.0 * math.cos(y / 700.0)
        junctions.append(f" {n}\t{elev:.2f}\t{rnd.uniform(0.02, 0.12):.4f}\tP1")
        zone = 1 + min(4, int((x - (cx - side / 2 * STEP_M)) / (side * STEP_M) * 5))
        tags.append(f"NODE\t{n}\tZ{zone}")
    vcount = 0
    for i, (a, b) in enumerate(edges):
        diam = rnd.choice([75, 100, 150]) if i % 9 else rnd.choice([200, 250, 300])
        length = STEP_M
        if rnd.random() < valve_prob:
            vcount += 1
            vn = f"VN{vcount:05d}"
            xa, already = coords[a]
            xb, yb = coords[b]
            coords[vn] = (xa + (xb - xa) * 0.1, already + (yb - already) * 0.1)
            elev = 12.0 + 3.0 * math.sin(coords[vn][0] / 900.0) + 2.0 * math.cos(coords[vn][1] / 700.0)
            junctions.append(f" {vn}\t{elev:.2f}\t0\t")
            valves.append(f" VA{vcount:05d}\t{a}\t{vn}\t{diam}\tTCV\t0\t0")
            pipes.append(f" P{i + 1:05d}\t{vn}\t{b}\t{length * 0.9:.1f}\t{diam}\t130\t0\tOpen")
        else:
            pipes.append(f" P{i + 1:05d}\t{a}\t{b}\t{length:.1f}\t{diam}\t130\t0\tOpen")
    # Reservoir and tank at the ends, joined by trunk mains
    rx, ry = cx - (side / 2 + 3) * STEP_M, cy
    tx, ty = cx + (side / 2 + 3) * STEP_M, cy
    coords["EMB1"] = (rx, ry)
    coords["TQ1"] = (tx, ty)
    mean_value = rows // 2
    pipes.append(f" PT1\tEMB1\tJ{mean_value}_0\t300\t400\t130\t0\tOpen")
    pipes.append(f" PT2\tTQ1\tJ{mean_value}_{side - 1}\t300\t300\t130\t0\tOpen")
    pattern = " ".join(
        f"{v:.2f}"
        for v in (0.5, 0.45, 0.4, 0.4, 0.5, 0.8, 1.2, 1.5, 1.4, 1.2, 1.1, 1.1)
        + (1.2, 1.1, 1.0, 1.0, 1.1, 1.3, 1.5, 1.4, 1.2, 0.9, 0.7, 0.6)
    )
    lines = [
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
        f" P1\t{pattern}",
        "",
        "[TIMES]",
        " Duration\t24:00",
        f" Hydraulic Timestep\t{hydraulic_step}",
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
    return "\n".join(lines)


def main() -> None:
    """Writes the network to ``--salida``."""
    p = argparse.ArgumentParser(description="Red sintética grande para medir tiempos (paso 0 de F27).")
    p.add_argument("--nodos", type=int, default=5000)
    p.add_argument("--paso", default="0:05", help="Paso hidráulico (h:mm)")
    p.add_argument("--salida", type=Path, required=True)
    a = p.parse_args()
    a.salida.write_text(generate(a.nodos, hydraulic_step=a.paso), encoding="utf-8")


if __name__ == "__main__":
    main()
