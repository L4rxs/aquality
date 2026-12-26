# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Which names of the API are still in Spanish, and the few that have a reason to be (ADR 0018).

`tests/conftest.py` checks with it every JSON response the test suite receives, so a new endpoint
is covered as soon as it has a test. `tests/test_english_code_standard.py` checks the rest.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from functools import cache
from typing import Any

from api.core.stored_json import DATA_KEYED, to_api
from scripts import guardrails

TERMS = guardrails.glossary_terms((guardrails.ROOT / guardrails.GLOSSARY).read_text(encoding="utf-8"))

# Spanish words that also exist in English (`red`, `media`): the glossary leaves them out, but no
# key, parameter or path of this API uses them in English.
API_ONLY_TERMS = {
    (word,) for word in ("fin", "ia", "indice", "indices", "media", "para", "radio", "red", "redes", "rol", "sectores")
}

# The address printed in the QR codes of documents already delivered: it can never change.
PRINTED_VERIFICATION_PATH = "/api/v1/auditoria/verificar/{huella}"

# Keys whose content is keyed by data (states, types, node ids): those inner keys are values, and
# values stay in Spanish. Names of the API and, for safety, the stored ones.
KEYED_BY_DATA = (
    DATA_KEYED
    | set(to_api(dict.fromkeys(DATA_KEYED)))
    | {
        "by_type",  # telemetry readings by kind of sensor
        "scenarios",  # results of an audit by rule scenario
        "statements",  # text each kind of document is signed with
    }
)


# "red" is the colour here: nodes the comparison paints in red
COLOR_NAMES = {"critical_nodes_red"}


@cache  # a large answer repeats the same few names thousands of times
def is_spanish(name: str) -> bool:
    if name in COLOR_NAMES:
        return False
    return guardrails.is_spanish(name, TERMS) or any((w,) in API_ONLY_TERMS for w in name.lower().split("_"))


def spanish_keys(body: Any, where: str = "") -> Iterator[str]:
    """Paths of the Spanish keys of a JSON body, at any depth."""
    if isinstance(body, Mapping):
        for key, value in body.items():
            if where.rpartition(".")[2] not in KEYED_BY_DATA and is_spanish(key):
                yield f"{where}.{key}"
            yield from spanish_keys(value, f"{where}.{key}")
    elif isinstance(body, list):
        for item in body:
            yield from spanish_keys(item, f"{where}[]")
