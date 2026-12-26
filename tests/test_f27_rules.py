# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F27 · source type per rule and rules per population and per area.

- only a confirmed regulatory design rule can produce RECHAZADO;
- tolerances per area of arts. 61 and 62 (area = Σ L/2 of each node);
- minimum diameter according to urban or rural area (art. 63 mod. 0799);
- distance between hydrants according to the area type (art. 71);
- fire flow per population and N simultaneous hydrants (art. 70).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text

from api.services.audit import rules_engine
from api.services.regulatory import RegulatoryService, choose_rule

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "epanet" / "ejemplos" / "proyecto_nuevo_epsg9377.inp"


@pytest.fixture
def rules(db):
    return RegulatoryService(db).audit_rules()


def _wn():
    import wntr

    return wntr.network.WaterNetworkModel(str(EXAMPLE))


class TestSourceType:
    def test_every_rule_has_a_type_and_a_citation_or_justification(self, db):
        rows = db.execute(
            text(
                "SELECT code AS codigo, source_type AS tipo_fuente, article AS articulo, justification AS justificacion FROM audit_rules"
            )
        ).fetchall()
        assert rows
        for code, kind, article, justification in rows:
            assert kind in ("normativa", "criterio_tecnico", "criterio_operativo"), code
            assert article if kind == "normativa" else justification, code

    def test_what_the_regulation_does_not_set_is_a_criterion(self, rules):
        for code in ("V_MIN", "V_MAX", "INCENDIO_P_RESIDUAL", "EDAD_AGUA_MAX", "EMPALME_DELTA_MAX"):
            assert rules[code]["tipo_fuente"] == "criterio_tecnico", code

    def test_no_criterion_can_reject(self, rules):
        """Hecho cuando of F27: no criterion rule can produce RECHAZADO."""
        ctx = rules_engine.Ctx(rules, {})
        for code, rule in rules.items():
            confirmed = {**rule, "estado_confirmacion": "confirmado"}
            ctx.finding("qmh", confirmed, "incumple", "nodo", "J1", 1, 2, "x", 0, "prueba")
            expected = (
                "incumple" if rule["tipo_fuente"] == "normativa" and rule["escenario"] != "lavado" else "advertencia"
            )
            assert ctx.findings[-1]["severidad"] == expected, code
            assert ctx.findings[-1]["tipo_fuente"] == rule["tipo_fuente"]
        criteria = [h for h in ctx.findings if h["tipo_fuente"] != "normativa"]
        assert criteria and rules_engine.verdict(criteria, {}, {}, {}) != "RECHAZADO"

    def test_flushing_is_operational_and_does_not_reject(self, rules):
        flushing = rules["LAVADO_V_MIN"]
        assert flushing["tipo_fuente"] == "normativa" and flushing["articulo"].startswith("Art. 92A")
        assert not rules_engine.can_reject(flushing)

    def test_every_regulatory_rule_is_checked_against_the_literal_text(self, db):
        """Revision 0008: each regulatory rule cites the literal text and is compared and confirmed."""
        rows = db.execute(
            text(
                "SELECT code AS codigo, quoted_text AS texto_citado, literal_text_checked AS texto_literal_cotejado, confirmation_status AS estado_confirmacion FROM audit_rules "
                "WHERE source_type = 'normativa' AND is_active"
            )
        ).fetchall()
        assert rows
        for code, citation, checked, status in rows:
            assert checked and status == "confirmado", code
            assert "RES_0330_2017_texto_literal.md" in citation, code

    def test_figures_from_the_literal_text(self, db):
        values = dict(
            db.execute(text("SELECT code AS codigo, COALESCE(min_value, max_value) FROM audit_rules")).fetchall()
        )
        expected = {
            "DOTACION_MAX_BAJA": 140,
            "DOTACION_MAX_MEDIA": 130,
            "DOTACION_MAX_ALTA": 120,
            "K1_MAX_HASTA_12500": 1.3,
            "K2_MAX_HASTA_12500": 1.6,
            "K1_MAX_MAS_12500": 1.2,
            "K2_MAX_MAS_12500": 1.5,
            "PERDIDAS_MAX": 25,
            "D_MIN": 75,
            "D_MIN_RURAL": 50,
            "HIDRANTE_DIAMETRO": 75,
            "HIDRANTE_DIAMETRO_DENSA": 100,
            "HIDRANTE_DIAMETRO_TUB150": 150,
        }
        for code, v in expected.items():
            assert float(values[code]) == v, code


class TestTolerances:
    BANDS_10 = {
        "direccion": "min",
        "bandas": [
            {"limite": 10, "fraccion_max": 0.10},
            {"limite": 8, "fraccion_max": 0.05},
            {"limite": 5, "fraccion_max": 0.0},
        ],
    }

    def test_area_is_half_of_the_pipes(self):
        wn = _wn()
        areas = rules_engine.junction_areas(wn)
        total = sum(float(wn.get_link(p).length) for p in wn.pipe_name_list)
        # Each pipe shares its length between its two ends; the one that reaches a reservoir loses that half
        assert 0 < sum(areas.values()) <= total

    def test_within_tolerance_is_an_observation(self):
        values = {"A": 9.0, "B": 12, "C": 12, "D": 12}
        areas = {"A": 5, "B": 40, "C": 30, "D": 25}  # A = 5 % of the area below 10 mwc
        classification, summary = rules_engine.evaluate_tolerances(values, areas, self.BANDS_10)
        assert classification == {"A": ("advertencia", 0)}
        assert summary[0]["fraccion"] == 0.05 and summary[0]["cumple"]

    def test_outside_the_tolerance_is_non_compliant(self):
        values = {"A": 9.0, "B": 9.5, "C": 12}
        areas = {"A": 10, "B": 10, "C": 80}  # 20 % of the area below 10 mwc > 10 %
        classification, _ = rules_engine.evaluate_tolerances(values, areas, self.BANDS_10)
        assert classification == {"A": ("incumple", 0), "B": ("incumple", 0)}

    def test_middle_band_and_last_band(self):
        values = {"A": 7.0, "B": 4.0, "C": 12}
        areas = {"A": 3, "B": 1, "C": 96}
        classification, summary = rules_engine.evaluate_tolerances(values, areas, self.BANDS_10)
        # 4 % below 10 and below 8 (it complies), but below 5 no node is accepted
        assert classification["A"] == ("advertencia", 1)
        assert classification["B"] == ("incumple", 2)
        assert [b["cumple"] for b in summary] == [True, True, False]

    def test_max_pressure(self):
        tol = {
            "direccion": "max",
            "bandas": [
                {"limite": 50, "fraccion_max": 0.10},
                {"limite": 55, "fraccion_max": 0.05},
                {"limite": 60, "fraccion_max": 0.0},
            ],
        }
        classification, _ = rules_engine.evaluate_tolerances({"A": 53, "B": 40}, {"A": 8, "B": 92}, tol)
        assert classification == {"A": ("advertencia", 0)}
        classification, _ = rules_engine.evaluate_tolerances({"A": 61, "B": 40}, {"A": 1, "B": 99}, tol)
        assert classification == {"A": ("incumple", 2)}


class TestRulesByPopulationAndZone:
    def test_diameter_by_zone(self, rules):
        assert choose_rule(rules, "diametro", "diseno", zone="urbana")["valor_min"] == 75
        assert choose_rule(rules, "diametro", "diseno", zone="rural")["valor_min"] == 50

    def test_fire_flow_by_population(self, rules):
        assert choose_rule(rules, "caudal_incendio", "incendio", population=5000)["valor_min"] == 5
        assert choose_rule(rules, "caudal_incendio", "incendio", population=20000)["valor_min"] == 10
        assert choose_rule(rules, "caudal_incendio", "incendio", population=None) is None

    @pytest.mark.parametrize(
        ("population", "zone", "expected"),
        [
            (5000, None, 1),
            (5000, "densa", 1),
            (30000, "densa", 3),
            (30000, "unifamiliar", 1),
            (100000, "densa", 3),
            (100000, "unifamiliar", 2),
        ],
    )
    def test_simultaneous_hydrants_art_70(self, rules, population, zone, expected):
        r = choose_rule(rules, "hidrantes_simultaneos", "incendio", population=population, zone=zone)
        assert r["valor_min"] == expected and r["articulo"] == "Art. 70"

    def test_supply_rate_by_altitude(self, rules):
        assert choose_rule(rules, "dotacion_neta", "declarado", altitude=20)["valor_max"] == 140
        assert choose_rule(rules, "dotacion_neta", "declarado", altitude=1500)["valor_max"] == 130
        assert choose_rule(rules, "dotacion_neta", "declarado", altitude=2600)["valor_max"] == 120
        assert choose_rule(rules, "dotacion_neta", "declarado", altitude=None) is None

    def test_min_diameter_by_project_zone(self, rules):
        diam = {"T1": 60.0}
        rural = rules_engine.Ctx(rules, {}, {"zona": "rural"})
        rules_engine.min_diameter(rural, diam)
        assert rural.findings == [] and "D_MIN_RURAL" in rural.evaluated
        urban = rules_engine.Ctx(rules, {}, {"zona": "urbana"})
        rules_engine.min_diameter(urban, diam)
        assert urban.findings[0]["severidad"] == "incumple" and urban.findings[0]["limite"] == 75
        without_zone = rules_engine.Ctx(rules, {}, {})
        rules_engine.min_diameter(without_zone, diam)
        assert without_zone.findings[0]["severidad"] == "advertencia"
        assert "no declara si es zona urbana o rural" in without_zone.findings[0]["mensaje"]

    def test_hydrants_in_commercial_zone_use_the_project_value(self, rules):
        wn = _wn()
        without_value = rules_engine.Ctx(rules, {}, {"tipo_zona": "comercial"})
        assert rules_engine.hydrants_rule(without_value, wn) == {"evaluada": False}
        assert "cuerpo de bomberos" in without_value.not_evaluated["HIDRANTE_DIST_MAX"]
        for j in ("J3", "J4"):  # every node of the example is a hydrant: two are removed
            wn.get_node(j).tag = None
        strict = rules_engine.Ctx(rules, {}, {"tipo_zona": "comercial", "distancia_hidrantes_m": 100})
        res = rules_engine.hydrants_rule(strict, wn)
        # F27b (D-F11-7): the firefighters' value limits the spacing between hydrants (J1–J2 at 200 m)
        spacing = [h for h in strict.findings if h["regla_codigo"] == "HIDRANTE_DIST_MAX"]
        assert res["tramos_excedidos"] >= 1 and spacing[0]["limite"] == 100
        assert all(h["severidad"] == "incumple" for h in spacing)


class TestFireWithSeveralHydrants:
    def test_n_hydrants_in_the_most_unfavorable_zone(self):
        wn = _wn()
        pressures = {j: 20.0 + i for i, j in enumerate(wn.junction_name_list)}
        points, criterion = rules_engine.fire_hydrants(wn, pressures, 3)
        assert len(points) == 3 and "hidrantes declarados" in criterion
        hydrants = [j for j in wn.junction_name_list if rules_engine.is_hydrant(wn.get_node(j))]
        assert set(points) <= set(hydrants)
        assert points[0] == min(hydrants, key=lambda h: pressures[h])

    def test_scenario_applies_the_art_70_number(self, rules):
        wn = _wn()
        nodes = {j: j for j in wn.junction_name_list}
        pressures = {j: 30.0 for j in nodes}
        ctx = rules_engine.Ctx(rules, {}, {"poblacion": 30000, "tipo_zona": "comercial"})
        res = rules_engine.fire_scenario(ctx, wn, wn, nodes, 6 * 3600, pressures)
        assert res["estado"] == "ejecutado"
        assert res["hidrantes_simultaneos"] == 3 and len(res["hidrantes"]) == 3
        assert res["caudal_incendio_lps"] == 10 and res["caudal_total_lps"] == 30
        assert res["regla_hidrantes"] == "HIDR_SIMUL_12500_60000_DENSA"
        assert "no es adicional" in res["interpretacion"]
        assert all(h["severidad"] == "advertencia" for h in ctx.findings), "La presión residual es criterio"

    def test_without_population_the_flow_is_not_invented(self, rules):
        wn = _wn()
        nodes = {j: j for j in wn.junction_name_list}
        ctx = rules_engine.Ctx(rules, {}, {"poblacion": None})
        res = rules_engine.fire_scenario(ctx, wn, wn, nodes, 6 * 3600, {j: 30.0 for j in nodes})
        assert res["estado"] == "omitido" and "población" in res["motivo"]


class TestChecks:
    def test_declared_values(self, rules):
        data = {"poblacion": 2900, "dotacion_neta": 150, "altitud_msnm": 15, "k1": 1.2, "k2": 1.6, "perdidas_pct": 30}
        ctx = rules_engine.Ctx(rules, {}, data)
        res = rules_engine.declared_checks(ctx)
        assert res["dotacion_neta"]["limite"] == 140 and res["k2"]["limite"] == 1.6
        exceeded = {h["regla_codigo"] for h in ctx.findings}
        assert exceeded == {"DOTACION_MAX_BAJA", "PERDIDAS_MAX"}
        # Figures compared with the literal text (0008): the excess fails
        assert all(h["severidad"] == "incumple" for h in ctx.findings)

    def test_undeclared_stays_unevaluated(self, rules):
        ctx = rules_engine.Ctx(rules, {}, {"poblacion": 2900, "dotacion_neta": 120})
        rules_engine.declared_checks(ctx)
        assert "la altitud" in ctx.not_evaluated["DOTACION_NETA"]
        assert {"K1_MAX_HASTA_12500", "K2_MAX_HASTA_12500", "PERDIDAS_MAX"} <= set(ctx.not_evaluated)

    def test_flushing_is_an_observation(self, rules):
        wn = _wn()
        nodes = {j: j for j in wn.junction_name_list}
        pipes = {p: p for p in wn.pipe_name_list}
        demanding = {**rules, "LAVADO_V_MIN": {**rules["LAVADO_V_MIN"], "valor_min": 25.0}}
        ctx = rules_engine.Ctx(demanding, {}, {})
        res = rules_engine.flushing_check(ctx, wn, wn, nodes, pipes)
        assert res["estado"] == "ejecutado" and res["sin_capacidad"]
        assert all(h["severidad"] == "advertencia" and h["escenario"] == "lavado" for h in ctx.findings)


class TestHydrantDiameter:
    """Art. 72: 75 mm (residential < 200 inhabitants/ha), 100 mm (commercial, industrial or dense), 150 mm (pipe ≥ 150)."""

    def test_without_a_declared_diameter_it_is_not_evaluated(self, rules):
        ctx = rules_engine.Ctx(rules, {}, {"tipo_zona": "residencial_unifamiliar"})
        assert rules_engine.hydrant_diameter(ctx, _wn()) == {"evaluada": False}
        assert "diámetro" in ctx.not_evaluated["HIDRANTE_DIAMETRO"]

    def test_low_density_residential_75_mm(self, rules):
        ctx = rules_engine.Ctx(
            rules, {}, {"tipo_zona": "residencial_unifamiliar", "densidad_hab_ha": 120, "diametro_hidrante_mm": 75}
        )
        res = rules_engine.hydrant_diameter(ctx, _wn())
        assert res["faltantes"] == 0 and ctx.findings == [] and "HIDRANTE_DIAMETRO" in ctx.evaluated

    def test_commercial_requires_100_mm_and_rejects(self, rules):
        ctx = rules_engine.Ctx(rules, {}, {"tipo_zona": "comercial", "diametro_hidrante_mm": 75})
        rules_engine.hydrant_diameter(ctx, _wn())
        assert ctx.findings and all(h["limite"] == 100 and h["severidad"] == "incumple" for h in ctx.findings)

    def test_high_density_in_residential(self, rules):
        ctx = rules_engine.Ctx(
            rules, {}, {"tipo_zona": "residencial_unifamiliar", "densidad_hab_ha": 250, "diametro_hidrante_mm": 75}
        )
        rules_engine.hydrant_diameter(ctx, _wn())
        assert ctx.findings and ctx.findings[0]["limite"] == 100 and ctx.findings[0]["severidad"] == "incumple"

    def test_without_density_the_assumption_is_an_observation(self, rules):
        ctx = rules_engine.Ctx(rules, {}, {"tipo_zona": "residencial_multifamiliar", "diametro_hidrante_mm": 75})
        rules_engine.hydrant_diameter(ctx, _wn())
        assert ctx.findings and all(h["severidad"] == "advertencia" for h in ctx.findings)
        assert "no declara la densidad" in ctx.findings[0]["mensaje"]

    def test_pipe_of_150_mm_requires_a_150_hydrant(self, rules):
        wn = _wn()
        wn.get_link("T1").diameter = 0.150  # T1 llega a J1
        ctx = rules_engine.Ctx(
            rules, {}, {"tipo_zona": "residencial_unifamiliar", "densidad_hab_ha": 120, "diametro_hidrante_mm": 100}
        )
        rules_engine.hydrant_diameter(ctx, wn)
        assert [(h["elemento_id"], h["limite"]) for h in ctx.findings] == [("J1", 150)]
