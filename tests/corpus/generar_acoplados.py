# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Caso sintético de corpus para la auditoría de proyectos acoplados (F27b).

Reproduce, con una red inventada, las cinco situaciones que la verificación en
el PC encontró con Altos de las Acacias (cuyos archivos derivan de OSM y no van
al repositorio):

- una red existente (``base.inp``, 20.000 hab.: mínimo de 15 mca, art. 61)
  con una zona sur que ya tiene demanda (la que el proyecto Z1 reemplaza);
- **Z1**: urbanización con una válvula TCV abierta en su empalme, una TCV
  cerrada hacia un segundo empalme y un ramal futuro detrás de una válvula
  cerrada (D-F11-6 y D-F11-10), hidrantes a 200 m entre sí → viable;
- **Z1 con errores**: un tramo de 50 mm y un hidrante a 336 m → rechazado por
  los arts. 63 y 71;
- **Z1 con refuerzo**: la segunda válvula abierta (dos empalmes en servicio) → viable;
- **Z4 hipotética**: urbanización en una loma alimentada por una tubería larga
  y delgada, a unos 4 mca en la hora de máximo consumo → rechazada por el art. 61;
- **Z4 con refuerzo**: una segunda conducción de 125 mm desde la red → viable;
  algunos usuarios existentes bajan de 15 mca dentro de la tolerancia (D-F11-9).

F24c (D-M2-5) agrega ``impacto_*.inp``: el impacto incremental sobre un usuario
existente que ya estaba en el umbral (10,03 mca), con los veredictos del criterio
del ingeniero civil revisor (despreciable sin cruce, despreciable o menor que
cruza 10 mca, caída >= 0,10 m bajo el límite absoluto, proyecto bajo el mínimo).

Coordenadas en EPSG:9377 alrededor de Cereté; longitudes iguales al trazado.
Obra propia de Aquality (se versiona).

Uso::

    python tests/corpus/generar_acoplados.py           # reescribe los archivos
    python tests/corpus/generar_acoplados.py --revisar # falla si difieren
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

DESTINO = Path(__file__).resolve().parent / "sinteticos" / "acoplados"
X0, Y0 = 4691050.0, 2541076.0
PATRON = "0.6 0.5 0.5 0.6 0.8 1.2 1.6 1.4 1.1 1.0 1.0 1.1 1.2 1.1 1.0 0.9 0.9 1.1 1.4 1.5 1.2 0.9 0.7 0.6"
POBLACION_EXISTENTE = 20000
POBLACION_PROYECTO = 2000
# Distancia (m) del nudo del proyecto a su nudo de empalme en la red existente
SEPARACION_EMPALME = 2.0
CARGA_EMBALSE = 32.2
COTA_LOMA = 17.0
# F24c: cota de U1 que lo deja en 10,03 mca en la hora de máxima demanda sin el proyecto
COTA_USUARIO_JUSTO = 29.96


@dataclass
class Red:
    """Red EPANET mínima escrita a mano (uniones, embalses, tuberías y válvulas)."""

    titulo: str
    nudos: dict[str, tuple[float, float, float, float]] = field(default_factory=dict)  # x, y, cota, demanda L/s
    embalses: dict[str, tuple[float, float, float]] = field(default_factory=dict)  # x, y, carga
    tubos: list[tuple[str, str, str, int, float]] = field(default_factory=list)  # id, a, b, diámetro mm, longitud
    valvulas: list[tuple[str, str, str, int, str, str]] = field(default_factory=list)  # id, a, b, mm, tipo, estado
    hidrantes: list[str] = field(default_factory=list)

    def nudo(self, nid: str, x: float, y: float, cota: float, demanda: float = 0.0) -> None:
        self.nudos[nid] = (X0 + x, Y0 + y, cota, demanda)

    def xy(self, nid: str) -> tuple[float, float]:
        n = self.nudos.get(nid) or self.embalses[nid]
        return n[0], n[1]

    def tubo(self, tid: str, a: str, b: str, mm: int, longitud: float | None = None) -> None:
        (xa, ya), (xb, yb) = self.xy(a), self.xy(b)
        self.tubos.append((tid, a, b, mm, round(longitud or math.hypot(xb - xa, yb - ya), 2)))

    def texto(self) -> str:
        lin = ["[TITLE]", self.titulo, "", "[JUNCTIONS]", ";ID  Cota  Demanda  Patrón"]
        lin += [f" {i}  {c:g}  {d:g}  P1" for i, (_, _, c, d) in self.nudos.items()]
        lin += ["", "[RESERVOIRS]", ";ID  Carga"]
        lin += [f" {i}  {h:g}" for i, (_, _, h) in self.embalses.items()]
        lin += ["", "[PIPES]", ";ID  Nudo1  Nudo2  Longitud  Diámetro  Rugosidad  PérdMenor  Estado"]
        lin += [f" {i}  {a}  {b}  {lg:g}  {mm}  130  0  Open" for i, a, b, mm, lg in self.tubos]
        lin += ["", "[VALVES]", ";ID  Nudo1  Nudo2  Diámetro  Tipo  Consigna  PérdMenor"]
        lin += [f" {i}  {a}  {b}  {mm}  {t}  0  0" for i, a, b, mm, t, _ in self.valvulas]
        lin += ["", "[STATUS]"]
        lin += [f" {i}  {e}" for i, _, _, _, _, e in self.valvulas if e != "Open"]
        lin += ["", "[TAGS]"] + [f" NODE  {h}  HIDRANTE" for h in self.hidrantes]
        lin += ["", "[PATTERNS]", f" P1  {PATRON}"]
        lin += ["", "[OPTIONS]", " Units  LPS", " Headloss  H-W"]
        lin += ["", "[TIMES]", " Duration  24:00", " Hydraulic Timestep  1:00", " Pattern Timestep  1:00"]
        lin += ["", "[COORDINATES]", ";Nudo  X  Y"]
        coords = {
            **{i: (x, y) for i, (x, y, _, _) in self.nudos.items()},
            **{i: (x, y) for i, (x, y, _) in self.embalses.items()},
        }
        lin += [f" {i}  {x:.2f}  {y:.2f}" for i, (x, y) in coords.items()]
        lin += ["", "[END]", ""]
        return "\n".join(lin)


def base() -> Red:
    """Red existente: troncal de 200 mm con anillo norte y la zona sur que Z1 reemplazará."""
    r = Red("Red existente sintetica (F27b)")
    r.embalses["R0"] = (X0 - 300, Y0, CARGA_EMBALSE)
    for k in range(8):
        # El extremo (E7 y B7) queda medio metro más alto: son los usuarios más justos de presión
        cota = 10.5 if k == 7 else 10.0
        r.nudo(f"E{k}", 400 * k, 0, cota, 1.2)
        r.nudo(f"B{k}", 400 * k, 300, cota, 1.0)
    r.tubo("TR", "R0", "E0", 250)
    for k in range(7):
        r.tubo(f"TE{k}", f"E{k}", f"E{k + 1}", 200)
        r.tubo(f"TB{k}", f"B{k}", f"B{k + 1}", 100)
    for k in range(8):
        r.tubo(f"TV{k}", f"E{k}", f"B{k}", 100)
    # Zona sur de Z1: hoy la atienden dos nudos con su demanda (la que el proyecto reemplaza)
    r.nudo("S1", 2500, -120, 10, 2.0)
    r.nudo("S2", 2700, -120, 10, 2.0)
    r.tubo("TS1", "E6", "S1", 100)
    r.tubo("TS2", "S1", "S2", 75)
    # Zona norte de Z4: la loma, sin usuarios hoy
    r.nudo("N1", 800, 700, 12, 0.3)
    r.tubo("TN1", "B2", "N1", 75)
    return r


def z1(errores: bool = False, refuerzo: bool = False) -> Red:
    """Urbanización Z1 al sur de E6, empalmada con válvulas (D-F11-6) y con un ramal futuro cerrado (D-F11-10)."""
    r = Red("Proyecto Z1" + (" con errores" if errores else "") + (" con refuerzo" if refuerzo else ""))
    r.nudo("ZP0", 2400, -SEPARACION_EMPALME, 10)
    r.nudo("ZP1", 2400, -20, 10, 0.6)
    r.nudo("ZP2", 2600, -20, 10, 0.6)
    r.nudo("ZP3", 2800, -20, 10, 0.6)
    r.nudo("ZP4", 2400, -220, 10, 0.6)
    r.nudo("ZP5", 2600, -220, 10, 0.6)
    r.nudo("ZP6", 2800, -220, 10, 0.6)
    r.nudo("ZP7", 2800, -SEPARACION_EMPALME, 10)
    r.nudo("ZF1", 3000, -20, 10)  # ramal futuro, sin servicio a propósito
    r.valvulas.append(("VE1", "ZP0", "ZP1", 150, "TCV", "Open"))
    r.valvulas.append(("VE2", "ZP7", "ZP3", 150, "TCV", "Open" if refuerzo else "Closed"))
    r.valvulas.append(("VF1", "ZP3", "ZF1", 100, "TCV", "Closed"))
    r.tubo("Z12", "ZP1", "ZP2", 100, 200)
    r.tubo("Z23", "ZP2", "ZP3", 100, 200)
    r.tubo("Z14", "ZP1", "ZP4", 100, 200)
    r.tubo("Z25", "ZP2", "ZP5", 100, 200)
    r.tubo("Z36", "ZP3", "ZP6", 100, 200)
    r.tubo("Z45", "ZP4", "ZP5", 50 if errores else 100, 200)
    r.tubo("Z56", "ZP5", "ZP6", 100, 200)
    r.hidrantes += ["ZP1", "ZP2", "ZP3", "ZP4", "ZP5", "ZP6"]
    if errores:
        # Hidrante a 336 m del más cercano (art. 71: máximo 300 m entre hidrantes)
        r.nudo("ZP9", 2800, -556, 10, 0.2)
        r.tubo("Z69", "ZP6", "ZP9", 100, 336)
        r.hidrantes.append("ZP9")
    return r


def z4(refuerzo: bool = False) -> Red:
    """Urbanización Z4 en una loma al norte de B2: tubería larga y delgada; el refuerzo baja desde E1."""
    r = Red("Proyecto Z4 hipotetica" + (" con refuerzo" if refuerzo else ""))
    r.nudo("WP0", 800, 300 + SEPARACION_EMPALME, 10)
    r.nudo("WP1", 800, 900, COTA_LOMA, 0.5)
    r.nudo("WP2", 1000, 900, COTA_LOMA, 0.5)
    r.nudo("WP3", 800, 1100, COTA_LOMA, 0.5)
    r.nudo("WP4", 1000, 1100, COTA_LOMA, 0.5)
    r.tubo("W01", "WP0", "WP1", 75)
    r.tubo("W12", "WP1", "WP2", 100)
    r.tubo("W13", "WP1", "WP3", 100)
    r.tubo("W24", "WP2", "WP4", 100)
    r.tubo("W34", "WP3", "WP4", 100)
    r.hidrantes += ["WP1", "WP2", "WP4"]
    if refuerzo:
        # Segunda conducción de 125 mm desde E1 que entra por WP3 (no es hidrante: art. 72 sin cambio)
        r.nudo("WR0", 400, SEPARACION_EMPALME, 10)
        r.nudo("WR1", 400, 1100, 14)
        r.tubo("WR01", "WR0", "WR1", 125)
        r.tubo("WR13", "WR1", "WP3", 125)
    return r


def impacto_base() -> Red:
    """Red existente de F24c (D-M2-5): un usuario (U1) justo en 10,03 mca en la hora de máxima demanda.

    20.000 hab.: límites 15 / 12 / 10 mca y absoluto 10 (art. 61). U1 ya incumple 15 sin el
    proyecto (déficit preexistente). La caída que causa el proyecto en U1 crece con su demanda
    porque toda el agua llega por la troncal TR.
    """
    r = Red("Red existente sintetica (F24c, impacto incremental)")
    r.embalses["R0"] = (X0 - 300, Y0, 40.0)
    r.nudo("K0", 0, 0, 10, 2.0)
    r.nudo("K1", 400, 0, 10, 2.0)
    r.nudo("U1", 0, 150, COTA_USUARIO_JUSTO, 0.2)
    r.tubo("TR", "R0", "K0", 450, 1500)
    r.tubo("TK", "K0", "K1", 150)
    r.tubo("TU", "K0", "U1", 150)
    return r


def impacto(demanda: float, mm: int = 100, cota: float = 10) -> Red:
    """Proyecto de F24c: empalme EP0 en K0 y dos usuarios-hidrante; ``demanda`` en L/s (20 % y 80 %)."""
    r = Red(f"Proyecto impacto {demanda:g} L/s")
    r.nudo("EP0", 0, -SEPARACION_EMPALME, cota)
    r.nudo("EP1", 0, -102, cota, round(0.2 * demanda, 3))
    r.nudo("EP2", 200, -102, cota, round(0.8 * demanda, 3))
    r.tubo("EA1", "EP0", "EP1", mm, 100)
    r.tubo("EA2", "EP1", "EP2", mm, 200)
    r.hidrantes += ["EP1", "EP2"]
    return r


# Archivo → (red, empalmes [(nodo del proyecto, nodo existente)], veredicto esperado, artículos que rechazan)
CASOS = {
    "base.inp": (base, [], None, set()),
    "z1_diseno.inp": (lambda: z1(), [("ZP0", "E6"), ("ZP7", "E7")], "viable", set()),
    "z1_errores.inp": (lambda: z1(errores=True), [("ZP0", "E6"), ("ZP7", "E7")], "RECHAZADO", {"Art. 63", "Art. 71"}),
    "z1_refuerzo.inp": (lambda: z1(refuerzo=True), [("ZP0", "E6"), ("ZP7", "E7")], "viable", set()),
    "z4_hipotetica.inp": (lambda: z4(), [("WP0", "B2")], "RECHAZADO", {"Art. 61"}),
    "z4_refuerzo.inp": (lambda: z4(refuerzo=True), [("WP0", "B2"), ("WR0", "E1")], "viable", set()),
}
# F24c (D-M2-5): impacto incremental sobre usuarios existentes. Archivo → (red, veredicto esperado,
# veredicto con una excepción justificada o None, caída aproximada en U1 en m). Población del
# sistema existente: POBLACION_EXISTENTE (límite absoluto 10 mca).
EMPALMES_IMPACTO = [("EP0", "K0")]
CASOS_IMPACTO = {
    "impacto_base.inp": (impacto_base, None, None, None),
    # 10,03 → 10,01: caída despreciable que no cruza ningún límite
    "impacto_sin_relevancia.inp": (lambda: impacto(3.4), "APROBADO", None, 0.02),
    # 10,03 → 9,99: caída despreciable (< 0,05 m) que cruza 10 mca
    "impacto_despreciable_cruza.inp": (lambda: impacto(6.2), "APROBADO_CON_OBSERVACIONES", None, 0.04),
    # caída de 0,05–0,10 m que cruza 10 mca
    "impacto_menor_cruza.inp": (lambda: impacto(9.3), "APROBADO_CON_OBSERVACIONES", None, 0.07),
    # caída >= 0,10 m que deja a U1 bajo 10 mca (límite absoluto)
    "impacto_bajo_absoluto.inp": (lambda: impacto(20, mm=125), "RECHAZADO", "APROBADO_CON_OBSERVACIONES", 0.22),
    # nudos propios del proyecto bajo el mínimo (loma a 33 m)
    "impacto_proyecto_bajo_minimo.inp": (lambda: impacto(3.4, cota=33), "RECHAZADO", None, 0.02),
}
# Nudos de la red existente cuya demanda reemplaza cada proyecto (D-F11-8)
DEMANDA_REEMPLAZADA = {"z1": ["S1", "S2"], "z4": ["N1"]}


def generar() -> dict[str, bytes]:
    """Contenido de cada archivo del caso."""
    return {nombre: fn().texto().encode("utf-8") for nombre, (fn, *_) in {**CASOS, **CASOS_IMPACTO}.items()}


def main(argv: list[str]) -> int:
    archivos = generar()
    if "--revisar" in argv:
        distintos = [n for n, b in archivos.items() if not (DESTINO / n).exists() or (DESTINO / n).read_bytes() != b]
        if distintos:
            sys.stderr.write(f"Difieren del generador: {distintos}\n")
            return 1
        return 0
    DESTINO.mkdir(parents=True, exist_ok=True)
    for nombre, contenido in archivos.items():
        (DESTINO / nombre).write_bytes(contenido)
    sys.stdout.write(f"{len(archivos)} archivos en {DESTINO}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
