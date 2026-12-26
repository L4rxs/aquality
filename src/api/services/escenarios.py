# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Escenarios hidráulicos *what-if* y análisis de cierre (lógica de negocio, F10a).

Antes vivía en ``api/routers/scenarios.py``. El router solo recibe, valida y
responde; aquí quedan las reglas: tipos de modificación permitidos, parámetros
obligatorios por tipo, estados desde los que se puede simular o eliminar, las
consultas de detalle y resumen, y el encolado de las tareas en Celery.

Las reglas incumplidas se lanzan como :class:`ErrorDeDominio` con el mismo
código HTTP, mensaje y ``error_code`` que la API devolvía antes.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errores import ErrorDeDominio
from api.schemas.escenarios import EscenarioCreate, ModificacionCreate

logger = logging.getLogger(__name__)

# Tipos de modificación permitidos (lista blanca, Fase 4)
TIPOS_VALIDOS = [
    "cerrar_valvula",
    "abrir_valvula",
    "cambiar_diametro",
    "cambiar_rugosidad",
    "agregar_demanda",
    "quitar_demanda",
    "cambiar_elevacion",
    "cerrar_bomba",
]

# Parámetro obligatorio de cada tipo y el ejemplo que se muestra si falta
PARAMETRO_OBLIGATORIO: dict[str, tuple[str, dict[str, float]]] = {
    "cambiar_diametro": ("diametro_mm", {"diametro_mm": 300}),
    "cambiar_rugosidad": ("rugosidad", {"rugosidad": 100}),
    "agregar_demanda": ("demanda_ls", {"demanda_ls": 5.0}),
    "cambiar_elevacion": ("elevacion_m", {"elevacion_m": 45.0}),
}

ESTADOS_SIMULABLES = ["borrador", "error"]


def _iso(valor: datetime | None) -> str | None:
    return valor.isoformat() if valor else None


def _f(valor: Any) -> float | None:
    return float(valor) if valor is not None else None


def _no_encontrado(escenario_id: int) -> ErrorDeDominio:
    return ErrorDeDominio(404, f"Escenario con id={escenario_id} no encontrado", error_code="SCENARIO_NOT_FOUND")


def validar_modificaciones(modificaciones: list[ModificacionCreate]) -> None:
    """Tipo en la lista blanca y parámetro obligatorio presente; 400 si no."""
    for mod in modificaciones:
        if mod.tipo not in TIPOS_VALIDOS:
            raise ErrorDeDominio(
                400,
                f"Tipo de modificación inválido: '{mod.tipo}'",
                error_code="SCENARIO_INVALID_MOD_TYPE",
                tipos_validos=TIPOS_VALIDOS,
            )
    for mod in modificaciones:
        obligatorio = PARAMETRO_OBLIGATORIO.get(mod.tipo)
        if obligatorio and obligatorio[0] not in mod.parametros:
            raise ErrorDeDominio(
                400,
                f"Modificación '{mod.tipo}' requiere parámetro '{obligatorio[0]}'",
                error_code="SCENARIO_MISSING_PARAM",
                elemento_id=mod.elemento_id,
                ejemplo=obligatorio[1],
            )


def crear(db: Session, data: EscenarioCreate, usuario: dict[str, Any]) -> dict[str, Any]:
    """Crea el escenario en ``borrador`` con sus modificaciones y devuelve su resumen."""
    fila = db.execute(
        text("SELECT id, code AS codigo FROM networks WHERE code = :cod"),
        {"cod": data.red_codigo},
    ).fetchone()
    if not fila:
        raise ErrorDeDominio(
            404,
            f"Red hidráulica '{data.red_codigo}' no encontrada",
            error_code="SCENARIO_RED_NOT_FOUND",
            sugerencia="Consulta GET /api/v1/redes para ver los códigos válidos",
        )
    validar_modificaciones(data.modificaciones)

    escenario_id, creado_en = db.execute(
        text("""
            INSERT INTO scenarios
                (network_id, name, description, status, created_by, created_at)
            VALUES
                (:mun_id, :nombre, :desc, 'borrador', :usuario_id, NOW())
            RETURNING id, created_at AS creado_en
        """),
        {"mun_id": fila[0], "nombre": data.nombre, "desc": data.descripcion, "usuario_id": usuario["id"]},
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
                "esc_id": escenario_id,
                "tipo": mod.tipo,
                "elem_id": mod.elemento_id,
                "params": json.dumps(mod.parametros),
                "desc_mod": mod.descripcion,
            },
        )
    db.commit()

    logger.info(
        "Escenario creado: id=%d nombre='%s' modificaciones=%d usuario=%s",
        escenario_id,
        data.nombre,
        len(data.modificaciones),
        usuario.get("username"),
    )
    return {
        "id": escenario_id,
        "nombre": data.nombre,
        "descripcion": data.descripcion,
        "red_codigo": data.red_codigo,
        "estado": "borrador",
        "num_modificaciones": len(data.modificaciones),
        "creado_en": creado_en.isoformat() if creado_en else datetime.now().isoformat(),
    }


def listar(db: Session, codigo_red: str, estado: str | None, limite: int) -> list[dict[str, Any]]:
    """Escenarios de la red, el más reciente primero; lista vacía si no hay."""
    consulta = """
        SELECT e.id, e.name AS nombre, e.description AS descripcion, m.code AS codigo, e.status AS estado,
               COUNT(me.id) as num_mods, e.created_at AS creado_en, e.simulated_at AS simulado_en
        FROM scenarios e
        JOIN networks m ON e.network_id = m.id
        LEFT JOIN scenario_changes me ON e.id = me.scenario_id
        WHERE m.code = :codigo
    """
    params: dict[str, Any] = {"codigo": codigo_red, "limite": limite}
    if estado:
        consulta += " AND e.status = :estado"
        params["estado"] = estado
    consulta += """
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
        for r in db.execute(text(consulta), params).fetchall()
    ]


def _parametros(valor: Any) -> dict[str, Any]:
    """Parámetros JSONB de una modificación; {} si no son un objeto válido."""
    if isinstance(valor, str):
        try:
            valor = json.loads(valor)
        except json.JSONDecodeError, TypeError:
            return {}
    return valor if isinstance(valor, dict) else {}


def _resultados(db: Session, escenario_id: int) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Los 50 nodos con peor Δ de presión y el resumen con semáforo."""
    filas = db.execute(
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
        {"id": escenario_id},
    ).fetchall()
    resultados = [
        {
            "nodo_id": r[0],
            "hora": r[1],
            "presion_base_mca": _f(r[2]),
            "presion_modificada_mca": _f(r[3]),
            "delta_presion_mca": _f(r[4]),
            "alerta": r[5],
            # Coordenadas reales del nodo (null si no tiene geometría)
            "lat": _f(r[6]),
            "lon": _f(r[7]),
        }
        for r in filas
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
        {"id": escenario_id},
    ).fetchone()
    resumen = None
    if stats:
        resumen = {
            "total_nodos": stats[0],
            "nodos_mejoran_verde": stats[1],
            "nodos_leve_amarillo": stats[2],
            "nodos_criticos_rojo": stats[3],
            "delta_min_mca": _f(stats[4]),
            "delta_max_mca": _f(stats[5]),
            "delta_promedio_mca": _f(stats[6]),
        }
    return resultados, resumen


def detalle(db: Session, escenario_id: int) -> dict[str, Any]:
    """Escenario con sus modificaciones y, si está completado, resultados y resumen."""
    esc = db.execute(
        text("""
            SELECT e.id, e.name AS nombre, e.description AS descripcion, m.code AS codigo, e.status AS estado,
                   e.created_at AS creado_en, e.simulated_at AS simulado_en, e.result_notes AS notas_resultado
            FROM scenarios e
            JOIN networks m ON e.network_id = m.id
            WHERE e.id = :id
        """),
        {"id": escenario_id},
    ).fetchone()
    if not esc:
        raise _no_encontrado(escenario_id)

    mods = db.execute(
        text("""
            SELECT type AS tipo, element_id AS elemento_id, parameters AS parametros, description AS descripcion
            FROM scenario_changes
            WHERE scenario_id = :id
            ORDER BY id
        """),
        {"id": escenario_id},
    ).fetchall()
    modificaciones = [
        {"tipo": m[0], "elemento_id": m[1], "parametros": _parametros(m[2]), "descripcion": m[3]} for m in mods
    ]

    resultados: list[dict[str, Any]] | None = None
    resumen: dict[str, Any] | None = None
    if esc[4] == "completado":
        resultados, resumen = _resultados(db, escenario_id)

    return {
        "id": esc[0],
        "nombre": esc[1],
        "descripcion": esc[2],
        "red_codigo": esc[3],
        "estado": esc[4],
        "modificaciones": modificaciones,
        "resultados": resultados,
        "resumen_resultados": resumen,
        "notas_resultado": esc[7],
        "creado_en": _iso(esc[5]),
        "simulado_en": _iso(esc[6]),
    }


def tuberias_para_cierre(
    db: Session, red_id: int, geometria: bool = False, ids: list[str] | None = None
) -> dict[str, Any]:
    """Tuberías activas de la red (sin límite), en GeoJSON, para /watermain.

    F24b (pendiente de F24a): por defecto **sin geometría**. El selector solo
    necesita los atributos y el mapa dibuja la red con teselas
    (``mvt_red_tuberias?todas=1``), así que /watermain ya no descarga la geometría
    de toda la red. La geometría viaja solo con ``geometria=True`` y, si se
    dan ``ids``, solo de esas tuberías (la elegida y las que cierra el análisis).
    """
    if not db.execute(text("SELECT 1 FROM networks WHERE id = :id"), {"id": red_id}).first():
        raise ErrorDeDominio(404, f"La red {red_id} no existe")
    columna_geom = "ST_AsGeoJSON(geom)::json" if geometria else "NULL::json"
    filtro_ids = "AND id = ANY(:ids)" if ids else ""
    filas = (
        db.execute(
            text(f"""
        SELECT id, start_node AS nodo_inicio, end_node AS nodo_fin, diameter_mm AS diametro_mm, length_m AS longitud_m, material,
               {columna_geom} AS geometria
          FROM pipes
         WHERE network_id = :red AND is_active AND COALESCE(type, 'pipe') = 'pipe' {filtro_ids}
         ORDER BY id
    """),
            {"red": red_id, "ids": ids or []},
        )
        .mappings()
        .all()
    )
    return {
        "type": "FeatureCollection",
        "count": len(filas),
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
            for f in filas
        ],
    }


def encolar_cierre(db: Session, red_id: int, tuberia_id: str, usuario: dict[str, Any]) -> dict[str, Any]:
    """Valida la tubería y encola el análisis de cierre en ``simulacion_interactiva``."""
    red = db.execute(text("SELECT id, code AS codigo FROM networks WHERE id = :id"), {"id": red_id}).first()
    if not red:
        raise ErrorDeDominio(404, f"La red {red_id} no existe")
    tubo = db.execute(
        text("""
        SELECT COALESCE(type, 'pipe') FROM pipes
         WHERE network_id = :red AND id = :tub AND is_active
    """),
        {"red": red_id, "tub": tuberia_id},
    ).first()
    if not tubo:
        raise ErrorDeDominio(404, f"La tubería '{tuberia_id}' no existe en la red {red[1]}")
    if tubo[0] != "pipe":
        raise ErrorDeDominio(400, f"'{tuberia_id}' no es una tubería ({tubo[0]})")

    from core.tareas import encolar

    try:
        task_id = encolar(
            db,
            "api.tasks.scenarios.analizar_cierre",
            tipo="cierre",
            referencia_id=red_id,
            red_id=red_id,
            kwargs={"red_id": red_id, "tuberia_id": tuberia_id, "usuario_id": usuario.get("id")},
        )
    except Exception as exc:
        logger.error("No se pudo encolar el análisis de cierre: %s", exc)
        raise ErrorDeDominio(503, "No se pudo encolar el análisis (cola no disponible)") from exc
    logger.info(
        "Cierre encolado: red=%s tubería=%s task_id=%s usuario=%s", red[1], tuberia_id, task_id, usuario.get("username")
    )
    return {"task_id": task_id, "estado": "encolado", "red_id": red_id, "tuberia_id": tuberia_id}


def encolar_simulacion(db: Session, escenario_id: int, usuario: dict[str, Any]) -> str:
    """Pasa el escenario a ``simulando`` y encola la simulación; devuelve el ``task_id``.

    Solo desde ``borrador`` o ``error``. Si el encolado falla, el escenario
    vuelve a ``borrador`` y se responde 503.
    """
    esc = db.execute(
        text("""
            SELECT e.id, e.status AS estado, e.network_id AS red_id, m.code AS codigo
            FROM scenarios e
            JOIN networks m ON e.network_id = m.id
            WHERE e.id = :id
        """),
        {"id": escenario_id},
    ).fetchone()
    if not esc:
        raise _no_encontrado(escenario_id)
    if esc[1] not in ESTADOS_SIMULABLES:
        raise ErrorDeDominio(
            400,
            f"Escenario en estado '{esc[1]}', solo se puede simular desde 'borrador' o 'error'",
            error_code="SCENARIO_INVALID_STATE",
            estado_actual=esc[1],
            estados_permitidos=ESTADOS_SIMULABLES,
        )

    db.execute(text("UPDATE scenarios SET status = 'simulando' WHERE id = :id"), {"id": escenario_id})
    db.commit()
    try:
        from core.tareas import encolar

        # F3: registro en async_tasks antes de enviar; la cola la decide task_routes
        task_id = encolar(
            db,
            "api.tasks.scenarios.run_scenario_simulation",
            tipo="escenario",
            referencia_id=escenario_id,
            red_id=esc[2],
            kwargs={
                "escenario_id": escenario_id,
                "red_id": esc[2],
                "red_codigo": esc[3],
                "usuario_id": usuario["id"],
            },
        )
    except Exception as exc:
        db.execute(text("UPDATE scenarios SET status = 'borrador' WHERE id = :id"), {"id": escenario_id})
        db.commit()
        logger.error("Error encolando tarea de simulación para escenario %d: %s", escenario_id, exc)
        raise ErrorDeDominio(503, "No se pudo encolar la simulación", error_code="SCENARIO_TASK_ERROR") from exc

    logger.info(
        "Simulación encolada en Celery: escenario_id=%d task_id=%s red=%s usuario=%s",
        escenario_id,
        task_id,
        esc[3],
        usuario.get("username"),
    )
    return task_id


def eliminar(db: Session, escenario_id: int, usuario: dict[str, Any]) -> None:
    """Elimina el escenario (las modificaciones y resultados caen por CASCADE); no si está simulando."""
    esc = db.execute(text("SELECT id, status AS estado FROM scenarios WHERE id = :id"), {"id": escenario_id}).fetchone()
    if not esc:
        raise _no_encontrado(escenario_id)
    if esc[1] == "simulando":
        raise ErrorDeDominio(
            400,
            "No se puede eliminar un escenario mientras se está simulando",
            error_code="SCENARIO_SIMULATING",
            sugerencia="Espere a que finalice la simulación o reporte el error",
        )
    db.execute(text("DELETE FROM scenarios WHERE id = :id"), {"id": escenario_id})
    db.commit()
    logger.info("Escenario eliminado: id=%d usuario=%s", escenario_id, usuario.get("username"))
