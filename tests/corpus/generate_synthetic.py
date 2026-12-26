# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Difficult synthetic cases of the import corpus (F25).

They are small networks written by hand to cover what the public networks do not: Latin-1 and
Windows-1252 encodings, MAGNA-SIRGAS coordinates in metres with several origins, local
coordinates, a network without coordinates, GPM with Darcy-Weisbach, emitters, every valve
type, rules and controls, pressure-driven demand, quality, 15 min steps, the [LEAKAGE] section
of EPANET 2.3 and a model with blocking errors.

The coordinates are computed with pyproj from real points of Colombia, so each case falls where
it says. They are Aquality's own work (they are versioned).

Usage::

    python tests/corpus/generate_synthetic.py           # rewrites the files
    python tests/corpus/generate_synthetic.py --revisar # fails if they differ
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pyproj import Transformer

DESTINATION = Path(__file__).resolve().parent / "sinteticos"

# Grid of 4 x 3 nodes every 150 m around the centre, plus a reservoir and a tank.
COLUMNS, ROWS, STEP_M = 4, 3, 150.0


@dataclass
class Case:
    """A synthetic file and what is expected from it."""

    file: str
    title: str
    encoding: str = "utf-8"
    center: tuple[float, float] | None = (-75.7924, 8.8842)  # lon, lat (Cereté)
    epsg: int | None = 9377
    units: str = "LPS"
    formula: str = "H-W"
    ids: Callable[[int], str] = lambda i: f"N{i}"
    roughness: float = 140.0
    extra_options: list[str] = field(default_factory=list)
    timings: list[str] = field(default_factory=lambda: ["DURATION 24:00", "HYDRAULIC TIMESTEP 1:00"])
    extra_sections: str = ""
    emitters: bool = False
    valves: bool = False
    without_supply: bool = False
    local_coordinates: bool = False


def _xy(case: Case) -> list[tuple[float, float]]:
    """Coordinates of the nodes (and of the reservoir and the tank at the end) in the case's system."""
    points = [(c * STEP_M, f * STEP_M) for f in range(ROWS) for c in range(COLUMNS)]
    points += [(-STEP_M, STEP_M), (COLUMNS * STEP_M, 2 * STEP_M)]  # embalse, tanque
    if case.local_coordinates:
        return [(round(x / 3 + 100, 2), round(y / 3 + 50, 2)) for x, y in points]
    assert case.center is not None and case.epsg is not None
    to_metres = Transformer.from_crs(4326, 9377, always_xy=True)
    cx, cy = to_metres.transform(*case.center)
    from_metres = Transformer.from_crs(9377, case.epsg, always_xy=True)
    output = []
    for x, y in points:
        px, py = from_metres.transform(cx + x, cy + y)
        output.append((round(px, 6), round(py, 6)) if case.epsg == 4326 else (round(px, 2), round(py, 2)))
    return output


def _text(case: Case) -> str:
    n = COLUMNS * ROWS
    ids = [case.ids(i + 1) for i in range(n)]
    emb, tan = "Embalse_1", "Tanque_1"
    gpm = case.units == "GPM"
    elevation = (lambda m: round(m * 3.28084, 1)) if gpm else (lambda m: m)
    length = (lambda m: round(m * 3.28084, 1)) if gpm else (lambda m: m)
    diam = (lambda mm: round(mm / 25.4, 1)) if gpm else (lambda mm: mm)
    dem = (lambda lps: round(lps * 15.8503, 2)) if gpm else (lambda lps: lps)

    lin: list[str] = ["[TITLE]", case.title, ""]
    lin += ["[JUNCTIONS]", ";ID  Cota  Demanda  Patrón"]
    for i, ident in enumerate(ids):
        lin.append(f" {ident}  {elevation(20 - (i % COLUMNS))}  {dem(1.5)}  P1")
    lin += ["", "[RESERVOIRS]"]
    if not case.without_supply:
        lin.append(f" {emb}  {elevation(60)}")
    lin += ["", "[TANKS]", ";ID Cota NivelIni NivelMin NivelMax Diámetro VolMin"]
    if not case.without_supply:
        lin.append(f" {tan}  {elevation(40)}  {elevation(3)}  {elevation(0.5)}  {elevation(6)}  {elevation(12)}  0")

    pipes: list[tuple[str, str, str]] = []
    k = 1
    for f in range(ROWS):
        for c in range(COLUMNS):
            i = f * COLUMNS + c
            if c + 1 < COLUMNS:
                pipes.append((f"T{k}", ids[i], ids[i + 1]))
                k += 1
            if f + 1 < ROWS:
                pipes.append((f"T{k}", ids[i], ids[i + COLUMNS]))
                k += 1
    if not case.without_supply:
        pipes.append((f"T{k}", tan, ids[2 * COLUMNS - 1]))
    lin += ["", "[PIPES]", ";ID Nudo1 Nudo2 Longitud Diámetro Rugosidad PérdMenor Estado"]
    roughness = case.roughness
    for tid, a, b in pipes:
        lin.append(f" {tid}  {a}  {b}  {length(150)}  {diam(150)}  {roughness}  0  Open")
    lin += ["", "[PUMPS]"]
    if not case.without_supply:
        lin.append(f" B1  {emb}  {ids[COLUMNS]}  HEAD C1")
    lin += ["", "[VALVES]", ";ID Nudo1 Nudo2 Diámetro Tipo Consigna PérdMenor"]
    if case.valves:
        # One of each EPANET 2.2 type, in parallel with existing pipes
        lin += [
            f" V_PRV  {ids[0]}  {ids[1]}  {diam(100)}  PRV  {elevation(35)}  0",
            f" V_PSV  {ids[8]}  {ids[9]}  {diam(100)}  PSV  {elevation(20)}  0",
            f" V_PBV  {ids[2]}  {ids[3]}  {diam(100)}  PBV  {elevation(2)}  0",
            f" V_FCV  {ids[4]}  {ids[5]}  {diam(100)}  FCV  {dem(3)}  0",
            f" V_TCV  {ids[5]}  {ids[6]}  {diam(100)}  TCV  5  0",
            f" V_GPV  {ids[6]}  {ids[7]}  {diam(100)}  GPV  C2  0",
        ]
    lin += ["", "[EMITTERS]"]
    if case.emitters:
        lin += [f" {ids[9]}  0.35", f" {ids[10]}  0.2"]
    lin += [
        "",
        "[PATTERNS]",
        " P1  0.6  0.5  0.5  0.6  0.8  1.1  1.4  1.5  1.3  1.2  1.1  1.0",
        " P1  1.0  1.1  1.2  1.3  1.4  1.5  1.4  1.2  1.0  0.9  0.8  0.7",
    ]
    lin += ["", "[CURVES]", ";ID X Y", f" C1  {dem(25)}  {elevation(45)}"]
    if case.valves:
        lin += [" C2  0  0", f" C2  {dem(5)}  {elevation(1)}", f" C2  {dem(10)}  {elevation(4)}"]
    lin += ["", "[CONTROLS]"]
    if not case.without_supply:
        lin.append(f" LINK B1 CLOSED IF NODE {tan} ABOVE {elevation(5.5)}")
        lin.append(f" LINK B1 OPEN IF NODE {tan} BELOW {elevation(1.5)}")
    lin += ["", "[RULES]"]
    if case.valves:
        lin += [
            "RULE R1",
            f"IF TANK {tan} LEVEL ABOVE {elevation(5)}",
            "THEN VALVE V_TCV STATUS IS CLOSED",
            "ELSE VALVE V_TCV STATUS IS OPEN",
            "PRIORITY 1",
        ]
    if case.extra_sections:
        lin += ["", *case.extra_sections.rstrip().split("\n")]
    lin += ["", "[TIMES]", *[f" {t}" for t in case.timings], " PATTERN TIMESTEP 1:00", " REPORT TIMESTEP 1:00"]
    lin += [
        "",
        "[OPTIONS]",
        f" UNITS {case.units}",
        f" HEADLOSS {case.formula}",
        *[f" {o}" for o in case.extra_options],
    ]
    if case.epsg is not None or case.local_coordinates:
        names = [*ids, emb, tan] if not case.without_supply else ids
        xy = _xy(case)
        lin += ["", "[COORDINATES]", ";Nudo X Y"]
        for name, (x, y) in zip(names, xy, strict=False):
            lin.append(f" {name}  {x}  {y}")
    lin += ["", "[END]", ""]
    return "\r\n".join(lin)


CASES: list[Case] = [
    Case("magna_9377_cerete.inp", "Red sintética en MAGNA-SIRGAS 2018 Origen Nacional (EPSG:9377), Cereté"),
    Case(
        "magna_3116_bogota_latin1.inp",
        "Red sintética Bogotá: cañerías y nudos con tildes y eñes (Latin-1, EPSG:3116)",
        encoding="latin-1",
        center=(-74.0817, 4.6097),
        epsg=3116,
        ids=lambda i: f"Nudo_Ñ{i}" if i % 2 else f"Cañería{i}",
    ),
    Case(
        "magna_3115_cali_cp1252.inp",
        "Red sintética Cali – “comillas” de Windows-1252 (EPSG:3115)",
        encoding="cp1252",
        center=(-76.5320, 3.4516),
        epsg=3115,
        ids=lambda i: f"N–{i}" if i == 1 else f"N{i}",
    ),
    Case(
        "magna_3117_arauca.inp",
        "Red sintética Arauca, origen Este Central (EPSG:3117)",
        center=(-70.7617, 7.0847),
        epsg=3117,
    ),
    Case(
        "magna_3118_puerto_carreno.inp",
        "Red sintética Puerto Carreño, origen Este (EPSG:3118)",
        center=(-67.4859, 6.1890),
        epsg=3118,
    ),
    Case(
        "magna_3114_tumaco.inp",
        "Red sintética Tumaco, origen Oeste Oeste (EPSG:3114)",
        center=(-78.7650, 1.8000),
        epsg=3114,
    ),
    Case(
        "magna_6257_medellin_urbana.inp",
        "Red sintética Medellín en la grilla urbana MAGNA-SIRGAS (EPSG:6257)",
        center=(-75.5636, 6.2518),
        epsg=6257,
    ),
    Case(
        "wgs84_monteria_gpm_dw_emisores.inp",
        "Red sintética Montería: GPM, Darcy-Weisbach, emisores, todas las válvulas, reglas, edad del agua, paso 15 min",
        center=(-75.8814, 8.7479),
        epsg=4326,
        units="GPM",
        formula="D-W",
        roughness=5.0,  # millifeet (D-W in US units) = 1.524 mm
        emitters=True,
        valves=True,
        extra_options=["QUALITY AGE"],
        timings=["DURATION 48:00", "HYDRAULIC TIMESTEP 0:15", "QUALITY TIMESTEP 0:05"],
    ),
    Case(
        "magna_9377_cmh_pdd_cloro.inp",
        "Red sintética: CMH, demanda dependiente de la presión (PDA) y cloro",
        units="CMH",
        extra_options=[
            "DEMAND MODEL PDA",
            "MINIMUM PRESSURE 2",
            "REQUIRED PRESSURE 15",
            "PRESSURE EXPONENT 0.5",
            "QUALITY Cloro mg/L",
        ],
        extra_sections="[QUALITY]\n Embalse_1  0.8\n\n[REACTIONS]\n GLOBAL BULK -0.5\n GLOBAL WALL -0.1",
    ),
    Case("sin_coordenadas.inp", "Red sintética sin coordenadas", epsg=None, center=None),
    Case(
        "coordenadas_locales.inp",
        "Red sintética con coordenadas locales de dibujo",
        epsg=None,
        center=None,
        local_coordinates=True,
    ),
    Case(
        "epanet23_leakage.inp",
        "Red sintética con la sección [LEAKAGE] de EPANET 2.3",
        extra_sections="[LEAKAGE]\n;Tubería  Área  Expansión\n T1  0.5  0.1",
    ),
    Case(
        "bloqueante_sin_fuente.inp",
        "Red sintética sin embalses ni tanques (no se puede simular)",
        without_supply=True,
    ),
]


def generate() -> dict[str, bytes]:
    """Content of each synthetic file."""
    return {c.file: _text(c).encode(c.encoding) for c in CASES}


def main(argv: list[str]) -> int:
    files = generate()
    if "--revisar" in argv:
        distinct_items = [
            n for n, b in files.items() if not (DESTINATION / n).exists() or (DESTINATION / n).read_bytes() != b
        ]
        if distinct_items:
            sys.stderr.write(f"Difieren de lo generado: {', '.join(distinct_items)}\n")
            return 1
        return 0
    DESTINATION.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (DESTINATION / name).write_bytes(content)
    sys.stdout.write(f"{len(files)} casos en {DESTINATION}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
