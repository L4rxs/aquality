#!/usr/bin/env python3
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Deterministic checks for mistakes this repository has already made once.

    python scripts/guardrails.py                    # check (pre-commit and CI)
    python scripts/guardrails.py --update-baseline  # after translating legacy files

Each rule comes from a real bug; the message says what to do instead. Messages are in
Spanish because the people committing read them. Standard library plus PyYAML only.
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
import unicodedata
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = "frontend/aquality-web/"
BASELINE = "scripts/guardrails_legacy_spanish.txt"
GLOSSARY = "docs/arquitectura/GLOSARIO_CODIGO_INGLES.md"
PLAN = "docs/proximos-pasos/PLAN_MAESTRO.md"
PLAN_YAML = "docs/proximos-pasos/plan.yaml"

Files = dict[str, str]


# ─── Line rules ─────────────────────────────────────────────────────────────

LINE_RULES: tuple[tuple[re.Pattern[str], re.Pattern[str], str], ...] = (
    (
        re.compile(rf"^{FRONTEND}src/(?!lib/demo/).*(?<!\.test)\.tsx?$"),
        re.compile(r"\b\w*(?:networkId|redId|red_id)\)?\s*(?:\?\?|\|\|)\s*\d", re.IGNORECASE),
        "se supone una red cuando no hay ninguna: use useActiveNetworkId() y espere con `enabled`",
    ),
    (
        re.compile(rf"^{FRONTEND}src/.*(?<!\.test)\.tsx?$"),
        re.compile(r"fmt(?:Num|Int)\([^,)]*(?:\([^)]*\))?[^,)]*(?:\?\?|\|\|)\s*0\b"),
        'un dato que falta saldría como 0: pase el valor tal cual, fmtNum/fmtInt escriben "Sin datos"',
    ),
    (
        re.compile(rf"^{FRONTEND}e2e/.*\.ts$"),
        re.compile(r"""\.once\(\s*["']idle["']|\.loaded\(\)"""),
        "con la animación de flujo el mapa nunca queda en reposo y la prueba se cuelga: use esperarMapa()",
    ),
    (
        re.compile(r"^src/epanet/.*\.py$"),
        re.compile(r"getattr\(\s*link\s*,\s*[\"']\w+[\"']\s*,\s*[\d.]+\s*\)"),
        'se inventa una medida que el .inp no trae: use None (la ficha dice "Sin datos")',
    ),
    (
        re.compile(r"^alembic/versions/(?!0016_).*\.py$"),
        re.compile(r"SELECT aq_(otorgar|grant)_rls\(\)"),
        "devuelve a la aplicación permisos que 0016 le quitó (organizaciones): dé GRANT solo a las tablas nuevas",
    ),
)


def check_lines(files: Files) -> Iterator[str]:
    for path, content in files.items():
        for applies, pattern, advice in LINE_RULES:
            if not applies.search(path):
                continue
            for number, line in enumerate(content.splitlines(), 1):
                if pattern.search(line) and not line.lstrip().startswith(("//", "*")):
                    yield f"{path}:{number}: {advice}"


# ─── API: the network is always given by the caller ─────────────────────────


def _assumed_default(node: ast.expr | None) -> bool:
    """True for a literal network (1, "cerete"), also inside Query(...) or Field(...)."""
    if isinstance(node, ast.Constant):
        return node.value is not None and node.value is not Ellipsis
    if isinstance(node, ast.Call):
        default = next((k.value for k in node.keywords if k.arg == "default"), node.args[0] if node.args else None)
        return _assumed_default(default)
    return False


def check_api_network_defaults(files: Files) -> Iterator[str]:
    names = {"red_id", "red_codigo", "codigo_red", "network_id", "network_code"}
    for path, content in files.items():
        if not re.match(r"src/api/(routers|schemas|services)/.*\.py$", path):
            continue
        for node in ast.walk(ast.parse(content)):
            pairs: list[tuple[str, ast.expr | None, int]] = []
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                a = node.args
                positional = [*a.posonlyargs, *a.args]
                defaults = [None] * (len(positional) - len(a.defaults)) + list(a.defaults)
                pairs = [
                    (arg.arg, default, arg.lineno)
                    for arg, default in [
                        *zip(positional, defaults, strict=True),
                        *zip(a.kwonlyargs, a.kw_defaults, strict=True),
                    ]
                ]
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                pairs = [(node.target.id, node.value, node.lineno)]
            for name, default, line in pairs:
                if name in names and _assumed_default(default):
                    yield f"{path}:{line}: `{name}` supone una red por defecto: hágalo obligatorio o None"


# ─── New code is named in English ───────────────────────────────────────────


def _plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c)).lower()


def _words(name: str) -> list[str]:
    return [_plain(w) for w in re.findall(r"[A-ZÁÉÍÓÚÑ]?[a-záéíóúñü]+|[A-ZÁÉÍÓÚÑ]+(?![a-z])", name)]


def glossary_terms(content: str) -> set[tuple[str, ...]]:
    """Spanish terms with their plurals. Words that are also English ("sector") do not count."""
    rows = re.findall(r"^\| ([a-z_]+) \| ([a-z ]+) \|$", content, re.MULTILINE)
    return {
        (*first, last + ending)
        for spanish, english in rows
        if spanish != english
        for *first, last in [spanish.split("_")]
        for ending in ("", "s", "es")
    }


def _defined_names(path: str, content: str) -> Iterator[str]:
    yield Path(path).name.split(".")[0]
    if path.endswith(".py"):
        for node in ast.walk(ast.parse(content)):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                yield node.name
    else:
        yield from re.findall(
            r"^(?:export )?(?:default )?(?:async )?(?:function|const|class|type|interface) (\w+)", content, re.MULTILINE
        )


def spanish_names(path: str, content: str, terms: set[tuple[str, ...]]) -> list[str]:
    longest = max(map(len, terms))

    def is_spanish(name: str) -> bool:
        words = _words(name)
        return any(tuple(words[i : i + n]) in terms for i in range(len(words)) for n in range(1, longest + 1))

    return sorted({n for n in _defined_names(path, content) if is_spanish(n)})


def _is_code(path: str) -> bool:
    return bool(re.match(rf"(src|scripts|tests|{FRONTEND}(src|e2e))/.*\.(py|ts|tsx)$", path))


def _legacy_with_spanish(files: Files) -> dict[str, list[str]]:
    terms = glossary_terms(files[GLOSSARY])
    found = {p: spanish_names(p, c, terms) for p, c in files.items() if _is_code(p)}
    return {p: names for p, names in found.items() if names}


def check_language(files: Files) -> Iterator[str]:
    legacy = set(files[BASELINE].split())
    found = _legacy_with_spanish(files)
    for path in sorted(found.keys() - legacy):
        yield f"{path}: nombres nuevos en español ({', '.join(found[path][:4])}): use inglés, ver {GLOSSARY}"
    for path in sorted(legacy - found.keys()):
        yield f"{path}: ya no tiene nombres en español (o no existe): quítelo de {BASELINE} (--update-baseline)"


# ─── The plan's table and its YAML say the same ─────────────────────────────


def check_plan(files: Files) -> Iterator[str]:
    plan, phases = files[PLAN], yaml.safe_load(files[PLAN_YAML])["fases"]
    table = plan[plan.index("### 2.3") : plan.index("### 2.4")]
    rows = [
        [c.strip() for c in line.strip("|").split(" | ")]
        for line in table.splitlines()
        if re.match(r"\| `\w+` \|", line)
    ]

    def ticked(cell: str) -> list[str]:
        return [x for x in re.findall(r"`([^`]+)`", cell) if x != "—"]

    ids = [ticked(r[0])[0] for r in rows]
    if ids != [p["id"] for p in phases]:
        yield f"{PLAN_YAML}: las fases o su orden no coinciden con la tabla 2.3 de {PLAN}"
        return
    done: set[str] = set()
    for row, phase in zip(rows, phases, strict=True):
        where = f"{PLAN_YAML}: fase {phase['id']}"
        if ticked(row[3]) != phase["depends_on"]:
            yield f"{where}: depends_on distinto de la tabla 2.3"
        if ticked(row[5]) != [m for option in phase["migraciones"] for m in option.split(" | ")]:
            yield f"{where}: migraciones distintas de la tabla 2.3"
        if ticked(row[6])[0] != phase["estado"]:
            yield f"{where}: estado distinto de la tabla 2.3"
        if not set(phase["depends_on"]) <= done:
            yield f"{where}: depende de una fase posterior"
        if plan.count(f"### {phase['id']}. ") != 1:
            yield f"{where}: debe tener una sola sección en {PLAN}"
        done.add(phase["id"])


CHECKS: tuple[Callable[[Files], Iterable[str]], ...] = (
    check_lines,
    check_api_network_defaults,
    check_language,
    check_plan,
)


def tracked_files() -> Files:
    """Text of every tracked or new (not ignored) file the rules look at."""
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    wanted = {BASELINE, GLOSSARY, PLAN, PLAN_YAML}
    return {
        p: (ROOT / p).read_text(encoding="utf-8")
        for p in dict.fromkeys(listed)
        if (p in wanted or _is_code(p)) and (ROOT / p).is_file()
    }


def main() -> int:
    files = tracked_files()
    if "--update-baseline" in sys.argv[1:]:
        remaining = _legacy_with_spanish(files).keys()
        previous = set(files.get(BASELINE, "").split())
        # The list only shrinks: a new file is never added here
        kept = sorted(remaining & previous) if previous else sorted(remaining)
        (ROOT / BASELINE).write_text("\n".join(kept) + "\n", encoding="utf-8")
        return 0
    problems = [p for check in CHECKS for p in check(files)]
    print("\n".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
