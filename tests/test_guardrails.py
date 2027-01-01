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
        ("src/features/a.tsx", '"N-101": { lat: 8.8852, lon: -75.7924 },', True),
        ("src/features/a.tsx", "elevation: 12.4 + (id.charCodeAt(2) % 5) * 0.3,", True),
        ("src/features/a.tsx", "{ lat: node.lat, lon: node.lon }", False),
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


@pytest.mark.parametrize(
    ("line", "caught"),
    [
        ('curl -s "$URL" | grep -q texto || exit 1', True),
        ("  | grep -qi '^cache-control:.*private' || falla", True),
        ('grep -q texto <<< "$salida"', False),
        ("comando || grep -q texto archivo", False),
        ("# con una tubería, curl | grep -q falla", False),
        ('curl -s "$URL" | grep -c texto', False),
    ],
)
def test_scripts_do_not_pipe_into_a_grep_that_stops_early(line, caught):
    assert bool(list(g.check_lines({"scripts/x.sh": line}))) is caught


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


def test_every_file_must_be_in_english():
    files = {g.GLOSSARY: GLOSSARY, "src/a.py": "def presion(): ...", "src/b.py": "def pressure(): ..."}
    assert [p.split(":")[0] for p in g.check_language(files)] == ["src/a.py"]


def _plan(depends="`A1`", status="`pendiente`"):
    table = f"### 2.3\n| `A1` | x | — | `—` | — | `—` | `hecha` |\n| `A2` | y | — | {depends} | — | `—` | {status} |\n### 2.4\n"
    phases = "fases:\n- {id: A1, depends_on: [], migraciones: [], estado: hecha}\n"
    phases += "- {id: A2, depends_on: [A1], migraciones: [], estado: pendiente}\n"
    return {g.PLAN: table + "### A1. x\n### A2. y\n", g.PLAN_YAML: phases}


def test_plan_and_yaml_agree():
    assert list(g.check_plan(_plan())) == []
    assert "depends_on" in next(iter(g.check_plan(_plan(depends="`—`"))))
    assert "estado" in next(iter(g.check_plan(_plan(status="`hecha`"))))


@pytest.mark.parametrize(
    ("text", "caught"),
    [
        ("<h4>95%</h4>", True),
        ("&lt; 1hr", True),
        ("12.4M m³", True),
        ("predecir la demanda con\n            alta precisión", True),
        ("viva al instante.", True),
        ("Agente de IA para Redes de Acueducto", True),
        ("Opera válvulas y bombas de forma remota", True),
        ("el módulo aísla automáticamente el área", True),
        ("Confían en Aquality Platform", True),
        ('href="https://qatium.app"', True),
        ("src={`https://ui-avatars.com/api/`}", True),
        ("by The Blue Company", True),
        ("Falta la imagen {tab}", True),
        ('img: "/Balance Hidraulico.png"', True),
        ("registra órdenes con simulación previa. No actúa sobre equipos", False),
        ("identifica las válvulas de aislamiento y la zona afectada", False),
        ("la Resolución 0330 de 2017", False),
        ('<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" className="w-3/4 bg-white/10">', False),
    ],
)
def test_the_public_page_only_says_what_the_product_does(text, caught):
    files = {g.LANDING + "src/a.tsx": text}
    assert bool([*g.check_landing(files), *g.check_landing_images(files)]) is caught


class TestImagesOfThePublicPage:
    """E0e: the captures of a closed list, and nothing else."""

    LABEL = "<figcaption>Red de demostración</figcaption>"

    def test_the_component_may_show_a_listed_capture(self):
        name, sha = next(iter(g.LANDING_CAPTURES.items()))
        files = {g.CAPTURE_COMPONENT: f"src: '/capturas/{name}' {self.LABEL}", g.CAPTURES_FOLDER + name: sha}
        assert list(g.check_landing_images(files)) == []

    @pytest.mark.parametrize(
        ("path", "content"),
        [
            ("src/components/ui/ProductCapture.tsx", "src: '/capturas/otra.webp' " + LABEL),
            ("src/components/ui/ProductCapture.tsx", "src: `/clientes/mapa.webp` " + LABEL),
            ("src/components/ui/ProductCapture.tsx", "src: '/capturas/mapa.webp' sin rótulo"),
            ("src/components/ui/ProductCapture.tsx", "/* Red de demostración */ src: '/capturas/mapa.webp'"),
            ("src/components/sections/HeroSection.tsx", '<img src="/capturas/mapa.webp" />'),
            ("src/index.css", "background: url(/capturas/mapa.webp)"),
            ("index.html", '<img src="logo-cliente.PNG">'),
            ("public/capturas/otra.webp", "0" * 64),
            ("public/capturas/mapa.webp", "0" * 64),  # the same name with another content
            ("public/logo.png", g.LANDING_CAPTURES["mapa.webp"]),  # the same content in another place
        ],
    )
    def test_any_other_image_is_rejected(self, path, content):
        assert list(g.check_landing_images({g.LANDING + path: content}))

    def test_every_listed_capture_exists(self):
        files = g.tracked_files()
        assert {g.CAPTURES_FOLDER + name for name in g.LANDING_CAPTURES} == {
            p for p in files if p.startswith(g.LANDING) and g.IMAGE_FILE.search(p)
        }


def test_the_repository_is_clean():
    files = g.tracked_files()
    assert [p for check in g.CHECKS for p in check(files)] == []
