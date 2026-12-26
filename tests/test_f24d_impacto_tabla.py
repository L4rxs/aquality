# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F24d (D-M2b-3): la tabla de impacto sobre usuarios existentes cumple el ADR 0017.

Caso de la reverificación M2b (Z1 diseño): 7 usuarios existentes pasan de 10,00 a 9,98 mca
(2 cm, caída despreciable) mientras cientos de usuarios tienen caídas mayores sin cruzar
ningún límite, y otros suben. Antes, la lista se recortaba a 500 ordenada por caída, los 7
quedaban fuera y la columna "Aumento" de la banda de 10 mca salía negativa (resta neta).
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
REGLAS = {
    "EMPALME_CAIDA_MENOR": {"codigo": "EMPALME_CAIDA_MENOR", "valor_max": 0.05},
    "EMPALME_CAIDA_REVISION": {"codigo": "EMPALME_CAIDA_REVISION", "valor_max": 0.10},
    "EMPALME_CAIDA_SIGNIFICATIVA": {"codigo": "EMPALME_CAIDA_SIGNIFICATIVA", "valor_max": 0.30},
}
SIETE = ["NV02578", "N00143", "NV00859", "NV00861", "N00612", "HID_0239", "N01376"]


@pytest.fixture(scope="module")
def imp() -> dict:
    p_solo: dict[str, float] = {}
    p_acop: dict[str, float] = {}
    # 7 usuarios cruzan 10 mca con 2 cm (despreciable)
    for i, n in enumerate(SIETE):
        p_solo[n] = 10.003 + i * 0.001
        p_acop[n] = p_solo[n] - 0.02
    # 600 usuarios con caídas significativas (0,31–0,99 m) muy por encima de 15 mca: antes
    # llenaban el tope de 500 por delante de los 7
    for i in range(600):
        p_solo[f"S{i:04d}"] = 25.0
        p_acop[f"S{i:04d}"] = 25.0 - (0.31 + i * 0.001)
    # 300 usuarios que el proyecto saca de debajo de 10 mca (suben): la resta neta del área
    # bajo 10 sale negativa aunque el proyecto lleve a los 7 bajo el límite
    for i in range(300):
        p_solo[f"U{i:04d}"] = 9.5
        p_acop[f"U{i:04d}"] = 10.5
    # 4 usuarios cruzan 12 mca y 3 cruzan 15 con caídas menores
    for i in range(4):
        p_solo[f"D{i}"] = 12.01
        p_acop[f"D{i}"] = 11.95
    for i in range(3):
        p_solo[f"Q{i}"] = 15.02
        p_acop[f"Q{i}"] = 14.99
    areas = dict.fromkeys(p_solo, 1.0)
    ctx = rules_engine.Ctx(REGLAS, {})
    return rules_engine.incremental_impact(ctx, PMIN, p_solo, p_acop, areas, 17.0)["impacto_existentes"]


def test_los_7_que_cruzan_10_mca_estan_y_van_primero(imp):
    usuarios = imp["usuarios"]
    assert [u["nudo"] for u in usuarios[:7]] == sorted(SIETE, key=lambda n: (-0.02, n))
    assert all(u["cruza"] == [10.0] and u["clase"] == "despreciable" for u in usuarios[:7])


def test_sin_tope_silencioso(imp):
    assert imp["usuarios_listados_de"] == len(imp["usuarios"]) == 7 + 600 + 4 + 3


def test_cruces_agrupados_por_limite_completos(imp):
    grupos = {g["limite"]: g for g in imp["cruces_por_limite"]}
    assert [g["limite"] for g in imp["cruces_por_limite"]] == [10.0, 12.0, 15.0]
    assert sorted(grupos[10.0]["nudos"]) == sorted(SIETE)
    assert grupos[10.0]["caida_min_m"] == grupos[10.0]["caida_max_m"] == 0.02
    assert grupos[12.0]["usuarios"] == 4 and grupos[15.0]["usuarios"] == 3


def test_orden_cruces_por_limite_y_luego_resto_por_caida(imp):
    nudos = [u["nudo"] for u in imp["usuarios"]]
    assert nudos[7:11] == ["D0", "D1", "D2", "D3"]
    assert nudos[11:14] == ["Q0", "Q1", "Q2"]
    resto = imp["usuarios"][14:]
    assert all(not u["cruza"] for u in resto)
    caidas = [-u["variacion_m"] for u in resto]
    assert caidas == sorted(caidas, reverse=True)


def test_aumento_es_el_area_nueva_y_la_resta_neta_va_aparte(imp):
    b10 = next(b for b in imp["bandas"] if b["limite"] == 10)
    total = 7 + 600 + 300 + 4 + 3
    assert b10["llevados_por_proyecto"] == 7
    assert b10["aumento_por_proyecto"] == pytest.approx(7 / total, abs=1e-6)
    assert b10["aumento_por_proyecto"] > 0
    assert b10["variacion_neta"] == pytest.approx((7 - 300) / total, abs=1e-4)
    assert b10["variacion_neta"] < 0


def test_el_dictamen_lista_los_cruces_completos_antes_del_resto(imp):
    grupos, resto = opinion.impact_groups(imp)
    assert [g[0] for g in grupos] == [10.0, 12.0, 15.0]
    assert sorted(u["nudo"] for u in grupos[0][1]) == sorted(SIETE)
    assert len(resto) == 600

    from reportlab.lib.styles import getSampleStyleSheet

    st = getSampleStyleSheet()["Normal"]
    flujo = opinion._impact_table(imp, st, st)
    textos = [f.text for f in flujo if hasattr(f, "text")]
    assert any("Cruzan 10 mca: 7 usuarios" in t for t in textos)
    assert any("Se muestran los 60 de mayor caída de esos 600" in t for t in textos)


def test_el_dictamen_resume_area_nueva_y_variacion_neta(imp):
    txt = opinion._impact_text(imp)
    b10 = next(b for b in imp["bandas"] if b["limite"] == 10)
    assert "bajo 10 mca" in txt
    assert f"área nueva por el proyecto {b10['aumento_por_proyecto'] * 100:.3f} %, 7 usuarios" in txt
    neta = (b10["fraccion_con_proyecto"] - b10["fraccion_sin_proyecto"]) * 100
    assert f"variación neta {neta:+.2f} %" in txt


def test_resultados_de_f24c_sin_campos_nuevos_siguen_agrupando(imp):
    viejo = dict(imp)
    viejo.pop("cruces_por_limite")
    grupos, _ = opinion.impact_groups(viejo)
    assert len(grupos[0][1]) == 7
