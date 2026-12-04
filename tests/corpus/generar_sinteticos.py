# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Casos sintéticos difíciles del corpus de importación (F25).

Son redes pequeñas escritas a mano para cubrir lo que las redes públicas no
cubren: codificaciones Latin-1 y Windows-1252, coordenadas MAGNA-SIRGAS en
metros de varios orígenes, coordenadas locales, red sin coordenadas, GPM con
Darcy-Weisbach, emisores, todos los tipos de válvula, reglas y controles,
demanda dependiente de la presión, calidad, pasos de 15 min, la sección
[LEAKAGE] de EPANET 2.3 y un modelo con errores bloqueantes.

Las coordenadas se calculan con pyproj desde puntos reales de Colombia, así
que cada caso cae donde dice. Son obra propia de Aquality (se versionan).

Uso::

    python tests/corpus/generar_sinteticos.py           # reescribe los archivos
    python tests/corpus/generar_sinteticos.py --revisar # falla si difieren
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pyproj import Transformer

DESTINO = Path(__file__).resolve().parent / "sinteticos"

# Malla de 4 x 3 nudos cada 150 m alrededor del centro, más embalse y tanque.
COLUMNAS, FILAS, PASO_M = 4, 3, 150.0


@dataclass
class Caso:
    """Un archivo sintético y lo que se espera de él."""

    archivo: str
    titulo: str
    codificacion: str = "utf-8"
    centro: tuple[float, float] | None = (-75.7924, 8.8842)  # lon, lat (Cereté)
    epsg: int | None = 9377
    unidades: str = "LPS"
    formula: str = "H-W"
    ids: Callable[[int], str] = lambda i: f"N{i}"
    rugosidad: float = 140.0
    opciones_extra: list[str] = field(default_factory=list)
    tiempos: list[str] = field(default_factory=lambda: ["DURATION 24:00", "HYDRAULIC TIMESTEP 1:00"])
    secciones_extra: str = ""
    emisores: bool = False
    valvulas: bool = False
    sin_fuente: bool = False
    coordenadas_locales: bool = False


def _xy(caso: Caso) -> list[tuple[float, float]]:
    """Coordenadas de los nudos (y del embalse y el tanque al final) en el sistema del caso."""
    puntos = [(c * PASO_M, f * PASO_M) for f in range(FILAS) for c in range(COLUMNAS)]
    puntos += [(-PASO_M, PASO_M), (COLUMNAS * PASO_M, 2 * PASO_M)]  # embalse, tanque
    if caso.coordenadas_locales:
        return [(round(x / 3 + 100, 2), round(y / 3 + 50, 2)) for x, y in puntos]
    assert caso.centro is not None and caso.epsg is not None
    a_metros = Transformer.from_crs(4326, 9377, always_xy=True)
    cx, cy = a_metros.transform(*caso.centro)
    de_metros = Transformer.from_crs(9377, caso.epsg, always_xy=True)
    salida = []
    for x, y in puntos:
        px, py = de_metros.transform(cx + x, cy + y)
        salida.append((round(px, 6), round(py, 6)) if caso.epsg == 4326 else (round(px, 2), round(py, 2)))
    return salida


def _texto(caso: Caso) -> str:
    n = COLUMNAS * FILAS
    ids = [caso.ids(i + 1) for i in range(n)]
    emb, tan = "Embalse_1", "Tanque_1"
    gpm = caso.unidades == "GPM"
    cota = (lambda m: round(m * 3.28084, 1)) if gpm else (lambda m: m)
    largo = (lambda m: round(m * 3.28084, 1)) if gpm else (lambda m: m)
    diam = (lambda mm: round(mm / 25.4, 1)) if gpm else (lambda mm: mm)
    dem = (lambda lps: round(lps * 15.8503, 2)) if gpm else (lambda lps: lps)

    lin: list[str] = ["[TITLE]", caso.titulo, ""]
    lin += ["[JUNCTIONS]", ";ID  Cota  Demanda  Patrón"]
    for i, ident in enumerate(ids):
        lin.append(f" {ident}  {cota(20 - (i % COLUMNAS))}  {dem(1.5)}  P1")
    lin += ["", "[RESERVOIRS]"]
    if not caso.sin_fuente:
        lin.append(f" {emb}  {cota(60)}")
    lin += ["", "[TANKS]", ";ID Cota NivelIni NivelMin NivelMax Diámetro VolMin"]
    if not caso.sin_fuente:
        lin.append(f" {tan}  {cota(40)}  {cota(3)}  {cota(0.5)}  {cota(6)}  {cota(12)}  0")

    tuberias: list[tuple[str, str, str]] = []
    k = 1
    for f in range(FILAS):
        for c in range(COLUMNAS):
            i = f * COLUMNAS + c
            if c + 1 < COLUMNAS:
                tuberias.append((f"T{k}", ids[i], ids[i + 1]))
                k += 1
            if f + 1 < FILAS:
                tuberias.append((f"T{k}", ids[i], ids[i + COLUMNAS]))
                k += 1
    if not caso.sin_fuente:
        tuberias.append((f"T{k}", tan, ids[2 * COLUMNAS - 1]))
    lin += ["", "[PIPES]", ";ID Nudo1 Nudo2 Longitud Diámetro Rugosidad PérdMenor Estado"]
    rug = caso.rugosidad
    for tid, a, b in tuberias:
        lin.append(f" {tid}  {a}  {b}  {largo(150)}  {diam(150)}  {rug}  0  Open")
    lin += ["", "[PUMPS]"]
    if not caso.sin_fuente:
        lin.append(f" B1  {emb}  {ids[COLUMNAS]}  HEAD C1")
    lin += ["", "[VALVES]", ";ID Nudo1 Nudo2 Diámetro Tipo Consigna PérdMenor"]
    if caso.valvulas:
        # Una de cada tipo de EPANET 2.2, en paralelo a tuberías existentes
        lin += [
            f" V_PRV  {ids[0]}  {ids[1]}  {diam(100)}  PRV  {cota(35)}  0",
            f" V_PSV  {ids[8]}  {ids[9]}  {diam(100)}  PSV  {cota(20)}  0",
            f" V_PBV  {ids[2]}  {ids[3]}  {diam(100)}  PBV  {cota(2)}  0",
            f" V_FCV  {ids[4]}  {ids[5]}  {diam(100)}  FCV  {dem(3)}  0",
            f" V_TCV  {ids[5]}  {ids[6]}  {diam(100)}  TCV  5  0",
            f" V_GPV  {ids[6]}  {ids[7]}  {diam(100)}  GPV  C2  0",
        ]
    lin += ["", "[EMITTERS]"]
    if caso.emisores:
        lin += [f" {ids[9]}  0.35", f" {ids[10]}  0.2"]
    lin += [
        "",
        "[PATTERNS]",
        " P1  0.6  0.5  0.5  0.6  0.8  1.1  1.4  1.5  1.3  1.2  1.1  1.0",
        " P1  1.0  1.1  1.2  1.3  1.4  1.5  1.4  1.2  1.0  0.9  0.8  0.7",
    ]
    lin += ["", "[CURVES]", ";ID X Y", f" C1  {dem(25)}  {cota(45)}"]
    if caso.valvulas:
        lin += [" C2  0  0", f" C2  {dem(5)}  {cota(1)}", f" C2  {dem(10)}  {cota(4)}"]
    lin += ["", "[CONTROLS]"]
    if not caso.sin_fuente:
        lin.append(f" LINK B1 CLOSED IF NODE {tan} ABOVE {cota(5.5)}")
        lin.append(f" LINK B1 OPEN IF NODE {tan} BELOW {cota(1.5)}")
    lin += ["", "[RULES]"]
    if caso.valvulas:
        lin += [
            "RULE R1",
            f"IF TANK {tan} LEVEL ABOVE {cota(5)}",
            "THEN VALVE V_TCV STATUS IS CLOSED",
            "ELSE VALVE V_TCV STATUS IS OPEN",
            "PRIORITY 1",
        ]
    if caso.secciones_extra:
        lin += ["", *caso.secciones_extra.rstrip().split("\n")]
    lin += ["", "[TIMES]", *[f" {t}" for t in caso.tiempos], " PATTERN TIMESTEP 1:00", " REPORT TIMESTEP 1:00"]
    lin += [
        "",
        "[OPTIONS]",
        f" UNITS {caso.unidades}",
        f" HEADLOSS {caso.formula}",
        *[f" {o}" for o in caso.opciones_extra],
    ]
    if caso.epsg is not None or caso.coordenadas_locales:
        nombres = [*ids, emb, tan] if not caso.sin_fuente else ids
        xy = _xy(caso)
        lin += ["", "[COORDINATES]", ";Nudo X Y"]
        for nombre, (x, y) in zip(nombres, xy, strict=False):
            lin.append(f" {nombre}  {x}  {y}")
    lin += ["", "[END]", ""]
    return "\r\n".join(lin)


CASOS: list[Caso] = [
    Caso("magna_9377_cerete.inp", "Red sintética en MAGNA-SIRGAS 2018 Origen Nacional (EPSG:9377), Cereté"),
    Caso(
        "magna_3116_bogota_latin1.inp",
        "Red sintética Bogotá: cañerías y nudos con tildes y eñes (Latin-1, EPSG:3116)",
        codificacion="latin-1",
        centro=(-74.0817, 4.6097),
        epsg=3116,
        ids=lambda i: f"Nudo_Ñ{i}" if i % 2 else f"Cañería{i}",
    ),
    Caso(
        "magna_3115_cali_cp1252.inp",
        "Red sintética Cali – “comillas” de Windows-1252 (EPSG:3115)",
        codificacion="cp1252",
        centro=(-76.5320, 3.4516),
        epsg=3115,
        ids=lambda i: f"N–{i}" if i == 1 else f"N{i}",
    ),
    Caso(
        "magna_3117_arauca.inp",
        "Red sintética Arauca, origen Este Central (EPSG:3117)",
        centro=(-70.7617, 7.0847),
        epsg=3117,
    ),
    Caso(
        "magna_3118_puerto_carreno.inp",
        "Red sintética Puerto Carreño, origen Este (EPSG:3118)",
        centro=(-67.4859, 6.1890),
        epsg=3118,
    ),
    Caso(
        "magna_3114_tumaco.inp",
        "Red sintética Tumaco, origen Oeste Oeste (EPSG:3114)",
        centro=(-78.7650, 1.8000),
        epsg=3114,
    ),
    Caso(
        "magna_6257_medellin_urbana.inp",
        "Red sintética Medellín en la grilla urbana MAGNA-SIRGAS (EPSG:6257)",
        centro=(-75.5636, 6.2518),
        epsg=6257,
    ),
    Caso(
        "wgs84_monteria_gpm_dw_emisores.inp",
        "Red sintética Montería: GPM, Darcy-Weisbach, emisores, todas las válvulas, reglas, edad del agua, paso 15 min",
        centro=(-75.8814, 8.7479),
        epsg=4326,
        unidades="GPM",
        formula="D-W",
        rugosidad=5.0,  # milipiés (D-W en unidades US) = 1.524 mm
        emisores=True,
        valvulas=True,
        opciones_extra=["QUALITY AGE"],
        tiempos=["DURATION 48:00", "HYDRAULIC TIMESTEP 0:15", "QUALITY TIMESTEP 0:05"],
    ),
    Caso(
        "magna_9377_cmh_pdd_cloro.inp",
        "Red sintética: CMH, demanda dependiente de la presión (PDA) y cloro",
        unidades="CMH",
        opciones_extra=[
            "DEMAND MODEL PDA",
            "MINIMUM PRESSURE 2",
            "REQUIRED PRESSURE 15",
            "PRESSURE EXPONENT 0.5",
            "QUALITY Cloro mg/L",
        ],
        secciones_extra="[QUALITY]\n Embalse_1  0.8\n\n[REACTIONS]\n GLOBAL BULK -0.5\n GLOBAL WALL -0.1",
    ),
    Caso("sin_coordenadas.inp", "Red sintética sin coordenadas", epsg=None, centro=None),
    Caso(
        "coordenadas_locales.inp",
        "Red sintética con coordenadas locales de dibujo",
        epsg=None,
        centro=None,
        coordenadas_locales=True,
    ),
    Caso(
        "epanet23_leakage.inp",
        "Red sintética con la sección [LEAKAGE] de EPANET 2.3",
        secciones_extra="[LEAKAGE]\n;Tubería  Área  Expansión\n T1  0.5  0.1",
    ),
    Caso(
        "bloqueante_sin_fuente.inp",
        "Red sintética sin embalses ni tanques (no se puede simular)",
        sin_fuente=True,
    ),
]


def generar() -> dict[str, bytes]:
    """Contenido de cada archivo sintético."""
    return {c.archivo: _texto(c).encode(c.codificacion) for c in CASOS}


def main(argv: list[str]) -> int:
    archivos = generar()
    if "--revisar" in argv:
        distintos = [n for n, b in archivos.items() if not (DESTINO / n).exists() or (DESTINO / n).read_bytes() != b]
        if distintos:
            sys.stderr.write(f"Difieren de lo generado: {', '.join(distintos)}\n")
            return 1
        return 0
    DESTINO.mkdir(parents=True, exist_ok=True)
    for nombre, contenido in archivos.items():
        (DESTINO / nombre).write_bytes(contenido)
    sys.stdout.write(f"{len(archivos)} casos en {DESTINO}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
