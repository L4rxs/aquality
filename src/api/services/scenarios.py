# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""What-if hydraulic scenarios and shutdown analysis (business logic, F10a).

It used to live in the scenarios router. The router only receives, validates and answers;
here are the rules: allowed modification types, required parameters per type, statuses from
which a scenario can be simulated or deleted, the detail and summary queries, and enqueueing
the Celery tasks.

Broken rules are raised as :class:`DomainError` with the same HTTP code, message and
``error_code`` the API returned before.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.core.stored_json import to_api, to_stored
from api.schemas.scenarios import ScenarioChangeCreate, ScenarioCreate

logger = logging.getLogger(__name__)

# Allowed modification types (whitelist, phase 4)
VALID_TYPES = [
    "cerrar_valvula",
    "abrir_valvula",
    "cambiar_diametro",
    "cambiar_rugosidad",
    "agregar_demanda",
    "quitar_demanda",
    "cambiar_elevacion",
    "cerrar_bomba",
]

# Required parameter of each type and the example shown if it is missing
REQUIRED_PARAMETER: dict[str, tuple[str, dict[str, float]]] = {
    "cambiar_diametro": ("diameter_mm", {"diameter_mm": 300}),
    "cambiar_rugosidad": ("roughness", {"roughness": 100}),
    "agregar_demanda": ("demand_ls", {"demand_ls": 5.0}),
    "cambiar_elevacion": ("elevation_m", {"elevation_m": 45.0}),
}

SIMULATABLE_STATUSES = ["borrador", "error"]


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _f(value: Any) -> float | None:
    return float(value) if value is not None else None


def _not_found(scenario_id: int) -> DomainError:
    return DomainError(404, f"Escenario con id={scenario_id} no encontrado", error_code="SCENARIO_NOT_FOUND")


def validate_changes(changes: list[ScenarioChangeCreate]) -> None:
    """Type in the whitelist and required parameter present; 400 otherwise."""
    for mod in changes:
        if mod.type not in VALID_TYPES:
            raise DomainError(
                400,
                f"Tipo de modificación inválido: '{mod.type}'",
                error_code="SCENARIO_INVALID_MOD_TYPE",
                valid_types=VALID_TYPES,
            )
    for mod in changes:
        required = REQUIRED_PARAMETER.get(mod.type)
        if required and required[0] not in mod.parameters:
            raise DomainError(
                400,
                f"Modificación '{mod.type}' requiere parámetro '{required[0]}'",
                error_code="SCENARIO_MISSING_PARAM",
                element_id=mod.element_id,
                example=required[1],
            )


def create(db: Session, data: ScenarioCreate, user: dict[str, Any]) -> dict[str, Any]:
    """Creates the scenario as ``borrador`` with its modifications and returns its summary."""
    row = db.execute(
        text("SELECT id, code FROM networks WHERE code = :cod"),
        {"cod": data.network_code},
    ).fetchone()
    if not row:
        raise DomainError(
            404,
            f"Red hidráulica '{data.network_code}' no encontrada",
            error_code="SCENARIO_RED_NOT_FOUND",
            suggestion="Consulta GET /api/v1/networks para ver los códigos válidos",
        )
    validate_changes(data.changes)

    scenario_id, created_at = db.execute(
        text("""
            INSERT INTO scenarios
                (network_id, name, description, status, created_by, created_at)
            VALUES
                (:mun_id, :name, :desc, 'borrador', :user_id, NOW())
            RETURNING id, created_at
        """),
        {"mun_id": row[0], "name": data.name, "desc": data.description, "user_id": user["id"]},
    ).one()

    for mod in data.changes:
        db.execute(
            text("""
                INSERT INTO scenario_changes
                    (scenario_id, type, element_id, parameters, description, created_at)
                VALUES
                    (:esc_id, :type, :elem_id, CAST(:params AS jsonb), :desc_mod, NOW())
            """),
            {
                "esc_id": scenario_id,
                "type": mod.type,
                "elem_id": mod.element_id,
                "params": json.dumps(to_stored(mod.parameters)),
                "desc_mod": mod.description,
            },
        )
    db.commit()

    logger.info(
        "Escenario creado: id=%d nombre='%s' modificaciones=%d usuario=%s",
        scenario_id,
        data.name,
        len(data.changes),
        user.get("username"),
    )
    return {
        "id": scenario_id,
        "name": data.name,
        "description": data.description,
        "network_code": data.network_code,
        "status": "borrador",
        "change_count": len(data.changes),
        "created_at": created_at.isoformat() if created_at else datetime.now().isoformat(),
    }


def list_items(db: Session, network_code: str, status: str | None, limit: int) -> list[dict[str, Any]]:
    """Scenarios of the network, most recent first; empty list if there are none."""
    query = """
        SELECT e.id, e.name, e.description, m.code, e.status,
               COUNT(me.id) as num_mods, e.created_at, e.simulated_at
        FROM scenarios e
        JOIN networks m ON e.network_id = m.id
        LEFT JOIN scenario_changes me ON e.id = me.scenario_id
        WHERE m.code = :code
    """
    params: dict[str, Any] = {"code": network_code, "limit": limit}
    if status:
        query += " AND e.status = :status"
        params["status"] = status
    query += """
        GROUP BY e.id, e.name, e.description, m.code, e.status,
                 e.created_at, e.simulated_at
        ORDER BY e.created_at DESC
        LIMIT :limit
    """
    return [
        {
            "id": r[0],
            "name": r[1],
            "description": r[2],
            "network_code": r[3],
            "status": r[4],
            "change_count": r[5],
            "created_at": _iso(r[6]),
            "simulated_at": _iso(r[7]),
        }
        for r in db.execute(text(query), params).fetchall()
    ]


def _parameters(value: Any) -> dict[str, Any]:
    """JSONB parameters of a modification; {} if they are not a valid object."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError, TypeError:
            return {}
    return value if isinstance(value, dict) else {}


def _results(db: Session, scenario_id: int) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """
    The 50 nodes with the worst pressure Δ, each one at its worst hour, and the summary with its
    traffic light. There is one row per node and hour: without choosing the hour, the 50 rows were
    the same two or three nodes repeated.
    """
    rows = db.execute(
        text("""
            SELECT r.node_id, r.simulation_hour, r.base_pressure_mwc,
                   r.modified_pressure_mwc, r.pressure_delta_mwc,
                   r.raised_alert,
                   ST_Y(n.geom) AS lat, ST_X(n.geom) AS lon,
                   n.type, n.elevation, n.base_demand
            FROM (
                SELECT DISTINCT ON (node_id) *
                FROM scenario_results
                WHERE scenario_id = :id
                -- An hour without any source has no pressure (NULL) and is worse than any drop
                ORDER BY node_id, (pressure_delta_mwc IS NULL AND raised_alert) DESC, pressure_delta_mwc ASC,
                         simulation_hour ASC
            ) r
            JOIN scenarios e ON e.id = r.scenario_id
            LEFT JOIN nodes n ON n.network_id = e.network_id AND n.id = r.node_id
            ORDER BY (r.pressure_delta_mwc IS NULL AND r.raised_alert) DESC, r.pressure_delta_mwc ASC, r.node_id
            LIMIT 50
        """),
        {"id": scenario_id},
    ).fetchall()
    results = [
        {
            "node_id": r[0],
            "hour": r[1],
            "base_pressure_mwc": _f(r[2]),
            "modified_pressure_mwc": _f(r[3]),
            "pressure_delta_mwc": _f(r[4]),
            "alert": r[5],
            # Real coordinates of the node (null if it has no geometry)
            "lat": _f(r[6]),
            "lon": _f(r[7]),
            # Data of the node in the network, null if missing: the map never makes them up
            "node_type": r[8],
            "elevation": _f(r[9]),
            "base_demand": _f(r[10]),
        }
        for r in rows
    ]
    stats = db.execute(
        text("""
            -- Each node counts once, so the three groups add up to the total. A node that rises at
            -- some hours and drops at others does not "improve".
            SELECT
                COUNT(*) as total_nodes,
                COUNT(*) FILTER (WHERE NOT critical AND min_delta >= 0 AND max_delta > 0) as improved_nodes,
                COUNT(*) FILTER (WHERE NOT critical AND NOT COALESCE(min_delta >= 0 AND max_delta > 0, FALSE)) as mild_nodes,
                -- Crítico = caída de CAIDA_CRITICA_OPERACION (audit_rules), marcada al simular
                COUNT(*) FILTER (WHERE critical) as critical_nodes,
                MIN(min_delta) as min_delta,
                MAX(max_delta) as max_delta,
                ROUND((SUM(sum_delta) / NULLIF(SUM(hours), 0))::numeric, 2) as mean_delta
            FROM (
                SELECT node_id, COALESCE(BOOL_OR(raised_alert), FALSE) AS critical,
                       MIN(pressure_delta_mwc) AS min_delta, MAX(pressure_delta_mwc) AS max_delta,
                       SUM(pressure_delta_mwc) AS sum_delta, COUNT(pressure_delta_mwc) AS hours
                FROM scenario_results
                WHERE scenario_id = :id
                GROUP BY node_id
            ) n
        """),
        {"id": scenario_id},
    ).fetchone()
    summary = None
    if stats:
        summary = {
            "total_nodes": stats[0],
            "improved_nodes_green": stats[1],
            "mild_nodes_yellow": stats[2],
            "critical_nodes_red": stats[3],
            "min_delta_mwc": _f(stats[4]),
            "max_delta_mwc": _f(stats[5]),
            "mean_delta_mwc": _f(stats[6]),
        }
    return results, summary


def detail(db: Session, scenario_id: int) -> dict[str, Any]:
    """Scenario with its modifications and, if completed, its results and summary."""
    scenario = db.execute(
        text("""
            SELECT e.id, e.name, e.description, m.code, e.status,
                   e.created_at, e.simulated_at, e.result_notes
            FROM scenarios e
            JOIN networks m ON e.network_id = m.id
            WHERE e.id = :id
        """),
        {"id": scenario_id},
    ).fetchone()
    if not scenario:
        raise _not_found(scenario_id)

    mods = db.execute(
        text("""
            SELECT type, element_id, parameters, description
            FROM scenario_changes
            WHERE scenario_id = :id
            ORDER BY id
        """),
        {"id": scenario_id},
    ).fetchall()
    changes = [
        {"type": m[0], "element_id": m[1], "parameters": to_api(_parameters(m[2])), "description": m[3]} for m in mods
    ]

    results: list[dict[str, Any]] | None = None
    summary: dict[str, Any] | None = None
    if scenario[4] == "completado":
        results, summary = _results(db, scenario_id)

    return {
        "id": scenario[0],
        "name": scenario[1],
        "description": scenario[2],
        "network_code": scenario[3],
        "status": scenario[4],
        "changes": changes,
        "results": results,
        "results_summary": summary,
        "result_notes": scenario[7],
        "created_at": _iso(scenario[5]),
        "simulated_at": _iso(scenario[6]),
    }


def pipes_for_shutdown(
    db: Session, network_id: int, geometry: bool = False, ids: list[str] | None = None
) -> dict[str, Any]:
    """Active pipes of the network (no limit), in GeoJSON, for /watermain.

    F24b (pending from F24a): **without geometry** by default. The selector only needs the
    attributes and the map draws the network with tiles, so /watermain no longer downloads the
    geometry of the whole network. The geometry only travels when it is asked for and, if ``ids``
    are given, only for those pipes (the chosen one and those the analysis closes).
    """
    if not db.execute(text("SELECT 1 FROM networks WHERE id = :id"), {"id": network_id}).first():
        raise DomainError(404, f"La red {network_id} no existe")
    geom_column = "ST_AsGeoJSON(geom)::json" if geometry else "NULL::json"
    ids_filter = "AND id = ANY(:ids)" if ids else ""
    rows = (
        db.execute(
            text(f"""
        SELECT id, start_node, end_node, diameter_mm, length_m, material,
               {geom_column} AS geometry
          FROM pipes
         WHERE network_id = :network AND is_active AND COALESCE(type, 'pipe') = 'pipe' {ids_filter}
         ORDER BY id
    """),
            {"network": network_id, "ids": ids or []},
        )
        .mappings()
        .all()
    )
    return {
        "type": "FeatureCollection",
        "count": len(rows),
        "features": [
            {
                "type": "Feature",
                "geometry": f["geometry"],
                "properties": {
                    "id": f["id"],
                    "start_node_id": f["start_node"],
                    "end_node_id": f["end_node"],
                    "diameter_mm": _f(f["diameter_mm"]),
                    "length_m": _f(f["length_m"]),
                    "material": f["material"],
                },
            }
            for f in rows
        ],
    }


def enqueue_shutdown(db: Session, network_id: int, pipe_id: str, user: dict[str, Any]) -> dict[str, Any]:
    """Validates the pipe and enqueues the shutdown analysis in the interactive queue."""
    network = db.execute(text("SELECT id, code FROM networks WHERE id = :id"), {"id": network_id}).first()
    if not network:
        raise DomainError(404, f"La red {network_id} no existe")
    pipe = db.execute(
        text("""
        SELECT COALESCE(type, 'pipe') FROM pipes
         WHERE network_id = :network AND id = :tub AND is_active
    """),
        {"network": network_id, "tub": pipe_id},
    ).first()
    if not pipe:
        raise DomainError(404, f"La tubería '{pipe_id}' no existe en la red {network[1]}")
    if pipe[0] != "pipe":
        raise DomainError(400, f"'{pipe_id}' no es una tubería ({pipe[0]})")

    from core.tracked_task import enqueue

    try:
        task_id = enqueue(
            db,
            "api.tasks.scenarios.analyze_shutdown",
            kind="cierre",
            reference_id=network_id,
            network_id=network_id,
            kwargs={"network_id": network_id, "pipe_id": pipe_id, "user_id": user.get("id")},
        )
    except Exception as exc:
        logger.error("No se pudo encolar el análisis de cierre: %s", exc)
        raise DomainError(503, "No se pudo encolar el análisis (cola no disponible)") from exc
    logger.info(
        "Cierre encolado: red=%s tubería=%s task_id=%s usuario=%s", network[1], pipe_id, task_id, user.get("username")
    )
    return {"task_id": task_id, "status": "encolado", "network_id": network_id, "pipe_id": pipe_id}


def enqueue_simulation(db: Session, scenario_id: int, user: dict[str, Any]) -> str:
    """Moves the scenario to ``simulando`` and enqueues the simulation; returns the ``task_id``.

    Only from ``borrador`` or ``error``. If enqueueing fails, the scenario goes back to
    ``borrador`` and the answer is 503.
    """
    scenario = db.execute(
        text("""
            SELECT e.id, e.status, e.network_id, m.code
            FROM scenarios e
            JOIN networks m ON e.network_id = m.id
            WHERE e.id = :id
        """),
        {"id": scenario_id},
    ).fetchone()
    if not scenario:
        raise _not_found(scenario_id)
    if scenario[1] not in SIMULATABLE_STATUSES:
        raise DomainError(
            400,
            f"Escenario en estado '{scenario[1]}', solo se puede simular desde 'borrador' o 'error'",
            error_code="SCENARIO_INVALID_STATE",
            estado_actual=scenario[1],
            estados_permitidos=SIMULATABLE_STATUSES,
        )

    db.execute(text("UPDATE scenarios SET status = 'simulando' WHERE id = :id"), {"id": scenario_id})
    db.commit()
    try:
        from core.tracked_task import enqueue

        # F3: recorded in async_tasks before sending; task_routes decides the queue
        task_id = enqueue(
            db,
            "api.tasks.scenarios.run_scenario_simulation",
            kind="escenario",
            reference_id=scenario_id,
            network_id=scenario[2],
            kwargs={
                "scenario_id": scenario_id,
                "network_id": scenario[2],
                "network_code": scenario[3],
                "user_id": user["id"],
            },
        )
    except Exception as exc:
        db.execute(text("UPDATE scenarios SET status = 'borrador' WHERE id = :id"), {"id": scenario_id})
        db.commit()
        logger.error("Error encolando tarea de simulación para escenario %d: %s", scenario_id, exc)
        raise DomainError(503, "No se pudo encolar la simulación", error_code="SCENARIO_TASK_ERROR") from exc

    logger.info(
        "Simulación encolada en Celery: escenario_id=%d task_id=%s red=%s usuario=%s",
        scenario_id,
        task_id,
        scenario[3],
        user.get("username"),
    )
    return task_id


def remove(db: Session, scenario_id: int, user: dict[str, Any]) -> None:
    """Deletes the scenario (modifications and results go by CASCADE); not while it is simulating."""
    scenario = db.execute(text("SELECT id, status FROM scenarios WHERE id = :id"), {"id": scenario_id}).fetchone()
    if not scenario:
        raise _not_found(scenario_id)
    if scenario[1] == "simulando":
        raise DomainError(
            400,
            "No se puede eliminar un escenario mientras se está simulando",
            error_code="SCENARIO_SIMULATING",
            suggestion="Espere a que finalice la simulación o reporte el error",
        )
    db.execute(text("DELETE FROM scenarios WHERE id = :id"), {"id": scenario_id})
    db.commit()
    logger.info("Escenario eliminado: id=%d usuario=%s", scenario_id, user.get("username"))
