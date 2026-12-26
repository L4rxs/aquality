"""
Sample networks for the pilot demo (Week 4).

It generates the files of epanet/ejemplos/ (which are versioned) and the tests use them.
Coordinates in EPSG:9377 around Cereté; declared lengths equal to the geometry (including a
curved stretch with [VERTICES]).

Sized to meet the rules confirmed in migration 022 with a design population of 2,900
inhabitants (≈ 5 L/s on average at 150 L/inhabitant·day):
  - every stretch ≥ 75 mm and with 0.5–3.0 m/s in the peak hour;
  - static pressure ≤ 50 mwc and dynamic ≥ 10 mwc (Art. 61, ≤ 12,500 inhabitants);
  - 5 L/s of fire flow at the least favourable node with ≥ 10 mwc residual;
  - hydrants ([TAGS] NODE Jn HIDRANTE) at the five nodes, less than 300 m apart along the
    network (art. 71, spacing between hydrants; F27b).

The "rechazado" variant reduces the last stretch T4 to 50 mm (controlled failure).
"""

import math

X0, Y0 = 4691050.0, 2541076.0  # ≈ (-75.8100, 8.8860) in EPSG:4326
PATTERN = "0.6 0.5 0.5 0.6 0.8 1.2 1.6 1.4 1.1 1.0 1.0 1.1 1.2 1.1 1.0 0.9 0.9 1.1 1.4 1.5 1.2 0.9 0.7 0.6"
DEMO_POPULATION = 2900
# F27: what the script declares when loading the examples: single-family residential urban
# area and the design values of the project (Cereté, ~15 m a.s.l.; K2 = 1.6 is the peak of the
# PATRON pattern of the example).
DEMO_DATA = {
    "zona": "urbana",
    "tipo_zona": "residencial_unifamiliar",
    "dotacion_neta": "120",
    "altitud_msnm": "15",
    "k1": "1.3",
    "k2": "1.6",
    "perdidas_pct": "20",
    # Art. 72: low-density residential area and pipes < 150 mm → 75 mm hydrants
    "diametro_hidrante_mm": "75",
    "densidad_hab_ha": "120",
}


def demo_network(diam_t4_mm: int = 75, name: str = "Urbanizacion El Prado - etapa 1") -> bytes:
    x0, y0 = X0, Y0
    nodes = {
        "R1": (x0, y0),
        "J1": (x0 + 300, y0),
        "J2": (x0 + 500, y0),
        "J3": (x0 + 680, y0 + 170),
        "J4": (x0 + 880, y0 + 200),
        "J5": (x0 + 300, y0 - 250),
    }
    # F27b: the curved stretch J2→J3 measures ~275 m; it used to measure 325 m and, with art. 71 read as
    # spacing between hydrants (≤ 300 m), the clean example would have failed
    vert_t3 = [(x0 + 580, y0 + 10), (x0 + 650, y0 + 80)]

    def d(a, b):
        return math.hypot(a[0] - b[0], a[1] - b[1])

    def length(a, b, vert=()):
        pts = [nodes[a], *vert, nodes[b]]
        return round(sum(d(pts[i], pts[i + 1]) for i in range(len(pts) - 1)), 2)

    # (id, elevation m, base demand L/s)
    junctions = [("J1", 14, 0.5), ("J2", 13, 0.8), ("J3", 12, 1.2), ("J4", 15, 1.5), ("J5", 16, 1.5)]
    pipes = [
        ("T1", "R1", "J1", length("R1", "J1"), 100),
        ("T2", "J1", "J2", length("J1", "J2"), 100),
        ("T3", "J2", "J3", length("J2", "J3", vert_t3), 100),
        ("T4", "J3", "J4", length("J3", "J4"), diam_t4_mm),
        ("T5", "J1", "J5", length("J1", "J5"), 75),
    ]
    lin = [f"[TITLE]\n{name}\n", "[JUNCTIONS]\n;ID Elev Demand Pattern"]
    lin += [f" {i} {e} {q} P1" for i, e, q in junctions]
    lin += ["\n[RESERVOIRS]\n;ID Head", " R1 58"]
    lin += ["\n[PIPES]\n;ID N1 N2 Length Diam Rough Minor Status"]
    lin += [f" {i} {a} {b} {l} {dm} 140 0 Open" for i, a, b, l, dm in pipes]
    lin += [
        "\n[PATTERNS]",
        f" P1 {PATTERN}",
        "\n[OPTIONS]\n Units LPS\n Headloss H-W",
        "\n[TIMES]\n Duration 24:00\n Hydraulic Timestep 1:00\n Pattern Timestep 1:00",
        "\n[COORDINATES]",
    ]
    lin += [f" {n} {x:.3f} {y:.3f}" for n, (x, y) in nodes.items()]
    lin += ["\n[VERTICES]"] + [f" T3 {x:.3f} {y:.3f}" for x, y in vert_t3]
    lin += ["\n[TAGS]"] + [f" NODE {i} HIDRANTE" for i, _, _ in junctions]
    lin += ["\n[END]\n"]
    return "\n".join(lin).encode()
