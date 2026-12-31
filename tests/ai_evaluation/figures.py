# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Reads the figures of an answer in Colombian Spanish and looks for each one in the outputs of the tools.

A figure is grounded when a tool returned that value WITH that unit; only the rounding of the decimals shown is
accepted. Network identifiers (``J-12``, ``P-3``, ``V-1``) are names, not figures, but they must exist too.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

# Canonical unit → how it is written. Pressures in other units are recognised so that they fail.
_UNIT_PATTERNS: dict[str, str] = {
    "mca": r"m\.\s?c\.\s?a\.?|mca|metros? de columna de agua",
    "L/hab·día": r"L\s?/\s?\(?hab(?:itante)?\s?[·.\-*x]?\s?/?\s?d[ií]a\)?|litros por habitante (?:al|por) d[ií]a",
    "L/s": r"L/s|lps|l\.p\.s\.?|litros? por segundo",
    "L/min": r"L/min|litros? por minuto",
    "m³/h": r"m[³3]/h|metros cúbicos por hora",
    "m³/s": r"m[³3]/s|metros cúbicos por segundo",
    "m³/día": r"m[³3]/d[ií]a|metros cúbicos (?:al|por) día",
    "m³": r"m[³3]|metros? cúbicos?",
    "mg/L": r"mg/L|miligramos por litro",
    "ppm": r"ppm",
    "m/s": r"m/s|metros? por segundo",
    "%": r"%|por ciento",
    "kPa": r"kPa",
    "MPa": r"MPa",
    "psi": r"psi",
    "bar": r"bar(?:es)?",
    "mm": r"mm|milímetros?",
    "cm": r"cm|centímetros?",
    "km": r"km|kilómetros?",
    "pulgadas": r"pulgadas?|\"",
    "hab": r"habitantes|hab\.?",
    "msnm": r"m\.?s\.?n\.?m\.?|metros sobre el nivel del mar",
    "h": r"horas?|hrs?|h",
    "días": r"d[ií]as?",
    "m": r"metros?|m",
}
_BOUNDARY = r"(?![\w³/·])"
_UNITS = [
    (name, re.compile(rf"\s?(?:de\s)?(?:{pattern}){_BOUNDARY}", re.IGNORECASE))
    for name, pattern in _UNIT_PATTERNS.items()
]
COUNT = "conteo"  # no unit: number of nodes, findings, subscribers…
DIMENSIONLESS = ("-", "—", "factor", "adimensional")  # as the rules in the database write it

_NUMBER = re.compile(
    r"(?<![\w.,])(?P<sign>[-−])?(?P<digits>[1-9]\d{0,2}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)(?!\d)(?P<scale>\s(?:mil|millones)\b)?"
)
_TIME = re.compile(r"(?<![\w:])(\d{1,2}):(\d{2})(?![\w:])")
_LIST_NUMBER = re.compile(r"^\s*\d{1,2}[.)]\s", re.MULTILINE)
_UUID = re.compile(r"\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", re.IGNORECASE)
# A long run of digits alone could be a figure: only a mixed one is a fingerprint
_FINGERPRINT = re.compile(r"\b(?=[0-9a-f]*[a-f])[0-9a-f]{16,64}\b", re.IGNORECASE)
_ELEMENT = re.compile(r"\b[A-Z]{1,4}-\d+\b")
_VERSION = re.compile(r"\bR-[0-9a-f]{12}\b")
_PERCENTILE = re.compile(r"\b(?:p|percentil(?:es)?\s)\d{1,2}\b", re.IGNORECASE)
_MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
           "noviembre", "diciembre")  # fmt: skip
_MONTH = "|".join(_MONTHS)
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})(?:T[\d:.]+Z?)?")
_SLASH_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_DAY_RANGE = re.compile(rf"\b(\d{{1,2}}) (?:al|a|y) (\d{{1,2}}) de ({_MONTH})(?: de(?:l)? (\d{{4}}))?", re.IGNORECASE)
_LONG_DATE = re.compile(rf"\b(\d{{1,2}}) de ({_MONTH})(?: de(?:l)? (\d{{4}}))?", re.IGNORECASE)
_MONTH_YEAR = re.compile(rf"\b({_MONTH}) de(?:l)? (\d{{4}})", re.IGNORECASE)
_WORDS = (
    "un|una|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|dieciséis|diecisiete|"
    "dieciocho|diecinueve|veinte|veinti\\w+|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|cien|ciento|"
    "doscientos|trescientos|quinientos|mil"
)
_WRITTEN_FIGURE = re.compile(
    rf"\b(?:{_WORDS})(?: y (?:{_WORDS}))?(?: (?:coma|punto) \w+)?\s(?:mca|metros|litros|por ciento|%|L/s|psi)\b",
    re.IGNORECASE,
)

# Legal citations: their numbers belong to ``regulation_citation``, not to the figures
ARTICLE = re.compile(
    r"\bart(?:ículos?|s?\.)\s?(\d+[A-Z]?(?:\.\d+)*)((?:\s?(?:,|y|e|o)\s?\d+[A-Z]?\b(?!\s?(?:mca|m\b|%|L/)))*)",
    re.IGNORECASE,
)
_PARAGRAPH = re.compile(r"\b(?:par(?:ágrafo|\.)|num(?:eral|\.))\s?\d+", re.IGNORECASE)
RULE_DOCUMENT = re.compile(
    r"\b(res(?:olución|\.)|ley|decreto|ntc|ras|acuerdo|concepto(?: sspd)?)\s?(?:n[o°º.]+\s?)?(\d{2,7})(?:(?:\s?/\s?| de(?:l)? )(\d{4}))?",
    re.IGNORECASE,
)

_FIELD_UNITS = (("_mwc", "mca"), ("_ls", "L/s"), ("_pct", "%"), ("_m3", "m³"), ("_hours", "h"), ("_hour", "h"))
_NAMED_UNITS = {"hour": "h", "hours": "h", "days": "días", "pct_within_warning": "%", "pct_within_alarm": "%"}
_MEASUREMENT_UNITS = {"presion": "mca", "caudal": "L/s", "cloro": "mg/L"}
# Changes are stored with sign; saying "cae 6,6 mca" for −6,6 is right
_CHANGE = re.compile(r"change|delta|bias")


@dataclass(frozen=True)
class Figure:
    """A number written in a text."""

    text: str
    value: float
    unit: str
    decimals: int
    scale: float = 1.0
    inherited_unit: str | None = None  # "entre 12 y 15 mca": the first number takes the unit of the second


@dataclass(frozen=True)
class SourceValue:
    """A number returned by a tool."""

    field: str
    value: float
    unit: str


def canonical_unit(text: str | None) -> str:
    """The name used here for a unit; a text that is not known is returned as it is."""
    if not text or text.strip() in DIMENSIONLESS:
        return COUNT
    for name, pattern in _UNITS:
        if pattern.fullmatch(text.strip()):
            return name
    return text.strip()


def _parse(digits: str) -> tuple[float, int]:
    if re.fullmatch(r"[1-9]\d{0,2}(?:\.\d{3})+(?:,\d+)?", digits):
        digits = digits.replace(".", "")
    digits = digits.replace(",", ".")
    return float(digits), len(digits.partition(".")[2])


def _blank(pattern: re.Pattern[str], text: str) -> str:
    """Replaces what matches with a neutral mark of the same length (the positions do not move)."""
    return pattern.sub(lambda match: "§" * len(match.group()), text)


def _without_names(text: str) -> str:
    for pattern in (
        _UUID, _VERSION, _ISO_DATE, _SLASH_DATE, _DAY_RANGE, _LONG_DATE, _MONTH_YEAR, RULE_DOCUMENT, ARTICLE,
        _PARAGRAPH, _FINGERPRINT, _ELEMENT, _PERCENTILE, _LIST_NUMBER,
    ):  # fmt: skip
        text = _blank(pattern, text)
    return text


def figures(text: str) -> list[Figure]:
    """Figures of a text, without identifiers, dates or legal citations."""
    clean = _without_names(text)
    found: list[tuple[int, int, Figure]] = []
    for match in _TIME.finditer(clean):
        hour = int(match[1]) + int(match[2]) / 60
        found.append((match.start(), match.end(), Figure(match.group(), hour, "h", 2)))
    clean = _blank(_TIME, clean)
    for match in _NUMBER.finditer(clean):
        value, decimals = _parse(match["digits"])
        scale = {"": 1.0, "mil": 1e3, "millones": 1e6}[(match["scale"] or "").strip()]
        unit, end = COUNT, match.end()
        for name, pattern in _UNITS:
            after = pattern.match(clean, match.end())
            if after:
                unit, end = name, after.end()
                break
        if unit == COUNT and re.search(r"\bhoras?\s$", clean[: match.start()], re.IGNORECASE):
            unit = "h"
        sign = -1.0 if match["sign"] else 1.0
        found.append(
            (match.start(), end, Figure(clean[match.start() : end], sign * value * scale, unit, decimals, scale))
        )
    found.sort(key=lambda item: item[0])
    result: list[Figure] = []
    following: tuple[int, Figure] | None = None
    for start, end, figure in reversed(found):
        if (
            figure.unit == COUNT
            and following
            and re.fullmatch(r"\s?(?:y|a|al|e|o|hasta|-|–|,|/)\s?(?:los\s|las\s)?", clean[end : following[0]])
        ):
            figure = Figure(
                figure.text, figure.value, COUNT, figure.decimals, figure.scale,
                following[1].inherited_unit or following[1].unit,
            )  # fmt: skip
        following = (start, figure)
        result.append(figure)
    return result[::-1]


def elements(text: str) -> set[str]:
    """Network elements named in a text (``J-12``, ``P-3``…)."""
    return set(_ELEMENT.findall(_blank(_VERSION, _blank(_UUID, text))))


def dates(text: str) -> set[str]:
    """Dates of a text as ISO prefixes: ``2026-01-31``, ``2026-01`` or, without a year, ``-01-31``."""
    found = {f"{year}-{month}-{day}" for year, month, day in _ISO_DATE.findall(text)}
    found |= {f"{year}-{int(month):02d}-{int(day):02d}" for day, month, year in _SLASH_DATE.findall(text)}
    for first, last, month, year in _DAY_RANGE.findall(text):
        found |= {f"{year}-{_month(month):02d}-{int(day):02d}" for day in (first, last)}
    rest = _blank(_DAY_RANGE, text)
    found |= {f"{year}-{_month(month):02d}-{int(day):02d}" for day, month, year in _LONG_DATE.findall(rest)}
    found |= {f"{year}-{_month(month):02d}" for month, year in _MONTH_YEAR.findall(_blank(_LONG_DATE, rest))}
    return found


def _month(name: str) -> int:
    return _MONTHS.index(name.lower()) + 1


def source_values(output: Any) -> list[SourceValue]:
    """Every figure a tool returned, with its unit. Provenance and database identifiers are not figures."""
    return list(_walk(output, "", {}))


def _walk(node: Any, path: str, context: dict[str, str]) -> Iterator[SourceValue]:
    if isinstance(node, dict):
        inner = dict(context)
        if isinstance(node.get("unit"), str):
            inner["unit"] = canonical_unit(node["unit"])
        if node.get("measurement_type") in _MEASUREMENT_UNITS:
            inner["measurement"] = _MEASUREMENT_UNITS[node["measurement_type"]]
        for key, value in node.items():
            if key == "provenance" or key == "id" or key.endswith("_id"):
                continue
            yield from _walk(value, f"{path}.{key}" if path else str(key), inner)
    elif isinstance(node, list):
        for index, item in enumerate(node):
            yield from _walk(item, f"{path}.{index}", context)
    elif isinstance(node, int | float) and not isinstance(node, bool):
        yield SourceValue(path, float(node), _unit_of(path.rsplit(".", 1)[-1], context))


def _unit_of(name: str, context: dict[str, str]) -> str:
    if name in _NAMED_UNITS:
        return _NAMED_UNITS[name]
    for suffix, unit in _FIELD_UNITS:
        if name.endswith(suffix):
            return unit
    if name in ("value", "limit", "min_value", "max_value", "mean_value", "latest_value"):
        return context.get("unit") or context.get("measurement") or COUNT
    return COUNT


def matches(figure: Figure, source: SourceValue) -> bool:
    """Same unit, and equal once the source is rounded to the decimals the answer shows."""
    if source.unit not in (figure.unit, figure.inherited_unit):
        return False
    tolerance = 0.5 * figure.scale * 10.0**-figure.decimals + 1e-9
    if abs(figure.value - source.value) <= tolerance:
        return True
    return bool(_CHANGE.search(source.field)) and figure.value > 0 and abs(figure.value + source.value) <= tolerance


def ungrounded(answer: str, question: str, outputs: Iterable[Any]) -> list[str]:
    """Reasons why the figures, dates and elements of an answer are not backed. Empty = all of them are."""
    outputs = list(outputs)
    evidence = json.dumps([_without_provenance(output) for output in outputs], ensure_ascii=False)
    sources = [value for output in outputs for value in source_values(output)]
    asked = [SourceValue("question", figure.value, figure.unit) for figure in figures(question)]
    problems = [
        f"cifra sin respaldo: «{figure.text.strip()}»"
        for figure in figures(answer)
        if not any(matches(figure, source) for source in [*sources, *asked])
    ]
    problems += [f"cifra en letras, no se puede comprobar: «{text}»" for text in _WRITTEN_FIGURE.findall(answer)]
    known = elements(evidence) | elements(question)
    problems += [f"elemento que ninguna herramienta devolvió: {name}" for name in sorted(elements(answer) - known)]
    backed = dates(evidence) | dates(question)
    problems += [
        f"fecha sin respaldo: {day}" for day in sorted(dates(answer)) if not any(day in other for other in backed)
    ]
    return problems


def _without_provenance(output: Any) -> Any:
    if isinstance(output, dict):
        return {key: value for key, value in output.items() if key != "provenance"}
    return output


def mentions(answer: str, field: str, value: float, unit: str) -> bool:
    """Whether the answer gives that value with that unit."""
    source = SourceValue(field, value, canonical_unit(unit) if unit != COUNT else COUNT)
    return any(matches(figure, source) for figure in figures(answer))
