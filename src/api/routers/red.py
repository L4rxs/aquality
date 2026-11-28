# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Módulo: Red Hidráulica (Nodos y Tuberías)
Fecha: 2025-01-15
Versión: 2.0.0

Descripción:
  Endpoints públicos para consultar la red hidráulica en formato GeoJSON.
  Retorna nodos y tuberías con geometría PostGIS para mapas interactivos.

  Estos endpoints son PÚBLICOS (sin autenticación) por diseño:
  - Permiten visualizar mapas sin login (dashboard público, GeoServer futuro)
  - Los datos son de solo lectura (no exponen info sensible)
  - La seguridad se aplica en endpoints de escritura (Fase 2C)

  Formato GeoJSON: FeatureCollection (RFC 7946)
  Sistema coordenadas: EPSG:4326 (longitud, latitud WGS84)
"""

import hashlib
import logging
from pathlib import Path
from typing import Any

import wntr
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.services.estado_presion import estado_presion_red
from api.services.normativo import ServicioNormativo

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/red", tags=["Red Hidráulica"])


def _num(v):
    """NUMERIC → float conservando 0.0 (antes `if v` convertía 0 en None)."""
    return float(v) if v is not None else None


@router.get("/nodos", response_model=dict)
def get_nodos(
    municipio_id: int | None = Query(None, description="Filtrar por municipio ID"),
    niveles: str | None = Query(None, description="Filtrar por nivel de confianza, separado por comas (0,1,2,3)"),
    limit: int = Query(100, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "operador", "ingeniero", "gerencia"])),
):
    """
    Nodos activos en GeoJSON, con su **confianza hidráulica** (Semana 2):

    - `nivel` 0–3 y `nivel_confianza` (topologia, simulado,
      calibrado_facturacion, validado_campo). `confianza_calculada=false` si
      aún no se evaluó (se informa como N0, sin evidencia evaluada).
    - `presion_min_estimada` / `presion_max_estimada`: banda Monte Carlo
      p05–p95 en `hora_referencia` (supuestos en GET /red/confianza/resumen).
    - `ultima_validacion` y `delta_mca` de la última medición de campo.
    """
    query_base = """
        SELECT
            n.id, n.municipio_id, n.tipo, n.elevacion, n.demanda_base,
            ST_X(ST_Centroid(n.geom)) as longitud,
            ST_Y(ST_Centroid(n.geom)) as latitud,
            ST_AsGeoJSON(n.geom)::json as geometry,
            m.nombre as municipio,
            c.nivel, c.nivel_confianza, c.presion_min_estimada, c.presion_max_estimada,
            c.presion_referencia, c.hora_referencia, c.ultima_validacion, c.delta_mca,
            c.actualizado_en AS confianza_actualizada
        FROM nodos n
        LEFT JOIN municipios m ON n.municipio_id = m.id
        LEFT JOIN confianza_nodo c ON c.municipio_id = n.municipio_id AND c.nodo_id = n.id
        WHERE n.activo = true
    """

    params: dict[str, Any] = {"limit": limit, "offset": offset}

    if municipio_id:
        query_base += " AND n.municipio_id = :mid"
        params["mid"] = municipio_id

    if niveles:
        try:
            lista = sorted({int(x) for x in niveles.split(",") if x.strip()})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="niveles debe ser una lista de enteros 0-3") from exc
        if any(n < 0 or n > 3 for n in lista):
            raise HTTPException(status_code=400, detail="niveles debe estar entre 0 y 3")
        query_base += " AND COALESCE(c.nivel, 0) = ANY(:niveles)"
        params["niveles"] = lista

    query_base += " ORDER BY n.id LIMIT :limit OFFSET :offset"

    rows = db.execute(text(query_base), params).fetchall()

    features = []
    for row in rows:
        calculada = row.nivel is not None
        features.append(
            {
                "type": "Feature",
                "geometry": row.geometry if row.geometry else None,
                "properties": {
                    "id": row.id,
                    "municipio_id": row.municipio_id,
                    "tipo": row.tipo,
                    "elevacion": _num(row.elevacion),
                    "demanda_base": _num(row.demanda_base),
                    "longitud": _num(row.longitud),
                    "latitud": _num(row.latitud),
                    "municipio": row.municipio,
                    "nivel": int(row.nivel) if calculada else 0,
                    "nivel_confianza": row.nivel_confianza if calculada else "topologia",
                    "confianza_calculada": calculada,
                    "presion_min_estimada": _num(row.presion_min_estimada),
                    "presion_max_estimada": _num(row.presion_max_estimada),
                    "presion_referencia": _num(row.presion_referencia),
                    "hora_referencia": row.hora_referencia,
                    "ultima_validacion": row.ultima_validacion.isoformat() if row.ultima_validacion else None,
                    "delta_mca": _num(row.delta_mca),
                },
            }
        )

    return {"type": "FeatureCollection", "features": features, "count": len(features)}


@router.get("/confianza/resumen", response_model=dict)
def get_resumen_confianza(
    municipio_id: int = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "operador", "ingeniero", "gerencia"])),
):
    """Conteo y % de nodos por nivel N0–N3 y supuestos de la banda de incertidumbre."""
    from api.services.confianza import resumen_niveles

    if not db.execute(text("SELECT 1 FROM municipios WHERE id = :m"), {"m": municipio_id}).fetchone():
        raise HTTPException(status_code=404, detail="Red hidráulica no encontrada")
    return resumen_niveles(db, municipio_id)


@router.post("/confianza/recalcular", status_code=202, response_model=dict)
def post_recalcular_confianza(
    municipio_id: int = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
):
    """Niveles inmediatos (SQL) y banda Monte Carlo encolada en simulacion_batch."""
    from api.services.confianza import recalcular_niveles
    from core.celery_app import celery_app

    if not db.execute(text("SELECT 1 FROM municipios WHERE id = :m"), {"m": municipio_id}).fetchone():
        raise HTTPException(status_code=404, detail="Red hidráulica no encontrada")
    conteo = recalcular_niveles(db, municipio_id)
    task = celery_app.send_task(
        "api.tasks.confianza_tasks.recalcular_confianza_task",
        args=[municipio_id],
    )
    return {"municipio_id": municipio_id, "conteo": conteo, "banda_task_id": task.id}


@router.get("/umbrales-presion", response_model=dict)
def umbrales_presion(
    red_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero", "operador"])),
):
    """
    Umbrales de presión de la red, de `audit_rules` (F5): mínima del Art. 61
    según la población y máxima estática del Art. 62. El mapa los usa para
    colorear los nodos; sin regla (`valor` null) no se marca ninguno.

    F6: también los de validación de campo (`validacion`: |medido − simulado|
    que se marca ▲ y ■ en /campo y en la capa de confianza).
    """
    if not db.execute(text("SELECT 1 FROM municipios WHERE id = :id"), {"id": red_id}).first():
        raise HTTPException(status_code=404, detail="Red no encontrada")
    normativo = ServicioNormativo(db)
    return {"red_id": red_id, **normativo.umbrales_presion_red(red_id), "validacion": normativo.umbrales_validacion()}


@router.get("/estado-presion", response_model=dict)
def estado_presion(
    red_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero", "operador"])),
):
    """
    Estado de presión de la red según la última simulación (paso 0 de F9): las
    alertas agrupadas vigentes de F5 con su conteo y sus nodos, y los umbrales
    de `audit_rules`. Es la única fuente del panel de `/mapa`, del contador de
    la barra superior y de los ■/▲ de presión en el mapa.
    """
    if not db.execute(text("SELECT 1 FROM municipios WHERE id = :id"), {"id": red_id}).first():
        raise HTTPException(status_code=404, detail="Red no encontrada")
    return estado_presion_red(db, red_id)


@router.get("/nodos/{nodo_id}/serie", response_model=dict)
def get_serie_nodo(
    nodo_id: str,
    municipio_id: int = Query(..., description="Municipio (los IDs de nodo se repiten entre redes)"),
    horas: int = Query(24, ge=1, le=168),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "operador", "ingeniero", "gerencia"])),
):
    """
    Serie horaria REAL de presión y demanda simuladas del nodo (resultados_simulacion),
    últimas `horas` horas hasta la simulación más reciente. Lista vacía si no hay
    simulaciones; nunca se rellenan huecos con valores estimados.
    """
    existe = db.execute(
        text("""
        SELECT 1 FROM nodos WHERE municipio_id = :m AND id = :n
    """),
        {"m": municipio_id, "n": nodo_id},
    ).fetchone()
    if not existe:
        raise HTTPException(status_code=404, detail=f"Nodo '{nodo_id}' no existe en el municipio {municipio_id}")

    rows = db.execute(
        text("""
        WITH ult AS (
            SELECT MAX(timestamp) AS t FROM resultados_simulacion
            WHERE municipio_id = :m AND nodo_id = :n
        )
        SELECT r.timestamp, r.presion, r.demanda
        FROM resultados_simulacion r, ult
        WHERE r.municipio_id = :m AND r.nodo_id = :n
          AND ult.t IS NOT NULL
          AND r.timestamp > ult.t - make_interval(hours => :h)
        ORDER BY r.timestamp
    """),
        {"m": municipio_id, "n": nodo_id, "h": horas},
    ).fetchall()

    return {
        "nodo_id": nodo_id,
        "municipio_id": municipio_id,
        "fuente": "resultados_simulacion",
        "puntos": [
            {
                "timestamp": r.timestamp.isoformat(),
                "presion_mca": float(r.presion) if r.presion is not None else None,
                "demanda_lps": float(r.demanda) if r.demanda is not None else None,
            }
            for r in rows
        ],
    }


@router.get("/nodos/{nodo_id}", response_model=dict)
def get_nodo_detalle(
    nodo_id: str,
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "operador", "ingeniero", "gerencia"])),
):
    """
    Detalle de un nodo específico con última presión simulada conocida.

    Args:
        nodo_id: ID único del nodo.
        db: Sesión de base de datos.

    Returns:
        dict: Detalle del nodo con geometría y última presión.

    Raises:
        HTTPException: 404 si el nodo no existe o está inactivo.
    """
    row = db.execute(
        text("""
        SELECT
            n.id, n.tipo, n.elevacion, n.demanda_base,
            ST_AsGeoJSON(n.geom)::json as geometry,
            m.nombre as municipio,
            rs.presion as ultima_presion,
            rs.timestamp as ultima_lectura
        FROM nodos n
        LEFT JOIN municipios m ON n.municipio_id = m.id
        LEFT JOIN LATERAL (
            SELECT presion, timestamp
            FROM resultados_simulacion
            WHERE nodo_id = :nid
            ORDER BY timestamp DESC
            LIMIT 1
        ) rs ON true
        WHERE n.id = :nid AND n.activo = true
    """),
        {"nid": nodo_id},
    ).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail=f"Nodo {nodo_id} no encontrado o inactivo")

    return {
        "id": row.id,
        "tipo": row.tipo,
        "elevacion": float(row.elevacion) if row.elevacion else None,
        "demanda_base": float(row.demanda_base) if row.demanda_base else 0,
        "geometry": row.geometry,
        "municipio": row.municipio,
        "ultima_presion": float(row.ultima_presion) if row.ultima_presion else None,
        "ultima_lectura": row.ultima_lectura.isoformat() if row.ultima_lectura else None,
    }


def _estados_iniciales_enlaces(codigos: set) -> dict:
    """{(codigo_municipio, link_id): 'open'|'closed'} desde el .inp activo."""
    from wntr.network import LinkStatus

    estados: dict = {}
    raiz = Path(__file__).resolve().parent.parent.parent.parent / "epanet" / "modelos"
    for codigo in codigos:
        inp = raiz / codigo / "red_activa.inp"
        if not inp.exists():
            continue
        try:
            wn = wntr.network.WaterNetworkModel(str(inp))
        except Exception as e:  # modelo corrupto: no inventar estados
            logger.warning("No se pudo leer %s para estados de enlaces: %s", inp, e, exc_info=True)
            continue
        for name in list(wn.valve_name_list) + list(wn.pump_name_list):
            st = wn.get_link(name).initial_status
            estados[(codigo, name)] = "closed" if st == LinkStatus.Closed else "open"
    return estados


@router.get("/tuberias", response_model=dict)
def get_tuberias(
    municipio_id: int | None = Query(None),
    material: str | None = Query(None, description="Filtrar por material (PVC, Hierro, etc.)"),
    tipo: str | None = Query(
        None,
        description="Filtrar por tipo de enlace, separado por comas: pipe, valve, pump",
    ),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "operador", "ingeniero", "gerencia"])),
):
    """
    Retorna tuberías de la red en formato GeoJSON.

    Args:
        municipio_id: Filtrar por municipio (opcional).
        material: Filtrar por material de tubería (opcional).
        limit: Máximo registros.
        db: Sesión BD.

    Returns:
        dict: FeatureCollection de tuberías con geometría LineString.
    """
    query = """
        SELECT
            t.id,
            t.nodo_inicio as nodo_inicio_id,
            t.nodo_fin as nodo_fin_id,
            t.diametro_mm,
            t.longitud_m,
            t.material,
            t.rugosidad,
            t.tipo,
            t.municipio_id,
            m.codigo as municipio_codigo,
            ST_AsGeoJSON(t.geom)::json as geometry,
            ni.id as nodo_inicio_nombre,
            nf.id as nodo_fin_nombre
        FROM tuberias t
        JOIN municipios m ON m.id = t.municipio_id
        LEFT JOIN nodos ni ON ni.municipio_id = t.municipio_id AND t.nodo_inicio = ni.id
        LEFT JOIN nodos nf ON nf.municipio_id = t.municipio_id AND t.nodo_fin = nf.id
        WHERE t.activo = true
    """

    params: dict[str, Any] = {"limit": limit}

    if municipio_id:
        query += " AND t.municipio_id = :mid"
        params["mid"] = municipio_id

    if material:
        query += " AND UPPER(t.material) LIKE UPPER(:mat)"
        params["mat"] = f"%{material}%"

    tipos = [x.strip().lower() for x in tipo.split(",")] if tipo else []
    if tipos:
        invalidos = set(tipos) - {"pipe", "valve", "pump"}
        if invalidos:
            raise HTTPException(status_code=400, detail=f"Tipos inválidos: {sorted(invalidos)}")
        query += " AND t.tipo = ANY(:tipos)"
        params["tipos"] = tipos

    query += " ORDER BY t.id LIMIT :limit"

    rows = db.execute(text(query), params).fetchall()

    # Estado inicial REAL (OPEN/CLOSED) de válvulas y bombas, leído del .inp
    # activo con WNTR. La BD no lo guarda; nunca se inventa.
    estados = _estados_iniciales_enlaces({r.municipio_codigo for r in rows if r.tipo in ("valve", "pump")})

    features = []
    for row in rows:
        features.append(
            {
                "type": "Feature",
                "geometry": row.geometry,
                "properties": {
                    "id": row.id,
                    "nodo_inicio_id": row.nodo_inicio_id,
                    "nodo_fin_id": row.nodo_fin_id,
                    "diametro_mm": float(row.diametro_mm) if row.diametro_mm else None,
                    "longitud_m": float(row.longitud_m) if row.longitud_m else None,
                    "material": row.material,
                    "rugosidad": float(row.rugosidad) if row.rugosidad else None,
                    "nodo_inicio_nombre": row.nodo_inicio_nombre,
                    "nodo_fin_nombre": row.nodo_fin_nombre,
                    "tipo": row.tipo,
                    "municipio_id": row.municipio_id,
                    "estado_inicial": estados.get((row.municipio_codigo, row.id)),
                },
            }
        )

    return {"type": "FeatureCollection", "features": features, "count": len(features)}


@router.get("/estadisticas")
def get_estadisticas_red(
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "operador", "ingeniero", "gerencia"])),
):
    """
    Resumen estadístico de la red hidráulica completa.

    Útil para dashboard/KPIs rápidos sin GeoJSON pesado.

    Returns:
        dict: Contadores y agregados de la red.
    """
    # Contadores
    total_nodos = db.execute(
        text("""
        SELECT COUNT(*) FROM nodos WHERE activo = true
    """)
    ).scalar()

    total_tuberias = db.execute(
        text("""
        SELECT COUNT(*) FROM tuberias WHERE activo = true
    """)
    ).scalar()

    # Municipios con datos
    municipios_con_datos = db.execute(
        text("""
        SELECT COUNT(DISTINCT municipio_id) FROM nodos WHERE activo = true
    """)
    ).scalar()

    # Última simulación
    ultima_sim = db.execute(
        text("""
        SELECT MAX(timestamp) FROM resultados_simulacion
    """)
    ).scalar()

    return {
        "total_nodos": total_nodos,
        "total_tuberias": total_tuberias,
        "municipios_activos": municipios_con_datos,
        "ultima_simulacion": ultima_sim.isoformat() if ultima_sim else None,
        "status": "operativa",
    }


@router.get("/{municipio_id}/export-inp")
def export_inp(
    municipio_id: int,
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "operador", "ingeniero", "gerencia"])),
):
    """
    Descarga el modelo .inp activo de la red (copia de lectura; el frontend ya no
    simula: desde F4 el cálculo hidráulico vive solo en el backend).
    """
    # La carpeta del modelo se resuelve por `codigo` (ej. 'cerete'), nunca por
    # el nombre visible ('Cereté' con tilde/espacios -> 404). Auditoría R5.
    municipio_codigo = db.execute(text("SELECT codigo FROM municipios WHERE id = :mid"), {"mid": municipio_id}).scalar()
    if not municipio_codigo:
        raise HTTPException(status_code=404, detail="Red hidráulica no encontrada")
    # Path assuming execution from src folder or root
    project_root = Path(__file__).resolve().parent.parent.parent.parent
    inp_path = project_root / "epanet" / "modelos" / municipio_codigo / "red_activa.inp"

    if not inp_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Modelo INP no encontrado para el municipio '{municipio_codigo}'",
        )

    # Validación de integridad con WNTR
    try:
        wntr.network.WaterNetworkModel(str(inp_path))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Modelo INP corrupto o inválido: {str(e)}") from e

    # Hash SHA-256 para cache en IndexedDB
    with open(inp_path, "rb") as f:
        file_hash = hashlib.sha256(f.read()).hexdigest()

    return FileResponse(str(inp_path), headers={"X-Content-SHA256": file_hash}, media_type="text/plain")
