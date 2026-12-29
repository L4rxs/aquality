# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0i4 (ADR 0018): code, API, tiles and pages are named in English, and it stays that way.

What each guard looks at:

- `scripts/guardrails.py`: files, functions, classes and types (also in pre-commit).
- this file: folders, routes, parameters, schemas, SQL aliases, dictionary keys, tiles and pages.
- `tests/conftest.py` with `tests/english_api.py`: the keys of every JSON response of the suite.
- `frontend/aquality-web/src/test/englishIdentifiers.test.ts`: every identifier of the frontend.

What stays in Spanish on purpose is listed below with its reason. Values (states, roles, types,
rule codes) are not names: they are stored in the database and are not translated.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator, Mapping

import pytest
from sqlalchemy import text

from api.core import stored_json
from api.core.database import SessionLocal
from scripts import guardrails
from tests.english_api import PRINTED_VERIFICATION_PATH, is_spanish, spanish_keys

FILES = guardrails.tracked_files()
WEB = guardrails.FRONTEND

# ─── Justified exceptions: name → reason ────────────────────────────────────

ALLOWED_API_NAMES = {
    PRINTED_VERIFICATION_PATH: "printed in the QR codes of documents already delivered",
    "huella": "path parameter of that same printed address",
}

VALUE = "value stored in the database, used here as a key"
ALLOWED_DICT_KEYS = {
    **dict.fromkeys(("despreciable", "menor", "requiere_revision", "significativa"), VALUE),
    **dict.fromkeys(("estatico", "incendio", "empalme", "topologia", "diseno", "diseno_declarado"), VALUE),
    **dict.fromkeys(("normativa", "criterio_tecnico", "criterio_operativo", "publica"), VALUE),
    **dict.fromkeys(("ejecutando", "pendiente_aprobacion", "calibrado_solo_facturacion", "aprobado"), VALUE),
    **dict.fromkeys(("presion_baja", "presion_alta", "demanda_anomala", "rotura_probable", "cloro_bajo"), VALUE),
    **dict.fromkeys(("desviacion_telemetria", "patron_atipico", "caudal_nocturno_alto", "residuo_persistente"), VALUE),
    **dict.fromkeys(("manometro_puntual", "caudal", "cloro"), VALUE),
    **dict.fromkeys(("sin_servicio", "bajo_minimo", "empeora_bajo_minimo", "firmado", "anulado"), VALUE),
    **dict.fromkeys(("cambiar_diametro", "cambiar_rugosidad", "agregar_demanda", "cambiar_elevacion"), VALUE),
    **dict.fromkeys(("tuberia", "valvula"), VALUE),
    **dict.fromkeys(("desconocida", "revocada", "vencida", "organizacion_inactiva"), VALUE),  # access_logs.detail
    "mca": "unit a measurement file may bring",
    "creada": "session record in Valkey: sessions opened before the update keep working",
    "error_lectura": "stored in network_imports.report",
    "bloqueados": "counter of the storage migration command, printed in its log",
    "_presiones": "private key of the audit engine, removed before storing",
}
ALLOWED_DICT_KEY_FILES = {
    "src/api/core/stored_json.py": "it is the table that translates the stored keys",
    "src/api/core/rls.py": "names of PostgreSQL settings that the RLS policies read",
}


# ─── The rules ──────────────────────────────────────────────────────────────


def api_names(schema: Mapping) -> Iterator[str]:
    """Paths, parameters, schemas and properties of an OpenAPI document."""
    yield from schema["paths"]
    yield from schema.get("components", {}).get("schemas", {})

    def walk(node: object) -> Iterator[str]:
        if isinstance(node, Mapping):
            if isinstance(node.get("properties"), Mapping):
                yield from node["properties"]
            if "in" in node and isinstance(node.get("name"), str):
                yield node["name"]
            for value in node.values():
                yield from walk(value)
        elif isinstance(node, list):
            for value in node:
                yield from walk(value)

    yield from walk(schema)


def spanish_api_names(schema: Mapping) -> list[str]:
    names = {n for n in api_names(schema) if any(is_spanish(part) for part in re.split(r"[/{}.\-]", n) if part)}
    return sorted(names - ALLOWED_API_NAMES.keys())


def spanish_names_in_descriptions(schema: Mapping) -> list[str]:
    """Names of parameters and keys the documentation cites (`name=value`, `{name: value}`); values are not looked at."""

    def texts(node: object) -> Iterator[str]:
        if isinstance(node, Mapping):
            yield from (node[k] for k in ("description", "summary") if isinstance(node.get(k), str))
            for value in node.values():
                yield from texts(value)
        elif isinstance(node, list):
            for value in node:
                yield from texts(value)

    cited = {n for t in texts(schema) for n in re.findall(r"\b([a-z_]\w*)(?==\S)|[`{]([a-z_]\w*)(?=: ?[^\s`])", t)}
    return sorted(n for pair in cited for n in pair if n and is_spanish(n))


def spanish_sql_aliases(code: str) -> list[str]:
    strings = [n.value for n in ast.walk(ast.parse(code)) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    aliases = {a for s in strings if "SELECT" in s for a in re.findall(r"\bAS\s+\"?([a-z_]\w*)", s)}
    return sorted(a for a in aliases if is_spanish(a))


STORED_KEYS = {
    *stored_json._API_KEYS,
    *stored_json._INPUT_KEYS.values(),
    *stored_json.RULE_STORED_KEYS.values(),
    *stored_json.PROJECT_STORED_KEYS.values(),
}


def spanish_dict_keys(code: str) -> list[str]:
    """Spanish keys of dictionaries that `stored_json` does not translate: they would reach the API as they are."""
    keys = {
        key.value
        for node in ast.walk(ast.parse(code))
        if isinstance(node, ast.Dict)
        for key in node.keys
        if isinstance(key, ast.Constant) and isinstance(key.value, str) and re.fullmatch(r"[a-z_0-9]+", key.value)
    }
    return sorted(k for k in keys - STORED_KEYS - ALLOWED_DICT_KEYS.keys() if is_spanish(k))


def spanish_folders(paths: list[str]) -> list[str]:
    folders = {part for p in paths for part in p.split("/")[:-1]}
    return sorted(f for f in folders if is_spanish(f.replace("-", "_")))


# ─── The repository follows them ────────────────────────────────────────────


def test_api_paths_parameters_and_schemas():
    from api.main import app

    assert spanish_api_names(app.openapi()) == []
    assert spanish_names_in_descriptions(app.openapi()) == []


def test_sql_aliases():
    found = {p: spanish_sql_aliases(c) for p, c in FILES.items() if re.match(r"src/.*\.py$", p)}
    assert {p: a for p, a in found.items() if a} == {}


def test_dictionary_keys_of_the_api():
    found = {
        p: spanish_dict_keys(c)
        for p, c in FILES.items()
        if re.match(r"src/api/(core|routers|schemas|services)/.*\.py$", p) and p not in ALLOWED_DICT_KEY_FILES
    }
    assert {p: k for p, k in found.items() if k} == {}


def test_files_functions_and_types():
    assert list(guardrails.check_language(FILES)) == []


def test_folders_and_pages():
    assert spanish_folders([p for p in FILES if re.match(rf"(src|tests|{WEB}(src|e2e))/", p)]) == []


def test_tile_layers_and_attributes():
    with SessionLocal() as db:
        rows = db.execute(text("SELECT proname, pg_get_functiondef(oid) FROM pg_proc WHERE proname LIKE 'mvt%'")).all()
    assert {r[0] for r in rows} >= {"mvt_network_nodes", "mvt_network_pipes"}
    for name, definition in rows:
        names = {name, *re.findall(r"\bAS\s+\"?([a-z_]\w*)", definition), *re.findall(r"->>?\s*'(\w+)'", definition)}
        names |= set(re.findall(r"ST_AsMVT\(\s*\w+\s*,\s*'(\w+)'", definition))
        assert [n for n in sorted(names) if is_spanish(n)] == [], name


# ─── And the guard really catches a Spanish name ────────────────────────────


def test_the_guard_fails_with_a_spanish_name():
    schema = {
        "paths": {
            "/api/v1/redes/{red_id}/presiones": {"get": {"parameters": [{"in": "query", "name": "fecha_inicio"}]}},
            "/api/v1/networks/{network_id}": {},
            PRINTED_VERIFICATION_PATH: {"get": {"parameters": [{"in": "path", "name": "huella"}]}},
        },
        "components": {"schemas": {"PlanVisitaIn": {"properties": {"nombre": {}, "status": {}}}}},
    }
    assert spanish_api_names(schema) == ["/api/v1/redes/{red_id}/presiones", "PlanVisitaIn", "fecha_inicio", "nombre"]
    text_ = {"description": "Con `geometria=true`, `{diametro_mm: 300}` o `status=aprobado`; estado: 'borrador'."}
    assert spanish_names_in_descriptions(text_) == ["diametro_mm", "geometria"]
    assert spanish_sql_aliases('q = "SELECT name AS nombre, code AS code FROM networks"') == ["nombre"]
    assert spanish_dict_keys('{"presion_nueva": 1, "pressure": 2, "estado": 3}') == ["presion_nueva"]
    assert spanish_folders(["src/api/tuberias/a.py", "frontend/src/app/anadir-red/page.tsx"]) == [
        "anadir-red",
        "tuberias",
    ]
    files = {guardrails.GLOSSARY: FILES[guardrails.GLOSSARY], "src/a.py": "def calcular_presion(): ..."}
    assert "calcular_presion" in next(iter(guardrails.check_language(files)))


@pytest.mark.parametrize(
    ("body", "found"),
    [
        ({"id": 1, "nombre": "Red Cereté"}, [".nombre"]),
        ([{"summary": {"nodos": 3}}], ["[].summary.nodos"]),
        ({"red": "cerete"}, [".red"]),
        ({"status": "aprobado", "type": "tuberia"}, []),  # values are not names
        ({"by_type": {"valvula": 2}}, []),  # nor when they are the keys of a count
        ({"scenarios": [{"nombre": "Base"}]}, [".scenarios[].nombre"]),
    ],
)
def test_the_response_guard(body, found):
    assert list(spanish_keys(body)) == found


def test_every_exception_is_still_needed():
    from api.main import app

    assert set(api_names(app.openapi())) >= ALLOWED_API_NAMES.keys()
    code = "\n".join(c for p, c in FILES.items() if re.match(r"src/api/.*\.py$", p))
    assert [k for k in ALLOWED_DICT_KEYS if f'"{k}"' not in code] == []
    assert ALLOWED_DICT_KEY_FILES.keys() <= FILES.keys()
