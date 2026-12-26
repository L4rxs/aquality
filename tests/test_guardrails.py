# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""The guard catches each mistake it exists for, and the repository is clean."""

from __future__ import annotations

import pytest

from scripts import guardrails as g

WEB = g.FRONTEND
GLOSSARY = "| presion | pressure |\n| plan_visita | visit plan |\n| sector | sector |\n"


@pytest.mark.parametrize(
    ("path", "line", "caught"),
    [
        ("src/a.tsx", "useAnomalias(selectedNetworkId || 1)", True),
        ("src/a.tsx", "const id = seleccionada.redId ?? 1;", True),
        ("src/a.tsx", "const id = selected ?? networks?.[0]?.id ?? null;", False),
        ("src/a.test.tsx", "const id = redId ?? 1;", False),
        ("src/lib/demo/a.ts", "const id = redId || 1;", False),
        ("src/a.tsx", "fmtNum(p.banda_min_mca ?? 0, 1)", True),
        ("src/a.tsx", "fmtInt(Number(r.nudos ?? 0))", True),
        ("src/a.tsx", "fmtNum(m, ejes.decimales ?? 0)", False),
        ("e2e/a.spec.ts", 'await new Promise((r) => mapa.once("idle", r));', True),
        ("e2e/a.spec.ts", "return m.loaded();", True),
        ("e2e/a.spec.ts", "return !m.isMoving() && m.areTilesLoaded();", False),
    ],
)
def test_line_rules(path, line, caught):
    assert bool(list(g.check_lines({WEB + path: line}))) is caught


@pytest.mark.parametrize(
    ("line", "caught"),
    [
        ('float(getattr(link, "length", 100) or 100)', True),
        ('getattr(link, "diameter", 0.1)', True),
        ('getattr(link, "length", None)', False),
        ('getattr(node, "elevation", 0)', False),
    ],
)
def test_importer_never_invents_a_link_measure(line, caught):
    assert bool(list(g.check_lines({"src/epanet/importer.py": line}))) is caught


def test_a_new_migration_does_not_reopen_revoked_permissions():
    code = 'op.execute("SELECT aq_otorgar_rls()")'
    assert list(g.check_lines({"alembic/versions/0021_x.py": code}))
    assert not list(g.check_lines({"alembic/versions/0016_organizaciones_rls.py": code}))


@pytest.mark.parametrize(
    ("code", "caught"),
    [
        ("def f(red_id: int = Query(1)): ...", True),
        ('def f(red_codigo: str = Query(default="cerete")): ...', True),
        ("async def f(*, red_id: int = 1): ...", True),
        ('class A(BaseModel):\n    red_codigo: str = Field("cerete")', True),
        ("def f(red_id: int = Query(..., ge=1)): ...", False),
        ("def f(red_id: int | None = Query(None), limite: int = Query(20)): ...", False),
        ("def f(red_id: int, limite: int = 20): ...", False),
    ],
)
def test_api_never_assumes_a_network(code, caught):
    assert bool(list(g.check_api_network_defaults({"src/api/routers/a.py": code}))) is caught


@pytest.mark.parametrize(
    ("path", "code", "names"),
    [
        ("src/a.py", "def leer_presion(): ...", ["leer_presion"]),
        ("src/a.py", "class PlanesVisita: ...", []),  # only the last word takes the plural
        ("src/a.py", "class PlanVisitas: ...", ["PlanVisitas"]),
        ("src/presiones.py", "", ["presiones"]),
        ("src/a.py", "def sector_pressure(red_id): ...", []),
        (WEB + "src/a.tsx", "export default function EstadoPresión() {}", ["EstadoPresión"]),
        (WEB + "src/a.ts", "  const presion = 1;", []),  # local names are not checked
    ],
)
def test_spanish_names(path, code, names):
    assert g.spanish_names(path, code, g.glossary_terms(GLOSSARY)) == names


def test_only_new_files_must_be_in_english_and_the_list_only_shrinks():
    files = {g.GLOSSARY: GLOSSARY, g.BASELINE: "src/old.py\nsrc/translated.py\n"}
    files |= {"src/old.py": "def presion(): ...", "src/new.py": "def presion(): ...", "src/translated.py": ""}
    problems = list(g.check_language(files))
    assert [p.split(":")[0] for p in problems] == ["src/new.py", "src/translated.py"]


def _plan(depends="`A1`", status="`pendiente`"):
    table = f"### 2.3\n| `A1` | x | — | `—` | — | `—` | `hecha` |\n| `A2` | y | — | {depends} | — | `—` | {status} |\n### 2.4\n"
    phases = "fases:\n- {id: A1, depends_on: [], migraciones: [], estado: hecha}\n"
    phases += "- {id: A2, depends_on: [A1], migraciones: [], estado: pendiente}\n"
    return {g.PLAN: table + "### A1. x\n### A2. y\n", g.PLAN_YAML: phases}


def test_plan_and_yaml_agree():
    assert list(g.check_plan(_plan())) == []
    assert "depends_on" in next(iter(g.check_plan(_plan(depends="`—`"))))
    assert "estado" in next(iter(g.check_plan(_plan(status="`hecha`"))))


def test_the_repository_is_clean():
    files = g.tracked_files()
    assert [p for check in g.CHECKS for p in check(files)] == []
