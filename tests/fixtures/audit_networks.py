"""
Generators of .inp networks for the audit tests (Week 3).

Coordinates in EPSG:9377 (MAGNA-SIRGAS Origen Nacional, metres) around Cereté; the declared
lengths match the drawing (including the curved stretch with [VERTICES]), so the cleaning
reports no inconsistencies.
"""

import math

X0, Y0 = 4691050.0, 2541076.0  # ≈ (-75.8100, 8.8860) in EPSG:4326
PATTERN = "0.6 0.5 0.5 0.6 0.8 1.2 1.6 1.4 1.1 1.0 1.0 1.1 1.2 1.1 1.0 0.9 0.9 1.1 1.4 1.5 1.2 0.9 0.7 0.6"


def network_9377(
    reservoir_head=45.0,
    extra_demand_lps=0.0,
    final_diam_mm=75,
    with_tank=False,
    problems=False,
    origin=(X0, Y0),
    name="Urbanizacion de prueba",
    without_reservoir=False,
):
    """
    without_reservoir=True: extension with no source of its own; the first node (J0) sits at
    `origin` to tie in with a node of the existing network.
    """
    x0, y0 = origin
    source_node = "J0" if without_reservoir else "R1"
    nodes = {
        source_node: (x0, y0),
        "J1": (x0 + 300, y0),
        "J2": (x0 + 500, y0),
        "J3": (x0 + 700, y0 + 200),
        "J4": (x0 + 880, y0 + 200),
    }
    vert_t3 = [(x0 + 600, y0 + 10), (x0 + 680, y0 + 90)]  # tramo curvo J2→J3

    def dist(a, b):
        return math.hypot(a[0] - b[0], a[1] - b[1])

    l_t3 = dist(nodes["J2"], vert_t3[0]) + dist(vert_t3[0], vert_t3[1]) + dist(vert_t3[1], nodes["J3"])
    junctions = ([("J0", 14, 0.0)] if without_reservoir else []) + [
        ("J1", 14, 0.5),
        ("J2", 13, 0.8),
        ("J3", 12, 0.6 + extra_demand_lps),
        ("J4", 15, 0.4),
    ]
    pipes = [
        ("T1", source_node, "J1", 300, 150),
        ("T2", "J1", "J2", 200, 100),
        ("T3", "J2", "J3", round(l_t3, 2), 100),
        ("T4", "J3", "J4", 180, final_diam_mm),
    ]
    extra_j = []
    if with_tank:
        nodes["TK1"] = (x0 + 500, y0 - 150)
        pipes.append(("T5", "J2", "TK1", 150, 100))
    if problems:
        nodes["J9"] = (x0 + 2000, y0 + 2000)  # orphan
        nodes["J7"] = (x0 + 3000, y0)
        nodes["J8"] = (x0 + 3100, y0)  # component without a source
        extra_j += [("J9", 10, 0.1), ("J7", 10, 0.1), ("J8", 10, 0.1)]
        pipes += [("T7", "J7", "J8", 100, 100), ("T8", "J1", "J2", 0, 100), ("T9", "J3", "J4", 180, 0)]
    lin = [f"[TITLE]\n{name}\n", "[JUNCTIONS]\n;ID Elev Demand Pattern"]
    lin += [f" {i} {e} {d} P1" for i, e, d in junctions + extra_j]
    if not without_reservoir:
        lin += ["\n[RESERVOIRS]\n;ID Head", f" R1 {reservoir_head}"]
    if with_tank:
        lin += ["\n[TANKS]\n;ID Elev InitLvl MinLvl MaxLvl Diam MinVol", " TK1 30 3 0.5 5 8 0"]
    lin += ["\n[PIPES]\n;ID N1 N2 Length Diam Rough Minor Status"]
    lin += [f" {i} {a} {b} {l} {d} 130 0 Open" for i, a, b, l, d in pipes]
    lin += [
        "\n[PATTERNS]",
        f" P1 {PATTERN}",
        "\n[OPTIONS]\n Units LPS\n Headloss H-W",
        "\n[TIMES]\n Duration 24:00\n Hydraulic Timestep 1:00\n Pattern Timestep 1:00",
        "\n[COORDINATES]",
    ]
    lin += [f" {n} {x:.3f} {y:.3f}" for n, (x, y) in nodes.items()]
    lin += ["\n[VERTICES]"] + [f" T3 {x:.3f} {y:.3f}" for x, y in vert_t3]
    lin += ["\n[END]\n"]
    return "\n".join(lin).encode()
