# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Sectores declarados en ``[TAGS]`` del modelo (paso 0A de F27).

EPANET permite etiquetar cada nudo en ``[TAGS]`` (``NODE <id> <etiqueta>``) y
muchos modeladores usan esa etiqueta para el sector hidráulico (``Z1``…``Z5`` en
la red de demostración del usuario). Criterio, declarado en el informe previo:

- se toman las etiquetas de las **uniones** (F27b, D-F11-1: las de tanques y
  embalses nombran la estructura, no un sector);
- no son sectores las etiquetas de tipo de elemento o de instrumento
  (``HIDRANTE``, ``SENSOR``, ``TANQUE``, ``PTAP``, ``BOMBA``…: ver
  :data:`ETIQUETAS_NO_SECTOR`) ni las que marcan muy pocos nudos (menos de
  :data:`MIN_NUDOS_SECTOR` o del 1 % de los nudos: un sensor o una estructura,
  no un sector). El informe previo dice cuáles descartó y por qué;
- hay sectores si quedan entre 2 y 200 etiquetas distintas y cubren al menos el
  30 % de los nudos (con menos, la etiqueta parece otra cosa y no se inventa
  una sectorización); los nudos sin etiqueta quedan "sin sector".

Verificación en el PC del usuario (5-dic-2026): una red con 5 sectores y
etiquetas de sensores, tanques y la PTAP salía con 27 "sectores".
"""

from __future__ import annotations

from collections import Counter
from typing import Any

ETIQUETAS_NO_SECTOR = (
    "HIDRANTE",
    "HYDRANT",
    "SENSOR",
    "MEDIDOR",
    "MACROMEDIDOR",
    "METER",
    "LOGGER",
    "TANQUE",
    "TANK",
    "PTAP",
    "PLANTA",
    "BOMBA",
    "PUMP",
    "VALVULA",
    "VÁLVULA",
    "VALVE",
    "EMBALSE",
    "RESERVOIR",
)
MIN_NUDOS_SECTOR = 3
FRACCION_MINIMA_SECTOR = 0.01
MIN_SECTORES = 2
MAX_SECTORES = 200
COBERTURA_MINIMA = 0.30
LARGO_MAXIMO = 64


def _etiqueta_cruda(nodo: Any) -> str | None:
    tag = str(getattr(nodo, "tag", None) or "").strip()
    return tag[:LARGO_MAXIMO] if tag else None


def _es_union(nodo: Any) -> bool:
    return getattr(nodo, "node_type", "Junction") == "Junction"


def clasificar_etiquetas(wn: Any) -> tuple[dict[str, str], dict[str, str]]:
    """``({nudo: sector}, {etiqueta descartada: motivo})`` antes de aplicar el criterio global."""
    nombres = list(wn.node_name_list)
    candidatas: dict[str, str] = {}
    descartadas: dict[str, str] = {}
    for n in nombres:
        nodo = wn.get_node(n)
        tag = _etiqueta_cruda(nodo)
        if tag is None:
            continue
        if any(e in tag.upper() for e in ETIQUETAS_NO_SECTOR):
            descartadas.setdefault(tag, "nombra un elemento o instrumento, no un sector")
        elif not _es_union(nodo):
            descartadas.setdefault(tag, "etiqueta de un tanque o embalse")
        else:
            candidatas[n] = tag
    conteo = Counter(candidatas.values())
    minimo = max(MIN_NUDOS_SECTOR, int(FRACCION_MINIMA_SECTOR * len(nombres)))
    pocas = {t for t, c in conteo.items() if c < minimo}
    for t in pocas:
        descartadas[t] = f"marca {conteo[t]} nudo(s), menos de {minimo}: un punto, no un sector"
    # una etiqueta descartada en un tanque puede seguir siendo sector en uniones
    sectores = {n: t for n, t in candidatas.items() if t not in pocas}
    for t in set(sectores.values()):
        descartadas.pop(t, None)
    return sectores, descartadas


def sectores_de_tags(wn: Any) -> dict[str, str]:
    """``{nudo: sector}`` si el modelo declara sectores según el criterio del módulo; si no, vacío."""
    nombres = list(wn.node_name_list)
    if not nombres:
        return {}
    etiquetas, _ = clasificar_etiquetas(wn)
    distintas = set(etiquetas.values())
    if not MIN_SECTORES <= len(distintas) <= MAX_SECTORES:
        return {}
    if len(etiquetas) / len(nombres) < COBERTURA_MINIMA:
        return {}
    return etiquetas


def resumen_sectores(wn: Any) -> dict[str, Any]:
    """Lo que el informe previo muestra: cuántos sectores, cuáles y cuántos nudos tiene cada uno."""
    asignados = sectores_de_tags(wn)
    _, descartadas = clasificar_etiquetas(wn) if wn.node_name_list else ({}, {})
    conteo = Counter(asignados.values())
    total = len(wn.node_name_list)
    detectados = len(conteo)
    if detectados:
        mensaje = (
            f"{detectados} sectores en [TAGS] ({', '.join(sorted(conteo)[:10])}"
            f"{'…' if detectados > 10 else ''}): se importan como sectores de la red."
        )
        if len(asignados) < total:
            mensaje += f" {total - len(asignados)} nudos no tienen sector."
        if descartadas:
            mensaje += (
                f" {len(descartadas)} etiquetas no se toman como sector (sensores, tanques, estructuras o puntos "
                "aislados): ver el detalle."
            )
    else:
        mensaje = "El modelo no declara sectores en [TAGS]."
    return {
        "detectados": detectados,
        "codigos": sorted(conteo),
        "nodos_por_sector": dict(sorted(conteo.items())),
        "nodos_sin_sector": total - len(asignados),
        "etiquetas_descartadas": dict(sorted(descartadas.items())[:50]),
        "criterio": (
            "Etiquetas de las uniones en [TAGS], sin las de elementos o instrumentos (hidrante, sensor, tanque, PTAP, "
            f"bomba, válvula…) ni las que marcan menos de {MIN_NUDOS_SECTOR} nudos o del "
            f"{int(FRACCION_MINIMA_SECTOR * 100)} % de la red; entre {MIN_SECTORES} y {MAX_SECTORES} distintas que "
            f"cubran al menos el {int(COBERTURA_MINIMA * 100)} % de los nudos."
        ),
        "mensaje": mensaje,
    }
