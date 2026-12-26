# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Regulatory audit engine (week 3).

Scenarios (WNTR / EpanetSimulator, demand-driven mode):
  1. estatico  — zero demand and tanks at maximum level → P_MAX_EST
  2. qmh       — the project's peak consumption hour (24 h) → P_MIN_DIN, V_MIN, V_MAX;
                 D_MIN is evaluated on the design
  3. eps72     — 72 h extended period → CONTINUIDAD_TANQUES, service (pressure ≤ 0) and
                 EDAD_AGUA_MAX
  4. incendio  — fire flow by population (art. 70) at N hydrants at once (art. 70, by
                 population and zone type), in the least favourable zone of QMH →
                 INCENDIO_P_RESIDUAL (criterion)
  5. empalme   — (extensions) A: existing network alone; B: with the project. Incremental
                 impact per existing user at the peak demand hour (F24c, D-M2-5: drop
                 classes and crossings of the art. 61 limits) and, with two or more
                 connections, the warning TRANSIT_GRID (F26 step 0)

Also on the design (without simulating): D_MIN, HIDRANTE_DIST_MAX (F26 step 0) and the
diameter of the hydrants (art. 72, F27).

Rules: a rule without a value is NOT evaluated (it goes to reglas_no_evaluadas). Since F27
only a **regulatory** design rule, 'confirmado', produces 'incumple' (and so RECHAZADO);
technical or operational criteria, 'pendiente_revision_ingeniero' rules and operation
rules (flushing, art. 92A) produce 'advertencia'. ``Ctx.finding`` enforces this for every
finding.

The pressures of arts. 61 and 62 allow tolerances by area (bands in
``audit_rules.tolerances``): each node's area is half the length of its pipes (see
``docs/normativa/RES_0330_2017_extractos.md``).

Extensions are coupled to an in-memory COPY of red_activa.inp, which is only read.
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
import tempfile
from typing import Any

from api.services.regulatory import choose_min_pressure, choose_rule

logger = logging.getLogger(__name__)

MODE = "DD (demanda fija, EPANET 2.2 vía WNTR)"
SEC = 3600
# [TAGS] tag that marks a node as a hydrant (case-insensitive)
HYDRANT_TAGS = ("HIDRANTE", "HYDRANT")
# Minimum flow for a connection to count as delivering water to the public network (transit grid): below it is the
# solver's numerical noise.
TRANSIT_GRID_TOL_LPS = 0.05
TRANSIT_GRID = "MALLA_DE_PASO"
# Nodes without service because of a closed element of the design (F27b, D-F11-10)
UNSERVED_BY_DESIGN = "SIN_SERVICIO_POR_DISENO"
# Regulatory rules of operation: they are reported but do not reject a design (F27)
OPERATING_SCENARIOS = ("lavado", "operacion")
# Zone type of the project → zone of the hydrant rules (arts. 70 and 71)
HYDRANTS_ZONE = {
    "residencial_unifamiliar": "unifamiliar",
    "residencial_multifamiliar": "densa",
    "comercial": "densa",
    "industrial": "densa",
    "publica": "densa",
}
RESIDENTIAL_ZONES = ("residencial_unifamiliar", "residencial_multifamiliar")


# ─────────────────────────────── utilidades ───────────────────────────────


def _run(wn, hours: float, age_quality: bool = False):
    import wntr

    wn.options.time.duration = int(hours * SEC)
    wn.options.time.hydraulic_timestep = SEC
    wn.options.time.report_timestep = SEC
    wn.options.time.quality_timestep = 300
    wn.options.quality.parameter = "AGE" if age_quality else "NONE"
    with tempfile.TemporaryDirectory(prefix="aq_audit_sim_") as d:
        return wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=os.path.join(d, "a"))


def _rule(rules: dict[str, dict], code: str) -> dict | None:
    r = rules.get(code)
    return r if r and r.get("activo", True) else None


def can_reject(rule: dict | None) -> bool:
    """Only a confirmed regulatory design rule can produce RECHAZADO (F27)."""
    if not rule:
        return False
    return (
        rule.get("tipo_fuente", "normativa") == "normativa"
        and rule.get("estado_confirmacion") == "confirmado"
        and rule.get("escenario") not in OPERATING_SCENARIOS
    )


def _sev(rule: dict) -> str:
    return "incumple" if can_reject(rule) else "advertencia"


def junction_areas(wn: Any) -> dict[str, float]:
    """Area of each junction for the tolerances: half the length of its pipes (m)."""
    area = {j: 0.0 for j in wn.junction_name_list}
    for name in wn.pipe_name_list:
        pipe = wn.get_link(name)
        half = float(pipe.length) / 2
        for endpoint_node in (pipe.start_node_name, pipe.end_node_name):
            if endpoint_node in area:
                area[endpoint_node] += half
    return area


def evaluate_tolerances(
    values: dict[str, float], areas: dict[str, float], tolerances: dict
) -> tuple[dict[str, tuple[str, int]], list[dict]]:
    """Classifies each node outside the limit by the area bands (arts. 61 and 62; F27).

    ``tolerances``: ``{"direccion": "min"|"max", "bandas": [{"limite", "fraccion_max"}]}``, with
    the first band at the rule's limit. Bands are nested: the fraction of the area beyond each
    limit cannot exceed its ``fraccion_max``. Returns ``({node: (severity, band)}, summary per
    band)``: a node is ``incumple`` if any band it belongs to exceeds its fraction; otherwise
    ``advertencia`` (within the tolerance). Without area (no pipes) each node weighs 1.
    """
    bands = tolerances.get("bandas") or []
    minimum = tolerances.get("direccion", "min") == "min"
    weight = {n: areas.get(n, 0.0) for n in values}
    if sum(weight.values()) <= 0:
        weight = {n: 1.0 for n in values}
    total = sum(weight.values()) or 1.0

    def outside(v: float, limit: float) -> bool:
        return v < limit if minimum else v > limit

    summary = []
    for b in bands:
        lim, fmax = float(b["limite"]), float(b["fraccion_max"])
        junctions = [n for n, v in values.items() if outside(v, lim)]
        frac = sum(weight[n] for n in junctions) / total
        summary.append(
            {
                "limite": lim,
                "fraccion_max": fmax,
                "fraccion": round(frac, 4),
                "nudos": len(junctions),
                "cumple": frac <= fmax + 1e-9 and (fmax > 0 or not junctions),
            }
        )
    classification: dict[str, tuple[str, int]] = {}
    for n, v in values.items():
        belongs = [i for i, b in enumerate(summary) if outside(v, b["limite"])]
        if not belongs:
            continue
        sev = "incumple" if any(not summary[i]["cumple"] for i in belongs) else "advertencia"
        classification[n] = (sev, max(belongs))
    return classification, summary


def min_pressure_rule(rules: dict[str, dict], population: int | None) -> dict | None:
    """Art. 61 rule that applies for the design population (RegulatoryService, F5)."""
    return choose_min_pressure(rules, population)


class Ctx:
    """State shared between the scenarios of one run."""

    def __init__(
        self,
        rules: dict[str, dict],
        coords: dict[str, tuple[float, float]],
        data: dict | None = None,
    ):
        self.rules = rules
        self.coords = coords
        # Data declared by the project (F27): zone, zone type, hydrant spacing, supply rate, K1, K2…
        self.data = data or {}
        self.areas: dict[str, float] = {}
        self.findings: list[dict] = []
        self.not_evaluated: dict[str, str] = {}
        self.evaluated: set = set()

    def finding(self, scenario, rule, severity, kind, eid, value, limit, unit, hour, msg):
        lon, lat = self.coords.get(eid, (None, None))
        # F27: no criterion (nor a pending or operation rule) can reject
        if severity == "incumple" and not can_reject(rule):
            severity = "advertencia"
        self.findings.append(
            {
                "escenario": scenario,
                "regla_codigo": rule["codigo"] if rule else None,
                "articulo": rule.get("articulo") if rule else None,
                "tipo_fuente": (rule.get("tipo_fuente") or "normativa") if rule else None,
                "severidad": severity,
                "elemento_tipo": kind,
                "elemento_id": eid,
                "valor": None if value is None else round(float(value), 4),
                "limite": None if limit is None else round(float(limit), 4),
                "unidad": unit,
                "hora": hour,
                "mensaje": msg,
                "lon": lon,
                "lat": lat,
            }
        )

    def mark_not_evaluated(self, code: str, reason: str):
        self.not_evaluated.setdefault(code, reason)


# ─────────────────────────────── modelo a auditar ─────────────────────────


def _copy_curve(wn_target: Any, wn_source: Any, name: str | None, mapping: dict[str, str]) -> str | None:
    """Copies a curve of the project into the coupled network with a short name (``PC{k}``); ``None`` if there is none."""
    if not name:
        return None
    key = f"curve:{name}"
    if key not in mapping:
        curve = wn_source.get_curve(name)
        new_item = f"PC{sum(1 for k in mapping if k.startswith('curve:'))}"
        wn_target.add_curve(new_item, curve.curve_type, [tuple(p) for p in curve.points])
        mapping[key] = new_item
    return mapping[key]


def _add_link(wn: Any, wn_project: Any, link: Any, lid: str, mapping: dict[str, str]) -> None:
    """Adds a pipe, valve or pump of the project to the coupled network with its status and setting (D-F11-6).

    Valves (PRV, PSV, PBV, FCV, TCV and GPV) keep diameter, setpoint, minor loss and initial
    status (a closed valve stays closed); pipes, their check valve; pumps, their curve or power
    and their speed pattern. Raises ``ValueError`` with the type if it cannot be coupled.
    """
    a, b = mapping[link.start_node_name], mapping[link.end_node_name]
    kind = link.link_type
    if kind == "Pipe":
        wn.add_pipe(
            lid,
            a,
            b,
            length=link.length,
            diameter=link.diameter,
            roughness=link.roughness,
            minor_loss=link.minor_loss,
            initial_status=link.initial_status,
            check_valve=bool(getattr(link, "check_valve", False)),
        )
    elif kind == "Valve":
        if link.valve_type == "GPV":
            setpoint: Any = _copy_curve(wn, wn_project, link.headloss_curve_name, mapping)
        else:
            setpoint = link.initial_setting
        wn.add_valve(
            lid,
            a,
            b,
            diameter=link.diameter,
            valve_type=link.valve_type,
            minor_loss=link.minor_loss,
            initial_setting=setpoint,
            initial_status=link.initial_status,
        )
    elif kind == "Pump":
        pattern = mapping.get(f"pattern:{link.speed_pattern_name}") if link.speed_pattern_name else None
        if link.pump_type == "HEAD":
            parameter: Any = _copy_curve(wn, wn_project, link.pump_curve_name, mapping)
        else:
            parameter = link.power
        wn.add_pump(
            lid,
            a,
            b,
            pump_type=link.pump_type,
            pump_parameter=parameter,
            speed=link.base_speed,
            pattern=pattern,
            initial_status=link.initial_status,
        )
    else:
        raise ValueError(f"El acople con la red existente no admite {kind} ({link.name})")


def uncoupleable_elements(wn_project: Any) -> list[dict[str, str]]:
    """Links of the project that the coupling cannot copy (D-F11-6): they go to the preliminary report.

    It really tries: each link is copied into an empty network with its two nodes. Today pipes,
    valves of every type and pumps are coupled; the list stays empty except for a new type or a
    value WNTR does not accept.
    """
    import wntr

    failures: list[dict[str, str]] = []
    for enl in wn_project.link_name_list:
        link = wn_project.get_link(enl)
        trial = wntr.network.WaterNetworkModel()
        mapping: dict[str, str] = {link.start_node_name: "A", link.end_node_name: "B"}
        for k, name in enumerate(wn_project.pattern_name_list):
            trial.add_pattern(f"PP{k}", list(wn_project.get_pattern(name).multipliers))
            mapping[f"pattern:{name}"] = f"PP{k}"
        trial.add_junction("A")
        trial.add_junction("B")
        try:
            _add_link(trial, wn_project, link, "L", mapping)
        except Exception as exc:  # noqa: BLE001 — any rejection by WNTR is reported in the preliminary report
            failures.append({"elemento_id": enl, "tipo": str(link.link_type), "motivo": str(exc)[:200]})
    return failures


def coupled_model(wn_existing, wn_project, connections: list[dict], replaced_demand: list[str] | None = None):
    """
    Copy of the existing network + the project's elements with short IDs (EPANET allows 31
    characters) and connection pipes. Returns (wn, project_map{original_id: model_id},
    assumptions).

    ``replaced_demand`` (D-F11-8): nodes of the existing network whose demand the project now
    serves, confirmed by the user; in the copy their base demand becomes 0 so it is not counted
    twice. ``red_activa.inp`` is not touched.
    """
    wn = copy.deepcopy(wn_existing)
    mapping: dict[str, str] = {}
    assumptions: list[str] = []

    if replaced_demand:
        removed = 0.0
        present_items = [n for n in replaced_demand if n in wn.junction_name_list]
        for n in present_items:
            for ts in wn.get_node(n).demand_timeseries_list:
                removed += float(ts.base_value)
                ts.base_value = 0.0
        missing = sorted(set(replaced_demand) - set(present_items))
        assumptions.append(
            f"Demanda existente reemplazada por el proyecto (confirmada por el usuario): {len(present_items)} nudos, "
            f"{removed * 1000:.2f} L/s de demanda base descontados en la copia de la red existente "
            f"({', '.join(present_items[:20])}{'…' if len(present_items) > 20 else ''})."
            + (f" No están en el modelo activo: {', '.join(missing[:10])}." if missing else "")
        )

    for k, name in enumerate(wn_project.pattern_name_list):
        pat = wn_project.get_pattern(name)
        wn.add_pattern(f"PP{k}", list(pat.multipliers))
        mapping[f"pattern:{name}"] = f"PP{k}"
    if wn_project.options.time.pattern_timestep != wn.options.time.pattern_timestep:
        assumptions.append(
            "El paso de los patrones del proyecto difiere del de la red existente; se usó el de la red existente."
        )

    for k, n in enumerate(wn_project.node_name_list):
        node = wn_project.get_node(n)
        nid = f"PN{k}"
        mapping[n] = nid
        if node.node_type == "Junction":
            tsl = node.demand_timeseries_list
            base = float(tsl[0].base_value) if tsl and len(tsl) else 0.0
            pat = mapping.get(f"pattern:{tsl[0].pattern_name}") if tsl and len(tsl) and tsl[0].pattern_name else None
            wn.add_junction(
                nid, base_demand=base, demand_pattern=pat, elevation=node.elevation, coordinates=node.coordinates
            )
        elif node.node_type == "Reservoir":
            wn.add_reservoir(nid, base_head=node.base_head, coordinates=node.coordinates)
        elif node.node_type == "Tank":
            wn.add_tank(
                nid,
                elevation=node.elevation,
                init_level=node.init_level,
                min_level=node.min_level,
                max_level=node.max_level,
                diameter=node.diameter,
                min_vol=node.min_vol,
                coordinates=node.coordinates,
            )

    for k, enl in enumerate(wn_project.link_name_list):
        link = wn_project.get_link(enl)
        lid = f"PL{k}"
        mapping[enl] = lid
        _add_link(wn, wn_project, link, lid, mapping)
    statuses = {"closed": "cerrada", "open": "abierta", "active": "activa con su consigna"}
    valves = [
        f"{v} ({wn_project.get_link(v).valve_type}, "
        f"{statuses.get(str(wn_project.get_link(v).initial_status).lower(), str(wn_project.get_link(v).initial_status))})"
        for v in wn_project.valve_name_list
    ]
    if valves:
        assumptions.append(
            "Válvulas del proyecto acopladas con su tipo, consigna, pérdida y estado: " + ", ".join(valves[:20]) + "."
        )

    for k, e in enumerate([e for e in connections if e.get("confirmado")]):
        np_, ne = e["nodo_proyecto"], e["nodo_existente"]
        if ne not in wn.node_name_list:
            raise ValueError(f"El nodo existente {ne} del empalme no está en el modelo activo")
        # D-F11-6: the reference stretch may be a valve (it has a diameter) if it is all there is at the node
        incidence = [wn_project.get_link(x) for x in wn_project.get_links_for_node(np_)]
        pipes = [x for x in incidence if x.link_type == "Pipe"]
        with_diameter = pipes or [x for x in incidence if x.link_type == "Valve"]
        ref = max(with_diameter, key=lambda p: p.diameter) if with_diameter else None
        diam = ref.diameter if ref else 0.1
        roughness = max(pipes, key=lambda p: p.diameter).roughness if pipes else 120
        wn.add_pipe(
            f"PE{k}", ne, mapping[np_], length=max(float(e["distancia_m"]), 1.0), diameter=diam, roughness=roughness
        )
        assumptions.append(
            f"Empalme {np_}↔{ne}: tubería de {max(float(e['distancia_m']), 1.0):.1f} m, "
            f"diámetro {diam * 1000:.0f} mm y C={roughness:.0f} tomados del tramo del proyecto más grande en ese nodo."
        )
    return wn, mapping, assumptions


def unserved_by_design(wn: Any) -> set[str]:
    """Junctions with no path to a reservoir or tank once the closed links are removed (D-F11-10).

    A node behind a connection or valve closed by design gets no water on purpose: its pressure
    is not a breach. Only the initial status in the ``.inp`` (``Closed``) counts; controls are
    not evaluated.
    """
    import networkx as nx

    g = nx.Graph()
    g.add_nodes_from(wn.node_name_list)
    for enl in wn.link_name_list:
        link = wn.get_link(enl)
        if str(link.initial_status).upper() in ("CLOSED", "0", "LINKSTATUS.CLOSED"):
            continue
        g.add_edge(link.start_node_name, link.end_node_name)
    sources = set(wn.reservoir_name_list) | set(wn.tank_name_list)
    reached_nodes: set[str] = set()
    for comp in nx.connected_components(g):
        if comp & sources:
            reached_nodes |= comp
    return {j for j in wn.junction_name_list if j not in reached_nodes}


def _base_demand(node: Any) -> float:
    """Sum of a junction's base demands (m³/s); 0 if it has none."""
    tsl = node.demand_timeseries_list
    return sum(float(ts.base_value) for ts in tsl) if tsl else 0.0


def project_boundary(wn_project: Any, connections: list[dict], exclude: set[str] | list[str]) -> list[str]:
    """Junctions of the project that are a boundary and not users (D-M2-6, F24c).

    They are left out of the project's pressures (static, QMH and fire) and reported apart:

    1. the confirmed connection nodes (``nodo_proyecto``) **without demand**: their pressure is
       that of the existing network or the level of the tank they join, and their effect is
       already measured in the connection scenario, at the existing node;
    2. in general, junctions without demand whose only path to a source goes through the
       existing network, or through a tank or reservoir without crossing any user of the
       project. Measured like this: in the project's graph with its open links and without
       tanks or reservoirs, the junction's component has no junction with demand.

    Stated interpretations: a connection node **with** demand is still a user and is evaluated;
    if the project declares no demand in any junction, rule 2 does not apply (otherwise nothing
    would be left to evaluate). ``exclude``: nodes already excluded (without service by design).
    """
    import networkx as nx

    exclude = set(exclude)
    junctions = [j for j in wn_project.junction_name_list if j not in exclude]
    with_demand = {j for j in junctions if _base_demand(wn_project.get_node(j)) > 0}
    without_demand = set(junctions) - with_demand
    boundary = {e["nodo_proyecto"] for e in connections if e.get("confirmado")} & without_demand
    if with_demand:
        g = nx.Graph()
        g.add_nodes_from(junctions)
        for enl in wn_project.link_name_list:
            link = wn_project.get_link(enl)
            if str(link.initial_status).upper() in ("CLOSED", "0", "LINKSTATUS.CLOSED"):
                continue
            a, b = link.start_node_name, link.end_node_name
            if a in g and b in g:
                g.add_edge(a, b)
        for comp in nx.connected_components(g):
            if not comp & with_demand:
                boundary |= comp & without_demand
    return sorted(boundary)


# ─────────────────────────────── escenarios ───────────────────────────────


def _pressures_with_tolerance(
    ctx: Ctx, scenario: str, rule: dict, vals: dict[str, float], hour: float | None, text_value: str
) -> dict[str, Any] | None:
    """Minimum or maximum pressure findings with the rule's tolerances by area (arts. 61 and 62).

    The text is "Presión dinámica … en QMH" or "Presión estática". Without tolerances, every
    node outside the limit is a finding with the rule's severity. Returns the summary per band
    (it goes to the scenario and the opinion) or ``None``.
    """
    minimum = rule.get("valor_min") is not None
    lim = float(rule["valor_min"] if minimum else rule["valor_max"])
    art = rule.get("articulo") or rule["codigo"]
    tol = rule.get("tolerancias")
    if isinstance(tol, str):
        tol = json.loads(tol)
    if tol and tol.get("bandas"):
        classification, summary = evaluate_tolerances(vals, ctx.areas, tol)
    else:
        classification = {n: (_sev(rule), 0) for n, p in vals.items() if (p < lim if minimum else p > lim)}
        summary = None
    for nid in sorted(classification, key=lambda n: vals[n] if minimum else -vals[n]):
        sev, band = classification[nid]
        p = vals[nid]
        if sev == "incumple":
            sev = _sev(rule)
        side = "bajo el mínimo" if minimum else "sobre el máximo"
        msg = f"{text_value} {p:.2f} mca {side} de {lim:.0f} mca"
        if summary:
            b = summary[band]
            sign_char = "bajo" if minimum else "sobre"
            status = "fuera de" if sev == "incumple" else "dentro de"
            msg += (
                f"; {status} la tolerancia del {art}: {b['fraccion'] * 100:.1f} % del área {sign_char} "
                f"{b['limite']:.0f} mca (máx. {b['fraccion_max'] * 100:.0f} %)"
            )
        ctx.finding(scenario, rule, sev, "nodo", nid, p, lim, "mca", hour, msg)
    return {"medida_area": "Σ L/2 de las tuberías de cada unión", "bandas": summary} if summary else None


def static_scenario(ctx: Ctx, wn, nodes: dict[str, str]) -> dict:
    rule = _rule(ctx.rules, "P_MAX_EST")
    w = copy.deepcopy(wn)
    for j in w.junction_name_list:
        for ts in w.get_node(j).demand_timeseries_list:
            ts.base_value = 0.0
    for t in w.tank_name_list:
        tk = w.get_node(t)
        tk.init_level = tk.max_level
    pres = _run(w, 0).node["pressure"].iloc[0]
    vals = {orig: float(pres[mid]) for orig, mid in nodes.items()}
    res: dict[str, Any] = {
        "estado": "ejecutado",
        "presion_max_mca": round(max(vals.values()), 3) if vals else None,
        "descripcion": "Demanda nula y tanques en nivel máximo.",
    }
    if not rule or rule.get("valor_max") is None:
        ctx.mark_not_evaluated("P_MAX_EST", "Regla sin valor máximo definido")
        return res
    ctx.evaluated.add("P_MAX_EST")
    tolerance = _pressures_with_tolerance(ctx, "estatico", rule, vals, 0, "Presión estática")
    if tolerance:
        res["tolerancia"] = tolerance
    return res


def qmh_scenario(
    ctx: Ctx,
    wn,
    nodes: dict[str, str],
    pipes: dict[str, str],
    population,
    diameters_mm,
    boundary: dict[str, str] | None = None,
) -> dict:
    r = _run(copy.deepcopy(wn), 24)
    dem = r.node["demand"][list(nodes.values())].sum(axis=1)
    t_qmh = int(dem.idxmax())
    pres = r.node["pressure"].loc[t_qmh]
    vel = r.link["velocity"].loc[t_qmh]
    hour = t_qmh / SEC
    vals_p = {o: float(pres[m]) for o, m in nodes.items()}
    vals_v = {o: abs(float(vel[m])) for o, m in pipes.items()}
    res = {
        "estado": "ejecutado",
        "hora_qmh": hour,
        "demanda_qmh_lps": round(float(dem.loc[t_qmh]) * 1000, 3),
        "presion_min_mca": round(min(vals_p.values()), 3) if vals_p else None,
        "velocidad_max_ms": round(max(vals_v.values()), 3) if vals_v else None,
        "presiones_negativas": sum(1 for p in vals_p.values() if p < 0),
        "_t_qmh": t_qmh,
        "_presiones": vals_p,
    }
    if boundary:
        # D-M2-6: boundary nodes are not users; their pressure is reported apart
        res["_presiones_frontera"] = {o: round(float(pres[m]), 3) for o, m in boundary.items()}
    if res["presiones_negativas"]:
        res["nota"] = (
            "Hay presiones negativas: en modo DD EPANET no limita la demanda; "
            "indican déficit real de presión, no un valor físico."
        )

    pmin = min_pressure_rule(ctx.rules, population)
    if pmin is None or pmin.get("valor_min") is None:
        ctx.mark_not_evaluated("P_MIN_DIN", "Sin población de diseño o regla sin valor")
    else:
        ctx.evaluated.add(pmin["codigo"])
        tolerance = _pressures_with_tolerance(
            ctx, "qmh", pmin, vals_p, hour, f"Presión dinámica en QMH (hora {hour:.0f}):"
        )
        if tolerance:
            res["tolerancia"] = tolerance

    for code, field, cmp_, txt in (
        ("V_MIN", "valor_min", lambda v, lim: v < lim, "bajo el mínimo"),
        ("V_MAX", "valor_max", lambda v, lim: v > lim, "sobre el máximo"),
    ):
        rule = _rule(ctx.rules, code)
        if not rule or rule.get(field) is None:
            ctx.mark_not_evaluated(code, "Regla sin valor definido (pendiente del ingeniero civil)")
            continue
        ctx.evaluated.add(code)
        lim = float(rule[field])
        for lid, v in vals_v.items():
            if cmp_(v, lim):
                ctx.finding(
                    "qmh",
                    rule,
                    _sev(rule),
                    "tuberia",
                    lid,
                    v,
                    lim,
                    "m/s",
                    hour,
                    f"Velocidad {v:.2f} m/s {txt} de {lim:.2f} m/s en QMH",
                )

    min_diameter(ctx, diameters_mm)
    return res


def min_diameter(ctx: Ctx, diameters_mm: dict[str, float]) -> None:
    """Minimum diameter for the project's zone (art. 63 amended by 0799: urban or rural; F27).

    If the project does not declare the zone, the urban minimum (the strictest) applies, but
    only as an observation, and the message says so.
    """
    zone = ctx.data.get("zona")
    rule = choose_rule(ctx.rules, "diametro", "diseno", zone=zone or "urbana")
    if not rule or rule.get("valor_min") is None:
        ctx.mark_not_evaluated("D_MIN", "Regla sin valor definido para la zona del proyecto")
        return
    ctx.evaluated.add(rule["codigo"])
    lim = float(rule["valor_min"])
    note = "" if zone else " (el proyecto no declara si es zona urbana o rural: se aplicó el mínimo urbano)"
    for lid, d in diameters_mm.items():
        if d < lim:
            ctx.finding(
                "diseno",
                rule,
                _sev(rule) if zone else "advertencia",
                "tuberia",
                lid,
                d,
                lim,
                "mm",
                None,
                f"Diámetro {d:.0f} mm menor que el mínimo de {lim:.0f} mm{note}",
            )


def is_hydrant(node: Any) -> bool:
    """A node is a hydrant if its [TAGS] tag says HIDRANTE (or HYDRANT)."""
    tag = str(getattr(node, "tag", None) or "").upper()
    return any(e in tag for e in HYDRANT_TAGS)


def distances_to_hydrants(wn_project: Any) -> tuple[list[str], dict[str, float]]:
    """Hydrants of the project and network distance (m) from each node to the nearest one.

    Multi-source Dijkstra on the project's pipes, with their declared length; valves and pumps
    count as length 0. A node with no path to any hydrant gets an infinite distance.
    """
    import networkx as nx

    hydrants = [j for j in wn_project.junction_name_list if is_hydrant(wn_project.get_node(j))]
    g = _graph(wn_project)
    dist: dict[str, float] = {j: float("inf") for j in wn_project.junction_name_list}
    if hydrants:
        reached_nodes = nx.multi_source_dijkstra_path_length(g, hydrants, weight="largo")
        for j in dist:
            if j in reached_nodes:
                dist[j] = float(reached_nodes[j])
    return hydrants, dist


ART71_INTERPRETATION = (
    "Art. 71 (separación entre hidrantes): la distancia se mide por la red (suma de las longitudes de tubería, "
    "lectura más exigente que la línea recta) entre hidrantes consecutivos: el árbol de expansión mínima de los "
    "hidrantes del proyecto no puede tener tramos mayores que la distancia máxima. Solo cuentan los hidrantes del "
    "proyecto. Sin hidrantes en más tubería que esa distancia, el proyecto incumple (arts. 70 num. 2 y 71). La "
    "cobertura de cada nudo (la mitad de la distancia) es un criterio técnico: solo produce observaciones."
)


def _hydrant_spacing_rule(ctx: Ctx) -> tuple[dict | None, str, str]:
    """Art. 71 rule for the zone type: (rule, severity, note); ``None`` if it cannot be evaluated."""
    rule = _rule(ctx.rules, "HIDRANTE_DIST_MAX")
    zone_type = ctx.data.get("tipo_zona")
    note = ""
    if zone_type and zone_type not in RESIDENTIAL_ZONES:
        # F27, art. 71: outside a residential zone, the value of the fire brigade or the utility rules
        design_demand = ctx.data.get("distancia_hidrantes_m")
        if design_demand is None:
            ctx.mark_not_evaluated(
                "HIDRANTE_DIST_MAX",
                f"Zona {zone_type.replace('_', ' ')}: falta la distancia entre hidrantes del cuerpo de bomberos "
                "o del prestador (art. 71)",
            )
            return None, "", ""
        rule = {
            **(rule or {"codigo": "HIDRANTE_DIST_MAX", "articulo": "Art. 71", "estado_confirmacion": "confirmado"}),
            "valor_max": float(design_demand),
            "zona": zone_type,
            "tipo_fuente": "normativa",
        }
        note = " (valor del cuerpo de bomberos o del prestador declarado en el proyecto)"
    if not rule or rule.get("valor_max") is None:
        ctx.mark_not_evaluated("HIDRANTE_DIST_MAX", "Regla sin valor definido (pendiente del ingeniero civil)")
        return None, "", ""
    if not zone_type:
        note = " (el proyecto no declara el tipo de zona: se aplicó la distancia residencial, como observación)"
    return rule, (_sev(rule) if zone_type else "advertencia"), note


def hydrant_spacing(wn_project: Any, hydrants: list[str]) -> list[tuple[str, str, float]]:
    """Stretches of the hydrants' minimum spanning tree, with their network distance (D-F11-7).

    Returns ``(hydrant_a, hydrant_b, metres)``; hydrants with no path between them
    (disconnected parts of the project) form no stretch.
    """
    import networkx as nx

    g = _graph(wn_project)
    complete = nx.Graph()
    complete.add_nodes_from(hydrants)
    for h in hydrants:
        dist = nx.single_source_dijkstra_path_length(g, h, weight="largo")
        for other in hydrants:
            if other != h and other in dist:
                complete.add_edge(h, other, largo=float(dist[other]))
    tree = nx.minimum_spanning_tree(complete, weight="largo")
    return sorted(((a, b, float(d["largo"])) for a, b, d in tree.edges(data=True)), key=lambda t: (-t[2], t[0]))


def hydrants_rule(ctx: Ctx, wn_project: Any) -> dict[str, Any]:
    """Hydrants of the design: regulatory spacing (art. 71) and coverage as a criterion (D-F11-7).

    ``HIDRANTE_DIST_MAX`` (regulatory): no stretch between consecutive hydrants (minimum
    spanning tree, network distances) exceeds the maximum distance; without hydrants and with
    more pipe than that distance, one finding. ``HIDRANTE_COBERTURA`` (technical criterion): no
    node farther than its value (150 m) from the nearest hydrant; observations only.
    """
    rule, rule_severity, note = _hydrant_spacing_rule(ctx)
    if rule is None:
        return {"evaluada": False}
    ctx.evaluated.add("HIDRANTE_DIST_MAX")
    d_max = float(rule["valor_max"])
    hydrants, dist = distances_to_hydrants(wn_project)
    longitude = sum(float(wn_project.get_link(p).length) for p in wn_project.pipe_name_list)
    res: dict[str, Any] = {
        "evaluada": True,
        "hidrantes": len(hydrants),
        "distancia_max_m": d_max,
        "tramos_excedidos": 0,
        "faltantes": 0,
        "interpretacion": ART71_INTERPRETATION,
    }
    if not hydrants:
        if longitude > d_max:
            res["faltantes"] = 1
            ctx.finding(
                "diseno",
                rule,
                rule_severity,
                "proyecto",
                "-",
                longitude,
                d_max,
                "m",
                None,
                f"El proyecto no declara hidrantes ([TAGS] NODE <id> HIDRANTE) en {longitude:.0f} m de tubería; "
                f"la distancia máxima entre hidrantes es {d_max:.0f} m (arts. 70 num. 2 y 71){note}",
            )
        return res

    stretches = hydrant_spacing(wn_project, hydrants)
    res["separacion_max_m"] = round(stretches[0][2], 1) if stretches else None
    for a, b, meters_value in stretches:
        if meters_value <= d_max + 1e-6:
            continue
        res["tramos_excedidos"] += 1
        ctx.finding(
            "diseno",
            rule,
            rule_severity,
            "nodo",
            b,
            meters_value,
            d_max,
            "m",
            None,
            f"Hidrante {b} a {meters_value:.0f} m por la red del hidrante más cercano ({a}); la distancia máxima entre "
            f"hidrantes es {d_max:.0f} m{note}",
        )
    res["cobertura"] = hydrant_coverage(ctx, wn_project, dist)
    return res


def hydrant_coverage(ctx: Ctx, wn_project: Any, dist: dict[str, float]) -> dict[str, Any]:
    """``HIDRANTE_COBERTURA`` (technical criterion, D-F11-7): nodes far from the nearest hydrant.

    Each connected zone of nodes beyond the rule's value produces one observation at its
    farthest node. It never rejects.
    """
    import networkx as nx

    rule = _rule(ctx.rules, "HIDRANTE_COBERTURA")
    if not rule or rule.get("valor_max") is None:
        ctx.mark_not_evaluated("HIDRANTE_COBERTURA", "Criterio de cobertura sin valor")
        return {"evaluada": False}
    ctx.evaluated.add("HIDRANTE_COBERTURA")
    radius = float(rule["valor_max"])
    far_nodes = {j for j, d in dist.items() if d > radius}
    g = nx.Graph()
    g.add_nodes_from(far_nodes)
    for enl in wn_project.link_name_list:
        link = wn_project.get_link(enl)
        if link.start_node_name in far_nodes and link.end_node_name in far_nodes:
            g.add_edge(link.start_node_name, link.end_node_name)
    zones = 0
    for zone in sorted(nx.connected_components(g), key=lambda z: sorted(z)[0]):
        worst = max(sorted(zone), key=lambda j: dist[j])
        d = dist[worst]
        zones += 1
        text_value = (
            "sin camino a ningún hidrante" if d == float("inf") else f"a {d:.0f} m por la red del hidrante más cercano"
        )
        ctx.finding(
            "diseno",
            rule,
            "advertencia",
            "nodo",
            worst,
            None if d == float("inf") else d,
            radius,
            "m",
            None,
            f"Cobertura de hidrantes: el nudo queda {text_value} (criterio técnico de {radius:.0f} m, no lo fija la norma)"
            + (f"; la zona tiene {len(zone)} nudos" if len(zone) > 1 else ""),
        )
    return {"evaluada": True, "radio_m": radius, "zonas_lejanas": zones}


# Art. 72: from this pipe diameter on, the hydrant must be 150 mm
HYDRANT_PIPE_150_MM = 150.0
HIGH_DENSITY_POP_HA = 200.0


def _hydrant_diameter_zone(data: dict) -> tuple[str, str]:
    """Art. 72 zone ('unifamiliar' = residential < 200 inh/ha, 'densa' = the rest) and the assumption, if any."""
    zone_type = data.get("tipo_zona")
    density = data.get("densidad_hab_ha")
    if zone_type in ("comercial", "industrial"):
        return "densa", ""
    if zone_type in RESIDENTIAL_ZONES:
        if density is not None:
            return ("unifamiliar" if float(density) < HIGH_DENSITY_POP_HA else "densa"), ""
        zone = "unifamiliar" if zone_type == "residencial_unifamiliar" else "densa"
        return zone, (
            " (el proyecto no declara la densidad: se supuso "
            + ("menor" if zone == "unifamiliar" else "mayor o igual")
            + " de 200 hab/ha, como observación)"
        )
    if zone_type == "publica":
        return (
            "densa",
            " (el art. 72 no nombra la zona pública: se aplicó el valor de zonas comerciales, como observación)",
        )
    return "densa", " (el proyecto no declara el tipo de zona: se aplicó el valor más exigente, como observación)"


def hydrant_diameter(ctx: Ctx, wn_project: Any) -> dict[str, Any]:
    """Minimum diameter of the hydrants (art. 72; F27) against the one the project declares.

    The minimum depends on the zone (75 mm residential < 200 inh/ha; 100 mm commercial,
    industrial or dense residential) and on the largest pipe the hydrant connects to (150 mm if
    it is 150 mm or more). Without hydrants, or without the declared diameter, the rule is not
    evaluated: a value is never assumed.
    """
    hydrants = [j for j in wn_project.junction_name_list if is_hydrant(wn_project.get_node(j))]
    if not hydrants:
        ctx.mark_not_evaluated("HIDRANTE_DIAMETRO", "El proyecto no declara hidrantes")
        return {"evaluada": False}
    declared = ctx.data.get("diametro_hidrante_mm")
    if declared is None:
        ctx.mark_not_evaluated("HIDRANTE_DIAMETRO", "El proyecto no declara el diámetro de sus hidrantes (art. 72)")
        return {"evaluada": False}
    declared = float(declared)
    zone, assumption = _hydrant_diameter_zone(ctx.data)
    max_pipe: dict[str, float] = {h: 0.0 for h in hydrants}
    for name in wn_project.pipe_name_list:
        pipe = wn_project.get_link(name)
        for endpoint_node in (pipe.start_node_name, pipe.end_node_name):
            if endpoint_node in max_pipe:
                max_pipe[endpoint_node] = max(max_pipe[endpoint_node], float(pipe.diameter) * 1000)
    res: dict[str, Any] = {"evaluada": True, "declarado_mm": declared, "hidrantes": len(hydrants), "faltantes": 0}
    for h in hydrants:
        if max_pipe[h] >= HYDRANT_PIPE_150_MM - 0.5:
            rule, note = choose_rule(ctx.rules, "diametro_hidrante_tub150", "diseno"), ""
        else:
            rule, note = choose_rule(ctx.rules, "diametro_hidrante", "diseno", zone=zone), assumption
        if not rule or rule.get("valor_min") is None:
            ctx.mark_not_evaluated("HIDRANTE_DIAMETRO", "Regla del art. 72 sin valor para la zona del proyecto")
            continue
        ctx.evaluated.add(rule["codigo"])
        lim = float(rule["valor_min"])
        if declared < lim:
            res["faltantes"] += 1
            ctx.finding(
                "diseno",
                rule,
                "advertencia" if note else _sev(rule),
                "nodo",
                h,
                declared,
                lim,
                "mm",
                None,
                f"Hidrante de {declared:.0f} mm menor que el mínimo de {lim:.0f} mm del art. 72 "
                f"(tubería de {max_pipe[h]:.0f} mm){note}",
            )
    return res


def eps72_scenario(ctx: Ctx, wn, nodes: dict[str, str], tanks: dict[str, str]) -> dict:
    w = copy.deepcopy(wn)
    r = _run(w, 72, age_quality=True)
    pres = r.node["pressure"]
    age_h = r.node["quality"] / SEC
    res = {"estado": "ejecutado", "horas": 72}

    rule_c = _rule(ctx.rules, "CONTINUIDAD_TANQUES")
    if rule_c:
        ctx.evaluated.add("CONTINUIDAD_TANQUES")
        for orig, mid in tanks.items():
            tk = w.get_node(mid)
            levels = r.node["head"][mid] - tk.elevation
            is_empty = levels[levels <= tk.min_level + 1e-3]
            if len(is_empty):
                h = float(is_empty.index[0]) / SEC
                ctx.finding(
                    "eps72",
                    rule_c,
                    _sev(rule_c),
                    "tanque",
                    orig,
                    float(levels.min()),
                    float(tk.min_level),
                    "m",
                    h,
                    f"El tanque llega a su nivel mínimo en la hora {h:.0f} de 72",
                )
        unserved = 0
        for orig, mid in nodes.items():
            neg = pres[mid][pres[mid] <= 0]
            if len(neg):
                unserved += 1
                h = float(neg.index[0]) / SEC
                ctx.finding(
                    "eps72",
                    rule_c,
                    _sev(rule_c),
                    "nodo",
                    orig,
                    float(pres[mid].min()),
                    0.0,
                    "mca",
                    h,
                    f"Sin servicio (presión ≤ 0) desde la hora {h:.0f} de la simulación de 72 h",
                )
        res["nodos_sin_servicio"] = unserved
    res["edad_max_h"] = round(float(age_h[list(nodes.values())].iloc[-1].max()), 2) if nodes else None

    rule_e = _rule(ctx.rules, "EDAD_AGUA_MAX")
    if not rule_e or rule_e.get("valor_max") is None:
        ctx.mark_not_evaluated("EDAD_AGUA_MAX", "Regla sin valor definido (pendiente)")
    else:
        ctx.evaluated.add("EDAD_AGUA_MAX")
        lim = float(rule_e["valor_max"])
        for orig, mid in nodes.items():
            e = float(age_h[mid].iloc[-1])
            if e > lim:
                ctx.finding(
                    "eps72",
                    rule_e,
                    _sev(rule_e),
                    "nodo",
                    orig,
                    e,
                    lim,
                    "h",
                    72,
                    f"Edad del agua {e:.1f} h al final de 72 h supera {lim:.0f} h",
                )
    return res


def _graph(wn: Any) -> Any:
    """Undirected graph of the network with the length of each pipe (valves and pumps: 0)."""
    import networkx as nx

    g = nx.Graph()
    g.add_nodes_from(wn.node_name_list)
    for enl in wn.link_name_list:
        link = wn.get_link(enl)
        length = float(link.length) if link.link_type == "Pipe" else 0.0
        a, b = link.start_node_name, link.end_node_name
        if not g.has_edge(a, b) or g[a][b]["largo"] > length:
            g.add_edge(a, b, largo=length)
    return g


def fire_hydrants(wn_project: Any, qmh_pressures: dict[str, float], n: int) -> tuple[list[str], str]:
    """The ``n`` points where the fire is opened, in the least favourable zone (F27).

    If the project declares hydrants ([TAGS] HIDRANTE): the one with the lowest pressure in QMH
    and the ``n − 1`` hydrants nearest to it along the network. If it declares none: the node
    with the lowest pressure and the ``n − 1`` nearest nodes. Returns (nodes, criterion as text
    for the opinion).
    """
    import networkx as nx

    hydrants = [j for j in wn_project.junction_name_list if is_hydrant(wn_project.get_node(j))]
    candidates = [h for h in hydrants if h in qmh_pressures] or list(qmh_pressures)
    worst = min(candidates, key=lambda c: (qmh_pressures[c], c))
    dist = nx.single_source_dijkstra_path_length(_graph(wn_project), worst, weight="largo")
    nearby_nodes = sorted((c for c in candidates if c in dist), key=lambda c: (dist[c], c))[: max(n, 1)]
    kind = "hidrantes declarados" if hydrants else "nudos (el proyecto no declara hidrantes)"
    return (
        nearby_nodes,
        f"{len(nearby_nodes)} {kind}: el de menor presión en QMH ({worst}) y los más cercanos por la red",
    )


def fire_scenario(ctx: Ctx, wn, wn_project, nodes: dict[str, str], t_qmh: int, qmh_pressures: dict[str, float]) -> dict:
    """Fire with N hydrants at once at the peak consumption hour (F27, art. 70).

    The flow per hydrant and the number of simultaneous hydrants come from the rules by
    population and zone type. The residual pressure is a technical criterion (the standard does
    not set it): it only produces observations.
    """
    population = ctx.data.get("poblacion")
    zone_type = ctx.data.get("tipo_zona")
    rc = choose_rule(ctx.rules, "caudal_incendio", "incendio", population=population)
    rp = _rule(ctx.rules, "INCENDIO_P_RESIDUAL")
    if not rc or rc.get("valor_min") is None or not rp or rp.get("valor_min") is None:
        reason = (
            "Sin población de diseño para elegir el caudal de incendio (art. 70)"
            if rc is None and population is None
            else "Falta el caudal de incendio o la presión residual (pendientes)"
        )
        ctx.mark_not_evaluated("INCENDIO_P_RESIDUAL", reason)
        return {"estado": "omitido", "motivo": reason}
    assumptions: list[str] = []
    zona_h = HYDRANTS_ZONE.get(zone_type or "")
    rn = choose_rule(ctx.rules, "hidrantes_simultaneos", "incendio", population=population, zone=zona_h)
    if rn is None and zone_type is None:
        rn = choose_rule(ctx.rules, "hidrantes_simultaneos", "incendio", population=population, zone="densa")
        if rn is not None:
            assumptions.append("El proyecto no declara el tipo de zona: se usó el número de hidrantes de zona densa.")
    if rn is None or rn.get("valor_min") is None:
        n = 1
        assumptions.append("Sin regla de hidrantes simultáneos aplicable (art. 70): se simuló un hidrante.")
    else:
        n = int(float(rn["valor_min"]))
        ctx.evaluated.add(rn["codigo"])
    q_lps = float(rc["valor_min"])
    points, criterion = fire_hydrants(wn_project, qmh_pressures, n)
    if len(points) < n:
        assumptions.append(f"El proyecto solo tiene {len(points)} puntos posibles para {n} hidrantes simultáneos.")
    w = copy.deepcopy(wn)
    for point in points:
        w.get_node(nodes[point]).add_demand(q_lps / 1000.0, None, "incendio")
    r = _run(w, t_qmh / SEC)
    pres = r.node["pressure"].iloc[-1]
    vals = {o: float(pres[m]) for o, m in nodes.items()}
    ctx.evaluated.add(rc["codigo"])
    ctx.evaluated.add("INCENDIO_P_RESIDUAL")
    lim = float(rp["valor_min"])
    items = ", ".join(points)
    for nid, p in vals.items():
        if p < lim:
            ctx.finding(
                "incendio",
                rp,
                _sev(rp),
                "nodo",
                nid,
                p,
                lim,
                "mca",
                t_qmh / SEC,
                f"Con {len(points)} × {q_lps:.1f} L/s de incendio ({items}), presión residual {p:.2f} mca "
                f"< {lim:.0f} mca (criterio técnico)",
            )
    return {
        "estado": "ejecutado",
        "nodo_critico": points[0] if points else None,
        "hidrantes": points,
        "hidrantes_simultaneos": n,
        "caudal_incendio_lps": q_lps,
        "caudal_total_lps": round(q_lps * len(points), 3),
        "criterio": criterion,
        "regla_caudal": rc["codigo"],
        "regla_hidrantes": rn["codigo"] if rn else None,
        "supuestos": assumptions,
        "interpretacion": (
            "La norma dice que el caudal de incendio no es adicional al máximo horario; el motor lo suma en la "
            "hora de máximo consumo (criterio más exigente). Interpretación a confirmar por el ingeniero firmante."
        ),
        "presion_residual_min_mca": round(min(vals.values()), 3),
        "hora": t_qmh / SEC,
    }


# Checks of values declared by the project (F27): (rule, field, text, unit, selector)
DECLARED = (
    ("dotacion_neta", "dotacion_neta", "Dotación neta declarada", "L/hab·día", "altitud"),
    ("k1", "k1", "Coeficiente K1 declarado", "", "poblacion"),
    ("k2", "k2", "Coeficiente K2 declarado", "", "poblacion"),
    ("perdidas", "perdidas_pct", "Pérdidas técnicas de diseño declaradas", "%", None),
)
# Maximum number of flushing points simulated (one per simulation)
MAX_FLUSHING_POINTS = 30


def declared_checks(ctx: Ctx) -> dict[str, Any]:
    """Supply rate (art. 43), K1/K2 (art. 47 par. 2) and losses (art. 44) declared by the project (F27).

    If the project does not declare the value (or the altitude, for the supply rate), the rule
    is "not evaluated" with the reason: a value is never assumed.
    """
    res: dict[str, Any] = {}
    for parameter, field, text_value, unit, selector in DECLARED:
        value = ctx.data.get(field)
        if selector == "altitud":
            altitude = ctx.data.get("altitud_msnm")
            rule = choose_rule(ctx.rules, parameter, "declarado", altitude=altitude)
            missing_item = "la dotación neta" if value is None else ("la altitud" if altitude is None else None)
        elif selector == "poblacion":
            rule = choose_rule(ctx.rules, parameter, "declarado", population=ctx.data.get("poblacion"))
            missing_item = text_value.lower().replace(" declarado", "") if value is None else None
        else:
            rule = choose_rule(ctx.rules, parameter, "declarado")
            missing_item = "las pérdidas técnicas de diseño" if value is None else None
        code = rule["codigo"] if rule else parameter.upper()
        if missing_item or value is None:
            ctx.mark_not_evaluated(code, f"El proyecto no declara {missing_item or text_value.lower()}")
            continue
        if not rule or rule.get("valor_max") is None:
            ctx.mark_not_evaluated(code, "Sin regla aplicable con valor")
            continue
        ctx.evaluated.add(code)
        lim = float(rule["valor_max"])
        value = float(value)
        res[field] = {"valor": value, "limite": lim, "regla": code}
        if value > lim:
            ctx.finding(
                "diseno",
                rule,
                _sev(rule),
                "proyecto",
                "-",
                value,
                lim,
                unit or None,
                None,
                f"{text_value} {value:g}{(' ' + unit) if unit else ''} supera el máximo de {lim:g} "
                f"({rule.get('articulo')})",
            )
    return res


def flushing_check(ctx: Ctx, wn, wn_project, nodes: dict[str, str], pipes: dict[str, str]) -> dict[str, Any]:
    """Can the network reach 1.8 m/s for flushing (art. 92A, operation rule; F27)?

    At the lowest consumption hour, each hydrant of the project (or each dead end if it
    declares no hydrants) is opened one at a time with the flow that gives 1.8 m/s in the
    largest pipe reaching it. If the pressure at that point becomes negative, the network
    cannot deliver that flow: an observation (it does not reject a design). At most
    ``MAX_FLUSHING_POINTS`` points; if there are more, it says so.
    """
    import math

    rule = _rule(ctx.rules, "LAVADO_V_MIN")
    if not rule or rule.get("valor_min") is None:
        ctx.mark_not_evaluated("LAVADO_V_MIN", "Regla de lavado sin valor")
        return {"estado": "omitido"}
    flushing_velocity = float(rule["valor_min"])
    hydrants = [j for j in wn_project.junction_name_list if is_hydrant(wn_project.get_node(j)) and j in nodes]
    endpoints = [j for j in nodes if len(wn_project.get_links_for_node(j)) == 1]
    candidates = hydrants or endpoints
    if not candidates:
        ctx.mark_not_evaluated("LAVADO_V_MIN", "El proyecto no tiene hidrantes ni puntas muertas donde lavar")
        return {"estado": "omitido"}
    points = sorted(candidates)[:MAX_FLUSHING_POINTS]
    base = _run(copy.deepcopy(wn), 24)
    t_min = int(base.node["demand"][list(nodes.values())].sum(axis=1).idxmin())
    ctx.evaluated.add("LAVADO_V_MIN")
    without_capacity = []
    for point in points:
        point_pipes = [
            wn_project.get_link(x)
            for x in wn_project.get_links_for_node(point)
            if wn_project.get_link(x).link_type == "Pipe"
        ]
        if not point_pipes:
            continue
        diameter = max(float(t.diameter) for t in point_pipes)
        q = flushing_velocity * math.pi * diameter**2 / 4  # m³/s
        w = copy.deepcopy(wn)
        w.get_node(nodes[point]).add_demand(q, None, "lavado")
        p = float(_run(w, t_min / SEC).node["pressure"].iloc[-1][nodes[point]])
        if p < 0:
            without_capacity.append(point)
            ctx.finding(
                "lavado",
                rule,
                _sev(rule),
                "nodo",
                point,
                p,
                0.0,
                "mca",
                t_min / SEC,
                f"Para lavar a {flushing_velocity:g} m/s la tubería de {diameter * 1000:.0f} mm de {point} hacen falta "
                f"{q * 1000:.1f} L/s; con ese caudal la presión queda en {p:.1f} mca (art. 92A, regla de operación)",
            )
    return {
        "estado": "ejecutado",
        "puntos": len(points),
        "puntos_omitidos": max(0, len(candidates) - len(points)),
        "sin_capacidad": without_capacity,
        "hora": t_min / SEC,
        "criterio": (
            f"{'Hidrantes' if hydrants else 'Puntas muertas'} abiertos de uno en uno en la hora de menor consumo "
            f"con el caudal de {flushing_velocity:g} m/s en su tubería más grande"
        ),
    }


def transit_grid(ctx: Ctx, connection_flows: Any, connections: list[dict]) -> dict[str, Any] | None:
    """Warns if flow of the public network goes through the project (F26 step 0).

    ``connection_flows``: flow (m³/s, DataFrame time × pipe ``PE{k}``) of the connection pipes,
    positive from the existing network to the project. If at some instant one connection gives
    water to the public network while another receives it, public water goes through the project
    ("transit grid"): the project should have a single connection or check valves.
    """
    confirmed = [e for e in connections if e.get("confirmado")]
    if len(confirmed) < 2 or connection_flows is None or connection_flows.empty:
        return None
    q = connection_flows * 1000.0  # L/s
    input_value = q.clip(lower=0).sum(axis=1)
    output = (-q).clip(lower=0).sum(axis=1)
    step = input_value.combine(output, min)
    if float(step.max()) <= TRANSIT_GRID_TOL_LPS:
        return {"detectada": False}
    t = step.idxmax()
    q_max = float(step.loc[t])
    hour = float(t) / SEC
    outputs = [c for c in q.columns if float(q.loc[t, c]) < -TRANSIT_GRID_TOL_LPS]
    column = outputs[0] if outputs else q.columns[0]
    connection = confirmed[int(str(column)[2:])]
    ctx.finding(
        "empalme",
        {"codigo": TRANSIT_GRID, "articulo": None, "tipo_fuente": "criterio_tecnico"},
        "advertencia",
        "nodo",
        connection["nodo_proyecto"],
        q_max,
        TRANSIT_GRID_TOL_LPS,
        "L/s",
        hour,
        f"Malla de paso: {q_max:.2f} L/s de la red pública entran por un empalme y salen por "
        f"{connection['nodo_proyecto']}↔{connection['nodo_existente']} (hora {hour:.0f}). "
        "Use un solo empalme o instale válvulas de retención.",
    )
    return {"detectada": True, "caudal_paso_max_lps": round(q_max, 3), "hora": hour}


def connection_scenario(
    ctx: Ctx, wn_existing, wn_coupled, existing_population: int | None, connections: list[dict] | None = None
) -> dict:
    """Scenario A (existing network alone) against B (with the project), same conditions (F24c, D-M2-5).

    The comparison is made at the peak demand hour of the existing network (the critical design
    condition); the daily average and the minimum of the period are reported apart, without
    deciding the verdict.
    """
    exist = list(wn_existing.junction_name_list)
    only = _run(copy.deepcopy(wn_existing), 24)
    dem = only.node["demand"][exist].sum(axis=1)
    t = int(dem.idxmax())
    series_a = only.node["pressure"][exist]
    coupling = _run(copy.deepcopy(wn_coupled), 24)
    series_b = coupling.node["pressure"][exist]
    p_alone = series_a.loc[t]
    p_coupled = series_b.loc[t]
    delta = p_coupled - p_alone
    res = {
        "estado": "ejecutado",
        "hora": t / SEC,
        "usuarios_existentes": len(exist),
        "caida_max_mca": round(float(-delta.min()), 3) if len(delta) else 0.0,
    }
    pe = [c for c in coupling.link["flowrate"].columns if str(c).startswith("PE")]
    mesh = transit_grid(ctx, coupling.link["flowrate"][pe] if pe else None, connections or [])
    if mesh is not None:
        res["malla_de_paso"] = mesh

    pmin = min_pressure_rule(ctx.rules, existing_population)
    if pmin is None or pmin.get("valor_min") is None:
        ctx.mark_not_evaluated(
            "EMPALME_P_MIN",
            "Población de diseño del sistema existente por confirmar: sin ella no se elige el límite del art. 61",
        )
    else:
        res.update(
            incremental_impact(
                ctx,
                pmin,
                {n: float(p_alone[n]) for n in exist},
                {n: float(p_coupled[n]) for n in exist},
                junction_areas(wn_existing),
                t / SEC,
                indicators={
                    n: (
                        float(series_a[n].mean()),
                        float(series_a[n].min()),
                        float(series_b[n].mean()),
                        float(series_b[n].min()),
                    )
                    for n in exist
                },
            )
        )
    return res


# F24c (D-M2-5): technical thresholds of the drop in existing users (criterion of the reviewing civil engineer;
# editable per version of the rule set). If a rule is missing, this value is used and the rule is reported as not
# evaluated.
DROP_THRESHOLDS = {
    "EMPALME_CAIDA_MENOR": 0.05,
    "EMPALME_CAIDA_REVISION": 0.10,
    "EMPALME_CAIDA_SIGNIFICATIVA": 0.30,
}
DROP_CATEGORIES = ("despreciable", "menor", "requiere_revision", "significativa")
EXISTING_USERS_EXCEPTION = "EMPALME_USUARIOS_EXISTENTES"

ART61_CONNECTION_INTERPRETATION = (
    "Criterio técnico del ingeniero civil revisor (F24c), no concepto jurídico: se separa el cumplimiento normativo "
    "del impacto incremental. El art. 61 se verifica en los nudos de consumo del proyecto, en la hora de máxima "
    "demanda y con las tolerancias por área. Sobre los usuarios existentes se comparan A (sin el proyecto) y B "
    "(con el proyecto) en la misma hora: el déficit que ya existía en A es de la red existente y se informa "
    "aparte; la variación es del proyecto. Todo usuario que pasa de >= a < un límite del art. 61 se marca, sea "
    "cual sea la caída. Rechaza solo llevar a un usuario por debajo del límite absoluto (la última banda del "
    "art. 61) con una caída mayor o igual al umbral de revisión."
)


def _drop_thresholds(ctx: Ctx) -> dict[str, float]:
    out = {}
    for code, default in DROP_THRESHOLDS.items():
        r = _rule(ctx.rules, code)
        if r and r.get("valor_max") is not None:
            ctx.evaluated.add(code)
            out[code] = float(r["valor_max"])
        else:
            ctx.mark_not_evaluated(code, f"Umbral técnico sin definir: se usa {default:.2f} m (criterio del revisor)")
            out[code] = default
    return out


def drop_category(drop: float, thresholds: dict[str, float]) -> str:
    """Class of the pressure drop (m) by the technical thresholds (at the edges, the higher class wins)."""
    if drop > thresholds["EMPALME_CAIDA_SIGNIFICATIVA"]:
        return "significativa"
    if drop >= thresholds["EMPALME_CAIDA_REVISION"]:
        return "requiere_revision"
    if drop >= thresholds["EMPALME_CAIDA_MENOR"]:
        return "menor"
    return "despreciable"


def sort_impact_users(users: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order of the impact table (F24d, D-M2b-3, ADR 0017).

    First, every user who crosses a limit, from the lowest limit they cross to the highest and,
    within each one, from the largest to the smallest drop; then the rest from the largest to
    the smallest drop. A change threshold never takes a crossing off the top of the list.
    """

    def key(f: dict[str, Any]) -> tuple[int, float, float, str]:
        crosses = f.get("cruza") or []
        return (0 if crosses else 1, min(crosses) if crosses else 0.0, float(f["variacion_m"]), str(f["nudo"]))

    return sorted(users, key=key)


def boundary_crossings(users: list[dict[str, Any]], limits: list[float]) -> list[dict[str, Any]]:
    """Users who cross each limit, from the absolute to the highest (a user can be in several)."""
    out = []
    for limit in sorted(limits):
        junctions = [u for u in users if limit in (u.get("cruza") or [])]
        drops = [-float(u["variacion_m"]) for u in junctions]
        out.append(
            {
                "limite": limit,
                "usuarios": len(junctions),
                "nudos": [u["nudo"] for u in junctions],
                "caida_min_m": round(min(drops), 3) if drops else None,
                "caida_max_m": round(max(drops), 3) if drops else None,
            }
        )
    return out


def incremental_impact(
    ctx: Ctx,
    pmin: dict,
    p_alone: dict[str, float],
    p_coupled: dict[str, float],
    areas: dict[str, float],
    hour: float,
    indicators: dict[str, tuple[float, float, float, float]] | None = None,
) -> dict[str, Any]:
    """Incremental impact of the project on the existing users (F24c, D-M2-5).

    Per user: pressure A and B at the peak demand hour, absolute and percentage change, drop
    class and art. 61 limits crossed (from >= to <). The limits and the absolute one (the last
    band) are regulatory; the drop thresholds, a technical criterion. Findings:

    - crosses the absolute limit with a drop >= review → ``incumple`` (art. 61): RECHAZADO,
      which allows a justified exception by the signing engineer;
    - crosses a limit with a drop below review, or drops >= review without ending below the
      absolute limit (or was already below it in A) → ``advertencia`` (technical review).

    A negligible or minor drop that crosses no limit produces no finding.
    """
    lim = float(pmin["valor_min"])
    art = pmin.get("articulo") or pmin["codigo"]
    tol = pmin.get("tolerancias")
    if isinstance(tol, str):
        tol = json.loads(tol)
    bands = [(float(b["limite"]), float(b["fraccion_max"])) for b in (tol or {}).get("bandas") or []] or [(lim, 0.0)]
    limits = [b[0] for b in bands]
    absolute = min(limits)
    threshold = _drop_thresholds(ctx)
    revision = threshold["EMPALME_CAIDA_REVISION"]
    weight = {n: areas.get(n, 0.0) for n in p_alone}
    if sum(weight.values()) <= 0:
        weight = {n: 1.0 for n in p_alone}
    total = sum(weight.values()) or 1.0

    # Area of each band. F24d (D-M2b-3): the increase is the NEW area the project takes below the limit (>= in A and <
    # in B), not the net difference of percentages: if other users rise, the net difference can be negative even though
    # the project takes someone below the limit. The net difference is reported apart as ``variacion_neta``.
    bands_summary = []
    for limit, fmax in bands:
        a = sum(weight[n] for n in p_alone if p_alone[n] < limit) / total
        b = sum(weight[n] for n in p_alone if p_coupled[n] < limit) / total
        carried = [n for n in p_alone if p_alone[n] >= limit > p_coupled[n]]
        new_item = sum(weight[n] for n in carried) / total
        bands_summary.append(
            {
                "limite": limit,
                "fraccion_max": fmax,
                "fraccion_sin_proyecto": round(a, 4),
                "fraccion_con_proyecto": round(b, 4),
                "aumento_por_proyecto": round(new_item, 6),
                "variacion_neta": round(b - a, 4),
                "llevados_por_proyecto": len(carried),
                "fraccion_llevada": round(new_item, 6),
            }
        )

    count_value = dict.fromkeys(DROP_CATEGORIES, 0)
    users: list[dict[str, Any]] = []
    rejecting: list[str] = []
    for n in p_alone:
        pa, pb = p_alone[n], p_coupled[n]
        drop = pa - pb
        category = drop_category(drop, threshold) if drop > 0 else "despreciable"
        count_value[category] += 1
        crossings = [L for L in limits if pa >= L > pb]
        below_absolute = pb < absolute
        if not crossings and category in ("despreciable", "menor"):
            continue
        row: dict[str, Any] = {
            "nudo": n,
            "presion_a": round(pa, 3),
            "presion_b": round(pb, 3),
            "variacion_m": round(pb - pa, 3),
            "variacion_pct": round((pb - pa) / pa * 100, 2) if abs(pa) > 1e-9 else None,
            "clase": category,
            "cruza": crossings,
            "deficit_previo": pa < lim,
        }
        if indicators and n in indicators:
            ma, mina, mb, minb = indicators[n]
            row.update(
                {
                    "media_a": round(ma, 3),
                    "minimo_a": round(mina, 3),
                    "media_b": round(mb, 3),
                    "minimo_b": round(minb, 3),
                }
            )
        if absolute in crossings and drop >= revision:
            row["resultado"] = "rechaza"
            rejecting.append(n)
            ctx.finding(
                "empalme",
                pmin,
                _sev(pmin),
                "red_existente",
                n,
                pb,
                absolute,
                "mca",
                hour,
                f"El proyecto lleva a este usuario existente de {pa:.2f} a {pb:.2f} mca (caída {drop:.2f} m, "
                f">= {revision:.2f} m), por debajo del límite absoluto de {absolute:.0f} mca del {art}: requiere "
                "corrección (o una excepción justificada del ingeniero firmante)",
            )
        else:
            row["resultado"] = "revision_tecnica"
            if crossings:
                text_value = (
                    f"Cambio de condición normativa: el usuario existente pasa de {pa:.2f} a {pb:.2f} mca y cruza "
                    f"{', '.join(f'{c:.0f}' for c in crossings)} mca ({art}) con una caída de {drop:.2f} m "
                    f"({category.replace('_', ' ')}): requiere revisión técnica"
                )
            elif below_absolute:
                text_value = (
                    f"El usuario existente ya estaba bajo {absolute:.0f} mca sin el proyecto ({pa:.2f} mca) y baja "
                    f"{drop:.2f} m más ({pb:.2f} mca): empeora un déficit preexistente; requiere revisión técnica"
                )
            else:
                text_value = (
                    f"Caída de {drop:.2f} m ({category.replace('_', ' ')}) en un usuario existente ({pa:.2f} → "
                    f"{pb:.2f} mca) sin quedar bajo {absolute:.0f} mca: requiere revisión técnica"
                )
            ctx.finding(
                "empalme",
                {
                    "codigo": "EMPALME_CAIDA_REVISION",
                    "articulo": art if crossings else None,
                    "tipo_fuente": "criterio_tecnico",
                },
                "advertencia",
                "red_existente",
                n,
                pb,
                min(crossings) if crossings else None,
                "mca",
                hour,
                text_value,
            )
        users.append(row)
    users = sort_impact_users(users)
    previous_items = [n for n in p_alone if p_alone[n] < lim]
    return {
        "usuarios_bajo_minimo_por_proyecto": sum(1 for n in p_alone if p_alone[n] >= lim > p_coupled[n]),
        "usuarios_bajo_minimo_antes_del_proyecto": len(previous_items),
        "impacto_existentes": {
            "criterio": "F24c: cumplimiento normativo separado del impacto incremental (A sin proyecto, B con él)",
            "hora": hour,
            "limites_mca": limits,
            "limite_absoluto_mca": absolute,
            "umbrales_caida_m": {
                "menor": threshold["EMPALME_CAIDA_MENOR"],
                "requiere_revision": threshold["EMPALME_CAIDA_REVISION"],
                "significativa": threshold["EMPALME_CAIDA_SIGNIFICATIVA"],
            },
            "conteo_por_clase": count_value,
            # F24d (D-M2b-3): no cap. Those who cross a limit go first and complete.
            "usuarios": users,
            "usuarios_listados_de": len(users),
            "cruces_por_limite": boundary_crossings(users, limits),
            "rechazan": len(rejecting),
            "excepcion_posible": bool(rejecting),
            "deficit_preexistente": {
                "usuarios": len(previous_items),
                "fraccion_area": round(sum(weight[n] for n in previous_items) / total, 4),
                "nudos": sorted(previous_items, key=lambda x: p_alone[x])[:50],
            },
            "bandas": bands_summary,
            "medida_area": "Σ L/2 de las tuberías de cada unión de la red existente",
            "indicadores": "Promedio diario y mínimo del periodo simulado (24 h) en A y en B: informativos",
            "interpretacion": ART61_CONNECTION_INTERPRETATION,
        },
    }


# ─────────────────────────────── orchestration ────────────────────────────


def mark_unserved(ctx: Ctx, wn_project: Any, isolated: list[str]) -> dict[str, Any] | None:
    """Marks the nodes without service by design (D-F11-10); those with demand, as an observation."""
    if not isolated:
        return None
    with_demand = []
    for j in isolated:
        tsl = wn_project.get_node(j).demand_timeseries_list
        base = sum(float(ts.base_value) for ts in tsl) if tsl else 0.0
        if base > 0:
            with_demand.append(j)
            ctx.finding(
                "diseno",
                {"codigo": UNSERVED_BY_DESIGN, "articulo": None, "tipo_fuente": "criterio_tecnico"},
                "advertencia",
                "nodo",
                j,
                base * 1000,
                None,
                "L/s",
                None,
                f"El nudo tiene {base * 1000:.2f} L/s de demanda y queda sin servicio por un elemento cerrado del "
                "diseño: revise si el cierre es intencional",
            )
    return {
        "estado": "no_aplica",
        "nudos": isolated,
        "con_demanda": with_demand,
        "motivo": "Nudos detrás de un empalme o una válvula cerrados por diseño: sus presiones no se evalúan",
    }


def interpretations(scenarios: dict[str, dict], kind: str) -> list[str]:
    """Interpretations of the standard this audit applied (F27 and F27b), for the opinion and the signer."""
    out = [ART71_INTERPRETATION]
    if kind == "ampliacion":
        out.append(ART61_CONNECTION_INTERPRETATION)
    return out


def verdict(
    findings: list[dict], rules: dict[str, dict], not_evaluated: dict[str, str], scenarios: dict[str, dict]
) -> str:
    if any(h["severidad"] == "incumple" for h in findings):
        return "RECHAZADO"
    pending = any(r["estado_confirmacion"] != "confirmado" and r.get("activo", True) for r in rules.values())
    skipped = any(e.get("estado") != "ejecutado" for e in scenarios.values())
    if findings or not_evaluated or pending or skipped:
        return "APROBADO_CON_OBSERVACIONES"
    return "APROBADO"


def fingerprint(content: dict) -> str:
    canon = json.dumps(content, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def run_audit(
    project_path: str,
    kind: str,
    population: int | None,
    rules: dict[str, dict],
    coords: dict[str, tuple[float, float]],
    diagnosis: dict,
    connections: list[dict],
    existing_path: str | None = None,
    existing_population: int | None = None,
    data: dict | None = None,
    replaced_demand: list[str] | None = None,
) -> dict:
    """Audits a project. ``data``: what the project declares (F27): zone, zone type, hydrant
    spacing, net supply rate, k1, k2, losses, altitude, hydrant diameter and population
    density. ``replaced_demand`` (F27b, D-F11-8): nodes of the existing network whose demand
    the project serves, confirmed by the user.
    """
    import wntr

    wn_p = wntr.network.WaterNetworkModel(project_path)
    ctx = Ctx(rules, coords, {**(data or {}), "poblacion": population})
    ctx.areas = junction_areas(wn_p)
    assumptions: list[str] = []

    for p in diagnosis.get("problemas", []):
        if p["severidad"] == "advertencia":
            ctx.findings.append(
                {
                    "escenario": "topologia",
                    "regla_codigo": p["codigo"],
                    "articulo": None,
                    "tipo_fuente": "criterio_tecnico",
                    "severidad": "advertencia",
                    "elemento_tipo": p["elemento_tipo"],
                    "elemento_id": p["elemento_id"],
                    "valor": p.get("valor"),
                    "limite": None,
                    "unidad": None,
                    "hora": None,
                    "mensaje": p["mensaje"],
                    "lon": coords.get(p["elemento_id"], (None, None))[0],
                    "lat": coords.get(p["elemento_id"], (None, None))[1],
                }
            )

    if kind == "ampliacion":
        wn_e = wntr.network.WaterNetworkModel(existing_path)  # read-only
        wn, mapping, assumptions = coupled_model(wn_e, wn_p, connections, replaced_demand)
    else:
        wn_e, wn = None, wn_p
        mapping = {n: n for n in wn_p.node_name_list + wn_p.link_name_list}

    # D-F11-10: nodes with no path to a source because of a closed element are not evaluated by pressure
    model_isolated = unserved_by_design(wn)
    isolated = sorted(j for j in wn_p.junction_name_list if mapping[j] in model_isolated)
    unserved = mark_unserved(ctx, wn_p, isolated)
    if isolated:
        assumptions.append(
            f"{len(isolated)} nudos del proyecto quedan sin servicio por un elemento cerrado del diseño "
            f"({', '.join(isolated[:15])}{'…' if len(isolated) > 15 else ''}): no se evalúan sus presiones."
        )
    boundary = project_boundary(wn_p, connections if kind == "ampliacion" else [], isolated)
    if boundary:
        assumptions.append(
            f"{len(boundary)} nudos del proyecto son frontera, no usuarios (empalmes sin demanda o uniones sin "
            f"demanda que solo se alimentan por la red existente o un tanque): {', '.join(boundary[:15])}"
            f"{'…' if len(boundary) > 15 else ''}. Se excluyen de las presiones del proyecto (estática, QMH e "
            "incendio) y se informan aparte; su efecto se mide en el escenario de empalme."
        )
    nodes = {j: mapping[j] for j in wn_p.junction_name_list if j not in isolated}
    pressure_nodes = {j: m for j, m in nodes.items() if j not in boundary}
    boundary_nodes = {j: nodes[j] for j in boundary}
    pipes = {enl: mapping[enl] for enl in wn_p.pipe_name_list}
    tanks = {t: mapping[t] for t in wn_p.tank_name_list}
    diameters = {enl: float(wn_p.get_link(enl).diameter) * 1000 for enl in wn_p.pipe_name_list}

    scenarios: dict[str, dict] = {}
    for name, fn in (
        ("estatico", lambda: static_scenario(ctx, wn, pressure_nodes)),
        ("qmh", lambda: qmh_scenario(ctx, wn, pressure_nodes, pipes, population, diameters, boundary_nodes)),
    ):
        try:
            scenarios[name] = fn()
        except Exception as exc:
            logger.exception("Escenario %s falló", name)
            scenarios[name] = {"estado": "error", "motivo": str(exc)[:300]}

    try:
        hydrants_rule(ctx, wn_p)
    except Exception:
        logger.warning("Auditoría: la revisión de hidrantes falló; queda sin evaluar", exc_info=True)
        ctx.mark_not_evaluated("HIDRANTE_DIST_MAX", "No se pudo revisar la cobertura de hidrantes")

    try:
        hydrant_diameter(ctx, wn_p)
    except Exception:
        logger.warning("Auditoría: la revisión del diámetro de hidrantes falló; queda sin evaluar", exc_info=True)
        ctx.mark_not_evaluated("HIDRANTE_DIAMETRO", "No se pudo revisar el diámetro de los hidrantes")

    q = scenarios.get("qmh", {})
    try:
        scenarios["eps72"] = eps72_scenario(ctx, wn, nodes, tanks)
    except Exception as exc:
        logger.warning("Auditoría: el escenario EPS 72 h falló; queda como error en el dictamen", exc_info=True)
        scenarios["eps72"] = {"estado": "error", "motivo": str(exc)[:300]}
    if q.get("estado") == "ejecutado":
        try:
            scenarios["incendio"] = fire_scenario(ctx, wn, wn_p, pressure_nodes, q["_t_qmh"], q["_presiones"])
        except Exception as exc:
            logger.warning("Auditoría: el escenario de incendio falló; queda como error en el dictamen", exc_info=True)
            scenarios["incendio"] = {"estado": "error", "motivo": str(exc)[:300]}
    else:
        scenarios["incendio"] = {"estado": "omitido", "motivo": "QMH no se ejecutó"}
    try:
        scenarios["diseno_declarado"] = {"estado": "ejecutado", **declared_checks(ctx)}
    except Exception as exc:
        logger.warning("Auditoría: las comprobaciones declaradas fallaron", exc_info=True)
        scenarios["diseno_declarado"] = {"estado": "error", "motivo": str(exc)[:300]}
    try:
        scenarios["lavado"] = flushing_check(ctx, wn, wn_p, nodes, pipes)
    except Exception as exc:
        logger.warning("Auditoría: la comprobación de lavado falló; queda como error en el dictamen", exc_info=True)
        scenarios["lavado"] = {"estado": "error", "motivo": str(exc)[:300]}
    if kind == "ampliacion":
        try:
            scenarios["empalme"] = connection_scenario(ctx, wn_e, wn, existing_population, connections)
        except Exception as exc:
            logger.warning("Auditoría: el escenario de empalme falló; queda como error en el dictamen", exc_info=True)
            scenarios["empalme"] = {"estado": "error", "motivo": str(exc)[:300]}
    else:
        scenarios["empalme"] = {"estado": "no_aplica", "motivo": "Diseño nuevo sin red existente"}

    if unserved:
        scenarios["sin_servicio_por_diseno"] = unserved
    if boundary:
        scenarios["frontera_proyecto"] = {
            "estado": "no_aplica",
            "nudos": boundary,
            "presiones_qmh_mca": q.get("_presiones_frontera", {}),
            "motivo": "Nudos de empalme o de conexión sin demanda: no son usuarios del proyecto; sus presiones "
            "se informan aquí y no se evalúan contra el art. 61",
        }
    for e in scenarios.values():
        for k in [k for k in e if k.startswith("_")]:
            e.pop(k)

    applicable = {k: v for k, v in scenarios.items() if v.get("estado") != "no_aplica"}
    v = verdict(ctx.findings, rules, ctx.not_evaluated, applicable)
    summary = {
        "incumplimientos": sum(1 for h in ctx.findings if h["severidad"] == "incumple"),
        "advertencias": sum(1 for h in ctx.findings if h["severidad"] == "advertencia"),
        "reglas_evaluadas": sorted(ctx.evaluated),
        "reglas_no_evaluadas": ctx.not_evaluated,
        "reglas_pendientes": sorted(
            c for c, r in rules.items() if r["estado_confirmacion"] != "confirmado" and r.get("activo", True)
        ),
        "supuestos": assumptions,
        "interpretaciones": interpretations(scenarios, kind),
    }
    # F24c (D-M2-5): the justified exception only fits if everything that rejects is existing users
    non_compliant = [h for h in ctx.findings if h["severidad"] == "incumple"]
    summary["excepcion_posible"] = bool(non_compliant) and all(
        h["escenario"] == "empalme" and h["elemento_tipo"] == "red_existente" for h in non_compliant
    )
    return {"modo": MODE, "escenarios": scenarios, "hallazgos": ctx.findings, "resumen": summary, "veredicto": v}
