"""
F24c, D-M2-6: los nudos de empalme y las uniones de conexión sin demanda son frontera, no usuarios.

En la verificación en el PC previa a M2, EMP_TQ_Z1 (empalme al tanque elevado) y EMP_1_N00882
(empalme de calle detrás de una válvula cerrada) se evaluaron como usuarios del proyecto y
bastaron para rechazar dos variantes. La regla nueva los excluye de las presiones del proyecto
(estática, QMH e incendio) y los informa aparte. Redes inventadas, escritas aquí.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from api.services.audit import rules_engine
from api.services.audit.service import current_rules

PATRON = "1.0 1.0 1.0 1.0 1.0 1.0 1.2 1.4 1.4 1.2 1.0 1.0 1.0 1.0 1.0 1.0 1.1 1.4 1.6 1.4 1.2 1.0 1.0 1.0"


def _inp(titulo: str, juntas, tubos, valvulas=(), embalses=(), tanques=()) -> str:
    """Archivo EPANET mínimo: juntas (id, cota, L/s), tubos (id, a, b, m, mm), válvulas TCV (id, a, b, mm, estado)."""
    out = [f"[TITLE]\n{titulo}\n", "[JUNCTIONS]"]
    out += [f"{j} {c} {q} PAT" for j, c, q in juntas]
    out.append("\n[RESERVOIRS]")
    out += [f"{r} {h}" for r, h in embalses]
    out.append("\n[TANKS]")
    out += [f"{t} {c} {n} 0 {mx} {d} 0" for t, c, n, mx, d in tanques]
    out.append("\n[PIPES]")
    out += [f"{p} {a} {b} {largo} {mm} 120 0 Open" for p, a, b, largo, mm in tubos]
    out.append("\n[VALVES]")
    out += [f"{v} {a} {b} {mm} TCV 0 0" for v, a, b, mm, _ in valvulas]
    out.append("\n[STATUS]")
    out += [f"{v} {e}" for v, *_, e in valvulas if e == "Closed"]
    out.append(f"\n[PATTERNS]\nPAT {PATRON}\n")
    out.append("[OPTIONS]\nUnits LPS\nHeadloss H-W\n\n[TIMES]\nDuration 24:00\nHydraulic Timestep 1:00\n")
    out.append("Pattern Timestep 1:00\nReport Timestep 1:00\n\n[END]\n")
    return "\n".join(out)


@pytest.fixture(scope="module")
def reglas():
    from api.core.database import SessionLocal

    s = SessionLocal()
    try:
        yield current_rules(s)
    finally:
        s.close()


def _auditar(tmp_path: Path, reglas, existente: str, proyecto: str, pares) -> dict:
    (tmp_path / "ex.inp").write_text(existente)
    (tmp_path / "pr.inp").write_text(proyecto)
    empalmes = [{"nodo_proyecto": a, "nodo_existente": b, "distancia_m": 1.0, "confirmado": True} for a, b in pares]
    return rules_engine.run_audit(
        str(tmp_path / "pr.inp"),
        "ampliacion",
        2000,  # art. 61: 10 mca para el proyecto
        reglas,
        {},
        {"problemas": []},
        empalmes,
        existing_path=str(tmp_path / "ex.inp"),
        existing_population=2000,
        data={"zona": "urbana", "tipo_zona": "residencial_unifamiliar"},
    )


def _hallazgos_presion(res: dict, nudo: str) -> list[dict]:
    return [
        h
        for h in res["hallazgos"]
        if h["elemento_id"] == nudo and h["escenario"] in ("estatico", "qmh", "incendio") and h["unidad"] == "mca"
    ]


def _incumple_art_61(res: dict) -> list[str]:
    """Incumplimientos del art. 61 (las redes de prueba no declaran hidrantes: el art. 71 no se mira aquí)."""
    return [h["mensaje"] for h in res["hallazgos"] if h["severidad"] == "incumple" and "61" in (h["articulo"] or "")]


def test_empalme_a_un_tanque_es_frontera_y_no_un_usuario(tmp_path, reglas):
    """Como EMP_TQ_Z1: su "presión" es la lámina del tanque sobre su cota, no la de un usuario."""
    existente = _inp(
        "Red existente con tanque elevado",
        juntas=[("J1", 10, 1.0), ("J2", 10, 1.0), ("J3", 10, 1.0)],
        tubos=[("T1", "TQ", "J1", 50, 300), ("T2", "J1", "J2", 200, 200), ("T3", "J2", "J3", 200, 200)],
        tanques=[("TQ", 22, 5, 6, 60)],
    )
    proyecto = _inp(
        "Proyecto colgado del tanque",
        juntas=[("EMP_TQ", 24, 0), ("P1", 8, 0.5), ("P2", 8, 0.5), ("P3", 8, 0.5)],
        tubos=[("R1", "VR", "P1", 300, 150), ("R2", "P1", "P2", 200, 100), ("R3", "P2", "P3", 200, 100)],
        valvulas=[("AA_VR", "EMP_TQ", "VR", 150, "Open")],
    ).replace("[JUNCTIONS]\n", "[JUNCTIONS]\nVR 8 0 PAT\n")
    res = _auditar(tmp_path, reglas, existente, proyecto, [("EMP_TQ", "TQ")])
    frontera = res["escenarios"]["frontera_proyecto"]
    assert "EMP_TQ" in frontera["nudos"]
    # VR: unión sin demanda entre el empalme y el resto del proyecto, en la misma componente que los usuarios
    assert "VR" not in frontera["nudos"]
    assert frontera["presiones_qmh_mca"]["EMP_TQ"] < 10  # antes de F24c esto rechazaba por el art. 61
    assert not _hallazgos_presion(res, "EMP_TQ")
    assert any("frontera" in s for s in res["resumen"]["supuestos"])
    assert not _incumple_art_61(res), _incumple_art_61(res)


def test_empalme_detras_de_una_valvula_cerrada_es_frontera(tmp_path, reglas):
    """Como EMP_1_N00882: queda del lado de la red existente; su déficit es de la red existente."""
    existente = _inp(
        "Red existente con un usuario alto",
        juntas=[("J1", 10, 1.0), ("J2", 10, 1.0), ("J3", 10, 1.0), ("JL", 33, 0.2)],
        tubos=[
            ("T1", "R0", "J1", 50, 300),
            ("T2", "J1", "J2", 200, 200),
            ("T3", "J2", "J3", 200, 200),
            ("T4", "J3", "JL", 100, 100),
        ],
        embalses=[("R0", 40)],
    )
    proyecto = _inp(
        "Proyecto con un empalme cerrado",
        juntas=[("EMP_A", 10, 0), ("EMP_C", 33, 0), ("JX", 33, 0), ("P1", 10, 0.5), ("P2", 10, 0.5), ("P3", 10, 0.5)],
        tubos=[("R1", "P1", "P2", 200, 100), ("R2", "P2", "P3", 200, 100), ("RX", "EMP_C", "JX", 20, 100)],
        valvulas=[("VE_A", "EMP_A", "P1", 100, "Open"), ("VE_C", "JX", "P3", 100, "Closed")],
    )
    res = _auditar(tmp_path, reglas, existente, proyecto, [("EMP_A", "J1"), ("EMP_C", "JL")])
    frontera = res["escenarios"]["frontera_proyecto"]
    # EMP_A y EMP_C por ser empalmes sin demanda; JX por la regla general (solo se alimenta por la red existente)
    assert frontera["nudos"] == ["EMP_A", "EMP_C", "JX"]
    assert frontera["presiones_qmh_mca"]["EMP_C"] < 10
    assert frontera["presiones_qmh_mca"]["JX"] < 10
    for nudo in ("EMP_C", "JX"):
        assert not _hallazgos_presion(res, nudo)
    # Los usuarios del proyecto sí se evalúan
    assert set(res["escenarios"]["qmh"]) >= {"presion_min_mca"}
    assert res["escenarios"]["qmh"]["presion_min_mca"] > 10
    assert not _incumple_art_61(res), _incumple_art_61(res)


def test_reglas_de_frontera_en_el_grafo():
    import wntr

    wn = wntr.network.WaterNetworkModel()
    wn.add_pattern("PAT", [1.0])
    for j, q in (("E", 0), ("A", 0), ("U", 0.001), ("H", 0), ("Z", 0), ("D", 0.002)):
        wn.add_junction(j, base_demand=q, elevation=10)
    wn.add_pipe("p1", "E", "A", length=10)
    wn.add_pipe("p2", "A", "U", length=10)
    wn.add_pipe("p3", "U", "H", length=10)  # H: hidrante sin demanda junto a usuarios: se evalúa
    wn.add_pipe("p4", "Z", "D", length=10)
    emp = [{"nodo_proyecto": "E", "confirmado": True}, {"nodo_proyecto": "D", "confirmado": True}]
    # E: empalme sin demanda → frontera. D: empalme con demanda → sigue siendo usuario. A está con usuarios.
    assert rules_engine.project_boundary(wn, emp, set()) == ["E"]
    # Un empalme no confirmado no es frontera por sí mismo
    assert rules_engine.project_boundary(wn, [{"nodo_proyecto": "E", "confirmado": False}], set()) == []
    # Los excluidos (sin servicio por diseño) no se repiten
    assert rules_engine.project_boundary(wn, emp, {"E"}) == []


def test_sin_demanda_declarada_no_se_excluye_todo():
    """Si el proyecto no declara demanda en ninguna unión, solo cuentan los empalmes (si no, no quedaría nada)."""
    import wntr

    wn = wntr.network.WaterNetworkModel()
    for j in ("E", "A", "B"):
        wn.add_junction(j, base_demand=0, elevation=10)
    wn.add_pipe("p1", "E", "A", length=10)
    wn.add_pipe("p2", "A", "B", length=10)
    assert rules_engine.project_boundary(wn, [{"nodo_proyecto": "E", "confirmado": True}], set()) == ["E"]
