# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Sectors declared in the model's ``[TAGS]`` (F27 step 0A).

EPANET allows tagging each node in ``[TAGS]`` (``NODE <id> <tag>``) and many modellers use
that tag for the hydraulic sector (``Z1``…``Z5`` in the user's demonstration network).
Criterion, stated in the preliminary report:

- the tags of the **junctions** are used (F27b, D-F11-1: those of tanks and reservoirs name
  the structure, not a sector);
- tags for a type of element or instrument (``HIDRANTE``, ``SENSOR``, ``TANQUE``, ``PTAP``,
  ``BOMBA``…: see :data:`NON_SECTOR_TAGS`) are not sectors, nor are those that mark very few
  nodes (fewer than :data:`MIN_SECTOR_JUNCTIONS` or than 1 % of the nodes: a sensor or a
  structure, not a sector). The preliminary report says which ones it discarded and why;
- there are sectors if between 2 and 200 different tags remain and they cover at least 30 %
  of the nodes (with less, the tag looks like something else and no sectorization is made
  up); nodes without a tag stay "sin sector".

Check on the user's PC (5 Dec 2026): a network with 5 sectors and tags for sensors, tanks
and the treatment plant showed up with 27 "sectors".

Full tags (F24a): WNTR only stores the first word of the tag (``NODE BQ_1 San Jose`` ended
as "San"), and with quotes it stores the quote. :func:`apply_tags` reads ``[TAGS]`` again
from the text and leaves the whole tag in the model: what is between quotes or, without
quotes, the rest of the line. Those with spaces and no quotes are reported in the
preliminary report: EPANET only reads their first word, so the file does not behave the same
there.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

NON_SECTOR_TAGS = (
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
MIN_SECTOR_JUNCTIONS = 3
MIN_SECTOR_FRACTION = 0.01
MIN_SECTORS = 2
MAX_SECTORS = 200
MIN_COVERAGE = 0.30
MAX_LENGTH = 64


def read_tags(sectioned: Any) -> tuple[dict[tuple[str, str], str], list[dict[str, Any]]]:
    """
    ``({(NODE|LINK, id): full tag}, [tags with spaces and no quotes])``.

    ``sectioned`` is the file's :class:`SectionedText` (lines already without comments). Each
    warning has the line, the element and the tag read.
    """
    tags: dict[tuple[str, str], str] = {}
    unquoted: list[dict[str, Any]] = []
    for num, data in sectioned.sections.get("[TAGS]", []):
        fields = data.split(None, 2)
        if len(fields) < 3 or fields[0].upper() not in ("NODE", "LINK"):
            continue
        kind, eid, rest = fields[0].upper(), fields[1], fields[2].strip()
        if rest.startswith('"'):
            shutdown = rest.find('"', 1)
            tag = (rest[1:shutdown] if shutdown > 0 else rest[1:]).strip()
        else:
            words = rest.split()
            tag = " ".join(words)
            if len(words) > 1:
                unquoted.append({"linea": num, "tipo": kind, "id": eid, "etiqueta": tag[:MAX_LENGTH]})
        if tag:
            tags[(kind, eid)] = tag
    return tags, unquoted


def apply_tags(wn: Any, sectioned: Any) -> list[dict[str, Any]]:
    """Leaves in ``wn`` the full tag of each node and link; returns those with spaces and no quotes."""
    tags, unquoted = read_tags(sectioned)
    if not tags:
        return unquoted
    junctions = set(wn.node_name_list)
    links = set(wn.link_name_list)
    for (kind, eid), tag in tags.items():
        if kind == "NODE" and eid in junctions:
            wn.get_node(eid).tag = tag
        elif kind == "LINK" and eid in links:
            wn.get_link(eid).tag = tag
    return unquoted


def unquoted_tags_notice(unquoted: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Problem in the preliminary report for tags with spaces and no quotes; ``None`` if there are none."""
    if not unquoted:
        return None
    distinct_items = list(dict.fromkeys(x["etiqueta"] for x in unquoted))
    return {
        "codigo": "ETIQUETAS_CON_ESPACIOS",
        "severidad": "advertencia",
        "mensaje": (
            f"{len(unquoted)} etiqueta{'s' if len(unquoted) > 1 else ''} de [TAGS] "
            f"tiene{'n' if len(unquoted) > 1 else ''} espacios sin comillas (p. ej. «{distinct_items[0]}»). "
            "La plataforma toma la etiqueta completa, pero EPANET solo lee la primera palabra: "
            'póngalas entre comillas ("San Jose") para que el archivo funcione igual en los dos'
        ),
        "total": len(unquoted),
        "ejemplos": [f"línea {x['linea']}: {x['tipo']} {x['id']} {x['etiqueta']}" for x in unquoted[:5]],
    }


def _raw_tag(node: Any) -> str | None:
    tag = str(getattr(node, "tag", None) or "").strip()
    return tag[:MAX_LENGTH] if tag else None


def _is_junction(node: Any) -> bool:
    return getattr(node, "node_type", "Junction") == "Junction"


def classify_tags(wn: Any) -> tuple[dict[str, str], dict[str, str]]:
    """``({node: sector}, {discarded tag: reason})`` before applying the global criterion."""
    names = list(wn.node_name_list)
    candidate_items: dict[str, str] = {}
    discarded: dict[str, str] = {}
    for n in names:
        node = wn.get_node(n)
        tag = _raw_tag(node)
        if tag is None:
            continue
        if any(e in tag.upper() for e in NON_SECTOR_TAGS):
            discarded.setdefault(tag, "nombra un elemento o instrumento, no un sector")
        elif not _is_junction(node):
            discarded.setdefault(tag, "etiqueta de un tanque o embalse")
        else:
            candidate_items[n] = tag
    count_value = Counter(candidate_items.values())
    minimum = max(MIN_SECTOR_JUNCTIONS, int(MIN_SECTOR_FRACTION * len(names)))
    few = {t for t, c in count_value.items() if c < minimum}
    for t in few:
        discarded[t] = f"marca {count_value[t]} nudo(s), menos de {minimum}: un punto, no un sector"
    # a tag discarded on a tank may still be a sector on junctions
    sectors = {n: t for n, t in candidate_items.items() if t not in few}
    for t in set(sectors.values()):
        discarded.pop(t, None)
    return sectors, discarded


def sectors_from_tags(wn: Any) -> dict[str, str]:
    """``{node: sector}`` if the model declares sectors by the module's criterion; otherwise empty."""
    names = list(wn.node_name_list)
    if not names:
        return {}
    tags, _ = classify_tags(wn)
    distinct_items = set(tags.values())
    if not MIN_SECTORS <= len(distinct_items) <= MAX_SECTORS:
        return {}
    if len(tags) / len(names) < MIN_COVERAGE:
        return {}
    return tags


def sectors_summary(wn: Any) -> dict[str, Any]:
    """What the preliminary report shows: how many sectors, which ones and how many nodes each has."""
    assigned_items = sectors_from_tags(wn)
    _, discarded = classify_tags(wn) if wn.node_name_list else ({}, {})
    count_value = Counter(assigned_items.values())
    total = len(wn.node_name_list)
    detected_items = len(count_value)
    if detected_items:
        message = (
            f"{detected_items} sectores en [TAGS] ({', '.join(sorted(count_value)[:10])}"
            f"{'…' if detected_items > 10 else ''}): se importan como sectores de la red."
        )
        if len(assigned_items) < total:
            message += f" {total - len(assigned_items)} nudos no tienen sector."
        if discarded:
            message += (
                f" {len(discarded)} etiquetas no se toman como sector (sensores, tanques, estructuras o puntos "
                "aislados): ver el detalle."
            )
    else:
        message = "El modelo no declara sectores en [TAGS]."
    return {
        "detectados": detected_items,
        "codigos": sorted(count_value),
        "nodos_por_sector": dict(sorted(count_value.items())),
        "nodos_sin_sector": total - len(assigned_items),
        "etiquetas_descartadas": dict(sorted(discarded.items())[:50]),
        "criterio": (
            "Etiquetas de las uniones en [TAGS], sin las de elementos o instrumentos (hidrante, sensor, tanque, PTAP, "
            f"bomba, válvula…) ni las que marcan menos de {MIN_SECTOR_JUNCTIONS} nudos o del "
            f"{int(MIN_SECTOR_FRACTION * 100)} % de la red; entre {MIN_SECTORS} y {MAX_SECTORS} distintas que "
            f"cubran al menos el {int(MIN_COVERAGE * 100)} % de los nudos."
        ),
        "mensaje": message,
    }
