# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Lectura de las secciones de un ``.inp`` sobre el texto ya decodificado.

WNTR (1.5) conoce las secciones de EPANET 2.2 y **rechaza el archivo entero**
ante una que no conoce (por ejemplo ``[LEAKAGE]`` de EPANET 2.3). Aquí se
separan las secciones, se quitan las que WNTR no lee y se devuelven para que el
informe previo las declare como no soportadas: nada se descarta en silencio.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field

# Secciones que WNTR 1.5 lee (wntr.epanet.io._INP_SECTIONS).
SECCIONES_WNTR: tuple[str, ...] = (
    "[OPTIONS]",
    "[TITLE]",
    "[JUNCTIONS]",
    "[RESERVOIRS]",
    "[TANKS]",
    "[PIPES]",
    "[PUMPS]",
    "[VALVES]",
    "[EMITTERS]",
    "[CURVES]",
    "[PATTERNS]",
    "[ENERGY]",
    "[STATUS]",
    "[CONTROLS]",
    "[RULES]",
    "[DEMANDS]",
    "[QUALITY]",
    "[REACTIONS]",
    "[SOURCES]",
    "[MIXING]",
    "[TIMES]",
    "[REPORT]",
    "[COORDINATES]",
    "[VERTICES]",
    "[LABELS]",
    "[BACKDROP]",
    "[TAGS]",
)
# Para qué sirve cada sección que EPANET conoce y WNTR no (se informa así).
SECCIONES_SOLO_EPANET: dict[str, str] = {
    "[LEAKAGE]": "Fugas por tubería de EPANET 2.3 (FAVAD); no se simulan: use [EMITTERS] para fugas por presión.",
}
# Secciones de solo dibujo: se leen pero no cambian la hidráulica.
SECCIONES_SOLO_DIBUJO = ("[LABELS]", "[BACKDROP]", "[TAGS]")


def _normalizar_cabecera(cabecera: str) -> str:
    """Igual que WNTR: tolera una 'S' de más o de menos (``[JUNCTION]``)."""
    sec = cabecera.upper()
    if sec in SECCIONES_WNTR or sec == "[END]":
        return sec
    con_s = sec.replace("]", "S]")
    if con_s in SECCIONES_WNTR:
        return con_s
    sin_s = sec.replace("S]", "]")
    if sin_s in SECCIONES_WNTR:
        return sin_s
    return sec


@dataclass
class TextoSeccionado:
    """Secciones del archivo (líneas sin comentarios, con su número) y lo apartado."""

    secciones: OrderedDict[str, list[tuple[int, str]]] = field(default_factory=OrderedDict)
    ignoradas: dict[str, int] = field(default_factory=dict)  # sección → líneas de datos
    texto_saneado: str = ""


def seccionar(texto: str) -> TextoSeccionado:
    """
    Separa el texto en secciones y arma ``texto_saneado`` sin las que WNTR no lee.

    Las líneas de las secciones conocidas se conservan tal cual (con sus
    comentarios); las de las desconocidas se quitan y se cuentan en
    ``ignoradas``. Todo lo que sigue a ``[END]`` se conserva sin tocar.
    """
    resultado = TextoSeccionado()
    salida: list[str] = []
    actual: str | None = None
    descartando = False
    terminado = False
    for num, linea in enumerate(texto.splitlines(), start=1):
        if terminado:
            salida.append(linea)
            continue
        limpia = linea.strip()
        if limpia.startswith("["):
            cabecera = _normalizar_cabecera(limpia.split(None, 1)[0])
            if cabecera == "[END]":
                terminado = True
                descartando = False
                salida.append(linea)
                continue
            actual = cabecera
            descartando = cabecera not in SECCIONES_WNTR
            if descartando:
                resultado.ignoradas.setdefault(cabecera, 0)
            else:
                resultado.secciones.setdefault(cabecera, [])
                salida.append(linea)
            continue
        if descartando:
            datos = limpia.split(";", 1)[0].strip()
            if datos and actual is not None:
                resultado.ignoradas[actual] += 1
            continue
        salida.append(linea)
        datos = limpia.split(";", 1)[0].strip()
        if datos and actual is not None:
            resultado.secciones[actual].append((num, datos))
    resultado.texto_saneado = "\n".join(salida) + "\n"
    return resultado


def quitar_linea(texto: str, numero: int) -> str:
    """Comenta la línea ``numero`` (base 1) para que WNTR la ignore, conservando la numeración."""
    lineas = texto.splitlines()
    if 1 <= numero <= len(lineas):
        lineas[numero - 1] = ";[F25 ignorada] " + lineas[numero - 1]
    return "\n".join(lineas) + "\n"


def ids_con_coordenadas(seccionado: TextoSeccionado) -> set[str]:
    """Identificadores de nodo que tienen fila en ``[COORDINATES]`` (sensible a mayúsculas, como EPANET)."""
    return {datos.split()[0] for _, datos in seccionado.secciones.get("[COORDINATES]", []) if datos.split()}


def tipos_de_valvula(seccionado: TextoSeccionado) -> dict[str, int]:
    """Conteo de válvulas por tipo según el texto (``PRV``, ``FCV``…)."""
    conteo: dict[str, int] = {}
    for _, datos in seccionado.secciones.get("[VALVES]", []):
        partes = datos.split()
        if len(partes) >= 5:
            tipo = partes[4].upper()
            conteo[tipo] = conteo.get(tipo, 0) + 1
    return conteo


def lineas_de(seccionado: TextoSeccionado, seccion: str) -> int:
    """Número de líneas de datos de una sección."""
    return len(seccionado.secciones.get(seccion, []))
