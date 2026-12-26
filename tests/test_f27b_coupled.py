"""
F27b, block 1: audit of projects coupled to an existing network.

Covers D-F11-6 (valves and pumps in the coupling, with what cannot be coupled in the preliminary
report), D-F11-7 (art. 71 as spacing between hydrants; coverage as a technical criterion), D-F11-8
(existing demand the project replaces), D-F11-9 (tolerances of art. 61 on the existing users) and
D-F11-10 (nodes behind an element closed by design), and the acceptance test: the synthetic corpus case
with the five variants of Altos de las Acacias (``tests/corpus/generate_coupled.py``; the user's files
derive from OSM and do not go into the repository).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from pyproj import Transformer
from sqlalchemy import text

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests" / "corpus"))
sys.path.insert(0, str(ROOT / "tests"))

import generate_coupled as G  # noqa: E402
from fixtures.audit_networks import network_9377  # noqa: E402

from api.services.audit import ingestion, rules_engine  # noqa: E402
from api.services.audit.service import current_rules  # noqa: E402
from tests.test_audit import _auth, _create, isolated_audit  # noqa: E402, F401

COUPLED = ROOT / "tests" / "corpus" / "sinteticos" / "acoplados"
DATA = {
    "zona": "urbana",
    "tipo_zona": "residencial_unifamiliar",
    "diametro_hidrante_mm": 75,
    "dotacion_neta": 120,
    "k1": 1.3,
    "k2": 1.6,
    "perdidas_pct": 20,
    "altitud_msnm": 15,
}


def _audit_case(rules: dict, name: str, replacement: bool = True) -> dict:
    _, pairs, _, _ = G.CASES[name]
    connections = [
        {"nodo_proyecto": a, "nodo_existente": b, "distancia_m": G.CONNECTION_SPACING, "confirmado": True}
        for a, b in pairs
    ]
    return rules_engine.run_audit(
        str(COUPLED / name),
        "ampliacion",
        G.PROJECT_POPULATION,
        rules,
        {},
        {"problemas": []},
        connections,
        existing_path=str(COUPLED / "base.inp"),
        existing_population=G.EXISTING_POPULATION,
        data=DATA,
        replaced_demand=G.REPLACED_DEMAND[name[:2]] if replacement else None,
    )


def _rejecting_articles(res: dict) -> set[str]:
    # "Art. 63 (mod. Res. 0799/2021)" → "Art. 63"
    return {" ".join(h["articulo"].split()[:2]) for h in res["hallazgos"] if h["severidad"] == "incumple"}


@pytest.fixture(scope="module")
def rules():
    """Current rules of the test database (with revision 0013 of F27b)."""
    from api.core.database import SessionLocal

    s = SessionLocal()
    try:
        yield current_rules(s)
    finally:
        s.close()


# ───────────────────────────── synthetic corpus ─────────────────────────────


def test_the_versioned_case_is_the_one_the_script_generates():
    r = subprocess.run(
        [sys.executable, str(ROOT / "tests" / "corpus" / "generate_coupled.py"), "--revisar"],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr


@pytest.mark.parametrize("name", [n for n in G.CASES if n != "base.inp"])
def test_five_variants_give_the_expected_verdict(rules, name):
    """Acceptance test of F27b: the expected verdicts of the five variants."""
    _, _, expected, articles = G.CASES[name]
    res = _audit_case(rules, name)
    errors = {k: v for k, v in res["escenarios"].items() if v.get("estado") == "error"}
    assert not errors, errors
    if expected == "viable":
        assert res["veredicto"] in ("APROBADO", "APROBADO_CON_OBSERVACIONES"), [
            h["mensaje"] for h in res["hallazgos"] if h["severidad"] == "incumple"
        ]
        assert res["resumen"]["incumplimientos"] == 0
    else:
        assert res["veredicto"] == expected
        assert _rejecting_articles(res) == articles


def test_without_discounting_the_existing_demand_z1_is_rejected_for_double_counting(rules):
    """D-F11-8: without confirming the demand it replaces, the existing users drop because of double counting."""
    res = _audit_case(rules, "z1_diseno.inp", replacement=False)
    assert res["veredicto"] == "RECHAZADO"
    assert _rejecting_articles(res) == {"Art. 61"}
    assert all(h["elemento_tipo"] == "red_existente" for h in res["hallazgos"] if h["severidad"] == "incumple")
    conn = _audit_case(rules, "z1_diseno.inp")
    assert any("Demanda existente reemplazada" in s and "S1" in s for s in conn["resumen"]["supuestos"])


def test_z1_couples_open_and_closed_valves_and_excludes_the_closed_branch(rules):
    """D-F11-6 and D-F11-10 on the Z1 case: valves at the tie-ins and a closed future branch."""
    res = _audit_case(rules, "z1_diseno.inp")
    assert any(
        "VE1 (TCV, activa con su consigna)" in s and "VE2 (TCV, cerrada)" in s for s in res["resumen"]["supuestos"]
    )
    without = res["escenarios"]["sin_servicio_por_diseno"]
    assert without["nudos"] == ["ZF1"] and without["con_demanda"] == []
    assert not any(h["elemento_id"] == "ZF1" for h in res["hallazgos"])


def test_z4_with_reinforcement_marks_the_15_mwc_crossings_as_technical_review(rules):
    """D-F11-9, replaced in F24c by D-M2-5: existing users that go below 15 mwc without ending below the
    absolute limit are a change of regulatory condition (technical review), not a rejection.
    """
    res = _audit_case(rules, "z4_refuerzo.inp")
    e = res["escenarios"]["empalme"]
    assert e["usuarios_bajo_minimo_por_proyecto"] >= 1
    band = e["impacto_existentes"]["bandas"][0]
    assert band["limite"] == 15 and band["aumento_por_proyecto"] > 0 and band["llevados_por_proyecto"] >= 1
    existing_items = [h for h in res["hallazgos"] if h["elemento_tipo"] == "red_existente"]
    assert existing_items and all(h["severidad"] == "advertencia" for h in existing_items)
    assert any("Cambio de condición normativa" in h["mensaje"] for h in existing_items)
    assert rules_engine.ART61_CONNECTION_INTERPRETATION in res["resumen"]["interpretaciones"]


# ───────────────────────────── D-F11-6: valves and pumps ────────────────────


def test_coupling_keeps_type_status_and_setpoint_of_every_valve():
    import wntr

    existing = wntr.network.WaterNetworkModel(str(COUPLED / "base.inp"))
    candidates = [
        p
        for p in (ROOT / "tests" / "corpus" / "sinteticos").glob("*.inp")
        if "V_GPV" in p.read_text(encoding="latin-1")
    ]
    assert candidates, "El corpus sintético de F25 trae un caso con todos los tipos de válvula"
    project = wntr.network.WaterNetworkModel(str(candidates[0]))
    assert rules_engine.uncoupleable_elements(project) == []
    wn, mapping, _ = rules_engine.coupled_model(existing, project, [])
    for v in project.valve_name_list:
        orig, copied = project.get_link(v), wn.get_link(mapping[v])
        assert copied.valve_type == orig.valve_type
        assert str(copied.initial_status) == str(orig.initial_status)
        assert copied.diameter == pytest.approx(orig.diameter)
        if orig.valve_type != "GPV":
            assert copied.initial_setting == pytest.approx(orig.initial_setting)
        else:
            assert copied.headloss_curve_name == mapping[f"curve:{orig.headloss_curve_name}"]
    for b in project.pump_name_list:
        assert wn.get_link(mapping[b]).link_type == "Pump"


def test_an_uncoupleable_link_is_reported_and_blocks_in_the_import_report(monkeypatch):
    odd = SimpleNamespace(link_type="Exotica", name="X1", start_node_name="A", end_node_name="B")
    with pytest.raises(ValueError, match="no admite Exotica"):
        rules_engine._add_link(None, None, odd, "L", {"A": "A", "B": "B"})

    monkeypatch.setattr(
        rules_engine, "uncoupleable_elements", lambda wn: [{"elemento_id": "V9", "tipo": "Valve", "motivo": "prueba"}]
    )
    content = network_9377(without_reservoir=True)
    wn = ingestion.load_model(content)
    geo = ingestion.build_geojson(wn, "EPSG:9377")
    connections = [{"nodo_proyecto": "J0", "nodo_existente": "X", "distancia_m": 1.0}]
    diag = ingestion.diagnose(wn, geo, "ampliacion", connections)
    assert not diag["apto_para_auditoria"]
    assert any(p["codigo"] == "ELEMENTO_NO_ACOPLABLE" and p["elemento_id"] == "V9" for p in diag["problemas"])
    # In a new design there is no coupling: it is not checked
    assert all(
        p["codigo"] != "ELEMENTO_NO_ACOPLABLE" for p in ingestion.diagnose(wn, geo, "diseno_nuevo", [])["problemas"]
    )


# ───────────────────────────── D-F11-7: spacing between hydrants ────────────


def _linear_network(stretches: list[float], hydrants: list[int]):
    import wntr

    wn = wntr.network.WaterNetworkModel()
    wn.add_reservoir("R", base_head=40)
    wn.add_junction("N0", elevation=10)
    wn.add_pipe("P0", "R", "N0", length=10, diameter=0.1, roughness=130)
    for i, length in enumerate(stretches, start=1):
        wn.add_junction(f"N{i}", elevation=10)
        wn.add_pipe(f"P{i}", f"N{i - 1}", f"N{i}", length=length, diameter=0.1, roughness=130)
    for i in hydrants:
        wn.get_node(f"N{i}").tag = "HIDRANTE"
    return wn


def test_minimum_spanning_tree_spacing_detects_far_pairs():
    # Two pairs of hydrants 100 m apart, separated 900 m: the nearest neighbour would not see it
    wn = _linear_network([100, 900, 100], [0, 1, 2, 3])
    stretches = rules_engine.hydrant_spacing(wn, ["N0", "N1", "N2", "N3"])
    assert stretches[0][2] == pytest.approx(900) and {stretches[0][0], stretches[0][1]} == {"N1", "N2"}
    assert len(stretches) == 3


def test_art_71_rejects_the_spacing_and_coverage_only_warns(rules):
    ctx = rules_engine.Ctx(rules, {}, {"tipo_zona": "residencial_unifamiliar"})
    # Hydrants 250 m apart (they comply with art. 71) and a 400 m branch without a hydrant (coverage only)
    wn = _linear_network([250, 250, 400], [0, 1, 2])
    res = rules_engine.hydrants_rule(ctx, wn)
    assert res["tramos_excedidos"] == 0 and res["separacion_max_m"] == pytest.approx(250)
    assert not [h for h in ctx.findings if h["severidad"] == "incumple"]
    coverage = [h for h in ctx.findings if h["regla_codigo"] == "HIDRANTE_COBERTURA"]
    assert len(coverage) == 1 and coverage[0]["severidad"] == "advertencia" and coverage[0]["elemento_id"] == "N3"
    assert coverage[0]["tipo_fuente"] == "criterio_tecnico"

    ctx = rules_engine.Ctx(rules, {}, {"tipo_zona": "residencial_unifamiliar"})
    rules_engine.hydrants_rule(ctx, _linear_network([336], [0, 1]))
    inc = [h for h in ctx.findings if h["severidad"] == "incumple"]
    assert len(inc) == 1 and inc[0]["regla_codigo"] == "HIDRANTE_DIST_MAX" and inc[0]["valor"] == pytest.approx(336)


def test_without_hydrants_over_300_m_is_non_compliant_and_with_one_there_is_no_spacing(rules):
    ctx = rules_engine.Ctx(rules, {}, {"tipo_zona": "residencial_unifamiliar"})
    rules_engine.hydrants_rule(ctx, _linear_network([200, 200], []))
    assert [h["severidad"] for h in ctx.findings if h["regla_codigo"] == "HIDRANTE_DIST_MAX"] == ["incumple"]
    ctx = rules_engine.Ctx(rules, {}, {"tipo_zona": "residencial_unifamiliar"})
    rules_engine.hydrants_rule(ctx, _linear_network([200, 200], [0]))
    assert not [h for h in ctx.findings if h["regla_codigo"] == "HIDRANTE_DIST_MAX"]


def test_f27b_rules_and_new_version_without_endorsement(db):
    rows = {
        r[0]: r[1:]
        for r in db.execute(
            text(
                "SELECT code AS codigo, source_type AS tipo_fuente, max_value AS valor_max, confirmation_status AS estado_confirmacion, justification AS justificacion FROM audit_rules "
                "WHERE code IN ('HIDRANTE_DIST_MAX', 'HIDRANTE_COBERTURA')"
            )
        )
    }
    assert rows["HIDRANTE_DIST_MAX"][0] == "normativa" and float(rows["HIDRANTE_DIST_MAX"][1]) == 300
    assert rows["HIDRANTE_COBERTURA"][0] == "criterio_tecnico" and float(rows["HIDRANTE_COBERTURA"][1]) == 150
    assert rows["HIDRANTE_COBERTURA"][3], "Un criterio técnico lleva su justificación"
    assert not rules_engine.can_reject({"tipo_fuente": "criterio_tecnico", "estado_confirmacion": "confirmado"})


# ───────────────────────────── D-F11-9: tolerances on existing ones ─────────


def _pmin(rules: dict) -> dict:
    return rules_engine.min_pressure_rule(rules, 20000)


def test_impact_separates_the_existing_deficit_from_what_the_project_pushes(rules):
    """F24c (D-M2-5): the earlier deficit is reported apart; the variation belongs to the project."""
    ctx = rules_engine.Ctx(rules, {}, {})
    areas = {f"E{i}": 100.0 for i in range(20)}
    p_alone = {n: 16.0 for n in areas} | {"E0": 11.0}  # E0 was already below the minimum
    p_coupled = dict(p_alone) | {"E1": 14.5, "E0": 10.5}  # the project takes E1 below 15
    res = rules_engine.incremental_impact(ctx, _pmin(rules), p_alone, p_coupled, areas, 6)
    assert res["usuarios_bajo_minimo_por_proyecto"] == 1 and res["usuarios_bajo_minimo_antes_del_proyecto"] == 1
    assert res["impacto_existentes"]["deficit_preexistente"]["nudos"] == ["E0"]
    assert sorted(h["elemento_id"] for h in ctx.findings) == ["E0", "E1"]
    assert {h["severidad"] for h in ctx.findings} == {"advertencia"}  # nadie queda bajo 10 mca


def test_impact_rejects_only_below_the_absolute_limit_with_a_review_drop(rules):
    """Without a tolerance per area on the existing ones: 20 % of the area below 15 mwc is a technical review."""
    ctx = rules_engine.Ctx(rules, {}, {})
    areas = {f"E{i}": 100.0 for i in range(10)}
    p_alone = {n: 16.0 for n in areas}
    rules_engine.incremental_impact(ctx, _pmin(rules), p_alone, dict(p_alone) | {"E1": 14.0, "E2": 14.0}, areas, 6)
    assert {h["severidad"] for h in ctx.findings} == {"advertencia"}

    ctx = rules_engine.Ctx(rules, {}, {})
    areas = {f"E{i}": 100.0 for i in range(100)}
    p_alone = {n: 16.0 for n in areas}
    rules_engine.incremental_impact(ctx, _pmin(rules), p_alone, dict(p_alone) | {"E3": 9.0}, areas, 6)
    assert [h["severidad"] for h in ctx.findings] == ["incumple"], "Bajo 10 mca con caída >= 0,10 m rechaza"


# ───────────────────────────── D-F11-10: elementos cerrados ─────────────────


def test_unserved_by_design_behind_a_closed_element():
    wn = _linear_network([100, 100], [])
    wn.get_link("P2").initial_status = "Closed"
    assert rules_engine.unserved_by_design(wn) == {"N2"}
    wn.get_link("P2").initial_status = "Open"
    assert rules_engine.unserved_by_design(wn) == set()


# ───────────────────────────── D-F11-8: preliminary report and API ──────────


def test_import_report_proposes_the_existing_demand(db):
    cer, (lon, lat) = db.execute(
        text("""
        SELECT m.id, ARRAY[ST_X(n.geom), ST_Y(n.geom)] FROM nodes n JOIN networks m ON m.id = n.network_id
        WHERE m.code = 'cerete' AND n.id = 'BQ_BELLA_VISTA'
    """)
    ).fetchone()
    x, y = Transformer.from_crs(4326, 9377, always_xy=True).transform(lon, lat)
    content = network_9377(without_reservoir=True, origin=(x + 1.0, y))
    analysis = ingestion.analyze(db, content, "ampliacion", None, cer, 50.0)
    proposal = analysis["demanda_existente"]
    assert proposal and all(not d["confirmado"] and d["demanda_lps"] > 0 for d in proposal)
    summary = analysis["diagnostico"]["resumen"]
    assert summary["demanda_existente_en_area_lps"] == pytest.approx(sum(d["demanda_lps"] for d in proposal), abs=1e-3)
    assert summary["demanda_proyecto_lps"] == pytest.approx(2.3, abs=1e-3)
    assert ingestion.analyze(db, content, "diseno_nuevo", None, cer, 50.0)["demanda_existente"] == []


def test_api_confirms_the_replaced_demand_along_with_the_connections(client, admin_token, db, isolated_audit):
    cer, (lon, lat) = db.execute(
        text("""
        SELECT m.id, ARRAY[ST_X(n.geom), ST_Y(n.geom)] FROM nodes n JOIN networks m ON m.id = n.network_id
        WHERE m.code = 'cerete' AND n.id = 'BQ_BELLA_VISTA'
    """)
    ).fetchone()
    x, y = Transformer.from_crs(4326, 9377, always_xy=True).transform(lon, lat)
    r = _create(
        client,
        admin_token,
        network_9377(without_reservoir=True, origin=(x + 1.0, y)),
        tipo="ampliacion",
        red_objetivo_id=str(cer),
        poblacion_diseno="3000",
        radio_empalme_m="50",
    )
    assert r.status_code == 201, r.text
    pid, proposal = r.json()["id"], r.json()["demanda_existente"]
    assert proposal
    url = f"/api/v1/auditoria/proyectos/{pid}/empalmes"
    bad = client.put(url, headers=_auth(admin_token), json={"confirmados": ["J0"], "demanda_reemplazada": ["NO"]})
    assert bad.status_code == 422
    chosen = proposal[0]["nodo"]
    ok = client.put(url, headers=_auth(admin_token), json={"confirmados": ["J0"], "demanda_reemplazada": [chosen]})
    assert ok.status_code == 200
    assert [d["nodo"] for d in ok.json()["demanda_existente"] if d["confirmado"]] == [chosen]
    # Leaving the list out keeps the selection
    other = client.put(url, headers=_auth(admin_token), json={"confirmados": ["J0"]})
    assert [d["nodo"] for d in other.json()["demanda_existente"] if d["confirmado"]] == [chosen]
    run = client.post(f"/api/v1/auditoria/proyectos/{pid}/ejecutar", headers=_auth(admin_token)).json()["run_id"]
    res = client.get(f"/api/v1/auditoria/proyectos/{pid}/auditorias/{run}", headers=_auth(admin_token)).json()
    assert res["estado"] == "completado", res.get("error")
    assert any("Demanda existente reemplazada" in s and chosen in s for s in res["resumen"]["supuestos"])
