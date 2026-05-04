# Workflow: Fase 2A - Rutas Base (Red + Alertas)

## Trigger
`/run-2a`

## Contexto
Este workflow se ejecuta DESPUÉS del análisis previo (STEP 1 del orquestador). 
Se asume que 00-analisis-fase2.md ya existe.

## Tareas de Código a Generar (OBLIGATORIO)

### 1. Crear `src/api/app/routers/red.py`
Generar archivo Python completo con:

```python
"""Router: Red Hidráulica - Nodos y Tuberías en GeoJSON"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from app.core.database import SessionLocal
from typing import Optional, Dict, Any

router = APIRouter(prefix="/red", tags=["Red Hidráulica"])

@router.get("/nodos")
def get_nodos(
    municipio_id: Optional[int] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0)
):
    """Retorna nodos en formato GeoJSON FeatureCollection."""
    with SessionLocal() as db:
        query = """
            SELECT n.id, n.tipo, n.elevacion, n.demanda_base,
                   ST_X(n.geom) as longitud, ST_Y(n.geom) as latitud,
                   ST_AsGeoJSON(n.geom)::json as geometry
            FROM nodos n WHERE n.activo = true
        """
        params: Dict[str, Any] = {}
        if municipio_id:
            query += " AND n.municipio_id = :mun"
            params["mun"] = municipio_id
        query += " ORDER BY n.id LIMIT :lim OFFSET :off"
        params["lim"], params["off"] = limit, offset
        
        rows = db.execute(text(query), params).fetchall()
        
        features = []
        for row in rows:
            features.append({
                "type": "Feature",
                "geometry": row.geometry,
                "properties": {
                    "id": row.id, "tipo": row.tipo,
                    "elevacion": float(row.elevacion) if row.elevacion else 0,
                    "demanda_base": float(row.demanda_base) if row.demanda_base else 0
                }
            })
        
        return {"type": "FeatureCollection", "features": features, "count": len(features)}

@router.get("/nodos/{nodo_id}")
def get_nodo_detalle(nodo_id: str):
    """Detalle de nodo con última presión simulada."""
    with SessionLocal() as db:
        row = db.execute(text("""
            SELECT n.*, ST_AsGeoJSON(n.geom)::json as geometry,
                   m.nombre as municipio_nombre,
                   rs.presion as ultima_presion
            FROM nodos n
            LEFT JOIN municipios m ON n.municipio_id = m.id
            LEFT JOIN LATERAL (
                SELECT presion FROM resultados_simulacion
                WHERE nodo_id = :nid ORDER BY timestamp DESC LIMIT 1
            ) rs ON true WHERE n.id = :nid AND n.activo = true
        """), {"nid": nodo_id}).fetchone()
        
        if not row:
            raise HTTPException(status_code=404, detail=f"Nodo '{nodo_id}' no encontrado")
        
        return {
            "id": row.id, "tipo": row.tipo,
            "elevacion": float(row.elevacion),
            "municipio": row.municipio_nombre,
            "geometry": row.geometry,
            "ultima_presion": float(row.ultima_presion) if row.ultima_presion else None
        }

@router.get("/tuberias")
def get_tuberias(
    municipio_id: Optional[int] = Query(None),
    material: Optional[str] = Query(None),
    limit: int = Query(100), offset: int = Query(0)
):
    """Tuberías en formato GeoJSON."""
    with SessionLocal() as db:
        query = """
            SELECT t.id, t.diametro_mm, t.longitud_m, t.material,
                   ST_AsGeoJSON(t.geom)::json as geometry,
                   ni.id as nodo_inicio_id, nf.id as nodo_fin_id
            FROM tuberias t
            JOIN nodes ni ON t.nodo_inicio = ni.id
            JOIN nodes nf ON t.nodo_fin = nf.id
            WHERE t.activo = true
        """
        # ... (filtros similares a nodos) ...
        # rows = db.execute(text(query), params).fetchall()
        # ... (return FeatureCollection)

@router.get("/estadisticas")
def get_estadisticas_red():
    """Resumen estadístico de la red."""
    # ... (aggregation queries) ...
```

### 2. Crear `src/api/app/routers/alertas.py`
Generar archivo con:

* `GET /alertas/` (listado paginado con filtros severidad/atendida/tipo)
* `GET /alertas/{id}` (detalle completo)
* `PATCH /alertas/{id}/atender` (marcar atendida)
* `POST /alertas/` (crear alerta manual)
* Pydantic schemas: `AlertaCreate`, `AlertaUpdate`

### 3. Registrar en main.py
Agregar al inicio de `main.py`:

```python
from app.routers import red, alertas

app.include_router(red.router)
app.include_router(alertas.router)
```

### 4. Validar
Ejecutar los siguientes comandos para confirmar que los routers están levantados y respondiendo:

```bash
docker compose restart app && sleep 10
curl -s http://localhost:8000/red/nodos | jq '.count'  # Debe ser >0
curl -s http://localhost:8000/docs | grep -q "red\|alertas"  # Debe existir
```

## Output Esperado
* **Archivos creados:** `src/routers/red.py`, `src/routers/alertas.py`
* **Archivos modificados:** `src/main.py`
* **Error esperado si:** Falla la compilación o los imports no resuelven.
```
