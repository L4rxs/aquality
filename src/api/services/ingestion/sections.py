# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Reads the sections of an ``.inp`` from the text already decoded.

WNTR (1.5) knows the sections of EPANET 2.2 and **rejects the whole file** when it meets one
it does not know (for example ``[LEAKAGE]`` of EPANET 2.3). Here the sections are split, the
ones WNTR does not read are removed, and they are returned so the preliminary report lists
them as not supported: nothing is silently discarded.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field

# Sections WNTR 1.5 reads (wntr.epanet.io._INP_SECTIONS).
WNTR_SECTIONS: tuple[str, ...] = (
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
# What each section that EPANET knows and WNTR does not is for (reported like this).
EPANET_ONLY_SECTIONS: dict[str, str] = {
    "[LEAKAGE]": "Fugas por tubería de EPANET 2.3 (FAVAD); no se simulan: use [EMITTERS] para fugas por presión.",
}
# Drawing-only sections: they are read but do not change the hydraulics.
DRAWING_ONLY_SECTIONS = ("[LABELS]", "[BACKDROP]", "[TAGS]")


def _normalize_header(header: str) -> str:
    """Like WNTR: tolerates one 'S' more or less (``[JUNCTION]``)."""
    sec = header.upper()
    if sec in WNTR_SECTIONS or sec == "[END]":
        return sec
    conn_s = sec.replace("]", "S]")
    if conn_s in WNTR_SECTIONS:
        return conn_s
    without_s = sec.replace("S]", "]")
    if without_s in WNTR_SECTIONS:
        return without_s
    return sec


@dataclass
class SectionedText:
    """Sections of the file (lines without comments, with their number) and what was set aside."""

    sections: OrderedDict[str, list[tuple[int, str]]] = field(default_factory=OrderedDict)
    ignored: dict[str, int] = field(default_factory=dict)  # section → data lines
    sanitized_text: str = ""


def split_sections(text_value: str) -> SectionedText:
    """
    Splits the text into sections and builds ``sanitized_text`` without those WNTR does not read.

    The lines of the known sections are kept as they are (with their comments); those of the
    unknown ones are removed and counted as ignored. Everything after ``[END]`` is kept
    untouched.
    """
    result = SectionedText()
    output: list[str] = []
    current: str | None = None
    discarding = False
    finished = False
    for num, line in enumerate(text_value.splitlines(), start=1):
        if finished:
            output.append(line)
            continue
        cleaned = line.strip()
        if cleaned.startswith("["):
            header = _normalize_header(cleaned.split(None, 1)[0])
            if header == "[END]":
                finished = True
                discarding = False
                output.append(line)
                continue
            current = header
            discarding = header not in WNTR_SECTIONS
            if discarding:
                result.ignored.setdefault(header, 0)
            else:
                result.sections.setdefault(header, [])
                output.append(line)
            continue
        if discarding:
            data = cleaned.split(";", 1)[0].strip()
            if data and current is not None:
                result.ignored[current] += 1
            continue
        output.append(line)
        data = cleaned.split(";", 1)[0].strip()
        if data and current is not None:
            result.sections[current].append((num, data))
    result.sanitized_text = "\n".join(output) + "\n"
    return result


def remove_line(text_value: str, number: int) -> str:
    """Comments out the line ``number`` (base 1) so WNTR ignores it, keeping the numbering."""
    lines = text_value.splitlines()
    if 1 <= number <= len(lines):
        lines[number - 1] = ";[F25 ignorada] " + lines[number - 1]
    return "\n".join(lines) + "\n"


def ids_with_coordinates(sectioned: SectionedText) -> set[str]:
    """Node identifiers with a row in ``[COORDINATES]`` (case-sensitive, like EPANET)."""
    return {data.split()[0] for _, data in sectioned.sections.get("[COORDINATES]", []) if data.split()}


def valve_types(sectioned: SectionedText) -> dict[str, int]:
    """Count of valves by type according to the text (``PRV``, ``FCV``…)."""
    count_value: dict[str, int] = {}
    for _, data in sectioned.sections.get("[VALVES]", []):
        parts = data.split()
        if len(parts) >= 5:
            kind = parts[4].upper()
            count_value[kind] = count_value.get(kind, 0) + 1
    return count_value


def lines_of(sectioned: SectionedText, section: str) -> int:
    """Number of data lines of a section."""
    return len(sectioned.sections.get(section, []))
