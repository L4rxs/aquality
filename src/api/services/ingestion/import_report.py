# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Preliminary report of an ``.inp`` and final georeference (F25).

The report is built **before** creating or replacing a network and says, without making
anything up, what was found and what the platform will do with each thing:

- file: name, size, SHA-256, detected encoding;
- model: flow units, head loss formula, demand model (DDA or PDA), time steps, quality;
- elements: junctions, reservoirs, tanks, pipes, valves by type, pumps, patterns, curves,
  controls, rules, emitters, quality sources;
- coordinates: detected system, candidates if there is ambiguity, local or missing
  coordinates, and reference nodes for the control points;
- topological diagnosis (aggregated by code, with examples);
- sectors declared in ``[TAGS]`` (F27 step 0A);
- trial simulation with EPANET over the longest window the platform uses;
- if the title says "demostración", the suggestion to mark the network as such (the user
  confirms);
- what is respected and what is not supported: what is simulated as it is and what is set
  aside, ignored or adapted, with its effect.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import re
import tempfile
import time
from collections.abc import Callable, Sequence
from typing import Any

import networkx as nx

from api.services.ingestion import crs as crs_mod
from api.services.ingestion.reader import ParsedModel, read_inp
from api.services.ingestion.sections import (
    DRAWING_ONLY_SECTIONS,
    EPANET_ONLY_SECTIONS,
    ids_with_coordinates,
    lines_of,
)
from api.services.ingestion.sectors import sectors_summary, unquoted_tags_notice

logger = logging.getLogger(__name__)

EXAMPLES_LIMIT = 20
MAX_BYTES_ID_EPANET = 31
RESULT_STEP_S = 3600
DEMO_PATTERN = re.compile(r"\bdemostraci[oó]n\b|\bdemo\b", re.IGNORECASE)
# Reports the progress of the analysis: (stage, percentage 0–100, message for the user)
Progress = Callable[[str, int, str], None]
DEMAND_MODELS = {"DD": "DDA", "DDA": "DDA", "PDD": "PDA", "PDA": "PDA"}
FORMULAS = {"H-W": "Hazen-Williams", "D-W": "Darcy-Weisbach", "C-M": "Chezy-Manning"}


def sha256_bytes(content: bytes) -> str:
    """SHA-256 in hexadecimal."""
    return hashlib.sha256(content).hexdigest()


def _hours(seconds: float | int | None) -> str | None:
    if seconds is None:
        return None
    s = int(seconds)
    return f"{s // 3600}:{(s % 3600) // 60:02d}"


# ─── Coordenadas ────────────────────────────────────────────────────────────


def model_points(parsed: ParsedModel) -> tuple[list[tuple[float, float]], set[str]]:
    """Raw coordinates of the nodes with a row in ``[COORDINATES]`` (plus vertices) and their ids."""
    wn = parsed.wn
    conn = ids_with_coordinates(parsed.sectioned) & set(wn.node_name_list)
    pts = [tuple(map(float, wn.get_node(n).coordinates)) for n in conn]
    for enl in wn.link_name_list:
        pts.extend((float(v[0]), float(v[1])) for v in (getattr(wn.get_link(enl), "vertices", None) or []))
    return [(p[0], p[1]) for p in pts], conn


def _reference_nodes(parsed: ParsedModel, conn: set[str]) -> list[dict[str, Any]]:
    """Nodes easy to locate in the field (reservoirs and tanks) and the extremes of the network."""
    wn = parsed.wn
    refs: list[str] = [n for n in list(wn.reservoir_name_list) + list(wn.tank_name_list) if n in conn][:8]
    if conn:
        coords = {n: wn.get_node(n).coordinates for n in conn}
        for key in (
            lambda n: coords[n][0],
            lambda n: -coords[n][0],
            lambda n: coords[n][1],
            lambda n: -coords[n][1],
        ):
            endpoint_node = min(conn, key=key)
            if endpoint_node not in refs:
                refs.append(endpoint_node)
    return [
        {
            "id": n,
            "tipo": wn.get_node(n).node_type.lower(),
            "x": float(wn.get_node(n).coordinates[0]),
            "y": float(wn.get_node(n).coordinates[1]),
        }
        for n in refs
    ]


def coordinates_report(parsed: ParsedModel) -> dict[str, Any]:
    """Status of the coordinates: detected, ambiguous, local or without coordinates."""
    points, conn = model_points(parsed)
    total = len(parsed.wn.node_name_list)
    base: dict[str, Any] = {
        "nodos_con_coordenadas": len(conn),
        "nodos_sin_coordenadas": total - len(conn),
        "extension": None,
        "candidatos": [],
        "crs_detectado": None,
        "nodos_referencia": [],
    }
    if not crs_mod.usable_coordinates(points):
        base["estado"] = "sin_coordenadas"
        base["mensaje"] = "El modelo no tiene coordenadas: la red se importará y se simulará, pero no tendrá mapa."
        return base
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    base["extension"] = {"xmin": min(xs), "ymin": min(ys), "xmax": max(xs), "ymax": max(ys)}
    base["nodos_referencia"] = _reference_nodes(parsed, conn)
    cands = crs_mod.candidates(points)
    base["candidatos"] = [c.as_dict() for c in cands]
    if len(cands) == 1:
        base["estado"] = "detectado"
        base["crs_detectado"] = cands[0].code
        base["mensaje"] = f"Sistema detectado: {cands[0].code} ({cands[0].name})."
    elif cands:
        base["estado"] = "ambiguo"
        base["mensaje"] = (
            f"Las coordenadas caen en Colombia con {len(cands)} sistemas distintos (en sitios distintos): "
            "elija el correcto."
        )
    else:
        base["estado"] = "locales"
        base["mensaje"] = (
            "Las coordenadas no corresponden a ningún sistema MAGNA-SIRGAS ni WGS84 en Colombia "
            "(coordenadas locales): georreferencie la red con dos o más puntos de control, o impórtela sin mapa."
        )
    if base["nodos_sin_coordenadas"]:
        base["mensaje"] += f" {base['nodos_sin_coordenadas']} nodos no tienen coordenadas y no se dibujarán."
    return base


def resolve_georeference(
    parsed: ParsedModel,
    crs: str | None = None,
    control_points: Sequence[dict[str, Any]] | None = None,
    unmapped: bool = False,
) -> dict[str, Any]:
    """
    Final georeference from the user's decision.

    Priority: control points, chosen system, detected system. With ambiguous or local
    coordinates and no decision it raises `crs_mod.CrsError` with what is missing. ``unmapped``
    imports the network without geometry on purpose.
    """
    points, _ = model_points(parsed)
    if unmapped or not crs_mod.usable_coordinates(points):
        return {"metodo": "sin_coordenadas"}
    if control_points:
        wn = parsed.wn
        complete_items: list[dict[str, Any]] = []
        for i, p in enumerate(control_points, start=1):
            q = dict(p)
            if q.get("nodo") is not None and (q.get("x") is None or q.get("y") is None):
                node = str(q["nodo"])
                if node not in wn.node_name_list:
                    raise crs_mod.CrsError(f"Punto de control {i}: el nodo '{node}' no existe en el modelo")
                q["x"], q["y"] = (float(v) for v in wn.get_node(node).coordinates)
            complete_items.append(q)
        adjustment = crs_mod.fit_similarity(crs_mod.read_points(complete_items))
        georef = adjustment.as_dict()
        georef["puntos"] = complete_items
        transform = crs_mod.transformer(georef)
        assert transform is not None
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        for x, y in crs_mod.sample(list(zip(xs, ys, strict=True))):
            if not crs_mod.in_colombia(*transform(x, y)):
                raise crs_mod.CrsError(
                    "Con estos puntos de control la red queda fuera de Colombia: revise las coordenadas de los puntos"
                )
        return georef
    if crs:
        system = crs_mod.validate_chosen(crs, points)
        return {"metodo": "epsg", "crs": system.code}
    cands = crs_mod.candidates(points)
    if len(cands) == 1:
        return {"metodo": "epsg", "crs": cands[0].code}
    if cands:
        raise crs_mod.CrsError(
            "El sistema de coordenadas es ambiguo; elija uno de los candidatos",
            {"crs_candidatos": [c.code for c in cands], "requiere_crs": True},
        )
    raise crs_mod.CrsError(
        "Coordenadas locales: indique dos o más puntos de control o confirme importar la red sin mapa",
        {"crs_candidatos": [], "requiere_puntos_control": True},
    )


# ─── Model, elements and fidelity ───────────────────────────────────────────


def _options(wn: Any) -> dict[str, Any]:
    hydrant = wn.options.hydraulic
    elapsed = wn.options.time
    quality = wn.options.quality
    demand_model = DEMAND_MODELS.get(str(hydrant.demand_model).upper(), str(hydrant.demand_model))
    formula = str(hydrant.headloss).upper()
    return {
        "unidades_caudal": str(hydrant.inpfile_units).upper(),
        "formula_perdidas": formula,
        "formula_nombre": FORMULAS.get(formula, formula),
        "modelo_demanda": demand_model,
        "pdd": (
            {
                "presion_minima": hydrant.minimum_pressure,
                "presion_requerida": hydrant.required_pressure,
                "exponente": hydrant.pressure_exponent,
            }
            if demand_model == "PDA"
            else None
        ),
        "multiplicador_demanda": hydrant.demand_multiplier,
        "exponente_emisores": hydrant.emitter_exponent,
        "tiempos": {
            "duracion_s": elapsed.duration,
            "paso_hidraulico_s": elapsed.hydraulic_timestep,
            "paso_patron_s": elapsed.pattern_timestep,
            "paso_reporte_s": elapsed.report_timestep,
            "inicio_reporte_s": elapsed.report_start,
            "paso_calidad_s": elapsed.quality_timestep,
            "hora_inicio_s": elapsed.start_clocktime,
            "duracion": _hours(elapsed.duration),
            "paso_hidraulico": _hours(elapsed.hydraulic_timestep),
        },
        "calidad": {"parametro": str(quality.parameter).upper(), "quimico": quality.chemical_name or None},
    }


def _elements(parsed: ParsedModel) -> dict[str, Any]:
    wn = parsed.wn
    sec = parsed.sectioned
    emitters = sum(1 for j in wn.junction_name_list if (wn.get_node(j).emitter_coefficient or 0) > 0)
    multiples = sum(1 for j in wn.junction_name_list if len(wn.get_node(j).demand_timeseries_list) > 1)
    rules = sum(1 for _, d in sec.sections.get("[RULES]", []) if d.upper().startswith("RULE"))
    valves: dict[str, int] = {}
    for v in wn.valve_name_list:
        t = str(wn.get_link(v).valve_type).upper()
        valves[t] = valves.get(t, 0) + 1
    return {
        "nudos": len(wn.junction_name_list),
        "embalses": len(wn.reservoir_name_list),
        "tanques": len(wn.tank_name_list),
        "tuberias": len(wn.pipe_name_list),
        "valvulas": len(wn.valve_name_list),
        "valvulas_por_tipo": valves,
        "bombas": len(wn.pump_name_list),
        "patrones": len(wn.pattern_name_list),
        "curvas": len(wn.curve_name_list),
        "controles": lines_of(sec, "[CONTROLS]"),
        "reglas": rules,
        "emisores": emitters,
        "nudos_con_varias_demandas": multiples,
        "fuentes_calidad": len(wn.source_name_list),
        "tramos_con_vertices": sum(1 for e in wn.link_name_list if getattr(wn.get_link(e), "vertices", None)),
    }


def _fidelity(parsed: ParsedModel, options: dict[str, Any], elements: dict[str, Any]) -> dict[str, list[Any]]:
    """What is respected as it is and what is not supported or is adapted (with its effect)."""
    honored: list[str] = []
    unsupported: list[dict[str, str]] = []

    def ns(element: str, detail: str, effect: str) -> None:
        unsupported.append({"elemento": element, "detalle": detail, "efecto": effect})

    honored.append(
        f"Unidades {options['unidades_caudal']} y fórmula {options['formula_nombre']}: la plataforma "
        "convierte todo a SI (l/s, m, mm, mca) sin cambiar el modelo."
    )
    if options["modelo_demanda"] == "PDA":
        honored.append("Demanda dependiente de la presión (PDA) con los parámetros del modelo.")
    else:
        honored.append("Demanda fija (DDA), como indica el modelo.")
    for key, singular, plural in (
        ("controles", "control simple", "controles simples"),
        ("reglas", "regla", "reglas"),
        ("curvas", "curva", "curvas"),
        ("emisores", "emisor (fuga dependiente de la presión)", "emisores (fugas dependientes de la presión)"),
        ("fuentes_calidad", "fuente de calidad", "fuentes de calidad"),
    ):
        if elements[key]:
            honored.append(f"{elements[key]} {singular if elements[key] == 1 else plural}.")
    if elements["valvulas_por_tipo"]:
        types = ", ".join(f"{t} {n}" for t, n in sorted(elements["valvulas_por_tipo"].items()))
        honored.append(f"Válvulas de todos los tipos del modelo: {types}.")
    if elements["valvulas"]:
        honored.append(
            f"Válvulas ({elements['valvulas']}): EPANET no define su longitud ni su rugosidad; "
            "la ficha dirá «Sin datos»."
        )
    if elements["bombas"]:
        honored.append(
            f"Bombas ({elements['bombas']}): EPANET no define su longitud, diámetro ni rugosidad; "
            "la ficha dirá «Sin datos»."
        )
    parameter = options["calidad"]["parametro"]
    if parameter in ("AGE", "CHEMICAL", "TRACE"):
        honored.append(f"Calidad del agua ({parameter}): se simula y se guarda cada hora.")
    if elements["nudos_con_varias_demandas"]:
        honored.append(
            f"{elements['nudos_con_varias_demandas']} nudos con varias categorías de demanda: se simulan todas; "
            "la tabla de nodos guarda la suma."
        )

    for section, lines in parsed.sectioned.ignored.items():
        ns(
            section,
            EPANET_ONLY_SECTIONS.get(section, "Sección que EPANET 2.2/WNTR no reconoce."),
            f"Se ignora ({lines} {'línea' if lines == 1 else 'líneas'} de datos); el resto del modelo se importa.",
        )
    for ap in parsed.set_aside_lines:
        ns(
            f"{ap['seccion']} línea {ap['linea']}",
            f"«{ap['texto']}»: {ap['motivo']}",
            "Se ignora esa línea (opción no soportada por EPANET 2.2/WNTR).",
        )
    for section in DRAWING_ONLY_SECTIONS:
        if lines_of(parsed.sectioned, section):
            ns(
                section,
                "Solo dibujo en EPANET (etiquetas, fondo o etiquetas de clasificación).",
                # E0e: the report listed the sectors read from [TAGS] and then said it was not used
                "Solo se leen los sectores y el tipo de elemento." if section == "[TAGS]" else "No se usa.",
            )
    if lines_of(parsed.sectioned, "[ENERGY]"):
        ns("[ENERGY]", "Precios y eficiencias de energía.", "Se simula, pero Aquality no informa costos de energía.")
    t = options["tiempos"]
    if (t["duracion_s"] or 0) != 24 * 3600:
        ns(
            "Duración",
            f"El modelo pide {t['duracion'] or '0:00'} h.",
            "Aquality simula ventanas móviles de 24 h desde la hora 0 del patrón (resultados horarios).",
        )
    else:
        honored.append("Duración de 24 h.")
    if 0 < (t["paso_hidraulico_s"] or 0) < RESULT_STEP_S:
        honored.append(f"Paso hidráulico de {t['paso_hidraulico']} h (los resultados se guardan cada hora).")
    if (t["paso_hidraulico_s"] or 0) > RESULT_STEP_S:
        ns(
            "Paso hidráulico",
            f"El modelo usa {t['paso_hidraulico']} h.",
            "Se reduce a 1 h para guardar resultados cada hora (como hace EPANET con el paso de reporte).",
        )
    if t["paso_reporte_s"] != RESULT_STEP_S or (t["inicio_reporte_s"] or 0) != 0:
        ns(
            "Reporte",
            f"Paso de reporte {_hours(t['paso_reporte_s'])} h desde {_hours(t['inicio_reporte_s'])} h.",
            "Los resultados se guardan cada hora desde la hora 0; los pasos hidráulicos del modelo se conservan.",
        )
    long_items = [
        n
        for n in list(parsed.wn.node_name_list) + list(parsed.wn.link_name_list)
        if len(n.encode("utf-8")) > MAX_BYTES_ID_EPANET
    ]
    if long_items:
        ns(
            "Identificadores",
            f"{len(long_items)} identificadores pasan de {MAX_BYTES_ID_EPANET} bytes en UTF-8 (p. ej. {long_items[0]}).",
            "EPANET los admite hasta 31 caracteres; la simulación puede fallar: revise la simulación de prueba.",
        )
    if parsed.wntr_notices:
        ns("Avisos de lectura", "; ".join(parsed.wntr_notices[:5]), "Revise que el modelo diga lo esperado.")
    return {"respetado": honored, "no_soportado": unsupported}


# ─── Topological diagnosis and trial simulation ─────────────────────────────


def _diagnosis(parsed: ParsedModel, coordinates: dict[str, Any]) -> dict[str, Any]:
    """Problems aggregated by code (with examples); blocking ones and warnings."""
    wn = parsed.wn
    groups: dict[str, dict[str, Any]] = {}

    def add(code: str, severity: str, message: str, element: str) -> None:
        g = groups.setdefault(code, {"codigo": code, "severidad": severity, "mensaje": message, "total": 0})
        g["total"] += 1
        g.setdefault("ejemplos", [])
        if len(g["ejemplos"]) < EXAMPLES_LIMIT:
            g["ejemplos"].append(element)

    g = nx.Graph()
    g.add_nodes_from(wn.node_name_list)
    for e in wn.link_name_list:
        link = wn.get_link(e)
        g.add_edge(link.start_node_name, link.end_node_name)
    for n in wn.node_name_list:
        if g.degree(n) == 0:
            add("NODO_HUERFANO", "advertencia", "Nodo sin ningún enlace", n)
    sources = set(wn.reservoir_name_list) | set(wn.tank_name_list)
    if not sources:
        add("SIN_FUENTE", "bloqueante", "El modelo no tiene embalses ni tanques", "-")
    for comp in nx.connected_components(g):
        if len(comp) > 1 and not comp & sources and sources:
            add(
                "COMPONENTE_SIN_FUENTE",
                "advertencia",
                "Grupo de nodos sin embalse ni tanque (queda sin agua)",
                f"{len(comp)} nodos: {', '.join(sorted(comp)[:3])}",
            )
    for e in wn.pipe_name_list:
        p = wn.get_link(e)
        if not (p.length > 0):
            add("LONGITUD_NO_POSITIVA", "bloqueante", "Longitud nula o negativa", e)
        if not (p.diameter > 0) or math.isnan(p.diameter):
            add("DIAMETRO_NO_POSITIVO", "bloqueante", "Diámetro nulo o negativo", e)
        if not (p.roughness > 0):
            add("RUGOSIDAD_NO_POSITIVA", "bloqueante", "Rugosidad nula o negativa", e)
    for e in wn.valve_name_list:
        if not (wn.get_link(e).diameter > 0):
            add("VALVULA_SIN_DIAMETRO", "advertencia", "Válvula sin diámetro: quedará «Sin datos»", e)
    zero_elevation = [j for j in wn.junction_name_list if float(wn.get_node(j).elevation) == 0.0]
    if zero_elevation and len(zero_elevation) == len(wn.junction_name_list):
        # F27b: a model without elevations is not "a few nodes without data": the pressures EPANET computes do not
        # match the terrain. It is said once and clearly.
        add(
            "COTA_CERO_EN_TODOS",
            "advertencia",
            f"Los {len(zero_elevation)} nudos tienen cota 0 m: el modelo no trae elevaciones y las presiones "
            "calculadas no corresponden al terreno. Cargue las cotas antes de usar presiones o alertas",
            "todos los nudos",
        )
    else:
        for j in zero_elevation:
            add("COTA_CERO", "advertencia", "Cota igual a 0 m: verificar si falta el dato", j)
    if coordinates["nodos_sin_coordenadas"] and coordinates["estado"] != "sin_coordenadas":
        conn = ids_with_coordinates(parsed.sectioned)
        for n in wn.node_name_list:
            if n not in conn:
                add("NODO_SIN_COORDENADAS", "advertencia", "Nodo sin coordenadas: no se dibujará", n)
    problems = sorted(groups.values(), key=lambda p: (p["severidad"] != "bloqueante", p["codigo"]))
    blocked = sum(1 for p in problems if p["severidad"] == "bloqueante")
    return {
        "problemas": problems,
        "bloqueantes": blocked,
        "advertencias": len(problems) - blocked,
        "componentes": nx.number_connected_components(g),
    }


def trial_simulation(wn: Any) -> dict[str, Any]:
    """
    Simulates with EPANET the longest 48 h the platform uses (moving window).

    This way a model that EPANET stops (e.g. ``UNBALANCED STOP``) or that does not converge at
    some hour is detected before creating the network. The model's times are left as they were.
    """
    from epanet.simulator import MAX_WINDOW_H, SimulationError, adjust_times, run_epanet

    t = wn.options.time
    saved = (t.duration, t.hydraulic_timestep, t.report_timestep, t.report_start)
    start = time.perf_counter()
    not_converged: list[str] = []
    try:
        adjust_times(wn, MAX_WINDOW_H)
        with tempfile.TemporaryDirectory(prefix="aq_prueba_") as d:
            results, not_converged = run_epanet(wn, d)
        ok = results.node["pressure"].shape[0] > 0
        message = f"EPANET resolvió {MAX_WINDOW_H} h del modelo." if ok else "EPANET no devolvió resultados."
        if ok and not_converged:
            message += f" Sin convergencia en: {', '.join(not_converged[:5])} (revise el modelo)."
    except SimulationError as exc:
        ok, message = False, str(exc)
    except Exception as exc:  # noqa: BLE001 - EPANET raises several types; the message is reported
        logger.warning("Simulación de prueba fallida", exc_info=True)
        ok, message = False, f"EPANET no pudo resolver el modelo: {str(exc).splitlines()[0]}"
    finally:
        t.duration, t.hydraulic_timestep, t.report_timestep, t.report_start = saved
    return {
        "ok": ok,
        "mensaje": message,
        "horas": MAX_WINDOW_H,
        "sin_convergencia": not_converged,
        "segundos": round(time.perf_counter() - start, 3),
    }


MAX_NAME_LENGTH = 100  # the one of ``schemas.networks`` (column of the network)


def _full_name(parsed: ParsedModel, file_name: str) -> str:
    title = parsed.sectioned.sections.get("[TITLE]", [])
    if title and title[0][1].strip():
        return title[0][1].strip()
    base = os.path.splitext(os.path.basename(file_name or "red"))[0]
    return base.replace("_", " ").strip() or "Red"


def suggested_name(parsed: ParsedModel, file_name: str) -> str:
    """First line of ``[TITLE]`` or the file name without extension (up to 100 characters)."""
    return _full_name(parsed, file_name)[:MAX_NAME_LENGTH].rstrip()


def name_notice(parsed: ParsedModel, file_name: str) -> dict[str, Any] | None:
    """F27b: if the suggested name was cut, the report says so (it used to be cut without notice)."""
    complete = _full_name(parsed, file_name)
    if len(complete) <= MAX_NAME_LENGTH:
        return None
    return {
        "codigo": "NOMBRE_RECORTADO",
        "severidad": "advertencia",
        "mensaje": (
            f"El nombre del modelo tiene {len(complete)} caracteres y la red admite {MAX_NAME_LENGTH}: "
            "se propone recortado. Revíselo antes de confirmar"
        ),
        "total": 1,
        "ejemplos": [complete[:200]],
    }


def suggests_demo(parsed: ParsedModel) -> bool:
    """Does the model's title say "demostración" (or "demo")? It only proposes the checkbox; the user confirms."""
    title = " ".join(t for _, t in parsed.sectioned.sections.get("[TITLE]", []))
    return bool(DEMO_PATTERN.search(title))


def _no_progress(stage: str, percentage: int, message: str) -> None:
    """Default progress: only the log."""


def build_report(
    content: bytes,
    file_name: str,
    parsed: ParsedModel | None = None,
    progress: Progress | None = None,
) -> dict[str, Any]:
    """Reads the file and builds the full preliminary report (writes nothing).

    ``progress`` receives each stage (reading, coordinates, diagnosis, trial simulation) so the
    asynchronous task can show it; each stage also goes to the log with its duration.
    """
    notify = progress or _no_progress
    start = time.perf_counter()

    def stage(name: str, percentage: int, message: str) -> None:
        logger.info("Informe previo %s: %s (%s %%, %.1f s)", file_name, name, percentage, time.perf_counter() - start)
        notify(name, percentage, message)

    if parsed is None:
        stage("lectura", 5, "Leyendo el archivo (codificación, secciones y modelo)")
        parsed = read_inp(content)
    options = _options(parsed.wn)
    elements = _elements(parsed)
    stage("coordenadas", 20, f"Detectando el sistema de coordenadas de {len(parsed.wn.node_name_list)} nodos")
    coordinates = coordinates_report(parsed)
    stage("diagnostico", 35, "Diagnóstico topológico y sectores")
    diagnosis = _diagnosis(parsed, coordinates)
    clip = name_notice(parsed, file_name)
    if clip:
        diagnosis["problemas"].append(clip)
        diagnosis["advertencias"] += 1
    tags = unquoted_tags_notice(parsed.unquoted_tags)
    if tags:
        diagnosis["problemas"].append(tags)
        diagnosis["advertencias"] += 1
    sectors = sectors_summary(parsed.wn)
    stage("simulacion", 45, "Simulación de prueba con EPANET (la ventana más larga que usa la plataforma)")
    trial = trial_simulation(parsed.wn)
    fidelity = _fidelity(parsed, options, elements)
    fit_for_use = diagnosis["bloqueantes"] == 0 and trial["ok"]
    stage("listo", 100, "Informe previo listo")
    return {
        "archivo": {
            "nombre": file_name,
            "bytes": len(content),
            "sha256": sha256_bytes(content),
            "codificacion": parsed.decoded.encoding,
            "codificacion_detalle": parsed.decoded.detail,
            "lineas": parsed.decoded.text_value.count("\n") + 1,
            "normalizado_utf8": parsed.decoded.encoding != "UTF-8"
            or parsed.decoded.byte_order_mark
            or bool(parsed.sectioned.ignored)
            or bool(parsed.set_aside_lines),
        },
        "nombre_sugerido": suggested_name(parsed, file_name),
        "modelo": options,
        "elementos": elements,
        "coordenadas": coordinates,
        "diagnostico": diagnosis,
        "sectores": sectors,
        "simulacion_prueba": trial,
        "sugerir_demostracion": suggests_demo(parsed),
        "segundos_analisis": round(time.perf_counter() - start, 2),
        "respetado": fidelity["respetado"],
        "no_soportado": fidelity["no_soportado"],
        "apto": fit_for_use,
    }
