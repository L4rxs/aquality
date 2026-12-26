# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Loads an ``.inp`` with WNTR from its bytes, without losing information.

1. Decodes with the detected encoding (`encoding`).
2. Removes the sections WNTR does not read (`sections`).
3. Writes the text in UTF-8 to a temporary folder (WNTR only reads paths, always in UTF-8)
   and loads it.
4. If WNTR rejects a line of a configuration section (``[OPTIONS]``, ``[TIMES]``,
   ``[REPORT]``, ``[ENERGY]``), for example an EPANET 2.3 option, the line is set aside,
   reported and loading is retried. An error in the topology (junctions, pipes, valves…) is
   not dodged: it is reported with its line number.

The resulting text (``wntr_text``) is the one stored as the active model: the simulator and
the rest of the platform read it with WNTR without surprises.
"""

from __future__ import annotations

import logging
import os
import re
import tempfile
import warnings
from dataclasses import dataclass, field
from typing import Any

from api.services.ingestion.encoding import DecodedText, decode
from api.services.ingestion.sections import SectionedText, remove_line, split_sections
from api.services.ingestion.sectors import apply_tags

logger = logging.getLogger(__name__)

MAX_BYTES = 50 * 1024 * 1024
RETRYABLE_SECTIONS = ("[OPTIONS]", "[TIMES]", "[REPORT]", "[ENERGY]")
MAX_RETRIES = 25
_LINE_RE = re.compile(r"at line (\d+)")
# Limit of EPANET 2.2 (and WNTR) for identifiers, in UTF-8 bytes.
MAX_BYTES_ID_EPANET = 31
# Sections whose first field is the identifier of an element, pattern or curve
SECTIONS_WITH_ID = (
    "[JUNCTIONS]",
    "[RESERVOIRS]",
    "[TANKS]",
    "[PIPES]",
    "[PUMPS]",
    "[VALVES]",
    "[PATTERNS]",
    "[CURVES]",
)


class ReadError(ValueError):
    """The file is not an EPANET model that can be read."""

    def __init__(self, message: str, http_status: int = 422, extra: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.http_status = http_status
        self.extra = extra or {}


@dataclass
class ParsedModel:
    """WNTR model and everything it took to read it."""

    wn: Any
    decoded: DecodedText
    sectioned: SectionedText
    wntr_text: str
    set_aside_lines: list[dict[str, Any]] = field(default_factory=list)
    wntr_notices: list[str] = field(default_factory=list)
    # F24a: [TAGS] tags with spaces and no quotes (see ingestion.sectors.apply_tags)
    unquoted_tags: list[dict[str, Any]] = field(default_factory=list)


# Warnings WNTR gives when reading any model of that kind and that say nothing about the file (e.g. when reading D-W,
# because it starts in H-W and then changes).
_NO_EFFECT_NOTICES = ("will not change the units of the roughness coefficient",)


def _no_effect_notice(notice: str) -> bool:
    return any(t in notice for t in _NO_EFFECT_NOTICES)


def _translate_notices(notices: list[str]) -> list[str]:
    """WNTR warnings in Spanish and without temporary paths."""
    curves = [a.split('"')[1] for a in notices if a.startswith("Curve was not used:") and a.count('"') >= 2]
    output = [
        a for a in notices if not a.startswith("Curve was not used:") and not a.startswith("Not all curves were used")
    ]
    if curves:
        examples = ", ".join(curves[:5]) + ("…" if len(curves) > 5 else "")
        output.insert(
            0,
            f"{len(curves)} {'curva definida que el modelo no usa' if len(curves) == 1 else 'curvas definidas que el modelo no usa'} "
            f"({examples}); se conservan sin tipo",
        )
    return output


class _Collector(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def validate_bytes(content: bytes, max_bytes: int = MAX_BYTES) -> None:
    """Non-empty file, within the limit and with EPANET's minimum sections."""
    if not content:
        raise ReadError("El archivo está vacío", 400)
    if len(content) > max_bytes:
        raise ReadError(f"El archivo supera {max_bytes // (1024 * 1024)} MB", 400)


def long_identifiers(sectioned: SectionedText) -> list[dict[str, Any]]:
    """Identifiers of more than 31 bytes (EPANET's limit), with their section and line.

    WNTR rejects them with a message in English that does not say which ones they are (F26
    step 0): they are searched first so the preliminary report can list them.
    """
    seen: dict[str, dict[str, Any]] = {}
    for section in SECTIONS_WITH_ID:
        for num, line in sectioned.sections.get(section, []):
            fields = line.split(";", 1)[0].split()
            if not fields or fields[0].startswith("["):
                continue
            eid = fields[0]
            if len(eid.encode("utf-8")) > MAX_BYTES_ID_EPANET and eid not in seen:
                seen[eid] = {"id": eid, "caracteres": len(eid), "seccion": section, "linea": num}
    return list(seen.values())


def _load(text_value: str) -> Any:
    import wntr

    with tempfile.TemporaryDirectory(prefix="aq_ingesta_") as d:
        path = os.path.join(d, "modelo.inp")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text_value)
        return wntr.network.WaterNetworkModel(path)


def _error_line(exc: BaseException) -> int | None:
    for e in (exc, exc.__cause__, exc.__context__):
        if e is not None:
            m = _LINE_RE.search(str(e))
            if m:
                return int(m.group(1))
    return None


def read_inp(content: bytes, max_bytes: int = MAX_BYTES) -> ParsedModel:
    """Reads ``content`` (bytes of an ``.inp``) and returns the model with its traceability."""
    validate_bytes(content, max_bytes)
    decoded = decode(content)
    sectioned = split_sections(decoded.text_value)
    if "[JUNCTIONS]" not in sectioned.sections or "[PIPES]" not in sectioned.sections:
        raise ReadError("No es un modelo EPANET: faltan las secciones [JUNCTIONS] y [PIPES]", 400)
    long_items = long_identifiers(sectioned)
    if long_items:
        examples = ", ".join(f"{x['id']} ({x['caracteres']}, línea {x['linea']})" for x in long_items[:5])
        raise ReadError(
            f"{len(long_items)} identificador{'es' if len(long_items) > 1 else ''} pasa{'n' if len(long_items) > 1 else ''} de "
            f"{MAX_BYTES_ID_EPANET} caracteres, el límite de EPANET: {examples}"
            + (f" y {len(long_items) - 5} más" if len(long_items) > 5 else "")
            + ". Acórtelos en el modelo y vuelva a subirlo.",
            422,
            {"identificadores_largos": long_items},
        )
    line_section = {num: sec for sec, rows in sectioned.sections.items() for num, _ in rows}
    lines = decoded.text_value.splitlines()

    text_value = sectioned.sanitized_text
    set_aside: list[dict[str, Any]] = []
    collector = _Collector()
    registro_wntr = logging.getLogger("wntr")
    registro_wntr.addHandler(collector)
    try:
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            for _ in range(MAX_RETRIES + 1):
                try:
                    wn = _load(text_value)
                    break
                except Exception as exc:  # noqa: BLE001 - WNTR raises several types; it is translated to ReadError
                    num = _error_line(exc)
                    section = line_section.get(num) if num is not None else None
                    if num is not None and section in RETRYABLE_SECTIONS and len(set_aside) < MAX_RETRIES:
                        set_aside.append(
                            {
                                "linea": num,
                                "seccion": section,
                                "texto": lines[num - 1].strip() if num <= len(lines) else "",
                                "motivo": str(exc.__cause__ or exc).splitlines()[0],
                            }
                        )
                        text_value = remove_line(text_value, num)
                        continue
                    detail = str(exc.__cause__ or exc)
                    extra: dict[str, Any] = {"error_epanet": detail}
                    if num is not None:
                        extra["linea"] = num
                        extra["texto_linea"] = lines[num - 1].strip() if num <= len(lines) else ""
                        extra["seccion"] = section
                    raise ReadError(
                        "El .inp no pudo leerse con EPANET/WNTR"
                        + (f" (línea {num}, {section})" if num is not None else "")
                        + f": {detail.splitlines()[0]}",
                        422,
                        extra,
                    ) from exc
            notices = [str(w.message) for w in captured]
    finally:
        registro_wntr.removeHandler(collector)
    unquoted_tags = apply_tags(wn, sectioned)
    return ParsedModel(
        wn=wn,
        decoded=decoded,
        sectioned=sectioned,
        wntr_text=text_value,
        set_aside_lines=set_aside,
        wntr_notices=_translate_notices(
            [a for a in dict.fromkeys(notices + collector.messages) if not _no_effect_notice(a)]
        ),
        unquoted_tags=unquoted_tags,
    )
