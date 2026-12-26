# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F24d (D-M2b-3): the table of impact on existing users follows ADR 0017.

Case of the M2b recheck (Z1 design): 7 existing users go from 10.00 to 9.98 mwc (2 cm, negligible drop) while
hundreds of users have larger drops without crossing any limit, and others go up. The list used to be cut at
500 sorted by drop, the 7 were left out and the "Aumento" column of the 10 mwc band came out negative (net
subtraction).
"""

from __future__ import annotations

import pytest

from api.services.audit import opinion, rules_engine

PMIN = {
    "codigo": "P_MIN_DIN_MAS_12500",
    "articulo": "Art. 61",
    "valor_min": 15,
    "tipo_fuente": "normativa",
    "estado_confirmacion": "confirmado",
    "escenario": "qmh",
    "tolerancias": {
        "direccion": "min",
        "bandas": [
            {"limite": 15, "fraccion_max": 0.10},
            {"limite": 12, "fraccion_max": 0.05},
            {"limite": 10, "fraccion_max": 0.0},
        ],
    },
}
RULES = {
    "EMPALME_CAIDA_MENOR": {"codigo": "EMPALME_CAIDA_MENOR", "valor_max": 0.05},
    "EMPALME_CAIDA_REVISION": {"codigo": "EMPALME_CAIDA_REVISION", "valor_max": 0.10},
    "EMPALME_CAIDA_SIGNIFICATIVA": {"codigo": "EMPALME_CAIDA_SIGNIFICATIVA", "valor_max": 0.30},
}
SEVEN = ["NV02578", "N00143", "NV00859", "NV00861", "N00612", "HID_0239", "N01376"]


@pytest.fixture(scope="module")
def imp() -> dict:
    p_alone: dict[str, float] = {}
    p_coupled: dict[str, float] = {}
    # 7 users cross 10 mwc with 2 cm (negligible)
    for i, n in enumerate(SEVEN):
        p_alone[n] = 10.003 + i * 0.001
        p_coupled[n] = p_alone[n] - 0.02
    # 600 users with significant drops (0.31–0.99 m) well above 15 mwc: they used to fill the cap of 500 ahead of the 7
    for i in range(600):
        p_alone[f"S{i:04d}"] = 25.0
        p_coupled[f"S{i:04d}"] = 25.0 - (0.31 + i * 0.001)
    # 300 users the project takes out from below 10 mwc (they go up): the net subtraction of the area below 10 comes
    # out negative although the project takes the 7 below the limit
    for i in range(300):
        p_alone[f"U{i:04d}"] = 9.5
        p_coupled[f"U{i:04d}"] = 10.5
    # 4 users cross 12 mwc and 3 cross 15 with minor drops
    for i in range(4):
        p_alone[f"D{i}"] = 12.01
        p_coupled[f"D{i}"] = 11.95
    for i in range(3):
        p_alone[f"Q{i}"] = 15.02
        p_coupled[f"Q{i}"] = 14.99
    areas = dict.fromkeys(p_alone, 1.0)
    ctx = rules_engine.Ctx(RULES, {})
    return rules_engine.incremental_impact(ctx, PMIN, p_alone, p_coupled, areas, 17.0)["impacto_existentes"]


def test_the_7_that_cross_10_mwc_are_there_and_go_first(imp):
    users = imp["usuarios"]
    assert [u["nudo"] for u in users[:7]] == sorted(SEVEN, key=lambda n: (-0.02, n))
    assert all(u["cruza"] == [10.0] and u["clase"] == "despreciable" for u in users[:7])


def test_without_a_silent_cap(imp):
    assert imp["usuarios_listados_de"] == len(imp["usuarios"]) == 7 + 600 + 4 + 3


def test_crossings_grouped_by_boundary_are_complete(imp):
    groups = {g["limite"]: g for g in imp["cruces_por_limite"]}
    assert [g["limite"] for g in imp["cruces_por_limite"]] == [10.0, 12.0, 15.0]
    assert sorted(groups[10.0]["nudos"]) == sorted(SEVEN)
    assert groups[10.0]["caida_min_m"] == groups[10.0]["caida_max_m"] == 0.02
    assert groups[12.0]["usuarios"] == 4 and groups[15.0]["usuarios"] == 3


def test_order_is_crossings_by_boundary_and_then_the_rest_by_drop(imp):
    junctions = [u["nudo"] for u in imp["usuarios"]]
    assert junctions[7:11] == ["D0", "D1", "D2", "D3"]
    assert junctions[11:14] == ["Q0", "Q1", "Q2"]
    rest = imp["usuarios"][14:]
    assert all(not u["cruza"] for u in rest)
    drops = [-u["variacion_m"] for u in rest]
    assert drops == sorted(drops, reverse=True)


def test_increase_is_the_new_area_and_the_net_subtraction_goes_apart(imp):
    b10 = next(b for b in imp["bandas"] if b["limite"] == 10)
    total = 7 + 600 + 300 + 4 + 3
    assert b10["llevados_por_proyecto"] == 7
    assert b10["aumento_por_proyecto"] == pytest.approx(7 / total, abs=1e-6)
    assert b10["aumento_por_proyecto"] > 0
    assert b10["variacion_neta"] == pytest.approx((7 - 300) / total, abs=1e-4)
    assert b10["variacion_neta"] < 0


def test_the_opinion_lists_the_complete_crossings_before_the_rest(imp):
    groups, rest = opinion.impact_groups(imp)
    assert [g[0] for g in groups] == [10.0, 12.0, 15.0]
    assert sorted(u["nudo"] for u in groups[0][1]) == sorted(SEVEN)
    assert len(rest) == 600

    from reportlab.lib.styles import getSampleStyleSheet

    st = getSampleStyleSheet()["Normal"]
    flow = opinion._impact_table(imp, st, st)
    texts = [f.text for f in flow if hasattr(f, "text")]
    assert any("Cruzan 10 mca: 7 usuarios" in t for t in texts)
    assert any("Se muestran los 60 de mayor caída de esos 600" in t for t in texts)


def test_the_opinion_summarizes_new_area_and_net_variation(imp):
    txt = opinion._impact_text(imp)
    b10 = next(b for b in imp["bandas"] if b["limite"] == 10)
    assert "bajo 10 mca" in txt
    assert f"área nueva por el proyecto {b10['aumento_por_proyecto'] * 100:.3f} %, 7 usuarios" in txt
    net = (b10["fraccion_con_proyecto"] - b10["fraccion_sin_proyecto"]) * 100
    assert f"variación neta {net:+.2f} %" in txt


def test_f24c_results_without_new_fields_still_group(imp):
    old_value = dict(imp)
    old_value.pop("cruces_por_limite")
    groups, _ = opinion.impact_groups(old_value)
    assert len(groups[0][1]) == 7
