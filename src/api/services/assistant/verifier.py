# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Reads the figures of an answer in Colombian Spanish and looks for each one in the outputs of the tools.

A figure is grounded when a tool returned that value WITH that unit; only the rounding of the decimals shown is
accepted. Network identifiers (``J-12``, ``P-3``, ``V-1``) are names, not figures, but they must exist too.

The assistant (``verify_answer``) and the evaluation bank (``tests/ai_evaluation``) use this same module. It only needs
the standard library, because the bank runs in an environment without the product's dependencies. The assistant is
stricter than the bank in one thing: a figure of the question is not a backing, only the outputs of the tools are.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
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
    # No tool uses these: without them "14 atm" would read as a count of 14 and a count of 14 nodes would back it
    "atm": r"atm|atm[óo]sferas?",
    "mbar": r"[dm]bar(?:es)?",
    "kg/cm²": r"kgf?\s?/\s?cm[²2]|kilogramos? por cent[íi]metro cuadrado",
    "Pa": r"h?Pa|(?:hecto|kilo|mega)?pascal(?:es)?",
    "gal/min": r"gpm|galones por minuto",
    "gal": r"gal(?:ones|[óo]n)?\.?",
    "L": r"litros?|L",
    "pies": r"pies?|ft",
    "min": r"min(?:utos?)?\.?",
    "s": r"segundos?|seg\.?",
    "wk": r"semanas?",
    "meses": r"mes(?:es)?",
    "años": r"años?",
    "COP": r"pesos|COP|USD|d[óo]lares",
    "kW": r"kWh?|HP|kilovatios?(?:[- ]hora)?",
    "°C": r"°\s?C|grados?",
    "ha": r"ha|hect[áa]reas?",
    "kg": r"kg|kilos?|kilogramos?",
    "veces": r"veces|vez",
    # Units of some rules ("3 hidrantes", "5 sigma"): a count of something else does not back them
    "hidrantes": r"hidrantes?",
    "sigma": r"sigmas?",
    "C": r"C",
}
# Any other unit with a bar, a middle dot or an exponent ("N/m²", "m³/min")
_COMPOUND_UNIT = re.compile(r"\s?\(?((?:[^\W\d_]{1,5}[²³]?[/·])+[^\W\d_]{1,6}[²³]?|[^\W\d_]{1,3}[²³])(?![\w³/·])")
_BOUNDARY = r"(?![\w³/·])"
_UNITS = [
    (name, re.compile(rf"\s?(?:de\s)?\(?(?:{pattern}){_BOUNDARY}", re.IGNORECASE))
    for name, pattern in _UNIT_PATTERNS.items()
]
COUNT = "conteo"  # no unit: number of nodes, findings, subscribers…
DIMENSIONLESS = ("-", "—", "factor", "adimensional")  # as the rules in the database write it

_NUMBER = re.compile(
    r"(?<![\w.,])(?P<sign>[-−])?(?P<digits>[1-9]\d{0,2}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)(?!\d)(?P<scale>\s(?:mil|millones)\b)?"
)
_TIME = re.compile(r"(?<![\w:])(\d{1,2}):(\d{2})(?![\w:])")
# Not "45. mca": what follows a list number is not a unit
_LIST_NUMBER = re.compile(r"^\s*\d{1,2}[.)]\s(?!\(?(?:mca|m\.c\.a|m|L/s|%|nodos?|horas?|h)\b)", re.MULTILINE)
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
    "cero|un|una|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|dieciséis|diecisiete|"
    "dieciseis|dieciocho|diecinueve|veinte|veinti\\w+|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|cien|ciento|"
    "doscient[oa]s|trescient[oa]s|cuatrocient[oa]s|quinient[oa]s|seiscient[oa]s|setecient[oa]s|ochocient[oa]s|"
    "novecient[oa]s|mil|docenas?|decenas?|centenar(?:es)?|media|medio"
)
_WRITTEN_FIGURE = re.compile(
    rf"\b(?!una? (?:hora|d[ií]a)\b)(?:{_WORDS})(?: y (?:{_WORDS}))?(?: (?:coma|punto)(?: \w+){{1,3}}?)?\s(?:de\s)?"
    r"(?:m\.\s?c\.\s?a|mca|metros?|litros?|por ciento|L/s|lps|psi|bar(?:es)?|[km]pa|kilopascal(?:es)?|atm[óo]sferas?|"
    r"mil[íi]metros?|cent[íi]metros?|kil[óo]metros?|miligramos?|pulgadas?|horas?|d[íi]as?|minutos?|segundos?|"
    r"semanas?|mes(?:es)?|años?|galones|pesos|veces)\b",
    re.IGNORECASE,
)

# Counts written in words ("cuatro nodos"): read as figures. "un" and "una" stay out: they are usually articles
_COUNT_WORDS = {
    word: value
    for value, word in enumerate(
        "dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete "
        "dieciocho diecinueve veinte veintiún veintidós veintitrés veinticuatro veinticinco veintiséis veintisiete "
        "veintiocho veintinueve".split(),
        start=2,
    )
} | {"cero": 0, "veintiuna": 21, "cien": 100, "dieciseis": 16, "veintiun": 21, "veintidos": 22, "veintitres": 23}
_TENS = {"treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90}
_UNITS_WORDS = {"un": 1, "una": 1} | {word: value for word, value in _COUNT_WORDS.items() if 2 <= value <= 9}
_COUNTED = (
    r"(?:nodos?|tuber[ií]as?|hallazgos?|incumplimientos?|advertencias?|avisos?|usuarios?|suscriptores|"
    r"habitantes|mediciones|sensores|v[áa]lvulas?|simulaciones)"
)
_WRITTEN_COUNT = re.compile(
    rf"\b(?:(?P<tens>{'|'.join(_TENS)})(?: y (?P<units>{'|'.join(_UNITS_WORDS)}))?|(?P<word>{'|'.join(_COUNT_WORDS)}))"
    rf"(?=\s(?:de\s(?:los|las)\s)?{_COUNTED}\b)",
    re.IGNORECASE,
)
# In the strict reading no other number in words is left: "baja a doce", "quince viviendas", "se duplica"
_LOOSE_WORDS = re.compile(
    r"\b(?:(?!(?:un|una|uno|medi[ao])\b)"
    rf"(?:{_WORDS}|mill[óo]n(?:es)?|millar(?:es)?)|dobles?|triples?|cu[áa]druples?|duplic\w+|triplic\w+|mitad|tercios?|"
    r"(?:un|tres) cuartos?|un medio de (?:la|el|lo)|(?:tercera|cuarta|quinta|d[ée]cima) parte)\b",
    re.IGNORECASE,
)
# "las dos tuberías" names the ones already said: it does not count anything
_THOSE_TWO = re.compile(r"\b(?:l|est|es)[oa]s\s$", re.IGNORECASE)
_ROMAN = re.compile(r"\b[IVXLCDM]+\s?(?:m\.?c\.?a|mca|metros?|L/s|nodos?|horas?)\b")
# Emphasis of Markdown: "**12,34** mca" is the same figure as "12,34 mca"
_EMPHASIS = re.compile(r"\*+|`+|__")
# Which way a change goes, said before the figure and inside the same clause
_UP = (
    r"sub(?:e|en|i\w*|ida)|aument\w*|increment\w*|gan(?:a|an|ancia|[óo]|ar\w*)|crec\w*|elev\w*|alzas?|ascien\w*|ascend\w*|"
    r"mejor\w*|recuper\w*"
)
_DOWN = (
    r"ca(?:e|en|er\w*|y[óo]|yeron|yendo|[íi]das?)|baj(?:a|an|as|ar\w*|[óo]|ando|ad\w+)|disminu\w*|reduc\w*|reduj\w*|pierden?|"
    r"p[ée]rdidas?|perd\w*|descien\w*|descen\w*|empeor\w*|desplom\w*|merm\w*"
)
_DIRECTION = re.compile(rf"\b(?P<no>no (?:se |le )?)?(?:(?P<up>{_UP})|(?P<down>{_DOWN}))\b", re.IGNORECASE)
# Said right after the figure: "6,6 mca más alta", "6,6 mca menos", "6,6 mca de caída"
_DIRECTION_AFTER = re.compile(
    rf"\)?\s(?:(?P<down>menos|menor(?:es)?|por debajo|m[áa]s baj[oa]s?|(?:de|en) (?:la )?(?:{_DOWN}))"
    rf"|(?P<up>m[áa]s|mayor(?:es)?|por encima|adicionales|(?:de|en) (?:la )?(?:{_UP})))\b",
    re.IGNORECASE,
)
# Between the verb and the figure: another figure, a comma or a full stop starts something else
_SAME_CLAUSE = re.compile(r"[^\d.,;:]{0,60}")
# The sentence, for the strict reading: "Mayor caída: 6,3 mca en N-7 y 5,1 mca en N-8"
_REACHED = re.compile(r"(?<!\bde )\b(?:a|hasta)\s(?:los\s|unos\s|solo\s)?$", re.IGNORECASE)
_SENTENCE_START = re.compile(r"[.;!?]\s|\n")

# Digits left after reading every figure ("aprox12 mca", "1,2e3", "½"). The exponents of a unit are not digits
_UNREAD = re.compile(r"(?:(?!m[²³])[^\W\d_§])*[\d⁰¹⁴-⁹₀-₉¼-¾⅐-⅞]+\w*|(?<!m)[²³]")
# A name written in the question ("TUB_12"), which the answer may repeat to say that it does not exist
_ASKED_NAME = re.compile(r"(?<![\w-])[A-Za-z][A-Za-z_]*[-_]?\d+(?:[-_][A-Za-z0-9]+)*(?![\w-])")
_NETWORK_ELEMENT = r"(?:nodos?|nudos?|tuber[ií]as?|tanques?|v[áa]lvulas?|bombas?|sensor(?:es)?)"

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
_DIRECTED = re.compile(r"change|delta")


@dataclass(frozen=True)
class Figure:
    """A number written in a text."""

    text: str
    value: float
    unit: str
    decimals: int
    scale: float = 1.0
    inherited_unit: str | None = None  # "entre 12 y 15 mca": the first number takes the unit of the second
    direction: int = 0  # 1 = the text says it goes up, -1 = it goes down, 0 = it does not say
    # The same, looking in the whole sentence: only the strict reading uses it
    sentence_direction: int = 0
    reached: bool = False  # "baja a 6,3 mca": the pressure it reaches, not how much it changes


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


def _without_names(text: str, names: Iterable[str] = ()) -> str:
    for name in sorted(names, key=len, reverse=True):
        text = _blank(re.compile(rf"(?<![\w-]){re.escape(name)}(?![\w-])"), text)
    for pattern in (
        _UUID, _VERSION, _ISO_DATE, _SLASH_DATE, _DAY_RANGE, _LONG_DATE, _MONTH_YEAR, RULE_DOCUMENT, ARTICLE,
        _PARAGRAPH, _FINGERPRINT, _ELEMENT, _PERCENTILE, _LIST_NUMBER,
    ):  # fmt: skip
        text = _blank(pattern, text)
    return text


def figures(text: str) -> list[Figure]:
    """Figures of a text, without identifiers, dates or legal citations."""
    return _read(text)[0]


def _read(text: str, names: Iterable[str] = ()) -> tuple[list[Figure], str]:
    """Figures of a text, and the same text with them and the known ``names`` erased."""
    clean = _without_names(_EMPHASIS.sub("", text), names)
    found: list[tuple[int, int, Figure]] = []
    for match in _TIME.finditer(clean):
        hour = int(match[1]) + int(match[2]) / 60
        found.append((match.start(), match.end(), Figure(match.group(), hour, "h", 2)))
    clean = _blank(_TIME, clean)
    for match in _WRITTEN_COUNT.finditer(clean):
        if match["word"] and match["word"].lower() == "dos" and _THOSE_TWO.search(clean[: match.start()]):
            continue
        if match["tens"]:
            count = _TENS[match["tens"].lower()] + _UNITS_WORDS.get((match["units"] or "").lower(), 0)
        else:
            count = _COUNT_WORDS[match["word"].lower()]
        found.append((match.start(), match.end(), Figure(match.group(), float(count), COUNT, 0)))
    for match in _NUMBER.finditer(clean):
        value, decimals = _parse(match["digits"])
        scale = {"": 1.0, "mil": 1e3, "millones": 1e6}[(match["scale"] or "").strip()]
        unit, end = COUNT, match.end()
        for name, pattern in _UNITS:
            after = pattern.match(clean, match.end())
            if after:
                unit, end = name, after.end()
                break
        else:
            other = _COMPOUND_UNIT.match(clean, match.end())
            if other:
                unit, end = other[1], other.end()
            elif re.search(r"(?:\$|\bUS)\s?$", clean[: match.start()]):
                unit = "COP"
        if unit == COUNT and re.search(r"\bhoras?\s$", clean[: match.start()], re.IGNORECASE):
            unit = "h"
        sign = -1.0 if match["sign"] else 1.0
        found.append(
            (
                match.start(),
                end,
                Figure(
                    clean[match.start() : end],
                    sign * value * scale,
                    unit,
                    decimals,
                    scale,
                    direction=(said := _direction(clean[: match.start()], clean[end:])),
                    sentence_direction=said or _sentence_direction(clean[: match.start()]),
                    reached=bool(_REACHED.search(clean[: match.start()])),
                ),
            )
        )
    found.sort(key=lambda item: item[0])
    rest = clean
    for start, end, _ in found:
        rest = rest[:start] + "§" * (end - start) + rest[end:]
    result: list[Figure] = []
    following: tuple[int, Figure] | None = None
    for start, end, figure in reversed(found):
        if (
            figure.unit == COUNT
            and following
            and re.fullmatch(r"\s?(?:y|a|al|e|o|hasta|-|–|,|/)\s?(?:los\s|las\s)?", clean[end : following[0]])
        ):
            figure = replace(figure, inherited_unit=following[1].inherited_unit or following[1].unit)
        following = (start, figure)
        result.append(figure)
    return result[::-1], rest


def _direction(before: str, after: str) -> int:
    """Which way the text says a figure goes, from the words next to it."""
    next_to = _DIRECTION_AFTER.match(after)
    if next_to:
        return 1 if next_to["up"] else -1
    if before.endswith("+"):
        return 1
    said = list(_DIRECTION.finditer(before))
    if not said or said[-1]["no"] or not _SAME_CLAUSE.fullmatch(before, said[-1].end()):
        return 0
    return 1 if said[-1]["up"] else -1


def _sentence_direction(before: str) -> int:
    """The last direction said in the sentence, also if there are commas or other figures in between."""
    starts = [match.end() for match in _SENTENCE_START.finditer(before)]
    said = list(_DIRECTION.finditer(before, starts[-1] if starts else 0))
    if not said or said[-1]["no"]:
        return 0
    return 1 if said[-1]["up"] else -1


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


def matches(figure: Figure, source: SourceValue, *, strict: bool = False) -> bool:
    """Same unit, and equal once the source is rounded to the decimals the answer shows.

    ``strict``: a drop has to be told as a drop. "Cambia 6,6 mca" for a change of −6,6 does not say which way, and
    "baja a 6,6 mca" gives it as the pressure that is left.
    """
    if source.unit not in (figure.unit, figure.inherited_unit):
        return False
    if figure.direction and source.value and _DIRECTED.search(source.field):
        if (source.value > 0) != (figure.direction > 0):
            return False  # "sube 6,6 mca" for a change of −6,6
    if strict and _DIRECTED.search(source.field):
        if figure.reached or (source.value < 0 < figure.value and figure.sentence_direction != -1):
            return False
    tolerance = 0.5 * figure.scale * 10.0**-figure.decimals + 1e-9
    if abs(figure.value - source.value) <= tolerance:
        return True
    return bool(_CHANGE.search(source.field)) and figure.value > 0 and abs(figure.value + source.value) <= tolerance


def ungrounded(answer: str, question: str, outputs: Iterable[Any], *, trust_question: bool = True) -> list[str]:
    """Reasons why the figures, dates and elements of an answer are not backed. Empty = all of them are.

    With ``trust_question=False`` (the assistant) the reading is strict: a figure that is only in the question is not
    backed, and neither is a digit or a number in words that could not be read, a drop that is not told as a drop, or a
    norm or a fingerprint that no tool returned.
    """
    outputs = list(outputs)
    strict = not trust_question
    everything = json.dumps(outputs, ensure_ascii=False, default=str)
    if strict:
        outputs = [_without_echo(output) for output in outputs]
    evidence = json.dumps([_without_provenance(output) for output in outputs], ensure_ascii=False)
    sources = [value for output in outputs for value in source_values(output)]
    asked = [SourceValue("question", figure.value, figure.unit) for figure in figures(question)]
    names: set[str] = set()
    if strict:
        asked, names = [], _identifiers(outputs, answer) | set(_ASKED_NAME.findall(question))
    read, rest = _read(answer, names)
    problems = [
        f"cifra sin respaldo: «{figure.text.strip()}»"
        for figure in read
        if not any(matches(figure, source, strict=strict) for source in [*sources, *asked])
    ]
    if strict:
        problems += [f"cifra que no se puede leer: «{text}»" for text in _UNREAD.findall(rest)]
        problems += [
            f"número en letras, no se puede comprobar: «{match.group()}»"
            for pattern in (_LOOSE_WORDS, _ROMAN)
            for match in pattern.finditer(rest)
            if not (match.group().lower() == "dos" and _THOSE_TWO.search(rest[: match.start()]))
        ]
        problems += _unbacked_references(answer, question, outputs, everything)
    problems += [f"cifra en letras, no se puede comprobar: «{text}»" for text in _WRITTEN_FIGURE.findall(answer)]
    known = elements(evidence) | elements(question)
    problems += [f"elemento que ninguna herramienta devolvió: {name}" for name in sorted(elements(answer) - known)]
    backed = dates(evidence) | dates(question)
    problems += [
        f"fecha sin respaldo: {day}" for day in sorted(dates(answer)) if not any(day in other for other in backed)
    ]
    return problems


def citations(text: str) -> set[str]:
    """Articles and norms named in a text, in a comparable form: ``art. 61``, ``res. 799``."""
    found = set()
    for first, others in ARTICLE.findall(text):
        found |= {f"art. {number.upper()}" for number in [first, *re.findall(r"\d+[A-Z]?", others)]}
    for kind, number, _ in RULE_DOCUMENT.findall(text):
        found.add(f"{_document_kind(kind)} {int(number)}")
    return found


def _document_kind(kind: str) -> str:
    return "res." if kind.lower().startswith("res") else kind.lower()


def _dated_citations(text: str) -> set[str]:
    """Norms with their year: ``res. 330 de 2017``."""
    return {f"{_document_kind(kind)} {int(n)} de {year}" for kind, n, year in RULE_DOCUMENT.findall(text) if year}


def _paragraphs(text: str) -> set[str]:
    return {f"{match[:3].lower()} {re.sub(r'[^0-9]', '', match)}" for match in _PARAGRAPH.findall(text)}


def regulation_texts(node: Any, key: str = "") -> Iterator[str]:
    """Only the fields where the product writes the norm: a planted text elsewhere does not back a citation."""
    if isinstance(node, dict):
        for name, value in node.items():
            yield from regulation_texts(value, name)
    elif isinstance(node, list):
        for item in node:
            yield from regulation_texts(item, key)
    elif isinstance(node, str) and key in ("article", "regulation_reference", "rule_title"):
        yield node


def _unbacked_references(answer: str, question: str, outputs: list[Any], everything: str) -> list[str]:
    """Norms and fingerprints that no tool returned. The ones of the question may be repeated, as the elements are."""
    norms = "\n".join([*(text for output in outputs for text in regulation_texts(output)), question])
    problems = [
        f"cita sin respaldo: {name}"
        for read in (citations, _dated_citations, _paragraphs)
        for name in sorted(read(answer) - read(norms))
    ]
    known = f"{everything}\n{question}".lower()
    return problems + [
        f"huella sin respaldo: {match.group()[:12]}…"
        for pattern in (_UUID, _VERSION, _FINGERPRINT)
        for match in pattern.finditer(answer)
        if match.group().lower() not in known
    ]


def _without_echo(output: Any) -> Any:
    """Without what ``query_regulation`` repeats from its arguments: the model writes them, so they back nothing."""
    if isinstance(output, dict):
        return {key: value for key, value in output.items() if key not in ("parameter", "scenario")}
    return output


def _identifiers(outputs: Iterable[Any], answer: str) -> set[str]:
    """Names with digits that the tools returned. One made only of digits counts where the answer says what it is."""
    found: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, Mapping):
            for key, value in node.items():
                if key != "provenance":
                    walk(value)
        elif isinstance(node, list | tuple):
            for value in node:
                walk(value)
        elif isinstance(node, str) and len(node) <= 120 and re.search(r"\d", node) and not re.search(r"\s", node):
            found.add(node)

    walk(list(outputs))
    # "45mca" is a figure, not the name of an element
    named = {name for name in found if re.search(r"[^\W\d_]", name) and not _is_figure(name)}
    plain = {
        name
        for name in found - named
        if re.search(rf"\b{_NETWORK_ELEMENT}\s{re.escape(name)}(?![\w.,]*\d)", answer, re.IGNORECASE)
    }
    return named | {f"{match[0]}" for name in plain for match in _named_element(name).finditer(answer)}


def _is_figure(name: str) -> bool:
    return any(figure.unit != COUNT for figure in figures(name))


def _named_element(name: str) -> re.Pattern[str]:
    return re.compile(rf"\b{_NETWORK_ELEMENT}\s{re.escape(name)}(?![\w.,]*\d)", re.IGNORECASE)


def _without_provenance(output: Any) -> Any:
    if isinstance(output, dict):
        return {key: value for key, value in output.items() if key != "provenance"}
    return output


def mentions(answer: str, field: str, value: float, unit: str) -> bool:
    """Whether the answer gives that value with that unit."""
    source = SourceValue(field, value, canonical_unit(unit) if unit != COUNT else COUNT)
    return any(matches(figure, source) for figure in figures(answer))


# ─── The answer of the assistant ────────────────────────────────────────────

# A hydraulic model does not measure losses and the assistant does not compute the IPUF (ADR 0021). Only the limit that
# a regulation sets may be quoted. "Pérdida de presión" is something else.
_LOSSES = re.compile(
    r"\b(?:ipuf|ianc|agua no contabilizada|fugas?|p[ée]rdidas?(?!\s+de\s+(?:presi[óo]n|carga|servicio|suministro|energ[íi]a)))\b",
    re.IGNORECASE,
)
_SENTENCE = re.compile(r"(?<=[.;!?])\s+|\n+")
REGULATION_TOOL = "query_regulation"


@dataclass(frozen=True)
class CheckedFigure:
    """A figure of the answer and the tool it came from."""

    text: str
    value: float
    unit: str
    tool: str
    field: str


@dataclass(frozen=True)
class Verdict:
    """Result of checking an answer. ``problems`` quotes the answer: it must not be stored nor shown."""

    problems: list[str]
    figures: list[CheckedFigure]

    @property
    def approved(self) -> bool:
        return not self.problems


def without_labels(text: str, labels: Iterable[str]) -> str:
    """The text without the exact phrases that the code wrote around a free name (``red «Sector 3»``)."""
    for label in labels:
        text = text.replace(label, "§" * len(label))
    return text


def verify_answer(
    answer: str, question: str, outputs: Sequence[tuple[str, Any]], *, labels: Iterable[str] = ()
) -> Verdict:
    """Checks an answer against the outputs ``(tool, output)`` of the tools called in the same execution.

    ``labels`` are phrases of the code (never of the model) with the name of a network or the title of a rule, whose
    digits are not figures.
    """
    answer = without_labels(answer, labels)
    outputs = [(tool, _without_echo(output)) for tool, output in outputs]
    values = [output for _, output in outputs]
    problems = ungrounded(answer, question, values, trust_question=False)
    regulation = [output for tool, output in outputs if tool == REGULATION_TOOL]
    for sentence in _SENTENCE.split(answer):
        if _LOSSES.search(sentence) and ungrounded(sentence, question, regulation, trust_question=False):
            if figures(sentence):
                problems.append("cifra de pérdidas o de IPUF: el asistente no las mide")
    sources = [(tool, value) for tool, output in outputs for value in source_values(output)]
    checked = []
    for figure in _read(answer, _identifiers(values, answer) | set(_ASKED_NAME.findall(question)))[0]:
        origin = next(((tool, source) for tool, source in sources if matches(figure, source, strict=True)), None)
        if origin:
            unit = figure.inherited_unit or figure.unit
            checked.append(CheckedFigure(figure.text.strip(), figure.value, unit, origin[0], origin[1].field))
    return Verdict(problems, checked)
