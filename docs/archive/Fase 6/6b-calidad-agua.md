# Workflow: Fase 6B - Calidad del Agua (Cloro y Edad)

## Trigger
`/run-6b`

## Contexto
Ejecuta DESPUÉS de validar 6A. Esta fase usa WNTR para simular decaimiento de cloro. **DEBE** usar la cola `simulacion`.

## Tareas de Código a Generar (OBLIGATORIO)

### 1. Crear `src/api/tasks/quality_tasks.py`
```python
"""
Fase 6B: Tarea Celery para Simulación de Calidad del Agua.
Usa WNTR Quality para calcular Cloro Residual y Edad del Agua.
"""
import os
from datetime import datetime, timezone
from sqlalchemy import text
from api.core.database import SessionLocal
from core.celery_app import celery
from api.core.config import MUNICIPIOS, ruta_inp

@celery.task(name="api.tasks.quality_tasks.simular_calidad_agua", queue="simulacion")
def simular_calidad_agua():
    import wntr
    ts = datetime.now(timezone.utc)
    resultados = []
    
    with SessionLocal() as db:
        for mun_codigo in MUNICIPIOS:
            inp = ruta_inp(mun_codigo)
            if not os.path.exists(inp): continue
            
            cfg = db.execute(text("""
                SELECT cloro_dosis_entrada, cloro_min_admisible, constante_decaimiento 
                FROM configuracion_calidad 
                WHERE municipio_id = (SELECT id FROM municipios WHERE codigo = :c)
            """), {"c": mun_codigo}).fetchone()
            if not cfg: continue
            
            try:
                # ── SIMULACIÓN CLORO ──
                wn = wntr.network.WaterNetworkModel(inp)
                wn.options.quality.parameter = 'CHEMICAL'
                
                for r_name in wn.reservoir_name_list:
                    wn.add_source(name=f"src_{r_name}", node_name=r_name, 
                                  source_type="CONCEN", quality=float(cfg[0]), pattern=None)
                
                for p_name in wn.pipe_name_list:
                    wn.get_link(p_name).bulk_lcoeff = -abs(float(cfg[2]))
                
                sim_cloro = wntr.sim.EpanetSimulator(wn)
                res_cloro = sim_cloro.run_sim()
                cloro_df = res_cloro.node['quality']
                
                # ── SIMULACIÓN EDAD (Dual) ──
                wn_age = wntr.network.WaterNetworkModel(inp)
                wn_age.options.quality.parameter = 'AGE'
                res_age = wntr.sim.EpanetSimulator(wn_age).run_sim()
                edad_df = res_age.node['quality'] / 3600.0  # Segundos a Horas
                
                hora = ts.hour
                mun_id = db.execute(text("SELECT id FROM municipios WHERE codigo = :c"), {"c": mun_codigo}).fetchone()[0]
                
                registros = []
                for nodo_id in cloro_df.columns:
                    cloro = float(cloro_df.iloc[hora][nodo_id])
                    edad = float(edad_df.iloc[hora][nodo_id])
                    cumple = float(cfg[1]) <= cloro <= 2.0
                    alerta = "cloro_bajo" if cloro < float(cfg[1]) else ("edad_excesiva" if edad > 72 else None)
                    
                    registros.append({
                        "m": mun_id, "n": nodo_id, "t": ts, 
                        "c": round(cloro, 4), "e": round(edad, 2), 
                        "cum": cumple, "a": alerta
                    })
                
                # Inserción batch segura
                from sqlalchemy.dialects.postgresql import insert as pg_insert
                from api.models.quality import ResultadoCalidad
                for i in range(0, len(registros), 5000):
                    db.execute(pg_insert(ResultadoCalidad), registros[i:i+5000])
                
                resultados.append(f"{mun_codigo}: OK ({len(registros)} nodos)")
            except Exception as e:
                resultados.append(f"{mun_codigo}: ERROR {str(e)}")
                
        db.commit()
    return {"estado": "exitoso", "detalle": resultados}
```

### 2. Crear `src/api/routers/calidad.py`
```python
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from api.core.database import SessionLocal
from api.core.security import require_role

router = APIRouter(prefix="/api/v1/calidad", tags=["Calidad Agua"])

@router.get("/cloro")
def obtener_calidad(
    municipio: str = Query(..., description="Código municipio"), 
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"]))
):
    with SessionLocal() as db:
        mun = db.execute(text("SELECT id FROM municipios WHERE codigo=:c"), {"c": municipio}).fetchone()
        if not mun: 
            raise HTTPException(404, "Municipio no encontrado")
        
        res = db.execute(text("""
            SELECT nodo_id, timestamp, cloro_residual, edad_agua_horas, cumple_norma, tipo_alerta 
            FROM resultados_calidad 
            WHERE municipio_id = :m 
            ORDER BY timestamp DESC LIMIT 500
        """), {"m": mun[0]}).fetchall()
        
        datos = [{
            "nodo": r[0], 
            "timestamp": r[1].isoformat(), 
            "cloro_mg": float(r[2]), 
            "edad_h": float(r[3]), 
            "cumple": r[4], 
            "alerta": r[5]
        } for r in res]
        
        return {"total": len(datos), "datos": datos}
```

### 3. Modificaciones existentes
* **`src/api/main.py`:** Importar y registrar `calidad.router`.
* **`src/core/celery_app.py`:** Agregar `"api.tasks.quality_tasks"` a `include` y al `beat_schedule`:
```python
"calidad-agua": {
    "task": "api.tasks.quality_tasks.simular_calidad_agua",
    "schedule": crontab(minute=0, hour="*/4"),
    'options': {'queue': 'simulacion'},
},
```

### 4. Validación
Reiniciar contenedores `api` y `bm-celery-sim`. Verificar que `bm-celery-sim` levanta y que no hay errores de sintaxis en el código de WNTR.