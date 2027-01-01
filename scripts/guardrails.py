#!/usr/bin/env python3
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Deterministic checks for mistakes this repository has already made once.

    python scripts/guardrails.py    # check (pre-commit and CI)

Each rule comes from a real bug; the message says what to do instead. Messages are in
Spanish because the people committing read them. Standard library plus PyYAML only.
"""

from __future__ import annotations

import ast
import hashlib
import re
import subprocess
import sys
import unicodedata
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = "frontend/aquality-web/"
GLOSSARY = "docs/arquitectura/GLOSARIO_CODIGO_INGLES.md"
PLAN = "docs/proximos-pasos/PLAN_MAESTRO.md"
PLAN_YAML = "docs/proximos-pasos/plan.yaml"

Files = dict[str, str]


# ─── Line rules ─────────────────────────────────────────────────────────────

LINE_RULES: tuple[tuple[re.Pattern[str], re.Pattern[str], str], ...] = (
    (
        re.compile(r"^scripts/.*\.sh$"),
        re.compile(r"^(?!\s*#)(?:.*[^|])?\|\s*grep\s+-\w*q"),
        'con pipefail, `| grep -q` falla a veces aunque encuentre el texto: guarde la salida y use `grep -q … <<< "$salida"`',
    ),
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
        re.compile(rf"^{FRONTEND}src/(?!lib/demo/).*(?<!\.test)\.tsx?$"),
        re.compile(r"\b(?:lat|lon|lng)\w*\s*:\s*-?\d+\.\d|\.charCodeAt\("),
        'coordenada o dato inventado: use los del nodo y, si faltan, no lo dibuje o muestre "Sin datos"',
    ),
    (
        re.compile(rf"^{FRONTEND}e2e/.*\.ts$"),
        re.compile(r"""\.once\(\s*["']idle["']|\.loaded\(\)"""),
        "con la animación de flujo el mapa nunca queda en reposo y la prueba se cuelga: use waitMap()",
    ),
    (
        re.compile(r"^src/epanet/.*\.py$"),
        re.compile(r"getattr\(\s*link\s*,\s*[\"']\w+[\"']\s*,\s*[\d.]+\s*\)"),
        'se inventa una medida que el .inp no trae: use None (la ficha dice "Sin datos")',
    ),
    (
        re.compile(r"^alembic/versions/(?!0016_|0025a_).*\.py$"),  # both rewrite the function first
        re.compile(r"SELECT aq_(otorgar|grant)_rls\(\)"),
        "devuelve a la aplicación permisos que 0016 le quitó (organizaciones): dé GRANT solo a las tablas nuevas",
    ),
    (
        re.compile(r"^src/(?!api/core/bi_views\.py$).*\.py$"),
        re.compile(r"""text\(\s*f?["']\s*(?:VACUUM|ANALYZE)\b""", re.IGNORECASE),
        "la aplicación no es dueña de las tablas: PostgreSQL se lo salta con un aviso, sin error; "
        "use aq_analyze_network_model() o una función como esa",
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


# ─── Code is named in English ───────────────────────────────────────────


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


def is_spanish(name: str, terms: set[tuple[str, ...]]) -> bool:
    words, longest = _words(name), max(map(len, terms))
    return any(tuple(words[i : i + n]) in terms for i in range(len(words)) for n in range(1, longest + 1))


def spanish_names(path: str, content: str, terms: set[tuple[str, ...]]) -> list[str]:
    return sorted({n for n in _defined_names(path, content) if is_spanish(n, terms)})


def _is_code(path: str) -> bool:
    return bool(re.match(rf"(src|scripts|tests|{FRONTEND}(src|e2e))/.*\.(py|ts|tsx)$", path))


def check_language(files: Files) -> Iterator[str]:
    terms = glossary_terms(files[GLOSSARY])
    for path in sorted(filter(_is_code, files)):
        if found := spanish_names(path, files[path], terms):
            yield f"{path}: nombres en español ({', '.join(found[:4])}): use inglés, ver {GLOSSARY}"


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


# ─── The public page only says what the product does (R-DEC-10) ─────────────

LANDING = "frontend/aquality-landing/"

LANDING_RULES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern, re.IGNORECASE), advice)
    for pattern, advice in (
        (
            r"\d\s?%|\bpor\s+ciento\b|\d(?:[.,]\d+)?\s?(?:M|millones)\b|\d\s?m³|(?:<|&lt;)\s?\d+\s?(?:h|min|s)",
            "cifra sin medición publicada: quítela",
        ),
        (
            r"alta\s+precisi[oó]n|precisi[oó]n\s+milim|\bal\s+instante|instant[aá]nea|tiempo\s+real"
            r"|\ben\s+(?:pocos\s+)?(?:segundos|minutos)\b|\bcupos\s+limitados",
            "promesa sin medir: describa lo que hace, sin precisión ni rapidez",
        ),
        (
            r"agentes?\s+de\s+IA|plataforma\s+de\s+IA|potenciad[ao]\s+por\s+IA|\bla\s+IA\s+que|inteligencia\s+artificial",
            "la IA está apagada por defecto y no hay agentes: no la anuncie",
        ),
        (
            r"\bopera\s+(?:v[aá]lvulas|bombas)|\b(?:abre|cierra|acciona|controla|a[ií]sla)\s+(?:\w+\s+)?autom[aá]ticamente"
            r"|forma\s+remota|a\s+distancia|\bacciona\s+(?:equipos|v[aá]lvulas|bombas)",
            "Aquality registra órdenes y no actúa sobre equipos",
        ),
        (
            r"conf[ií]an\s+en|nuestros\s+clientes|testimoni|ui-avatars|faviconV2|the\s+blue\s+company|qatium",
            "no hay clientes ni testimonios que mostrar, y la firma es Aquality S.A.S. (en constitución)",
        ),
        (r"falta\s+la\s+imagen|lorem\s+ipsum", "texto de desarrollo a la vista"),
        (
            r"https?://(?!fonts\.googleapis\.com|fonts\.gstatic\.com|www\.w3\.org/)",
            "la página no enlaza ni carga nada de otros sitios",
        ),
    )
)


# E0e: the only images the public page may have: captures of the product with a synthetic network, reviewed
# one by one (no real operator, personal data, secrets or base map). Another image, or one of these with other
# content, needs a change here, which is where it gets reviewed.
CAPTURES_FOLDER = f"{LANDING}public/capturas/"
CAPTURE_COMPONENT = f"{LANDING}src/components/ui/ProductCapture.tsx"
CAPTURE_LABEL = re.compile(r"<figcaption[^>]*>\s*Red de demostración\s*</figcaption>")
LANDING_CAPTURES: dict[str, str] = {
    "cierre.webp": "620173e108ad7f54fdd7122e3b1c81b366037d80e8b00c8d60a18cc24b35d348",
    "escenario.webp": "13dce06a382c938f3c6c3af41d594ba1e3c08451e9abf49a10a17f58decc4b80",
    "importar.webp": "546cfff2806c9bde9a4ae5b3681daf0d337b0b6eef7b6edaf31a2568c4e1141c",
    "mapa.webp": "fc295d4856baf6b27506e313de0df164678abcdc6c5d8ad42ca7dce3a8da65ab",
}
IMAGE_FILE = re.compile(r"\.(?:png|jpe?g|webp|gif|avif|bmp|ico|tiff?)$", re.IGNORECASE)
IMAGE_REFERENCE = re.compile(r"""["'`(/]([^"'`()]*\.(?:png|jpe?g|webp|gif|avif)\b)""", re.IGNORECASE)
IMAGE_ADVICE = (
    "imagen fuera de la lista cerrada: use ProductCapture (capturas revisadas) o ExampleFigure, que llevan su rótulo"
)


def check_landing_images(files: Files) -> Iterator[str]:
    """Only the captures of the closed list, only through the component that labels them."""
    for path, content in files.items():
        if path.startswith(LANDING) and IMAGE_FILE.search(path):
            name = path.removeprefix(CAPTURES_FOLDER)
            if LANDING_CAPTURES.get(name) != content:
                yield f"{path}: {IMAGE_ADVICE}"
        elif _is_landing(path):
            for match in IMAGE_REFERENCE.finditer(content):
                listed = match[1].lstrip("/") in {f"capturas/{name}" for name in LANDING_CAPTURES}
                if not (listed and path == CAPTURE_COMPONENT):
                    yield f"{path}:{content.count(chr(10), 0, match.start()) + 1}: {IMAGE_ADVICE}"
    if CAPTURE_COMPONENT in files and not CAPTURE_LABEL.search(files[CAPTURE_COMPONENT]):
        yield f"{CAPTURE_COMPONENT}: toda captura lleva el rótulo visible «Red de demostración»"


def _is_landing(path: str) -> bool:
    return bool(re.match(rf"{LANDING}(index\.html|src/.*\.(tsx?|css|html))$", path))


def check_landing(files: Files) -> Iterator[str]:
    """The whole file is searched: in JSX a sentence is often split across lines."""
    for path in filter(_is_landing, files):
        for pattern, advice in LANDING_RULES:
            for match in pattern.finditer(files[path]):
                yield f"{path}:{files[path].count(chr(10), 0, match.start()) + 1}: {advice}"


CHECKS: tuple[Callable[[Files], Iterable[str]], ...] = (
    check_lines,
    check_api_network_defaults,
    check_language,
    check_plan,
    check_landing,
    check_landing_images,
)


def tracked_files() -> Files:
    """Text of every tracked or new (not ignored) file the rules look at; of an image of the page, its SHA-256."""
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    wanted = {GLOSSARY, PLAN, PLAN_YAML}
    present = [p for p in dict.fromkeys(listed) if (ROOT / p).is_file()]
    texts = {p: (ROOT / p).read_text(encoding="utf-8") for p in present if p in wanted or _is_code(p) or _is_landing(p)}
    images = {
        p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
        for p in present
        if p.startswith(LANDING) and IMAGE_FILE.search(p)
    }
    return texts | images


def main() -> int:
    files = tracked_files()
    problems = [p for check in CHECKS for p in check(files)]
    print("\n".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
