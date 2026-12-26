"""
F24c, D-M2-6: tie-in nodes and connection junctions without demand are the boundary, not users.

In the check on the PC before M2, EMP_TQ_Z1 (tie-in to the elevated tank) and EMP_1_N00882 (street tie-in
behind a closed valve) were assessed as users of the project and were enough to reject two variants. The
new rule leaves them out of the project's pressures (static, peak hour and fire) and reports them
separately. Invented networks, written here.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from api.services.audit import rules_engine
from api.services.audit.service import current_rules

PATTERN = "1.0 1.0 1.0 1.0 1.0 1.0 1.2 1.4 1.4 1.2 1.0 1.0 1.0 1.0 1.0 1.0 1.1 1.4 1.6 1.4 1.2 1.0 1.0 1.0"


def _inp(title: str, junctions, pipes, valves=(), reservoirs=(), tanks=()) -> str:
    """Minimal EPANET file: junctions (id, elevation, L/s), pipes (id, a, b, m, mm), TCV valves (id, a, b, mm, status)."""
    out = [f"[TITLE]\n{title}\n", "[JUNCTIONS]"]
    out += [f"{j} {c} {q} PAT" for j, c, q in junctions]
    out.append("\n[RESERVOIRS]")
    out += [f"{r} {h}" for r, h in reservoirs]
    out.append("\n[TANKS]")
    out += [f"{t} {c} {n} 0 {mx} {d} 0" for t, c, n, mx, d in tanks]
    out.append("\n[PIPES]")
    out += [f"{p} {a} {b} {length} {mm} 120 0 Open" for p, a, b, length, mm in pipes]
    out.append("\n[VALVES]")
    out += [f"{v} {a} {b} {mm} TCV 0 0" for v, a, b, mm, _ in valves]
    out.append("\n[STATUS]")
    out += [f"{v} {e}" for v, *_, e in valves if e == "Closed"]
    out.append(f"\n[PATTERNS]\nPAT {PATTERN}\n")
    out.append("[OPTIONS]\nUnits LPS\nHeadloss H-W\n\n[TIMES]\nDuration 24:00\nHydraulic Timestep 1:00\n")
    out.append("Pattern Timestep 1:00\nReport Timestep 1:00\n\n[END]\n")
    return "\n".join(out)


@pytest.fixture(scope="module")
def rules():
    from api.core.database import SessionLocal

    s = SessionLocal()
    try:
        yield current_rules(s)
    finally:
        s.close()


def _audit(tmp_path: Path, rules, existing: str, project: str, pairs) -> dict:
    (tmp_path / "ex.inp").write_text(existing)
    (tmp_path / "pr.inp").write_text(project)
    connections = [{"nodo_proyecto": a, "nodo_existente": b, "distancia_m": 1.0, "confirmado": True} for a, b in pairs]
    return rules_engine.run_audit(
        str(tmp_path / "pr.inp"),
        "ampliacion",
        2000,  # art. 61: 10 mwc for the project
        rules,
        {},
        {"problemas": []},
        connections,
        existing_path=str(tmp_path / "ex.inp"),
        existing_population=2000,
        data={"zona": "urbana", "tipo_zona": "residencial_unifamiliar"},
    )


def _pressure_findings(res: dict, junction: str) -> list[dict]:
    return [
        h
        for h in res["hallazgos"]
        if h["elemento_id"] == junction and h["escenario"] in ("estatico", "qmh", "incendio") and h["unidad"] == "mca"
    ]


def _breaches_art_61(res: dict) -> list[str]:
    """Failures of art. 61 (the test networks declare no hydrants: art. 71 is not looked at here)."""
    return [h["mensaje"] for h in res["hallazgos"] if h["severidad"] == "incumple" and "61" in (h["articulo"] or "")]


def test_connection_to_a_tank_is_a_boundary_and_not_a_user(tmp_path, rules):
    """Like EMP_TQ_Z1: its "pressure" is the tank's water level above its elevation, not that of a user."""
    existing = _inp(
        "Red existente con tanque elevado",
        junctions=[("J1", 10, 1.0), ("J2", 10, 1.0), ("J3", 10, 1.0)],
        pipes=[("T1", "TQ", "J1", 50, 300), ("T2", "J1", "J2", 200, 200), ("T3", "J2", "J3", 200, 200)],
        tanks=[("TQ", 22, 5, 6, 60)],
    )
    project = _inp(
        "Proyecto colgado del tanque",
        junctions=[("EMP_TQ", 24, 0), ("P1", 8, 0.5), ("P2", 8, 0.5), ("P3", 8, 0.5)],
        pipes=[("R1", "VR", "P1", 300, 150), ("R2", "P1", "P2", 200, 100), ("R3", "P2", "P3", 200, 100)],
        valves=[("AA_VR", "EMP_TQ", "VR", 150, "Open")],
    ).replace("[JUNCTIONS]\n", "[JUNCTIONS]\nVR 8 0 PAT\n")
    res = _audit(tmp_path, rules, existing, project, [("EMP_TQ", "TQ")])
    boundary = res["escenarios"]["frontera_proyecto"]
    assert "EMP_TQ" in boundary["nudos"]
    # VR: junction without demand between the tie-in and the rest of the project, in the same component as the users
    assert "VR" not in boundary["nudos"]
    assert boundary["presiones_qmh_mca"]["EMP_TQ"] < 10  # before F24c this was rejected by art. 61
    assert not _pressure_findings(res, "EMP_TQ")
    assert any("frontera" in s for s in res["resumen"]["supuestos"])
    assert not _breaches_art_61(res), _breaches_art_61(res)


def test_connection_behind_a_closed_valve_is_a_boundary(tmp_path, rules):
    """Like EMP_1_N00882: it stays on the side of the existing network; its deficit belongs to the existing network."""
    existing = _inp(
        "Red existente con un usuario alto",
        junctions=[("J1", 10, 1.0), ("J2", 10, 1.0), ("J3", 10, 1.0), ("JL", 33, 0.2)],
        pipes=[
            ("T1", "R0", "J1", 50, 300),
            ("T2", "J1", "J2", 200, 200),
            ("T3", "J2", "J3", 200, 200),
            ("T4", "J3", "JL", 100, 100),
        ],
        reservoirs=[("R0", 40)],
    )
    project = _inp(
        "Proyecto con un empalme cerrado",
        junctions=[
            ("EMP_A", 10, 0),
            ("EMP_C", 33, 0),
            ("JX", 33, 0),
            ("P1", 10, 0.5),
            ("P2", 10, 0.5),
            ("P3", 10, 0.5),
        ],
        pipes=[("R1", "P1", "P2", 200, 100), ("R2", "P2", "P3", 200, 100), ("RX", "EMP_C", "JX", 20, 100)],
        valves=[("VE_A", "EMP_A", "P1", 100, "Open"), ("VE_C", "JX", "P3", 100, "Closed")],
    )
    res = _audit(tmp_path, rules, existing, project, [("EMP_A", "J1"), ("EMP_C", "JL")])
    boundary = res["escenarios"]["frontera_proyecto"]
    # EMP_A and EMP_C for being tie-ins without demand; JX by the general rule (it is only fed by the existing network)
    assert boundary["nudos"] == ["EMP_A", "EMP_C", "JX"]
    assert boundary["presiones_qmh_mca"]["EMP_C"] < 10
    assert boundary["presiones_qmh_mca"]["JX"] < 10
    for junction in ("EMP_C", "JX"):
        assert not _pressure_findings(res, junction)
    # The users of the project are assessed
    assert set(res["escenarios"]["qmh"]) >= {"presion_min_mca"}
    assert res["escenarios"]["qmh"]["presion_min_mca"] > 10
    assert not _breaches_art_61(res), _breaches_art_61(res)


def test_boundary_rules_in_the_graph():
    import wntr

    wn = wntr.network.WaterNetworkModel()
    wn.add_pattern("PAT", [1.0])
    for j, q in (("E", 0), ("A", 0), ("U", 0.001), ("H", 0), ("Z", 0), ("D", 0.002)):
        wn.add_junction(j, base_demand=q, elevation=10)
    wn.add_pipe("p1", "E", "A", length=10)
    wn.add_pipe("p2", "A", "U", length=10)
    wn.add_pipe("p3", "U", "H", length=10)  # H: hydrant without demand next to users: it is assessed
    wn.add_pipe("p4", "Z", "D", length=10)
    emp = [{"nodo_proyecto": "E", "confirmado": True}, {"nodo_proyecto": "D", "confirmado": True}]
    # E: tie-in without demand → boundary. D: tie-in with demand → still a user. A is with users.
    assert rules_engine.project_boundary(wn, emp, set()) == ["E"]
    # An unconfirmed tie-in is not a boundary by itself
    assert rules_engine.project_boundary(wn, [{"nodo_proyecto": "E", "confirmado": False}], set()) == []
    # The excluded ones (out of service by design) are not repeated
    assert rules_engine.project_boundary(wn, emp, {"E"}) == []


def test_without_declared_demand_not_everything_is_excluded():
    """If the project declares demand at no junction, only the tie-ins count (otherwise nothing would be left)."""
    import wntr

    wn = wntr.network.WaterNetworkModel()
    for j in ("E", "A", "B"):
        wn.add_junction(j, base_demand=0, elevation=10)
    wn.add_pipe("p1", "E", "A", length=10)
    wn.add_pipe("p2", "A", "B", length=10)
    assert rules_engine.project_boundary(wn, [{"nodo_proyecto": "E", "confirmado": True}], set()) == ["E"]
