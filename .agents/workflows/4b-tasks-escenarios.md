# Workflow: Fase 4B - Task Celery de Simulación Comparativa + SQL

## Trigger
`/run-4b`

## Contexto
Ejecuta DESPUÉS de validar 4A (router de escenarios funciona).
Este workflow crea las tablas de escenarios en PostgreSQL y construye la tarea Celery que ejecuta simulaciones comparativas WNTR.

## Tareas de Código a Generar (OBLIGATORIO)

### 1. SQL - Crear Tablas BD

Ejecutar en PostgreSQL via docker exec:

```sql
-- Archivo: sql/004_escenarios_tables.sql
-- Ejecutar: docker exec -i bm-postgres psql -U bmuser -d bluemetrics < sql/004_escenarios_tables.sql

-- =============================================
-- TABLA 1: ESCENARIOS (Header del escenario)
-- =============================================
CREATE TABLE IF NOT EXISTS escenarios (
    id SERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id),
    nombre VARCHAR(200) NOT NULL,
    descripcion TEXT,
    autor_id INTEGER REFERENCES usuarios(id),
    estado VARCHAR(20) DEFAULT 'borrador' 
        CHECK (estado IN ('borrador', 'simulando', 'completado', 'error')),
    modelo_base_id INTEGER REFERENCES calibraciones(id),
    archivo_inp_escenario TEXT,
    tarea_celery_id VARCHAR(200),
    creado_en TIMESTAMPTZ DEFAULT NOW(),
    simulado_en TIMESTAMPTZ,
    notas_resultado TEXT
);

CREATE INDEX IF NOT EXISTS idx_escenarios_municipio ON escenarios(municipio_id);
CREATE INDEX IF NOT EXISTS idx_escenarios_estado ON escenarios(estado);

COMMENT ON TABLE escenarios IS 
'Escenarios hipotéticos what-if para análisis de sensibilidad hidráulica.';


-- =============================================
-- TABLA 2: MODIFICACIONES ESCENARIO (Detalle)
-- =============================================
CREATE TABLE IF NOT EXISTS modificaciones_escenario (
    id SERIAL PRIMARY KEY,
    escenario_id INTEGER REFERENCES escenarios(id) ON DELETE CASCADE,
    tipo VARCHAR(30) NOT NULL,
    elemento_id VARCHAR(50) NOT NULL,
    parametros JSONB NOT NULL,
    geom GEOMETRY,
    descripcion TEXT,
    creada_en TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_modif_escenario ON modificaciones_escenario(escenario_id);

COMMENT ON TABLE modificaciones_escenario IS 
'Modificaciones aplicadas a un escenario (válvulas, tuberías, demandas).';

COMMENT ON COLUMN modificaciones_escenario.tipo IS 
'Tipos válidos: cerrar_valvula, abrir_valvula, cambiar_diametro, cambiar_rugosidad, agregar_demanda, quitar_demanda, cambiar_elevacion, cerrar_bomba';


-- =============================================
-- TABLA 3: RESULTADOS ESCENARIO (Delta presión)
-- =============================================
CREATE TABLE IF NOT EXISTS resultados_escenario (
    id BIGSERIAL PRIMARY KEY,
    escenario_id INTEGER REFERENCES escenarios(id) ON DELETE CASCADE,
    nodo_id VARCHAR(50) NOT NULL,
    hora_simulacion INTEGER NOT NULL,
    presion_mca NUMERIC(10,4),
    demanda_ls NUMERIC(10,6),
    presion_delta_mca NUMERIC(10,4),
    alerta_generada BOOLEAN DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS idx_res_esc_escenario ON resultados_escenario(escenario_id);
CREATE INDEX IF NOT EXISTS idx_res_esc_nodo ON resultados_escenario(escenario_id, nodo_id);
CREATE INDEX IF NOT EXISTS idx_res_esc_delta ON resultados_escenario(escenario_id, presion_delta_mca);

COMMENT ON TABLE resultados_escenario IS 
'Resultados de simulación por nodo con delta vs modelo base. presion_delta > 0 = mejora.';
```

### 2. Crear `src/api/tasks/scenarios.py`

Generar archivo con estas funciones OBLIGATORIAS:

```python
"""
Task de Simulación de Escenarios Hidráulicos What-If.

Este módulo ejecuta simulaciones comparativas:
1. Carga modelo BASE (calibrado)
2. Crea copia temporal
3. Aplica modificaciones del escenario
4. Simula con WNTR
5. Compara resultado vs base (delta presión)
6. Guarda resultados con semáforo de colores

CRÍTICO: Esta tarea va al queue "simulacion" (concurrency=1)
porque usa WNTR que NO es thread-safe.

Autor: BlueMetrics Team
Fecha: 2025-01
"""

import os
import shutil
import tempfile
from datetime import datetime
from typing import Dict, List, Optional, Any

from sqlalchemy import text
from celery import shared_task

from api.core.database import SessionLocal
from api.core.config import INP_DIR


@shared_task(name="app.tasks.scenarios.run_scenario_simulation", queue="simulacion")
def run_scenario_simulation(
    escenario_id: int,
    municipio_id: int,
    usuario_id: int
) -> Dict:
    """
    Ejecutar simulación completa de un escenario.
    
    Args:
    - escenario_id: ID del escenario en BD
    - municipio_id: ID del municipio
    - usuario_id: ID del usuario que inició la simulación
    
    Returns:
    - Dict con resultado: {"estado": "completado"/"error", "resumen": {...}}
    """
    
    db = SessionLocal()
    
    try:
        # === PASO 1: OBTENER DATOS DEL ESCENARIO ===
        print(f"[ESCENARIO {escenario_id}] Paso 1: Leyendo datos...")
        
        esc_row = db.execute(text("""
            SELECT e.id, e.nombre, m.codigo, e.modelo_base_id
            FROM escenarios e
            JOIN municipios m ON e.municipio_id = m.id
            WHERE e.id = :id
        """), {"id": escenario_id}).fetchone()
        
        if not esc_row:
            raise ValueError(f"Escenario {escenario_id} no encontrado")
        
        municipio_codigo = esc_row[2]
        
        # Obtener modificaciones
        mods = db.execute(text("""
            SELECT tipo, elemento_id, parametros
            FROM modificaciones_escenario
            WHERE escenario_id = :id
            ORDER BY id
        """), {"id": escenario_id}).fetchall()
        
        if not mods:
            raise ValueError("Escenario sin modificaciones")
        
        print(f"[ESCENARIO {escenario_id}] {len(mods)} modificaciones a aplicar")
        
        # === PASO 2: OBTENER RUTA .inp BASE ===
        print(f"[ESCENARIO {escenario_id}] Paso 2: Localizando modelo base...")
        
        inp_base_path = _obtener_ruta_inp_base(municipio_codigo)
        
        if not inp_base_path or not os.path.exists(inp_base_path):
            raise FileNotFoundError(f"No se encuentra .inp para {municipio_codigo}")
        
        # === PASO 3: CREAR COPIA TEMPORAL ===
        print(f"[ESCENARIO {escenario_id}] Paso 3: Creando copia temporal...")
        
        temp_dir = tempfile.mkdtemp(prefix=f"escenario_{escenario_id}_")
        temp_inp_path = os.path.join(temp_dir, "escenario.inp")
        shutil.copy2(inp_base_path, temp_inp_path)
        
        # Guardar ruta del archivo temporal en BD
        db.execute(text("""
            UPDATE escenarios SET archivo_inp_escenario = :ruta
            WHERE id = :id
        """), {"id": escenario_id, "ruta": temp_inp_path})
        db.commit()
        
        # === PASO 4: APLICAR MODIFICACIONES ===
        print(f"[ESCENARIO {escenario_id}] Paso 4: Aplicando modificaciones...")
        
        import wntr
        from wntr.network import WaterNetworkModel, LinkStatus
        
        wn = WaterNetworkModel(temp_inp_path)
        
        for mod in mods:
            tipo = mod[0]
            elem_id = mod[1]
            params = mod[2] if isinstance(mod[2], dict) else {}
            
            _aplicar_modificacion(wn, tipo, elem_id, params)
        
        # Guardar modelo modificado
        wn.write_inpfile(temp_inp_path)
        print(f"[ESCENARIO {escenario_id}] Modelo modificado guardado")
        
        # === PASO 5: SIMULAR AMBOS MODELOS ===
        print(f"[ESCENARIO {escenario_id}] Paso 5: Simulando...")
        
        from wntr.sim import EpanetSimulator
        
        # Simular modelo BASE
        wn_base = WaterNetworkModel(inp_base_path)
        sim_base = EpanetSimulator(wn_base)
        res_base = sim_base.run_sim()
        
        # Simular modelo MODIFICADO
        wn_mod = WaterNetworkModel(temp_inp_path)
        sim_mod = EpanetSimulator(wn_mod)
        res_mod = sim_mod.run_sim()
        
        print(f"[ESCENARIO {escenario_id}] Simulación completada")
        
        # === PASO 6: CALCULAR DELTAS Y GUARDAR ===
        print(f"[ESCENARIO {escenario_id}] Paso 6: Calculando deltas...")
        
        presiones_base = res_base.node['pressure']
        presiones_mod = res_mod.node['pressure']
        demandas_mod = res_mod.node['demand']
        
        nodos_procesados = 0
        nodos_criticos = 0
        
        for nodo_id in presiones_mod.columns:
            if nodo_id not in presiones_base.columns:
                continue
            
            for hora in range(24):  # 24 horas de simulación
                pres_base = float(presiones_base.iloc[hora][nodo_id])
                pres_mod = float(presiones_mod.iloc[hora][nodo_id])
                dem_mod = float(demandas_mod.iloc[hora][nodo_id])
                
                delta = pres_mod - pres_base
                alerta = delta < -5  # Caída > 5 mca = crítica
                
                if alerta:
                    nodos_criticos += 1
                
                db.execute(text("""
                    INSERT INTO resultados_escenario 
                    (escenario_id, nodo_id, hora_simulacion, presion_mca, demanda_ls, presion_delta_mca, alerta_generada)
                    VALUES (:esc_id, :nodo, :hora, :pres, :dem, :delta, :alerta)
                """), {
                    "esc_id": escenario_id,
                    "nodo": nodo_id,
                    "hora": hora,
                    "pres": pres_mod,
                    "dem": dem_mod,
                    "delta": delta,
                    "alerta": alerta
                })
                
                nodos_procesados += 1
        
        # Limpiar resultados anteriores si re-simulando
        # (ya se insertaron nuevos, los viejos quedan - esto es correcto para historial)
        
        # === PASO 7: ACTUALIZAR ESTADO ===
        print(f"[ESCENARIO {escenario_id}] Paso 7: Finalizando...")
        
        db.execute(text("""
            UPDATE escenarios 
            SET estado = 'completado', 
                simulado_en = NOW(),
                notas_resultado = :notas
            WHERE id = :id
        """), {
            "id": escenario_id,
            "notas": f"Nodos procesados: {nodos_procesados}, Nodos críticos (delta < -5mca): {nodos_criticos}"
        })
        db.commit()
        
        # Limpiar archivo temporal
        shutil.rmtree(temp_dir, ignore_errors=True)
        
        resultado = {
            "estado": "completado",
            "escenario_id": escenario_id,
            "nodos_procesados": nodos_procesados,
            "nodos_criticos": nodos_criticos,
            "mensaje": f"Simulación completada. {nodos_criticos} nodos con caída crítica."
        }
        
        print(f"[ESCENARIO {escenario_id}] ✅ COMPLETADO: {resultado}")
        return resultado
        
    except Exception as e:
        db.rollback()
        print(f"[ESCENARIO {escenario_id}] ❌ ERROR: {str(e)}")
        
        # Actualizar estado a error
        try:
            db.execute(text("""
                UPDATE escenarios 
                SET estado = 'error', notas_resultado = :error
                WHERE id = :id
            """), {"id": escenario_id, "error": str(e)[:500]})
            db.commit()
        except:
            pass
        
        return {"estado": "error", "mensaje": str(e)}
        
    finally:
        db.close()


def _obtener_ruta_inp_base(municipio_codigo: str) -> Optional[str]:
    """Obtener ruta al archivo .inp activo del municipio."""
    
    inp_dir = f"{INP_DIR}/{municipio_codigo}"
    
    if not os.path.exists(inp_dir):
        return None
    
    for filename in os.listdir(inp_dir):
        if filename.endswith('.inp'):
            return os.path.join(inp_dir, filename)
    
    return None


def _aplicar_modificacion(wn: object, tipo: str, elem_id: str, params: Dict) -> None:
    """
    Aplicar una modificación al modelo WNTR.
    
    CRÍTICO: Usar LinkStatus enum, NO strings.
    """
    
    from wntr.network import LinkStatus
    
    print(f"  [MOD] {tipo} en {elem_id} con params={params}")
    
    if tipo == "cerrar_valvula":
        link = wn.get_link(elem_id)
        link.initial_status = LinkStatus.Closed
        link.status = LinkStatus.Closed
        
    elif tipo == "abrir_valvula":
        link = wn.get_link(elem_id)
        link.initial_status = LinkStatus.Open
        link.status = LinkStatus.Open
        
    elif tipo == "cambiar_diametro":
        link = wn.get_link(elem_id)
        nuevo_diam = params.get("diametro_mm", 150)
        link.diameter = nuevo_diam / 1000  # mm → m
        
    elif tipo == "cambiar_rugosidad":
        link = wn.get_link(elem_id)
        nueva_rug = params.get("rugosidad", 120)
        link.roughness = nueva_rug
        
    elif tipo == "agregar_demanda":
        nodo = wn.get_node(elem_id)
        nueva_dem = params.get("demanda_ls", 1.0)
        # WNTR 1.x: agregar a demanda existente
        if hasattr(nodo, 'demand_timeseries_list') and len(nodo.demand_timeseries_list) > 0:
            actual = nodo.demand_timeseries_list[0].base_value
            nodo.demand_timeseries_list[0].base_value = actual + nueva_dem
        else:
            # Crear nueva demanda si no existe
            from wntr.network import Pattern
            patron_constante = Pattern.constant_pattern(1.0)
            nodo.add_demand(nueva_dem, patron_constante)
        
    elif tipo == "quitar_demanda":
        nodo = wn.get_node(elem_id)
        if hasattr(nodo, 'demand_timeseries_list') and len(nodo.demand_timeseries_list) > 0:
            nodo.demand_timeseries_list[0].base_value = 0.0
        
    elif tipo == "cambiar_elevacion":
        nodo = wn.get_node(elem_id)
        nueva_elev = params.get("elevacion_m", 50.0)
        nodo.elevation = nueva_elev
        
    elif tipo == "cerrar_bomba":
        link = wn.get_link(elem_id)
        link.initial_status = LinkStatus.Closed
        link.status = LinkStatus.Closed
        
    else:
        raise ValueError(f"Tipo de modificación no soportado: {tipo}")
    
    print(f"  [MOD] ✅ Aplicada: {tipo} en {elem_id}")
```

### 3. Validar Task y SQL

```bash
# Ejecutar SQL
docker exec -i bm-postgres psql -U bmuser -d bluemetrics < sql/004_escenarios_tables.sql

# Verificar tablas creadas
docker exec bm-postgres psql -U bmuser -d bluemetrics -c "\dt" | grep escen

# Reconstruir contenedor para incluir nueva task
docker compose build api && docker compose up -d app

# Verificar tarea registrada en Celery
docker exec bm_app celery -A src.core.celery_app inspect registered | grep scenario
# Debe mostrar: app.tasks.scenarios.run_scenario_simulation

# Verificar logs del worker
docker compose logs bm_worker --tail 20
```

## Output Esperado
* **SQL ejecutado:** Tablas `escenarios`, `modificaciones_escenario`, `resultados_escenario` creadas.
* **Archivo creado:** `src/api/tasks/scenarios.py` generado correctamente.
* **Task registrada:** `app.tasks.scenarios.run_scenario_simulation` visible en Celery inspect.
* **Validación:** La tarea está lista para ser llamada desde el router de la Fase 4A.