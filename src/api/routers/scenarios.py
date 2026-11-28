# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Fase 4A: Módulo de Escenarios Hidráulicos What-If
Endpoints para crear, listar, simular y eliminar escenarios hipotéticos.

Un escenario permite preguntar "¿qué pasa si..." al modelo hidráulico:
- Cerrar una válvula
- Cambiar diámetro de tubería
- Aumentar demanda en un sector
- Quitar una bomba

Endpoints:
    POST   /api/v1/escenarios              → Crear escenario (borrador)
    GET    /api/v1/escenarios              → Listar escenarios
    GET    /api/v1/escenarios/{id}         → Detalle con modificaciones y resultados
    POST   /api/v1/escenarios/{id}/simular → Disparar simulación comparativa
    DELETE /api/v1/escenarios/{id}         → Eliminar escenario (solo admin)

Roles:
    - Crear/Simular: admin, ingeniero
    - Listar/Detalle: admin, gerencia, ingeniero
    - Eliminar: admin

Fecha: 2026-05
Versión: 1.0.0
"""

import json
import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Router principal
# ---------------------------------------------------------------------------

router = APIRouter(
    prefix="/escenarios",
    tags=["Escenarios"],
)

# ---------------------------------------------------------------------------
# Tipos de modificación permitidos (WHITELIST — Fase 4 Constraints §8)
# ---------------------------------------------------------------------------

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

# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------


class ModificacionCreate(BaseModel):
    """Una modificación individual dentro del escenario."""

    tipo: str = Field(
        ...,
        description=(
            "Tipo: cerrar_valvula, abrir_valvula, cambiar_diametro, "
            "cambiar_rugosidad, agregar_demanda, quitar_demanda, "
            "cambiar_elevacion, cerrar_bomba"
        ),
    )
    elemento_id: str = Field(..., description="ID del elemento (nodo, tubería, válvula o bomba en EPANET)")
    parametros: dict[str, Any] = Field(
        default_factory=dict,
        description="Parámetros específicos según tipo (ej: {diametro_mm: 300})",
    )
    descripcion: str | None = Field(None, max_length=500, description="Descripción legible de la modificación")


class EscenarioCreate(BaseModel):
    """Payload para crear un nuevo escenario."""

    nombre: str = Field(..., min_length=3, max_length=200, description="Nombre del escenario")
    descripcion: str | None = Field(None, max_length=1000)
    municipio_codigo: str = Field("cerete", description="Código del municipio")
    modificaciones: list[ModificacionCreate] = Field(
        ..., min_length=1, description="Lista de modificaciones (mínimo 1)"
    )


class EscenarioResponse(BaseModel):
    """Respuesta al crear/listar escenarios."""

    id: int
    nombre: str
    descripcion: str | None = None
    municipio_codigo: str
    estado: str
    num_modificaciones: int
    creado_en: str
    simulado_en: str | None = None


class ModificacionResponse(BaseModel):
    """Detalle de una modificación."""

    tipo: str
    elemento_id: str
    parametros: dict[str, Any]
    descripcion: str | None = None


class EscenarioDetalleResponse(BaseModel):
    """Detalle completo de un escenario con resultados."""

    id: int
    nombre: str
    descripcion: str | None = None
    municipio_codigo: str
    estado: str
    modificaciones: list[ModificacionResponse]
    resultados: list[dict[str, Any]] | None = None
    resumen_resultados: dict[str, Any] | None = None
    notas_resultado: str | None = None
    creado_en: str
    simulado_en: str | None = None


# ═══════════════════════════════════════════════════════════════════════════
# POST / — Crear escenario
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "/",
    response_class=JSONResponse,
    status_code=201,
    summary="Crear escenario hipotético what-if",
    response_description="Escenario creado en estado 'borrador'",
)
def crear_escenario(
    data: EscenarioCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
):
    """
    Crear un nuevo escenario hipotético.

    El escenario se crea en estado **borrador**. Para simularlo,
    llamar `POST /api/v1/escenarios/{id}/simular`.

    **Tipos de modificación soportados (8):**
    - `cerrar_valvula`: Cerrar una válvula — `{}`
    - `abrir_valvula`: Abrir una válvula — `{}`
    - `cambiar_diametro`: Cambiar diámetro tubería — `{diametro_mm: 300}`
    - `cambiar_rugosidad`: Cambiar rugosidad — `{rugosidad: 100}`
    - `agregar_demanda`: Agregar consumo a nodo — `{demanda_ls: 5.0}`
    - `quitar_demanda`: Poner demanda en 0 — `{}`
    - `cambiar_elevacion`: Cambiar elevación nodo — `{elevacion_m: 45.0}`
    - `cerrar_bomba`: Apagar una bomba — `{}`

    **Roles requeridos:** `admin`, `ingeniero`
    """
    # ------------------------------------------------------------------
    # 1. Validar municipio existe
    # ------------------------------------------------------------------
    mun_row = db.execute(
        text("SELECT id, codigo FROM municipios WHERE codigo = :cod"),
        {"cod": data.municipio_codigo},
    ).fetchone()

    if not mun_row:
        raise HTTPException(
            status_code=404,
            detail={
                "detail": f"Red hidráulica '{data.municipio_codigo}' no encontrada",
                "error_code": "SCENARIO_MUNICIPIO_NOT_FOUND",
                "sugerencia": "Consulta GET /api/v1/municipios para ver los códigos válidos",
            },
        )

    municipio_id = mun_row[0]

    # ------------------------------------------------------------------
    # 2. Validar tipos de modificación (whitelist)
    # ------------------------------------------------------------------
    for mod in data.modificaciones:
        if mod.tipo not in TIPOS_VALIDOS:
            raise HTTPException(
                status_code=400,
                detail={
                    "detail": f"Tipo de modificación inválido: '{mod.tipo}'",
                    "error_code": "SCENARIO_INVALID_MOD_TYPE",
                    "tipos_validos": TIPOS_VALIDOS,
                },
            )

    # ------------------------------------------------------------------
    # 3. Validar parámetros según tipo
    # ------------------------------------------------------------------
    _validar_parametros_por_tipo(data.modificaciones)

    # ------------------------------------------------------------------
    # 4. Insertar escenario (header)
    # ------------------------------------------------------------------
    result = db.execute(
        text("""
            INSERT INTO escenarios
                (municipio_id, nombre, descripcion, estado, creado_por, creado_en)
            VALUES
                (:mun_id, :nombre, :desc, 'borrador', :usuario_id, NOW())
            RETURNING id, creado_en
        """),
        {
            "mun_id": municipio_id,
            "nombre": data.nombre,
            "desc": data.descripcion,
            "usuario_id": current_user["id"],
        },
    ).one()

    escenario_id = result[0]
    creado_en = result[1]

    # ------------------------------------------------------------------
    # 5. Insertar modificaciones (detalle)
    # ------------------------------------------------------------------
    for mod in data.modificaciones:
        db.execute(
            text("""
                INSERT INTO modificaciones_escenario
                    (escenario_id, tipo, elemento_id, parametros, descripcion, creada_en)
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
        current_user.get("username"),
    )

    return JSONResponse(
        status_code=201,
        content={
            "id": escenario_id,
            "nombre": data.nombre,
            "descripcion": data.descripcion,
            "municipio_codigo": data.municipio_codigo,
            "estado": "borrador",
            "num_modificaciones": len(data.modificaciones),
            "creado_en": creado_en.isoformat() if creado_en else datetime.now().isoformat(),
        },
    )


# ═══════════════════════════════════════════════════════════════════════════
# GET / — Listar escenarios
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/",
    summary="Listar escenarios existentes",
)
def listar_escenarios(
    municipio_codigo: str = Query(default="cerete", min_length=2, max_length=50),
    estado: str | None = Query(default=None, description="Filtrar: borrador, simulando, completado, error"),
    limite: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
):
    """
    Listar escenarios existentes para un municipio.

    **Filtros opcionales:**
    - `estado`: 'borrador', 'simulando', 'completado', 'error'
    - `municipio_codigo`: código del municipio (default: cerete)

    **Roles requeridos:** `admin`, `gerencia`, `ingeniero`
    """
    # Verificar tabla existe
    tabla_existe = db.execute(
        text("""
            SELECT EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = 'escenarios'
            )
        """)
    ).scalar()

    if not tabla_existe:
        return []

    query_base = """
        SELECT e.id, e.nombre, e.descripcion, m.codigo, e.estado,
               COUNT(me.id) as num_mods, e.creado_en, e.simulado_en
        FROM escenarios e
        JOIN municipios m ON e.municipio_id = m.id
        LEFT JOIN modificaciones_escenario me ON e.id = me.escenario_id
        WHERE m.codigo = :codigo
    """

    params: dict[str, Any] = {"codigo": municipio_codigo}

    if estado:
        query_base += " AND e.estado = :estado"
        params["estado"] = estado

    query_base += """
        GROUP BY e.id, e.nombre, e.descripcion, m.codigo, e.estado,
                 e.creado_en, e.simulado_en
        ORDER BY e.creado_en DESC
        LIMIT :limite
    """
    params["limite"] = limite

    rows = db.execute(text(query_base), params).fetchall()

    escenarios = []
    for row in rows:
        escenarios.append(
            {
                "id": row[0],
                "nombre": row[1],
                "descripcion": row[2],
                "municipio_codigo": row[3],
                "estado": row[4],
                "num_modificaciones": row[5],
                "creado_en": row[6].isoformat() if row[6] else None,
                "simulado_en": row[7].isoformat() if row[7] else None,
            }
        )

    logger.info(
        "Escenarios listados: municipio=%s total=%d usuario=%s",
        municipio_codigo,
        len(escenarios),
        current_user.get("username"),
    )

    return escenarios


# ═══════════════════════════════════════════════════════════════════════════
# GET /{id} — Detalle de escenario
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/{escenario_id}",
    summary="Detalle completo de un escenario",
)
def obtener_escenario(
    escenario_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
):
    """
    Detalle completo de un escenario: modificaciones, resultados (si simulado)
    y resumen estadístico con semáforo de colores.

    **Semáforo de delta presión:**
    - 🟢 `delta > 0` → Mejora presión
    - 🟡 `-5 < delta ≤ 0` → Leve degradación
    - 🔴 `delta ≤ -5` → Caída crítica

    **Roles requeridos:** `admin`, `gerencia`, `ingeniero`
    """
    # Header del escenario
    esc = db.execute(
        text("""
            SELECT e.id, e.nombre, e.descripcion, m.codigo, e.estado,
                   e.creado_en, e.simulado_en, e.notas_resultado
            FROM escenarios e
            JOIN municipios m ON e.municipio_id = m.id
            WHERE e.id = :id
        """),
        {"id": escenario_id},
    ).fetchone()

    if not esc:
        raise HTTPException(
            status_code=404,
            detail={
                "detail": f"Escenario con id={escenario_id} no encontrado",
                "error_code": "SCENARIO_NOT_FOUND",
            },
        )

    # Modificaciones
    mods = db.execute(
        text("""
            SELECT tipo, elemento_id, parametros, descripcion
            FROM modificaciones_escenario
            WHERE escenario_id = :id
            ORDER BY id
        """),
        {"id": escenario_id},
    ).fetchall()

    modificaciones = []
    for mod in mods:
        params = mod[2]
        if isinstance(params, str):
            try:
                params = json.loads(params)
            except (json.JSONDecodeError, TypeError):
                params = {}
        elif not isinstance(params, dict):
            params = {}

        modificaciones.append(
            {
                "tipo": mod[0],
                "elemento_id": mod[1],
                "parametros": params,
                "descripcion": mod[3],
            }
        )

    # Resultados (si estado = completado)
    resultados = None
    resumen = None

    if esc[4] == "completado":
        # Top 50 resultados ordenados por delta (peores primero)
        res_rows = db.execute(
            text("""
                SELECT r.nodo_id, r.hora_simulacion, r.presion_base_mca,
                       r.presion_modificada_mca, r.presion_delta_mca, r.alerta_generada,
                       ST_Y(n.geom) AS lat, ST_X(n.geom) AS lon
                FROM resultados_escenario r
                JOIN escenarios e ON e.id = r.escenario_id
                LEFT JOIN nodos n ON n.municipio_id = e.municipio_id AND n.id = r.nodo_id
                WHERE r.escenario_id = :id
                ORDER BY r.presion_delta_mca ASC
                LIMIT 50
            """),
            {"id": escenario_id},
        ).fetchall()

        resultados = [
            {
                "nodo_id": r[0],
                "hora": r[1],
                "presion_base_mca": float(r[2]) if r[2] is not None else None,
                "presion_modificada_mca": float(r[3]) if r[3] is not None else None,
                "delta_presion_mca": float(r[4]) if r[4] is not None else None,
                "alerta": r[5],
                # Coordenadas reales del nodo (null si no tiene geometría)
                "lat": float(r[6]) if r[6] is not None else None,
                "lon": float(r[7]) if r[7] is not None else None,
            }
            for r in res_rows
        ]

        # Resumen estadístico (hora pico = 8)
        stats = db.execute(
            text("""
                SELECT
                    COUNT(DISTINCT nodo_id) as total_nodos,
                    COUNT(DISTINCT nodo_id) FILTER (WHERE presion_delta_mca > 0) as nodos_mejoran,
                    COUNT(DISTINCT nodo_id) FILTER (WHERE presion_delta_mca <= 0) -
                        COUNT(DISTINCT nodo_id) FILTER (WHERE alerta_generada) as nodos_leve,
                    -- Crítico = caída de CAIDA_CRITICA_OPERACION (audit_rules), marcada al simular
                    COUNT(DISTINCT nodo_id) FILTER (WHERE alerta_generada) as nodos_criticos,
                    MIN(presion_delta_mca) as delta_min,
                    MAX(presion_delta_mca) as delta_max,
                    ROUND(AVG(presion_delta_mca)::numeric, 2) as delta_promedio
                FROM resultados_escenario
                WHERE escenario_id = :id
            """),
            {"id": escenario_id},
        ).fetchone()

        if stats:
            resumen = {
                "total_nodos": stats[0],
                "nodos_mejoran_verde": stats[1],
                "nodos_leve_amarillo": stats[2],
                "nodos_criticos_rojo": stats[3],
                "delta_min_mca": float(stats[4]) if stats[4] is not None else None,
                "delta_max_mca": float(stats[5]) if stats[5] is not None else None,
                "delta_promedio_mca": float(stats[6]) if stats[6] is not None else None,
            }

    logger.info(
        "Detalle escenario consultado: id=%d estado=%s usuario=%s",
        escenario_id,
        esc[4],
        current_user.get("username"),
    )

    return {
        "id": esc[0],
        "nombre": esc[1],
        "descripcion": esc[2],
        "municipio_codigo": esc[3],
        "estado": esc[4],
        "modificaciones": modificaciones,
        "resultados": resultados,
        "resumen_resultados": resumen,
        "notas_resultado": esc[7],
        "creado_en": esc[5].isoformat() if esc[5] else None,
        "simulado_en": esc[6].isoformat() if esc[6] else None,
    }


# ═══════════════════════════════════════════════════════════════════════════
# F4: Analizar un cierre (/watermain) — todo en el backend con WNTR
# ═══════════════════════════════════════════════════════════════════════════


class CierreRequest(BaseModel):
    """Tubería a cerrar en una red (``red_id`` es el id de la tabla municipios)."""

    red_id: int = Field(..., ge=1, description="Id de la red")
    tuberia_id: str = Field(..., min_length=1, max_length=50, description="Id EPANET de la tubería")


@router.get(
    "/cierre/tuberias",
    summary="Tuberías de una red para analizar un cierre (todas, sin límite)",
)
def tuberias_para_cierre(
    red_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero", "operador", "gerencia"])),
):
    """
    Todas las tuberías activas de la red, con su geometría, para el selector y
    el mapa de /watermain. Sin límite de filas: el selector de antes pedía
    `/red/tuberias` con `limit=1000` y en v9 (1583 tuberías) faltaban tramos.
    """
    if not db.execute(text("SELECT 1 FROM municipios WHERE id = :id"), {"id": red_id}).first():
        raise HTTPException(status_code=404, detail=f"La red {red_id} no existe")
    filas = (
        db.execute(
            text("""
        SELECT id, nodo_inicio, nodo_fin, diametro_mm, longitud_m, material,
               ST_AsGeoJSON(geom)::json AS geometria
          FROM tuberias
         WHERE municipio_id = :red AND activo AND COALESCE(tipo, 'pipe') = 'pipe'
         ORDER BY id
    """),
            {"red": red_id},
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
                    "diametro_mm": float(f["diametro_mm"]) if f["diametro_mm"] is not None else None,
                    "longitud_m": float(f["longitud_m"]) if f["longitud_m"] is not None else None,
                    "material": f["material"],
                },
            }
            for f in filas
        ],
    }


@router.post(
    "/cierre",
    status_code=202,
    summary="Analizar el cierre de una tubería (asíncrono)",
    response_description="Tarea encolada en simulacion_interactiva; sondear GET /tareas/{task_id}",
)
def analizar_cierre(
    data: CierreRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero", "operador"])),
):
    """
    Encola el análisis de cierre sobre el modelo activo **completo** de la red:
    busca las válvulas de aislamiento en la topología real (networkx), simula
    la red base y con el cierre (WNTR) y devuelve, en el resultado de la
    tarea, todos los nodos con su presión base, su presión con el cierre y su
    Δ, además de qué se cerró en realidad. Si el modelo no tiene válvulas que
    aíslen el tramo, el resultado lo dice y se cierra solo la tubería.
    """
    red = db.execute(text("SELECT id, codigo FROM municipios WHERE id = :id"), {"id": data.red_id}).first()
    if not red:
        raise HTTPException(status_code=404, detail=f"La red {data.red_id} no existe")
    tubo = db.execute(
        text("""
        SELECT COALESCE(tipo, 'pipe') FROM tuberias
         WHERE municipio_id = :red AND id = :tub AND activo
    """),
        {"red": data.red_id, "tub": data.tuberia_id},
    ).first()
    if not tubo:
        raise HTTPException(status_code=404, detail=f"La tubería '{data.tuberia_id}' no existe en la red {red[1]}")
    if tubo[0] != "pipe":
        raise HTTPException(status_code=400, detail=f"'{data.tuberia_id}' no es una tubería ({tubo[0]})")

    from core.tareas import encolar

    try:
        task_id = encolar(
            db,
            "api.tasks.scenarios.analizar_cierre",
            tipo="cierre",
            referencia_id=data.red_id,
            municipio_id=data.red_id,
            kwargs={"red_id": data.red_id, "tuberia_id": data.tuberia_id, "usuario_id": current_user.get("id")},
        )
    except Exception as exc:
        logger.error("No se pudo encolar el análisis de cierre: %s", exc)
        raise HTTPException(status_code=503, detail="No se pudo encolar el análisis (cola no disponible)") from exc
    logger.info(
        "Cierre encolado: red=%s tubería=%s task_id=%s usuario=%s",
        red[1],
        data.tuberia_id,
        task_id,
        current_user.get("username"),
    )
    return {"task_id": task_id, "estado": "encolado", "red_id": data.red_id, "tuberia_id": data.tuberia_id}


# ═══════════════════════════════════════════════════════════════════════════
# POST /{id}/simular — Disparar simulación
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "/{escenario_id}/simular",
    status_code=202,
    summary="Disparar simulación comparativa what-if",
    response_description="Simulación encolada en background",
)
def simular_escenario(
    escenario_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
):
    """
    Disparar simulación del escenario en background.

    El sistema usará Celery para lanzar el job pesado.

    ⚠️ v7.5: Endpoint migrado a asíncrono. Use GET /tareas/{task_id} para polling.
    3. Aplica todas las modificaciones a la copia
    4. Simula AMBOS modelos con WNTR (EpanetSimulator)
    5. Calcula delta presión por nodo por hora
    6. Guarda resultados con semáforo de colores

    **Solo funciona si el escenario está en estado 'borrador' o 'error'.**

    **Roles requeridos:** `admin`, `ingeniero`
    """
    # Verificar escenario existe y está en estado válido
    esc = db.execute(
        text("""
            SELECT e.id, e.estado, e.municipio_id, m.codigo
            FROM escenarios e
            JOIN municipios m ON e.municipio_id = m.id
            WHERE e.id = :id
        """),
        {"id": escenario_id},
    ).fetchone()

    if not esc:
        raise HTTPException(
            status_code=404,
            detail={
                "detail": f"Escenario con id={escenario_id} no encontrado",
                "error_code": "SCENARIO_NOT_FOUND",
            },
        )

    if esc[1] not in ("borrador", "error"):
        raise HTTPException(
            status_code=400,
            detail={
                "detail": f"Escenario en estado '{esc[1]}', solo se puede simular desde 'borrador' o 'error'",
                "error_code": "SCENARIO_INVALID_STATE",
                "estado_actual": esc[1],
                "estados_permitidos": ["borrador", "error"],
            },
        )

    # Actualizar estado a 'simulando'
    db.execute(
        text("UPDATE escenarios SET estado = 'simulando' WHERE id = :id"),
        {"id": escenario_id},
    )
    db.commit()

    # Disparar tarea en Celery
    try:
        from core.tareas import encolar

        # F3: registro en tareas_async antes de enviar; la cola la decide task_routes
        task_id = encolar(
            db,
            "api.tasks.scenarios.run_scenario_simulation",
            tipo="escenario",
            referencia_id=escenario_id,
            municipio_id=esc[2],
            kwargs={
                "escenario_id": escenario_id,
                "municipio_id": esc[2],
                "municipio_codigo": esc[3],
                "usuario_id": current_user["id"],
            },
        )

        logger.info(
            "Simulación encolada en Celery: escenario_id=%d task_id=%s municipio=%s usuario=%s",
            escenario_id,
            task_id,
            esc[3],
            current_user.get("username"),
        )
    except Exception as e:
        # Revertir estado si falla el encolado
        db.execute(
            text("UPDATE escenarios SET estado = 'borrador' WHERE id = :id"),
            {"id": escenario_id},
        )
        db.commit()
        logger.error(
            "Error encolando tarea de simulación para escenario %d: %s",
            escenario_id,
            str(e),
        )
        raise HTTPException(
            status_code=503,
            detail={"detail": "No se pudo encolar la simulación", "error_code": "SCENARIO_TASK_ERROR"},
        ) from e

    return JSONResponse(
        status_code=202,
        headers={"X-Async-Migration": "7.5"},
        content={
            "mensaje": "Simulación iniciada en background",
            "escenario_id": escenario_id,
            "estado": "simulando",
            "task_id": task_id,
            "status_url": f"/api/v1/tareas/{task_id}",
            "estimated_seconds": 900,
            "proximo_paso": f"Consultar GET /api/v1/tareas/{task_id} en ~2-5 minutos",
        },
    )


# ═══════════════════════════════════════════════════════════════════════════
# DELETE /{id} — Eliminar escenario
# ═══════════════════════════════════════════════════════════════════════════


@router.delete(
    "/{escenario_id}",
    status_code=204,
    summary="Eliminar escenario y datos asociados",
    response_description="Escenario eliminado",
)
def eliminar_escenario(
    escenario_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin"])),
):
    """
    Eliminar un escenario y todos sus datos asociados.

    Las modificaciones y resultados se eliminan automáticamente
    por ON DELETE CASCADE.

    **No se puede eliminar un escenario en estado 'simulando'.**

    **Roles requeridos:** `admin`
    """
    # Verificar existe
    esc = db.execute(
        text("SELECT id, estado FROM escenarios WHERE id = :id"),
        {"id": escenario_id},
    ).fetchone()

    if not esc:
        raise HTTPException(
            status_code=404,
            detail={
                "detail": f"Escenario con id={escenario_id} no encontrado",
                "error_code": "SCENARIO_NOT_FOUND",
            },
        )

    if esc[1] == "simulando":
        raise HTTPException(
            status_code=400,
            detail={
                "detail": "No se puede eliminar un escenario mientras se está simulando",
                "error_code": "SCENARIO_SIMULATING",
                "sugerencia": "Espere a que finalice la simulación o reporte el error",
            },
        )

    # Eliminar (CASCADE borra modificaciones y resultados)
    db.execute(
        text("DELETE FROM escenarios WHERE id = :id"),
        {"id": escenario_id},
    )
    db.commit()

    logger.info(
        "Escenario eliminado: id=%d usuario=%s",
        escenario_id,
        current_user.get("username"),
    )

    return None


# ---------------------------------------------------------------------------
# Funciones auxiliares
# ---------------------------------------------------------------------------


def _validar_parametros_por_tipo(modificaciones: list[ModificacionCreate]) -> None:
    """
    Valida que cada modificación tenga los parámetros requeridos según su tipo.
    Lanza HTTPException 400 si hay inconsistencias.
    """
    for mod in modificaciones:
        tipo = mod.tipo
        params = mod.parametros

        if tipo == "cambiar_diametro" and "diametro_mm" not in params:
            raise HTTPException(
                status_code=400,
                detail={
                    "detail": f"Modificación '{tipo}' requiere parámetro 'diametro_mm'",
                    "error_code": "SCENARIO_MISSING_PARAM",
                    "elemento_id": mod.elemento_id,
                    "ejemplo": {"diametro_mm": 300},
                },
            )
        elif tipo == "cambiar_rugosidad" and "rugosidad" not in params:
            raise HTTPException(
                status_code=400,
                detail={
                    "detail": f"Modificación '{tipo}' requiere parámetro 'rugosidad'",
                    "error_code": "SCENARIO_MISSING_PARAM",
                    "elemento_id": mod.elemento_id,
                    "ejemplo": {"rugosidad": 100},
                },
            )
        elif tipo == "agregar_demanda" and "demanda_ls" not in params:
            raise HTTPException(
                status_code=400,
                detail={
                    "detail": f"Modificación '{tipo}' requiere parámetro 'demanda_ls'",
                    "error_code": "SCENARIO_MISSING_PARAM",
                    "elemento_id": mod.elemento_id,
                    "ejemplo": {"demanda_ls": 5.0},
                },
            )
        elif tipo == "cambiar_elevacion" and "elevacion_m" not in params:
            raise HTTPException(
                status_code=400,
                detail={
                    "detail": f"Modificación '{tipo}' requiere parámetro 'elevacion_m'",
                    "error_code": "SCENARIO_MISSING_PARAM",
                    "elemento_id": mod.elemento_id,
                    "ejemplo": {"elevacion_m": 45.0},
                },
            )
