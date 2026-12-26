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
    "cambiar_diametro": ("diametro_mm", {"diametro_mm": 300}),
    "cambiar_rugosidad": ("rugosidad", {"rugosidad": 100}),
    "agregar_demanda": ("demanda_ls", {"demanda_ls": 5.0}),
    "cambiar_elevacion": ("elevacion_m", {"elevacion_m": 45.0}),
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
        if mod.tipo not in VALID_TYPES:
            raise DomainError(
                400,
                f"Tipo de modificación inválido: '{mod.tipo}'",
                error_code="SCENARIO_INVALID_MOD_TYPE",
                tipos_validos=VALID_TYPES,
            )
    for mod in changes:
        required = REQUIRED_PARAMETER.get(mod.tipo)
        if required and required[0] not in mod.parametros:
            raise DomainError(
                400,
                f"Modificación '{mod.tipo}' requiere parámetro '{required[0]}'",
                error_code="SCENARIO_MISSING_PARAM",
                elemento_id=mod.elemento_id,
                ejemplo=required[1],
            )


def create(db: Session, data: ScenarioCreate, user: dict[str, Any]) -> dict[str, Any]:
    """Creates the scenario as ``borrador`` with its modifications and returns its summary."""
    row = db.execute(
        text("SELECT id, code AS codigo FROM networks WHERE code = :cod"),
        {"cod": data.red_codigo},
    ).fetchone()
    if not row:
        raise DomainError(
            404,
            f"Red hidráulica '{data.red_codigo}' no encontrada",
            error_code="SCENARIO_RED_NOT_FOUND",
            sugerencia="Consulta GET /api/v1/redes para ver los códigos válidos",
        )
    validate_changes(data.modificaciones)

    scenario_id, created_at = db.execute(
        text("""
            INSERT INTO scenarios
                (network_id, name, description, status, created_by, created_at)
            VALUES
                (:mun_id, :nombre, :desc, 'borrador', :usuario_id, NOW())
            RETURNING id, created_at AS creado_en
        """),
        {"mun_id": row[0], "nombre": data.nombre, "desc": data.descripcion, "usuario_id": user["id"]},
    ).one()

    for mod in data.modificaciones:
        db.execute(
            text("""
                INSERT INTO scenario_changes
                    (scenario_id, type, element_id, parameters, description, created_at)
                VALUES
                    (:esc_id, :tipo, :elem_id, CAST(:params AS jsonb), :desc_mod, NOW())
            """),
            {
                "esc_id": scenario_id,
                "tipo": mod.tipo,
                "elem_id": mod.elemento_id,
                "params": json.dumps(mod.parametros),
                "desc_mod": mod.descripcion,
            },
        )
    db.commit()

    logger.info(
        "Escenario creado: id=%d nombre='%s' modificaciones=%d usuario=%s",
        scenario_id,
        data.nombre,
        len(data.modificaciones),
        user.get("username"),
    )
    return {
        "id": scenario_id,
        "nombre": data.nombre,
        "descripcion": data.descripcion,
        "red_codigo": data.red_codigo,
        "estado": "borrador",
        "num_modificaciones": len(data.modificaciones),
        "creado_en": created_at.isoformat() if created_at else datetime.now().isoformat(),
    }


def list_items(db: Session, network_code: str, status: str | None, limit: int) -> list[dict[str, Any]]:
    """Scenarios of the network, most recent first; empty list if there are none."""
    query = """
        SELECT e.id, e.name AS nombre, e.description AS descripcion, m.code AS codigo, e.status AS estado,
               COUNT(me.id) as num_mods, e.created_at AS creado_en, e.simulated_at AS simulado_en
        FROM scenarios e
        JOIN networks m ON e.network_id = m.id
        LEFT JOIN scenario_changes me ON e.id = me.scenario_id
        WHERE m.code = :codigo
    """
    params: dict[str, Any] = {"codigo": network_code, "limite": limit}
    if status:
        query += " AND e.status = :estado"
        params["estado"] = status
    query += """
        GROUP BY e.id, e.name, e.description, m.code, e.status,
                 e.created_at, e.simulated_at
        ORDER BY e.created_at DESC
        LIMIT :limite
    """
    return [
        {
            "id": r[0],
            "nombre": r[1],
            "descripcion": r[2],
            "red_codigo": r[3],
            "estado": r[4],
            "num_modificaciones": r[5],
            "creado_en": _iso(r[6]),
            "simulado_en": _iso(r[7]),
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
    """The 50 nodes with the worst pressure Δ and the summary with its traffic light."""
    rows = db.execute(
        text("""
            SELECT r.node_id AS nodo_id, r.simulation_hour AS hora_simulacion, r.base_pressure_mwc AS presion_base_mca,
                   r.modified_pressure_mwc AS presion_modificada_mca, r.pressure_delta_mwc AS presion_delta_mca,
                   r.raised_alert AS alerta_generada,
                   ST_Y(n.geom) AS lat, ST_X(n.geom) AS lon
            FROM scenario_results r
            JOIN scenarios e ON e.id = r.scenario_id
            LEFT JOIN nodes n ON n.network_id = e.network_id AND n.id = r.node_id
            WHERE r.scenario_id = :id
            ORDER BY r.pressure_delta_mwc ASC
            LIMIT 50
        """),
        {"id": scenario_id},
    ).fetchall()
    results = [
        {
            "nodo_id": r[0],
            "hora": r[1],
            "presion_base_mca": _f(r[2]),
            "presion_modificada_mca": _f(r[3]),
            "delta_presion_mca": _f(r[4]),
            "alerta": r[5],
            # Real coordinates of the node (null if it has no geometry)
            "lat": _f(r[6]),
            "lon": _f(r[7]),
        }
        for r in rows
    ]
    stats = db.execute(
        text("""
            SELECT
                COUNT(DISTINCT node_id) as total_nodos,
                COUNT(DISTINCT node_id) FILTER (WHERE pressure_delta_mwc > 0) as nodos_mejoran,
                COUNT(DISTINCT node_id) FILTER (WHERE pressure_delta_mwc <= 0) -
                    COUNT(DISTINCT node_id) FILTER (WHERE raised_alert) as nodos_leve,
                -- Crítico = caída de CAIDA_CRITICA_OPERACION (auditoria_reglas), marcada al simular
                COUNT(DISTINCT node_id) FILTER (WHERE raised_alert) as nodos_criticos,
                MIN(pressure_delta_mwc) as delta_min,
                MAX(pressure_delta_mwc) as delta_max,
                ROUND(AVG(pressure_delta_mwc)::numeric, 2) as delta_promedio
            FROM scenario_results
            WHERE scenario_id = :id
        """),
        {"id": scenario_id},
    ).fetchone()
    summary = None
    if stats:
        summary = {
            "total_nodos": stats[0],
            "nodos_mejoran_verde": stats[1],
            "nodos_leve_amarillo": stats[2],
            "nodos_criticos_rojo": stats[3],
            "delta_min_mca": _f(stats[4]),
            "delta_max_mca": _f(stats[5]),
            "delta_promedio_mca": _f(stats[6]),
        }
    return results, summary


def detail(db: Session, scenario_id: int) -> dict[str, Any]:
    """Scenario with its modifications and, if completed, its results and summary."""
    scenario = db.execute(
        text("""
            SELECT e.id, e.name AS nombre, e.description AS descripcion, m.code AS codigo, e.status AS estado,
                   e.created_at AS creado_en, e.simulated_at AS simulado_en, e.result_notes AS notas_resultado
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
            SELECT type AS tipo, element_id AS elemento_id, parameters AS parametros, description AS descripcion
            FROM scenario_changes
            WHERE scenario_id = :id
            ORDER BY id
        """),
        {"id": scenario_id},
    ).fetchall()
    changes = [{"tipo": m[0], "elemento_id": m[1], "parametros": _parameters(m[2]), "descripcion": m[3]} for m in mods]

    results: list[dict[str, Any]] | None = None
    summary: dict[str, Any] | None = None
    if scenario[4] == "completado":
        results, summary = _results(db, scenario_id)

    return {
        "id": scenario[0],
        "nombre": scenario[1],
        "descripcion": scenario[2],
        "red_codigo": scenario[3],
        "estado": scenario[4],
        "modificaciones": changes,
        "resultados": results,
        "resumen_resultados": summary,
        "notas_resultado": scenario[7],
        "creado_en": _iso(scenario[5]),
        "simulado_en": _iso(scenario[6]),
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
        SELECT id, start_node AS nodo_inicio, end_node AS nodo_fin, diameter_mm AS diametro_mm, length_m AS longitud_m, material,
               {geom_column} AS geometria
          FROM pipes
         WHERE network_id = :red AND is_active AND COALESCE(type, 'pipe') = 'pipe' {ids_filter}
         ORDER BY id
    """),
            {"red": network_id, "ids": ids or []},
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
                "geometry": f["geometria"],
                "properties": {
                    "id": f["id"],
                    "nodo_inicio_id": f["nodo_inicio"],
                    "nodo_fin_id": f["nodo_fin"],
                    "diametro_mm": _f(f["diametro_mm"]),
                    "longitud_m": _f(f["longitud_m"]),
                    "material": f["material"],
                },
            }
            for f in rows
        ],
    }


def enqueue_shutdown(db: Session, network_id: int, pipe_id: str, user: dict[str, Any]) -> dict[str, Any]:
    """Validates the pipe and enqueues the shutdown analysis in the interactive queue."""
    network = db.execute(text("SELECT id, code AS codigo FROM networks WHERE id = :id"), {"id": network_id}).first()
    if not network:
        raise DomainError(404, f"La red {network_id} no existe")
    pipe = db.execute(
        text("""
        SELECT COALESCE(type, 'pipe') FROM pipes
         WHERE network_id = :red AND id = :tub AND is_active
    """),
        {"red": network_id, "tub": pipe_id},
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
    return {"task_id": task_id, "estado": "encolado", "red_id": network_id, "tuberia_id": pipe_id}


def enqueue_simulation(db: Session, scenario_id: int, user: dict[str, Any]) -> str:
    """Moves the scenario to ``simulando`` and enqueues the simulation; returns the ``task_id``.

    Only from ``borrador`` or ``error``. If enqueueing fails, the scenario goes back to
    ``borrador`` and the answer is 503.
    """
    scenario = db.execute(
        text("""
            SELECT e.id, e.status AS estado, e.network_id AS red_id, m.code AS codigo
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
    scenario = db.execute(
        text("SELECT id, status AS estado FROM scenarios WHERE id = :id"), {"id": scenario_id}
    ).fetchone()
    if not scenario:
        raise _not_found(scenario_id)
    if scenario[1] == "simulando":
        raise DomainError(
            400,
            "No se puede eliminar un escenario mientras se está simulando",
            error_code="SCENARIO_SIMULATING",
            sugerencia="Espere a que finalice la simulación o reporte el error",
        )
    db.execute(text("DELETE FROM scenarios WHERE id = :id"), {"id": scenario_id})
    db.commit()
    logger.info("Escenario eliminado: id=%d usuario=%s", scenario_id, user.get("username"))
