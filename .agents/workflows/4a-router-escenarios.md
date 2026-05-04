# Workflow: Fase 4A - Router de Escenarios (CRUD + Trigger Simulación)

## Trigger
`/run-4a`

## Contexto
Este workflow se ejecuta DESPUÉS del análisis previo (STEP 1 del orquestador).
Se asume que `00-analisis-fase4.md` existe y Fase 3 está completa.

Este workflow crea los endpoints para gestionar escenarios hipotéticos "what-if".

## Tareas de Código a Generar (OBLIGATORIO)

### 1. Crear `src/api/routers/scenarios.py`

Generar archivo Python completo con:

```python
"""
Fase 4: Módulo de Escenarios Hidráulicos What-If
Endpoints para crear, listar, simular y eliminar escenarios hipotéticos.

Un escenario permite preguntar "¿qué pasa si..." al modelo hidráulico:
- Cerrar una válvula
- Cambiar diámetro de tubería
- Aumentar demanda en un sector
- Quitar una bomba

Autor: BlueMetrics Team
Fecha: 2025-01
Versión: 1.0.0
"""

from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import text
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime

from api.core.database import get_db
from api.core.security import get_current_user, require_role

router = APIRouter(
    prefix="/api/v1/escenarios",
    tags=["Escenarios"]
)


# ═══════════════════════════════════════════════════════════════
# PYDANTIC SCHEMAS
# ═══════════════════════════════════════════════════════════════

class ModificacionCreate(BaseModel):
    """Una modificación individual dentro del escenario."""
    tipo: str = Field(..., description="Tipo: cerrar_valvula, abrir_valvula, cambiar_diametro, cambiar_rugosidad, agregar_demanda, quitar_demanda, cambiar_elevacion, cerrar_bomba")
    elemento_id: str = Field(..., description="ID del elemento (nodo o tubería en EPANET)")
    parametros: Dict[str, Any] = Field(..., description="Parámetros específicos según tipo")
    descripcion: Optional[str] = Field(None, description="Descripción legible de la modificación")


class EscenarioCreate(BaseModel):
    """Payload para crear un nuevo escenario."""
    nombre: str = Field(..., min_length=3, max_length=200, description="Nombre del escenario")
    descripcion: Optional[str] = Field(None, max_length=1000)
    municipio_codigo: str = Field("cerete", description="Código del municipio")
    modificaciones: List[ModificacionCreate] = Field(..., min_length=1, description="Lista de modificaciones (mínimo 1)")


class EscenarioResponse(BaseModel):
    """Respuesta al crear/listar escenarios."""
    id: int
    nombre: str
    descripcion: Optional[str]
    municipio_codigo: str
    estado: str
    num_modificaciones: int
    creado_en: str
    simulado_en: Optional[str] = None


class ModificacionResponse(BaseModel):
    """Detalle de una modificación."""
    tipo: str
    elemento_id: str
    parametros: Dict[str, Any]
    descripcion: Optional[str]


class EscenarioDetalleResponse(BaseModel):
    """Detalle completo de un escenario con resultados."""
    id: int
    nombre: str
    descripcion: Optional[str]
    municipio_codigo: str
    estado: str
    modelo_base_id: Optional[int]
    modificaciones: List[ModificacionResponse]
    resultados: Optional[List[Dict[str, Any]]] = None
    resumen_resultados: Optional[Dict[str, Any]] = None
    creado_en: str
    simulado_en: Optional[str] = None


# ═══════════════════════════════════════════════════════════════
# ENDPOINTS
# ═══════════════════════════════════════════════════════════════

@router.post("/", response_model=EscenarioResponse, status_code=201)
def crear_escenario(
    data: EscenarioCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"]))
):
    """
    Crear un nuevo escenario hipotético.
    
    El escenario se crea en estado 'borrador'. Para simularlo,
    llamar POST /escenarios/{id}/simular.
    
    Tipos de modificación soportados:
    - cerrar_valvula: {elemento_id: "V-001"}
    - abrir_valvula: {elemento_id: "V-001"}
    - cambiar_diametro: {elemento_id: "P-050", diametro_mm: 300}
    - cambiar_rugosidad: {elemento_id: "P-050", rugosidad: 100}
    - agregar_demanda: {elemento_id: "J-100", demanda_ls: 5.0}
    - quitar_demanda: {elemento_id: "J-100"}
    - cambiar_elevacion: {elemento_id: "J-100", elevacion_m: 45.0}
    - cerrar_bomba: {elemento_id: "PUMP-001"}
    """
    
    # Validar municipio existe
    mun_row = db.execute(
        text("SELECT id, codigo FROM municipios WHERE codigo = :cod"),
        {"cod": data.municipio_codigo}
    ).fetchone()
    
    if not mun_row:
        raise HTTPException(status_code=404, detail=f"Municipio '{data.municipio_codigo}' no encontrado")
    
    municipio_id = mun_row[0]
    
    # Validar tipos de modificación
    tipos_validos = [
        "cerrar_valvula", "abrir_valvula", "cambiar_diametro",
        "cambiar_rugosidad", "agregar_demanda", "quitar_demanda",
        "cambiar_elevacion", "cerrar_bomba"
    ]
    
    for mod in data.modificaciones:
        if mod.tipo not in tipos_validos:
            raise HTTPException(
                status_code=400,
                detail=f"Tipo de modificación inválido: '{mod.tipo}'. "
                       f"Tipos válidos: {tipos_validos}"
            )
    
    # Insertar escenario (header)
    result = db.execute(text("""
        INSERT INTO escenarios (municipio_id, nombre, descripcion, estado, creado_en)
        VALUES (:mun_id, :nombre, :desc, 'borrador', NOW())
        RETURNING id
    """), {
        "mun_id": municipio_id,
        "nombre": data.nombre,
        "desc": data.descripcion
    }).fetchone()
    
    escenario_id = result[0]
    
    # Insertar modificaciones (detalle)
    for mod in data.modificaciones:
        db.execute(text("""
            INSERT INTO modificaciones_escenario 
            (escenario_id, tipo, elemento_id, parametros, descripcion, creada_en)
            VALUES (:esc_id, :tipo, :elem_id, :params::jsonb, :desc_mod, NOW())
        """), {
            "esc_id": escenario_id,
            "tipo": mod.tipo,
            "elem_id": mod.elemento_id,
            "params": str(mod.parametros).replace("'", '"'),  # Dict to JSON string
            "desc_mod": mod.descripcion
        })
    
    db.commit()
    
    return EscenarioResponse(
        id=escenario_id,
        nombre=data.nombre,
        descripcion=data.descripcion,
        municipio_codigo=data.municipio_codigo,
        estado="borrador",
        num_modificaciones=len(data.modificaciones),
        creado_en=datetime.now().isoformat()
    )


@router.get("/", response_model=List[EscenarioResponse])
def listar_escenarios(
    municipio_codigo: str = "cerete",
    estado: Optional[str] = None,
    limite: int = 20,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Listar escenarios existentes.
    
    Filtros opcionales:
    - estado: 'borrador', 'simulando', 'completado', 'error'
    - municipio_codigo: código del municipio
    """
    
    query_base = """
        SELECT e.id, e.nombre, e.descripcion, m.codigo, e.estado, 
               COUNT(me.id), e.creado_en, e.simulado_en
        FROM escenarios e
        JOIN municipios m ON e.municipio_id = m.id
        LEFT JOIN modificaciones_escenario me ON e.id = me.escenario_id
        WHERE m.codigo = :codigo
    """
    
    params = {"codigo": municipio_codigo}
    
    if estado:
        query_base += " AND e.estado = :estado"
        params["estado"] = estado
    
    query_base += """
        GROUP BY e.id, m.codigo
        ORDER BY e.creado_en DESC
        LIMIT :limite
    """
    params["limite"] = limite
    
    rows = db.execute(text(query_base), params).fetchall()
    
    return [
        EscenarioResponse(
            id=row[0],
            nombre=row[1],
            descripcion=row[2],
            municipio_codigo=row[3],
            estado=row[4],
            num_modificaciones=row[5],
            creado_en=row[6].isoformat() if row[6] else None,
            simulado_en=row[7].isoformat() if row[7] else None
        )
        for row in rows
    ]


@router.get("/{escenario_id}", response_model=EscenarioDetalleResponse)
def obtener_escenario(
    escenario_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Obtener detalle completo de un escenario.
    Incluye modificaciones y resultados si fue simulado.
    """
    
    # Header
    esc = db.execute(text("""
        SELECT e.id, e.nombre, e.descripcion, m.codigo, e.estado, 
               e.modelo_base_id, e.creado_en, e.simulado_en
        FROM escenarios e
        JOIN municipios m ON e.municipio_id = m.id
        WHERE e.id = :id
    """), {"id": escenario_id}).fetchone()
    
    if not esc:
        raise HTTPException(status_code=404, detail="Escenario no encontrado")
    
    # Modificaciones
    mods = db.execute(text("""
        SELECT tipo, elemento_id, parametros, descripcion
        FROM modificaciones_escenario
        WHERE escenario_id = :id
        ORDER BY id
    """), {"id": escenario_id}).fetchall()
    
    modificaciones = [
        ModificacionResponse(
            tipo=mod[0],
            elemento_id=mod[1],
            parametros=mod[2] if isinstance(mod[2], dict) else {},
            descripcion=mod[3]
        )
        for mod in mods
    ]
    
    # Resultados (si existen)
    resultados = None
    resumen = None
    
    if esc[4] == "completado":  # estado = completado
        res_rows = db.execute(text("""
            SELECT nodo_id, hora_simulacion, presion_mca, demanda_ls, presion_delta_mca, alerta_generada
            FROM resultados_escenario
            WHERE escenario_id = :id
            ORDER BY presion_delta_mca ASC
            LIMIT 50
        """), {"id": escenario_id}).fetchall()
        
        resultados = [
            {
                "nodo_id": r[0],
                "hora": r[1],
                "presion_mca": float(r[2]) if r[2] else None,
                "demanda_ls": float(r[3]) if r[3] else None,
                "delta_presion": float(r[4]) if r[4] else None,
                "alerta": r[5]
            }
            for r in res_rows
        ]
        
        # Resumen estadístico
        stats = db.execute(text("""
            SELECT 
                COUNT(*) as total_nodos,
                COUNT(*) FILTER (WHERE presion_delta_mca > 0) as nodos_mejoran,
                COUNT(*) FILTER (WHERE presion_delta_mca < -5) as nodos_criticos,
                MIN(presion_delta_mca) as delta_min,
                MAX(presion_delta_mca) as delta_max,
                AVG(presion_delta_mca) as delta_promedio
            FROM resultados_escenario
            WHERE escenario_id = :id AND hora_simulacion = 8
        """), {"id": escenario_id}).fetchone()
        
        if stats:
            resumen = {
                "total_nodos": stats[0],
                "nodos_mejoran": stats[1],
                "nodos_criticos": stats[2],
                "delta_min_mca": float(stats[3]) if stats[3] else None,
                "delta_max_mca": float(stats[4]) if stats[4] else None,
                "delta_promedio_mca": float(stats[5]) if stats[5] else None
            }
    
    return EscenarioDetalleResponse(
        id=esc[0],
        nombre=esc[1],
        descripcion=esc[2],
        municipio_codigo=esc[3],
        estado=esc[4],
        modelo_base_id=esc[5],
        modificaciones=modificaciones,
        resultados=resultados,
        resumen_resultados=resumen,
        creado_en=esc[6].isoformat() if esc[6] else None,
        simulado_en=esc[7].isoformat() if esc[7] else None
    )


@router.post("/{escenario_id}/simular")
def simular_escenario(
    escenario_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"]))
):
    """
    Disparar simulación del escenario en background.
    
    El sistema:
    1. Carga modelo base (.inp)
    2. Aplica todas las modificaciones
    3. Simula con WNTR
    4. Compara vs modelo base (delta presión)
    5. Guarda resultados con semáforo de colores
    """
    
    # Verificar escenario existe y está en estado válido
    esc = db.execute(text("""
        SELECT id, estado, municipio_id FROM escenarios WHERE id = :id
    """), {"id": escenario_id}).fetchone()
    
    if not esc:
        raise HTTPException(status_code=404, detail="Escenario no encontrado")
    
    if esc[1] not in ["borrador", "error"]:
        raise HTTPException(
            status_code=400,
            detail=f"Escenario en estado '{esc[1]}', solo se puede simular desde 'borrador' o 'error'"
        )
    
    # Actualizar estado a 'simulando'
    db.execute(text("""
        UPDATE escenarios SET estado = 'simulando', tarea_celery_id = :task_id
        WHERE id = :id
    """), {"id": escenario_id, "task_id": f"pending_{datetime.now().timestamp()}"})
    db.commit()
    
    # Disparar tarea Celery
    from api.tasks.scenarios import run_scenario_simulation
    
    task = background_tasks.add_task(
        run_scenario_simulation,
        escenario_id=escenario_id,
        municipio_id=esc[2],
        usuario_id=current_user["id"]
    )
    
    return JSONResponse(
        status_code=202,
        content={
            "mensaje": "Simulación iniciada en background",
            "escenario_id": escenario_id,
            "estado": "simulando",
            "proximo_paso": f"Consultar GET /api/v1/escenarios/{escenario_id} en ~2-5 minutos"
        }
    )


@router.delete("/{escenario_id}", status_code=204)
def eliminar_escenario(
    escenario_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin"]))
):
    """
    Eliminar un escenario y todos sus datos asociados.
    Solo permitido para rol admin.
    """
    
    # Verificar existe
    esc = db.execute(text("SELECT id, estado FROM escenarios WHERE id = :id"), 
                     {"id": escenario_id}).fetchone()
    
    if not esc:
        raise HTTPException(status_code=404, detail="Escenario no encontrado")
    
    if esc[1] == "simulando":
        raise HTTPException(status_code=400, detail="No se puede eliminar mientras se simula")
    
    # Eliminar en cascada (modificaciones y resultados se borran por ON DELETE CASCADE)
    db.execute(text("DELETE FROM escenarios WHERE id = :id"), {"id": escenario_id})
    db.commit()
    
    return None
```

### 2. Registrar en `main.py`

Agregar al inicio del archivo (con los otros imports):

```python
# Importar nuevo router (al inicio del archivo, con los otros imports)
from api.routers import scenarios  # <-- AGREGAR ESTO
```

Dentro de la función que crea la app:

```python
app.include_router(scenarios.router, tags=["Escenarios"])  # <-- AGREGAR ESTO
```

### 3. Validar

```bash
# Reconstruir contenedor API
docker compose build api && docker compose up -d app

# Verificar que arranca sin errores
docker compose logs bm_app --tail 30

# Verificar endpoint en Swagger
curl -s http://localhost:8000/docs | grep -i "escenarios"
# Debe aparecer tag "Escenarios"

# Test listado (vacío inicialmente)
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -d "username=admin&password=CambiaEstaContrasena2025!" | jq -r '.access_token')

curl -s http://localhost:8000/api/v1/escenarios \
  -H "Authorization: Bearer $TOKEN" | jq
# Debe retornar: []

# Test crear escenario
curl -s -X POST http://localhost:8000/api/v1/escenarios \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "nombre": "Prueba: Cerrar válvula V-001",
    "municipio_codigo": "cerete",
    "modificaciones": [
      {
        "tipo": "cerrar_valvula",
        "elemento_id": "V-001",
        "parametros": {},
        "descripcion": "Cerrar válvula principal sector norte"
      }
    ]
  }' | jq '{id, estado, num_modificaciones}'
# Debe retornar: {"id": 1, "estado": "borrador", "num_modificaciones": 1}
```

## Output Esperado
* **Archivos creados:** `src/api/routers/scenarios.py`
* **Archivos modificados:** `src/api/main.py`
* **Endpoints disponibles:** POST /, GET /, GET /{id}, POST /{id}/simular, DELETE /{id}
* **Error esperado si:** Falla la compilación o los imports no resuelven.