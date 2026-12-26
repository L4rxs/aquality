# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Synthetic corpus case for the audit of coupled projects (F27b).

It reproduces, with an invented network, the five situations found on the PC with Altos de
las Acacias (whose files derive from OSM and do not go into the repository):

- an existing network (``base.inp``, 20,000 inhabitants: minimum of 15 mwc, art. 61) with a
  southern area that already has demand (the one the Z1 project replaces);
- **Z1**: housing development with an open TCV valve at its tie-in, a closed TCV towards a
  second tie-in and a future branch behind a closed valve (D-F11-6 and D-F11-10), hydrants
  200 m apart → feasible;
- **Z1 with errors**: a 50 mm stretch and a hydrant 336 m away → rejected by arts. 63 and 71;
- **Z1 with reinforcement**: the second valve open (two tie-ins in service) → feasible;
- **hypothetical Z4**: housing development on a hill fed by a long, thin pipe, at about
  4 mwc in the peak hour → rejected by art. 61;
- **Z4 with reinforcement**: a second 125 mm main from the network → feasible; some existing
  users go below 15 mwc within the tolerance (D-F11-9).

F24c (D-M2-5) adds ``impacto_*.inp``: the incremental impact on an existing user who was
already at the threshold (10.03 mwc), with the verdicts of the criterion of the reviewing
civil engineer (negligible without crossing, negligible or minor that crosses 10 mwc, drop
>= 0.10 m below the absolute limit, project below the minimum).

Coordinates in EPSG:9377 around Cereté; lengths equal to the drawing. Aquality's own work
(it is versioned).

Usage::

    python tests/corpus/generate_coupled.py           # rewrites the files
    python tests/corpus/generate_coupled.py --revisar # fails if they differ
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

DESTINATION = Path(__file__).resolve().parent / "sinteticos" / "acoplados"
X0, Y0 = 4691050.0, 2541076.0
PATTERN = "0.6 0.5 0.5 0.6 0.8 1.2 1.6 1.4 1.1 1.0 1.0 1.1 1.2 1.1 1.0 0.9 0.9 1.1 1.4 1.5 1.2 0.9 0.7 0.6"
EXISTING_POPULATION = 20000
PROJECT_POPULATION = 2000
# Distance (m) from the project node to its tie-in node in the existing network
CONNECTION_SPACING = 2.0
RESERVOIR_HEAD = 32.2
HILL_ELEVATION = 17.0
# F24c: elevation of U1 that leaves it at 10.03 mwc in the peak hour without the project
BORDERLINE_USER_ELEVATION = 29.96


@dataclass
class Net:
    """Minimal EPANET network written by hand (junctions, reservoirs, pipes and valves)."""

    title: str
    junctions: dict[str, tuple[float, float, float, float]] = field(default_factory=dict)  # x, y, elevation, demand L/s
    reservoirs: dict[str, tuple[float, float, float]] = field(default_factory=dict)  # x, y, head
    pipes: list[tuple[str, str, str, int, float]] = field(default_factory=list)  # id, a, b, diameter mm, length
    valves: list[tuple[str, str, str, int, str, str]] = field(default_factory=list)  # id, a, b, mm, tipo, estado
    hydrants: list[str] = field(default_factory=list)

    def junction(self, nid: str, x: float, y: float, elevation: float, demand: float = 0.0) -> None:
        self.junctions[nid] = (X0 + x, Y0 + y, elevation, demand)

    def xy(self, nid: str) -> tuple[float, float]:
        n = self.junctions.get(nid) or self.reservoirs[nid]
        return n[0], n[1]

    def pipe(self, tid: str, a: str, b: str, mm: int, longitude: float | None = None) -> None:
        (xa, already), (xb, yb) = self.xy(a), self.xy(b)
        self.pipes.append((tid, a, b, mm, round(longitude or math.hypot(xb - xa, yb - already), 2)))

    def text_value(self) -> str:
        lin = ["[TITLE]", self.title, "", "[JUNCTIONS]", ";ID  Cota  Demanda  Patrón"]
        lin += [f" {i}  {c:g}  {d:g}  P1" for i, (_, _, c, d) in self.junctions.items()]
        lin += ["", "[RESERVOIRS]", ";ID  Carga"]
        lin += [f" {i}  {h:g}" for i, (_, _, h) in self.reservoirs.items()]
        lin += ["", "[PIPES]", ";ID  Nudo1  Nudo2  Longitud  Diámetro  Rugosidad  PérdMenor  Estado"]
        lin += [f" {i}  {a}  {b}  {lg:g}  {mm}  130  0  Open" for i, a, b, mm, lg in self.pipes]
        lin += ["", "[VALVES]", ";ID  Nudo1  Nudo2  Diámetro  Tipo  Consigna  PérdMenor"]
        lin += [f" {i}  {a}  {b}  {mm}  {t}  0  0" for i, a, b, mm, t, _ in self.valves]
        lin += ["", "[STATUS]"]
        lin += [f" {i}  {e}" for i, _, _, _, _, e in self.valves if e != "Open"]
        lin += ["", "[TAGS]"] + [f" NODE  {h}  HIDRANTE" for h in self.hydrants]
        lin += ["", "[PATTERNS]", f" P1  {PATTERN}"]
        lin += ["", "[OPTIONS]", " Units  LPS", " Headloss  H-W"]
        lin += ["", "[TIMES]", " Duration  24:00", " Hydraulic Timestep  1:00", " Pattern Timestep  1:00"]
        lin += ["", "[COORDINATES]", ";Nudo  X  Y"]
        coords = {
            **{i: (x, y) for i, (x, y, _, _) in self.junctions.items()},
            **{i: (x, y) for i, (x, y, _) in self.reservoirs.items()},
        }
        lin += [f" {i}  {x:.2f}  {y:.2f}" for i, (x, y) in coords.items()]
        lin += ["", "[END]", ""]
        return "\n".join(lin)


def base() -> Net:
    """Existing network: 200 mm trunk main with a northern loop and the southern area that Z1 will replace."""
    r = Net("Red existente sintetica (F27b)")
    r.reservoirs["R0"] = (X0 - 300, Y0, RESERVOIR_HEAD)
    for k in range(8):
        # The end (E7 and B7) sits half a metre higher: they are the users with the tightest pressure
        elevation = 10.5 if k == 7 else 10.0
        r.junction(f"E{k}", 400 * k, 0, elevation, 1.2)
        r.junction(f"B{k}", 400 * k, 300, elevation, 1.0)
    r.pipe("TR", "R0", "E0", 250)
    for k in range(7):
        r.pipe(f"TE{k}", f"E{k}", f"E{k + 1}", 200)
        r.pipe(f"TB{k}", f"B{k}", f"B{k + 1}", 100)
    for k in range(8):
        r.pipe(f"TV{k}", f"E{k}", f"B{k}", 100)
    # Southern area of Z1: today served by two nodes with their demand (the one the project replaces)
    r.junction("S1", 2500, -120, 10, 2.0)
    r.junction("S2", 2700, -120, 10, 2.0)
    r.pipe("TS1", "E6", "S1", 100)
    r.pipe("TS2", "S1", "S2", 75)
    # Northern area of Z4: the hill, with no users today
    r.junction("N1", 800, 700, 12, 0.3)
    r.pipe("TN1", "B2", "N1", 75)
    return r


def z1(errors: bool = False, reinforcement: bool = False) -> Net:
    """Z1 development south of E6, tied in with valves (D-F11-6) and with a closed future branch (D-F11-10)."""
    r = Net("Proyecto Z1" + (" con errores" if errors else "") + (" con refuerzo" if reinforcement else ""))
    r.junction("ZP0", 2400, -CONNECTION_SPACING, 10)
    r.junction("ZP1", 2400, -20, 10, 0.6)
    r.junction("ZP2", 2600, -20, 10, 0.6)
    r.junction("ZP3", 2800, -20, 10, 0.6)
    r.junction("ZP4", 2400, -220, 10, 0.6)
    r.junction("ZP5", 2600, -220, 10, 0.6)
    r.junction("ZP6", 2800, -220, 10, 0.6)
    r.junction("ZP7", 2800, -CONNECTION_SPACING, 10)
    r.junction("ZF1", 3000, -20, 10)  # future branch, out of service on purpose
    r.valves.append(("VE1", "ZP0", "ZP1", 150, "TCV", "Open"))
    r.valves.append(("VE2", "ZP7", "ZP3", 150, "TCV", "Open" if reinforcement else "Closed"))
    r.valves.append(("VF1", "ZP3", "ZF1", 100, "TCV", "Closed"))
    r.pipe("Z12", "ZP1", "ZP2", 100, 200)
    r.pipe("Z23", "ZP2", "ZP3", 100, 200)
    r.pipe("Z14", "ZP1", "ZP4", 100, 200)
    r.pipe("Z25", "ZP2", "ZP5", 100, 200)
    r.pipe("Z36", "ZP3", "ZP6", 100, 200)
    r.pipe("Z45", "ZP4", "ZP5", 50 if errors else 100, 200)
    r.pipe("Z56", "ZP5", "ZP6", 100, 200)
    r.hydrants += ["ZP1", "ZP2", "ZP3", "ZP4", "ZP5", "ZP6"]
    if errors:
        # Hydrant 336 m from the nearest one (art. 71: at most 300 m between hydrants)
        r.junction("ZP9", 2800, -556, 10, 0.2)
        r.pipe("Z69", "ZP6", "ZP9", 100, 336)
        r.hydrants.append("ZP9")
    return r


def z4(reinforcement: bool = False) -> Net:
    """Z4 development on a hill north of B2: a long, thin pipe; the reinforcement comes down from E1."""
    r = Net("Proyecto Z4 hipotetica" + (" con refuerzo" if reinforcement else ""))
    r.junction("WP0", 800, 300 + CONNECTION_SPACING, 10)
    r.junction("WP1", 800, 900, HILL_ELEVATION, 0.5)
    r.junction("WP2", 1000, 900, HILL_ELEVATION, 0.5)
    r.junction("WP3", 800, 1100, HILL_ELEVATION, 0.5)
    r.junction("WP4", 1000, 1100, HILL_ELEVATION, 0.5)
    r.pipe("W01", "WP0", "WP1", 75)
    r.pipe("W12", "WP1", "WP2", 100)
    r.pipe("W13", "WP1", "WP3", 100)
    r.pipe("W24", "WP2", "WP4", 100)
    r.pipe("W34", "WP3", "WP4", 100)
    r.hydrants += ["WP1", "WP2", "WP4"]
    if reinforcement:
        # Second 125 mm main from E1 that enters through WP3 (it is not a hydrant: art. 72 unchanged)
        r.junction("WR0", 400, CONNECTION_SPACING, 10)
        r.junction("WR1", 400, 1100, 14)
        r.pipe("WR01", "WR0", "WR1", 125)
        r.pipe("WR13", "WR1", "WP3", 125)
    return r


def base_impact() -> Net:
    """Existing network of F24c (D-M2-5): one user (U1) exactly at 10.03 mwc in the peak hour.

    20,000 inhabitants: limits 15 / 12 / 10 mwc and absolute 10 (art. 61). U1 already misses 15
    without the project (pre-existing deficit). The drop the project causes in U1 grows with its
    demand because all the water arrives through the TR trunk main.
    """
    r = Net("Red existente sintetica (F24c, impacto incremental)")
    r.reservoirs["R0"] = (X0 - 300, Y0, 40.0)
    r.junction("K0", 0, 0, 10, 2.0)
    r.junction("K1", 400, 0, 10, 2.0)
    r.junction("U1", 0, 150, BORDERLINE_USER_ELEVATION, 0.2)
    r.pipe("TR", "R0", "K0", 450, 1500)
    r.pipe("TK", "K0", "K1", 150)
    r.pipe("TU", "K0", "U1", 150)
    return r


def impact(demand: float, mm: int = 100, elevation: float = 10) -> Net:
    """F24c project: tie-in EP0 at K0 and two user-hydrants; ``demand`` in L/s (20 % and 80 %)."""
    r = Net(f"Proyecto impacto {demand:g} L/s")
    r.junction("EP0", 0, -CONNECTION_SPACING, elevation)
    r.junction("EP1", 0, -102, elevation, round(0.2 * demand, 3))
    r.junction("EP2", 200, -102, elevation, round(0.8 * demand, 3))
    r.pipe("EA1", "EP0", "EP1", mm, 100)
    r.pipe("EA2", "EP1", "EP2", mm, 200)
    r.hydrants += ["EP1", "EP2"]
    return r


# File → (network, tie-ins [(project node, existing node)], expected verdict, articles that reject)
CASES = {
    "base.inp": (base, [], None, set()),
    "z1_diseno.inp": (lambda: z1(), [("ZP0", "E6"), ("ZP7", "E7")], "viable", set()),
    "z1_errores.inp": (lambda: z1(errors=True), [("ZP0", "E6"), ("ZP7", "E7")], "RECHAZADO", {"Art. 63", "Art. 71"}),
    "z1_refuerzo.inp": (lambda: z1(reinforcement=True), [("ZP0", "E6"), ("ZP7", "E7")], "viable", set()),
    "z4_hipotetica.inp": (lambda: z4(), [("WP0", "B2")], "RECHAZADO", {"Art. 61"}),
    "z4_refuerzo.inp": (lambda: z4(reinforcement=True), [("WP0", "B2"), ("WR0", "E1")], "viable", set()),
}
# F24c (D-M2-5): incremental impact on existing users. File → (network, expected verdict, verdict with a justified
# exception or None, approximate drop in U1 in m). Population of the existing system: EXISTING_POPULATION (absolute
# limit 10 mwc).
IMPACT_CONNECTIONS = [("EP0", "K0")]
IMPACT_CASES = {
    "impacto_base.inp": (base_impact, None, None, None),
    # 10.03 → 10.01: negligible drop that crosses no limit
    "impacto_sin_relevancia.inp": (lambda: impact(3.4), "APROBADO", None, 0.02),
    # 10.03 → 9.99: negligible drop (< 0.05 m) that crosses 10 mwc
    "impacto_despreciable_cruza.inp": (lambda: impact(6.2), "APROBADO_CON_OBSERVACIONES", None, 0.04),
    # drop of 0.05–0.10 m that crosses 10 mwc
    "impacto_menor_cruza.inp": (lambda: impact(9.3), "APROBADO_CON_OBSERVACIONES", None, 0.07),
    # drop >= 0.10 m that leaves U1 below 10 mwc (absolute limit)
    "impacto_bajo_absoluto.inp": (lambda: impact(20, mm=125), "RECHAZADO", "APROBADO_CON_OBSERVACIONES", 0.22),
    # the project's own nodes below the minimum (hill at 33 m)
    "impacto_proyecto_bajo_minimo.inp": (lambda: impact(3.4, elevation=33), "RECHAZADO", None, 0.02),
}
# Nodes of the existing network whose demand each project replaces (D-F11-8)
REPLACED_DEMAND = {"z1": ["S1", "S2"], "z4": ["N1"]}


def generate() -> dict[str, bytes]:
    """Content of each file of the case."""
    return {name: fn().text_value().encode("utf-8") for name, (fn, *_) in {**CASES, **IMPACT_CASES}.items()}


def main(argv: list[str]) -> int:
    files = generate()
    if "--revisar" in argv:
        distinct_items = [
            n for n, b in files.items() if not (DESTINATION / n).exists() or (DESTINATION / n).read_bytes() != b
        ]
        if distinct_items:
            sys.stderr.write(f"Difieren del generador: {distinct_items}\n")
            return 1
        return 0
    DESTINATION.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (DESTINATION / name).write_bytes(content)
    sys.stdout.write(f"{len(files)} archivos en {DESTINATION}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
