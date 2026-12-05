# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Sectores declarados en ``[TAGS]`` del modelo (paso 0A de F27).

EPANET permite etiquetar cada nudo en ``[TAGS]`` (``NODE <id> <etiqueta>``) y
muchos modeladores usan esa etiqueta para el sector hidráulico (``Z1``…``Z5`` en
la red de demostración del usuario). Criterio, declarado en el informe previo:

- se toman las etiquetas de los nudos (uniones, tanques y embalses); las de
  tipo de elemento conocidas (``HIDRANTE``/``HYDRANT``) no son sectores;
- hay sectores si quedan entre 2 y 200 etiquetas distintas y cubren al menos el
  30 % de los nudos (con menos, la etiqueta parece otra cosa y no se inventa
  una sectorización); los nudos sin etiqueta quedan "sin sector".
"""

from __future__ import annotations

from collections import Counter
from typing import Any

ETIQUETAS_NO_SECTOR = ("HIDRANTE", "HYDRANT")
MIN_SECTORES = 2
MAX_SECTORES = 200
COBERTURA_MINIMA = 0.30
LARGO_MAXIMO = 64


def _etiqueta(nodo: Any) -> str | None:
    tag = str(getattr(nodo, "tag", None) or "").strip()
    if not tag or any(e in tag.upper() for e in ETIQUETAS_NO_SECTOR):
        return None
    return tag[:LARGO_MAXIMO]


def sectores_de_tags(wn: Any) -> dict[str, str]:
    """``{nudo: sector}`` si el modelo declara sectores según el criterio del módulo; si no, vacío."""
    nombres = list(wn.node_name_list)
    if not nombres:
        return {}
    etiquetas = {n: e for n in nombres if (e := _etiqueta(wn.get_node(n))) is not None}
    distintas = set(etiquetas.values())
    if not MIN_SECTORES <= len(distintas) <= MAX_SECTORES:
        return {}
    if len(etiquetas) / len(nombres) < COBERTURA_MINIMA:
        return {}
    return etiquetas


def resumen_sectores(wn: Any) -> dict[str, Any]:
    """Lo que el informe previo muestra: cuántos sectores, cuáles y cuántos nudos tiene cada uno."""
    asignados = sectores_de_tags(wn)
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
    else:
        mensaje = "El modelo no declara sectores en [TAGS]."
    return {
        "detectados": detectados,
        "codigos": sorted(conteo),
        "nodos_por_sector": dict(sorted(conteo.items())),
        "nodos_sin_sector": total - len(asignados),
        "criterio": (
            "Etiquetas de nudos en [TAGS] (sin HIDRANTE/HYDRANT); entre "
            f"{MIN_SECTORES} y {MAX_SECTORES} distintas que cubran al menos el {int(COBERTURA_MINIMA * 100)} % "
            "de los nudos."
        ),
        "mensaje": mensaje,
    }
