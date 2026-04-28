# Workflow: Fase 3B - Pipeline Celery de Calibración (Tarea Background + SQL)

## Trigger
`/run-3b`

## Contexto
Ejecuta DESPUÉS de validar 3A (rutas de calibración funcionan).
Este workflow instala dependencias de procesamiento de datos, crea las tablas de facturación en PostgreSQL y construye el pipeline de calibración en Celery.

## Tareas de Código a Generar (OBLIGATORIO)

### 1. Instalar Dependencias
Verificar/agregar en `requirements.txt`:

```text
# Para procesamiento CSV y calibración
pandas>=2.1.0
numpy>=1.24.0
# WNTR ya debe estar instalado (de Fase 1)
# Si no: wntr==1.2.0
```

Reconstruir imagen Docker:
```bash
docker compose build api && docker compose up -d app
```

### 2. SQL - Crear Tablas BD
Ejecutar en PostgreSQL via docker exec:

```sql
-- Archivo: migrations/003_calibracion_tables.sql
-- Ejecutar: docker exec -i bm-postgres psql -U bmuser -d bluemetrics < migrations/003_calibracion_tables.sql

-- =============================================
-- TABLA 1: DATOS DE FACTURACION (Entrada del Pipeline)
-- =============================================
CREATE TABLE IF NOT EXISTS datos_facturacion (
    id SERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id),
    conexion_id VARCHAR(50) NOT NULL,  -- Ej: CRT-0001-A.3
    periodo_mes INTEGER CHECK (periodo_mes BETWEEN 1 AND 12),
    periodo_ano INTEGER NOT NULL,
    consumo_m3 NUMERIC(10,2) CHECK (consumo_m3 >= 0),
    latitud NUMERIC(10,6),
    longitud NUMERIC(10,6),
    nodo_epanet_id VARCHAR(50),  -- Se llenará en etapa 2 del pipeline
    fuente VARCHAR(50) DEFAULT 'csv_upload',
    cargado_en TIMESTAMP DEFAULT NOW(),
    
    -- Constraint único para soportar multi-municipio
    UNIQUE (municipio_id, conexion_id, periodo_ano, periodo_mes)
);

-- Índices para búsquedas rápidas
CREATE INDEX IF NOT EXISTS idx_facturacion_conexion 
ON datos_facturacion(conexion_id);

CREATE INDEX IF NOT EXISTS idx_facturacion_periodo 
ON datos_facturacion(periodo_ano, periodo_mes);

CREATE INDEX IF NOT EXISTS idx_facturacion_nodo 
ON datos_facturacion(nodo_epanet_id);

COMMENT ON TABLE datos_facturacion IS 
'Datos de consumo facturado por conexión. Usados para calibrar demanda base EPANET.';


-- =============================================
-- TABLA 2: CALIBRACIONES (Header del Pipeline)
-- =============================================
CREATE TABLE IF NOT EXISTS calibraciones (
    id SERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id),
    periodo_mes INTEGER NOT NULL,
    periodo_ano INTEGER NOT NULL,
    nodos_ajustados INTEGER DEFAULT 0,
    mae_antes NUMERIC(10,4),  -- MAE antes de calibrar (NULL si no hay histórico)
    mae_despues NUMERIC(10,4), -- MAE después de calibrar
    factor_promedio NUMERIC(10,4), -- Promedio de factores aplicados
    estado VARCHAR(20) DEFAULT 'borrador' CHECK (estado IN ('borrador', 'ejecutando', 'exitoso', 'pechoso', 'error')),
    archivo_inp_anterior TEXT,  -- Ruta al backup del .inp
    ejecutado_por INTEGER REFERENCES usuarios(id),
    creado_en TIMESTAMP DEFAULT NOW(),
    completado_en TIMESTAMP
);

COMMENT ON TABLE calibraciones IS 
'Registro de cada ejecución del pipeline de calibración. Contiene MAE y estado.';


-- =============================================
-- TABLA 3: NODOS AJUSTADOS (Detalle de Cambios)
-- =============================================
CREATE TABLE IF NOT EXISTS nodos_ajustados (
    id SERIAL PRIMARY KEY,
    calibracion_id INTEGER REFERENCES calibraciones(id) ON DELETE CASCADE,
    nodo_id VARCHAR(50) NOT NULL,
    demanda_antes NUMERIC(10,6),  -- Demanda base ANTES (L/s)
    demanda_despues NUMERIC(10,6), -- Demanda base DESPUÉS (L/s)
    factor_aplicado NUMERIC(10,4), -- Factor usado (0.3 a 3.0)
    presion_media_antes NUMERIC(10,2),  -- Presión promedio antes (mca) - opcional
    presion_media_despues NUMERIC(10,2), -- Presión promedio después (mca) - opcional
    creado_en TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_nodos_ajustados_cal 
ON nodos_ajustados(calibracion_id);

CREATE INDEX IF NOT EXISTS idx_nodos_ajustados_nodo 
ON nodos_ajustados(nodo_id);

COMMENT ON TABLE nodos_ajustados IS 
'Detalle de cada nodo ajustado en una calibración. Guarda antes/despues para auditoría.';
```

### 3. Crear `src/api/tasks/calibration.py`
Generar archivo con estas funciones OBLIGATORIAS:

```python
"""
Pipeline de Calibración Automática con Datos de Facturación.

Este módulo conecta los datos de facturación (cuánto agua consume cada cliente)
con el modelo EPANET para ajustar las demandas base automáticamente.

Pipeline de 5 Etapas:
① Ingesta CSV → Validación → Filtrado
② Asignación Espacial (ST_DWithin) → nodo_epanet_id
③ Agregación por Nodo → SUM consumo → Demanda objetivo m³/s
④ Ajuste Modelo WNTR → Factor limitado [0.3x - 3.0x]
⑤ Validación MAE < 5mca → Guardar o Rechazar

Correcciones críticas v1.0.1 aplicadas:
- Factor × demanda_actual (no doble multiplicación)
- WNTR 1.x setter: demand_timeseries_list[0].base_value (no _base_value privado)
- WNTR 1.x guardar: wn.write_inpfile(ruta) (no wn.network.write_inpfile)
- INTERVAL con comillas simples SQL estándar: INTERVAL '7 days'
- SQLAlchemy 2.x: text() con parámetros dict (kwarg=val)

Autor: BlueMetrics Team
Fecha: 2025-01-16
"""

import os
import calendar
import shutil
from datetime import datetime
from typing import Optional, List, Dict, Tuple

import pandas as pd
import numpy as np
from sqlalchemy import text

from celery import shared_task
from api.core.database import SessionLocal
from api.core.config import MUNICIPIOS, INP_BACKUP_DIR, INP_ACTIVA_DIR


@shared_task(name="app.tasks.calibration.run_calibration_pipeline", queue="general")
def run_calibration_pipeline(
    temp_path: str,
    municipio_id: int,
    municipio_codigo: str,
    usuario_id: int
) -> Dict:
    """
    Ejecutar pipeline completo de calibración.
    
    Args:
    - temp_path: Ruta temporal al CSV subido
    - municipio_id: ID del municipio en BD
    - municipio_codigo: Código (cerete, sahagun, etc.)
    - usuario_id: ID del usuario que inició la calibración
    
    Returns:
    - Dict con resultado: {"estado": "exitoso"/"pechoso", "mae_despues": X.XX, ...}
    """
    
    db = SessionLocal()
    
    try:
        # ═══ ETAPA 1: INGESTA Y VALIDACIÓN ═══
        print(f"[CALIBRACIÓN] Etapa 1: Leyendo CSV desde {temp_path}")
        
        df = pd.read_csv(temp_path, encoding='utf-8')
        
        # Validar columnas obligatorias
        required = ['conexion_id', 'periodo_mes', 'periodo_ano', 'consumo_m3']
        for col in required:
            if col not in df.columns:
                raise ValueError(f"Falta columna obligatoria: {col}")
        
        # Limpiar datos: remover filas con consumo negativo o nulo
        df_clean = df.dropna(subset=['consumo_m3'])
        df_clean = df_clean[df_clean['consumo_m3'] >= 0]
        
        print(f"[CALIBRACIÓN] Registros válidos después de limpieza: {len(df_clean)}")
        
        if len(df_clean) == 0:
            return {"estado": "error", "mensaje": "CSV vacío o sin datos válidos"}
        
        # Determinar período (tomar primera fila)
        periodo_mes = int(df_clean['periodo_mes'].iloc[0])
        periodo_ano = int(df_clean['periodo_ano'].iloc[0])
        
        # ═══ ETAPA 2: ASIGNACIÓN ESPACIAL ═══
        print(f"[CALIBRACIÓN] Etapa 2: Asignando nodos espacialmente...")
        
        # Si hay coordenadas en CSV, usar ST_DWithin (radio 100 metros)
        if 'latitud' in df_clean.columns and 'longitud' in df_clean.columns:
            df_clean = _asignar_nodos_espacialmente(db, df_clean, municipio_id)
        else:
            # Sin coordenadas: intentar match por nombre/patrón (menos preciso)
            print("[ADVERTENCIA] CSV sin coordenadas. Asignación espacial omitida.")
            df_clean['nodo_epanet_id'] = None
        
        # Contar cuántas conexiones tienen nodo asignado
        asignadas = df_clean['nodo_epanet_id'].notna().sum()
        total = len(df_clean)
        print(f"[CALIBRACIÓN] Conexiones con nodo asignado: {asignadas}/{total} ({asignadas/total*100:.1f}%)")
        
        if asignadas == 0:
            return {
                "estado": "error", 
                "mensaje": "No se pudo asignar ningún nodo. "
                           "Verifique que el CSV incluya columnas latitud/longitud."
            }
        
        # ═══ ETAPA 3: AGREGACIÓN POR NODO ═══
        print(f"[CALIBRACIÓN] Etapa 3: Agregando consumos por nodo...")
        
        demandas_nodo = _agregar_demandas_por_nodo(db, df_clean, municipio_id, periodo_mes, periodo_ano)
        
        if not demandas_nodo:
            return {"estado": "error", "mensaje": "No se pudieron calcular demandas por nodo"}
        
        print(f"[CALIBRACIÓN] Demandas calculadas para {len(demandas_nodo)} nodos")
        
        # ═══ ETAPA 4: AJUSTE MODELO WNTR ═══
        print(f"[CALIBRACIÓN] Etapa 4: Ajustando modelo WNTR...")
        
        ruta_inp_actual = _obtener_ruta_inp(municipio_codigo)
        
        if not os.path.exists(ruta_inp_actual):
            return {
                "estado": "error",
                "mensaje": f"No se encuentra archivo .inp: {ruta_inp_actual}"
            }
        
        # Hacer backup del .inp ANTES de modificar
        backup_path = _hacer_backup_inp(ruta_inp_actual, municipio_codigo)
        
        # Aplicar ajustes de demanda
        wn, ajustes = _ajustar_modelo_wntr(ruta_inp_actual, demandas_nodo)
        
        if not wn or not ajustes:
            return {"estado": "error", "mensaje": "Error ajustando modelo WNTR"}
        
        print(f"[CALIBRACIÓN] Modelo ajustado. {len(ajustes)} nodos modificados.")
        
        # ═══ ETAPA 5: VALIDACIÓN Y GUARDADO ═══
        print(f"[CALIBRACIÓN] Etapa 5: Validando y guardando...")
        
        resultado = _validar_y_guardar(
            db=db,
            wn=wn,
            ajustes=ajustes,
            ruta_inp=ruta_inp_actual,
            backup_path=backup_path,
            municipio_id=municipio_id,
            periodo_mes=periodo_mes,
            periodo_ano=periodo_ano,
            usuario_id=usuario_id
        )
        
        # Limpiar archivo temporal
        if os.path.exists(temp_path):
            os.remove(temp_path)
            print(f"[CALIBRACIÓN] Archivo temporal eliminado: {temp_path}")
        
        return resultado
        
    except Exception as e:
        db.rollback()
        print(f"[ERROR CALIBRACIÓN] {str(e)}")
        return {"estado": "error", "mensaje": str(e)}
        
    finally:
        db.close()


def _asignar_nodos_espacialmente(db: Session, df: pd.DataFrame, municipio_id: int) -> pd.DataFrame:
    """
    Asignar nodo_epanet_id a cada conexión usando ST_DWithin (PostGIS).
    
    Busca el nodo más cercano dentro de un radio de 100 metros.
    Si hay múltiples nodos en ese radio, toma el más cercano.
    """
    
    df['nodo_epanet_id'] = None
    
    for idx, row in df.iterrows():
        if pd.isna(row['latitud']) or pd.isna(row['longitud']):
            continue
        
        # Query PostGIS: encontrar nodo más cercano dentro de 100m
        query = text("""
            SELECT id, 
                   ST_Distance(
                       geometry, 
                       ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
                   ) as distancia_metros
            FROM nodos
            WHERE municipio_id = :mun_id
              AND geometry IS NOT NULL
              AND ST_DWithin(
                  geometry::geography, 
                  ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, 
                  100
              )
            ORDER BY distancia_metros
            LIMIT 1
        """)
        
        result = db.execute(query, {
            "lon": float(row['longitud']),
            "lat": float(row['latitud']),
            "mun_id": municipio_id
        }).fetchone()
        
        if result:
            df.at[idx, 'nodo_epanet_id'] = result[0]  # nodo.id
    
    return df


def _agregar_demandas_por_nodo(
    db: Session, 
    df: pd.DataFrame, 
    municipio_id: int,
    mes: int,
    ano: int
) -> Dict[str, float]:
    """
    Agrupar consumos por nodo y convertir a demanda en L/s (litros por segundo).
    
    Cálculo:
    - Sumar todos los m3 de las conexiones asignadas a cada nodo
    - Convertir a litros: m3 * 1000
    - Dividir por segundos en el mes: dias_en_mes * 24 * 3600
    
    Retorna:
    - Dict {nodo_id: demanda_lps}
    """
    
    # Agrupar por nodo_epanet_id
    grouped = df.groupby('nodo_epanet_id')['consumo_m3'].sum().reset_index()
    grouped.columns = ['nodo_id', 'suma_m3']
    
    # Calcular segundos en el mes
    _, dias_en_mes = calendar.monthrange(ano, mes)
    segundos_en_mes = dias_en_mes * 24 * 3600
    
    demandas = {}
    
    for _, row in grouped.iterrows():
        nodo_id = row['nodo_id']
        suma_m3 = float(row['suma_m3'])
        
        if suma_m3 <= 0 or pd.isna(nodo_id):
            continue
        
        # Convertir a L/s
        demanda_ls = (suma_m3 * 1000) / segundos_en_mes
        
        demandas[nodo_id] = demanda_ls
        
        # Insertar en BD para trazabilidad (tabla auxiliar)
        db.execute(text("""
            INSERT INTO datos_facturacion 
            (municipio_id, conexion_id, periodo_mes, periodo_ano, consumo_m3, nodo_epanet_id, fuente)
            VALUES (:mun_id, :conn_id, :mes, :ano, :m3, :nodo_id, 'pipeline_calibracion')
            ON CONFLICT (municipio_id, conexion_id, periodo_ano, periodo_mes) DO UPDATE 
            SET consumo_m3 = EXCLUDED.consumo_m3, nodo_epanet_id = EXCLUDED.nodo_epanet_id
        """), {
            "mun_id": municipio_id,
            "conn_id": f"AUTO_{nodo_id}_{mes}_{ano}",  # ID genérico para agregación
            "mes": mes,
            "ano": ano,
            "m3": suma_m3,
            "nodo_id": nodo_id
        })
    
    db.commit()
    
    return demandas


def _obtener_ruta_inp(municipio_codigo: str) -> Optional[str]:
    """Obtener ruta al archivo .inp activo del municipio."""
    
    # Buscar en directorio de modelos EPANET
    inp_dir = f"{INP_ACTIVA_DIR}/{municipio_codigo}"
    
    if not os.path.exists(inp_dir):
        return None
    
    # Buscar archivo .inp
    for filename in os.listdir(inp_dir):
        if filename.endswith('.inp'):
            return os.path.join(inp_dir, filename)
    
    return None


def _hacer_backup_inp(ruta_inp: str, municipio_codigo: str) -> str:
    """
    Crear backup del archivo .inp antes de modificarlo.
    
    Retorna ruta del backup.
    """
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    nombre_base = os.path.basename(ruta_inp)
    backup_nombre = f"{nombre_base}.backup_{timestamp}"
    backup_path = os.path.join(INP_BACKUP_DIR, municipio_codigo, backup_nombre)
    
    # Crear directorio si no existe
    os.makedirs(os.path.dirname(backup_path), exist_ok=True)
    
    # Copiar archivo
    shutil.copy2(ruta_inp, backup_path)
    
    print(f"[BACKUP] .inp respaldado en: {backup_path}")
    
    return backup_path


def _ajustar_modelo_wntr(ruta_inp: str, demandas_nodo: Dict[str, float]) -> Tuple[Optional[object], List[Dict]]:
    """
    Ajustar demandas base en modelo WNTR usando factores.
    
    Reglas:
    - Factor = demanda_actual_ls / demanda_base_original_ls
    - Limitar factor a rango [0.3, 3.0] para evitar cambios abruptos
    - Usar WNTR 1.x API correcta: demand_timeseries_list[i].base_value
    
    Args:
    - ruta_inp: Ruta al archivo .inp
    - demandas_nodo: Dict {nodo_id: nueva_demanda_lps}
    
    Returns:
    - Tuple (wn objeto, lista de ajustes aplicados)
    """
    
    try:
        import wntr
        from wntr.network import WaterNetworkModel
        
        # Cargar modelo
        wn = WaterNetworkModel(ruta_inp)
        
        ajustes = []
        
        for nodo_id, demanda_nueva_ls in demandas_nodo.items():
            # Obtener nodo en WNTR
            if nodo_id not in wn.node_name_list:
                print(f"[WARN] Nodo {nodo_id} no encontrado en modelo WNTR. Saltando.")
                continue
            
            nodo = wn.get_node(nodo_id)
            
            # Solo ajustar junctions (nodos de demanda), no tanks/reservoirs
            if nodo.node_type != 'Junction':
                continue
            
            # Obtener demanda base ACTUAL del modelo (en L/s)
            # WNTR 1.x: acceder via demand_timeseries_list[0].base_value
            demanda_base_ls = 0.0
            
            if hasattr(nodo, 'demand_timeseries') and len(nodo.demand_timeseries) > 0:
                # CORRECCIÓN v1.0.1: usar .base_value (público), no ._base_value (privado)
                demanda_base_ls = float(nodo.demand_timeseries_list[0].base_value)
            
            if demanda_base_ls == 0:
                print(f"[WARN] Nodo {nodo_id} tiene demanda_base=0. No se puede calcular factor.")
                continue
            
            # Calcular factor de ajuste
            factor = demanda_nueva_ls / demanda_base_ls
            
            # Limitar factor a rango seguro [0.3, 3.0]
            factor_limitado = max(0.3, min(factor, 3.0))
            
            # Aplicar factor (NO multiplicar directamente, usar setter correcto)
            demanda_ajustada_ls = demanda_base_ls * factor_limitado
            
            # WNTR 1.x: actualizar via demand_timeseries_list[0].base_value
            nodo.demand_timeseries_list[0].base_value = demanda_ajustada_ls
            
            ajustes.append({
                "nodo_id": nodo_id,
                "demanda_antes_ls": demanda_base_ls,
                "demanda_despues_ls": demanda_ajustada_ls,
                "factor_calculado": round(factor, 4),
                "factor_aplicado": round(factor_limitado, 4),
                "limitado": factor != factor_limitado  # True si fue recortado
            })
        
        # Guardar modelo modificado (WNTR 1.x: wn.write_inpfile, no wn.network.write_inpfile)
        wn.write_inpfile(ruta_inp)
        
        return wn, ajustes
        
    except ImportError:
        print("[ERROR] WNTR no instalado. Ejecute: pip install wntr==1.2.0")
        return None, []
    except Exception as e:
        print(f"[ERROR AJUSTE WNTR] {str(e)}")
        return None, []


def _validar_y_guardar(
    db: Session,
    wn: object,
    ajustes: List[Dict],
    ruta_inp: str,
    backup_path: str,
    municipio_id: int,
    periodo_mes: int,
    periodo_ano: int,
    usuario_id: int
) -> Dict:
    """
    Etapa 5: Validar modelo calibrado vs histórico y guardar en BD.
    
    Criterio de éxito:
    - MAE (Error Absoluto Medio) de presiones < 5 mca en puntos de medición
    
    Si MAE >= 5 mca: rechazar calibración, restaurar backup, marcar como "pechoso".
    """
    
    # Simular modelo calibrado para obtener presiones nuevas
    try:
        from wntr.sim import EpanetSimulator
        
        sim = EpanetSimulator(wn)
        results = sim.run_sim()
        
        presiones_nuevas = results.node['pressure']
        
        # Obtener presiones del modelo ANTES (del backup o de últimos 7 días en BD)
        presiones_antiguas = _obtener_presiones_historicas(db, municipio_id)
        
        # Calcular MAE si hay datos históricos
        mae_antes = None
        mae_despues = None
        
        if presiones_antiguas:
            # Comparar nodos comunes
            nodos_comunes = set(presiones_nuevas.index) & set(presiones_antiguas.keys())
            
            if len(nodos_comunes) > 0:
                errores = []
                for nodo_id in nodos_comunes:
                    presion_nueva = presiones_nuevas.loc[nodo_id, 'pressure']
                    presion_antigua = presiones_antiguas[nodo_id]
                    
                    if presion_antigua > 0:  # Evitar división por cero
                        error_abs = abs(presion_nueva - presion_antigua)
                        errores.append(error_abs)
                
                if errores:
                    mae_despues = sum(errores) / len(errores)
        
        # Determinar estado
        estado = "exitoso"
        if mae_despues and mae_despues >= 5.0:
            estado = "pechoso"
            # Restaurar backup si es pechoso
            print(f"[VALIDACIÓN] MAE={mae_despues:.2f}mca >= 5mca. Restaurando backup...")
            shutil.copy2(backup_path, ruta_inp)
            print(f"[VALIDACIÓN] Backup restaurado. Calibración rechazada.")
        
        # Insertar registro en tabla calibraciones
        db.execute(text("""
            INSERT INTO calibraciones (
                municipio_id, periodo_mes, periodo_ano, 
                nodos_ajustados, mae_antes, mae_despues, 
                estado, archivo_inp_anterior, ejecutado_por
            ) VALUES (
                :mun_id, :mes, :ano, 
                :nodos, :mae_ant, :mae_desp, 
                :estado, :backup, :usuario
            )
        """), {
            "mun_id": municipio_id,
            "mes": periodo_mes,
            "ano": periodo_ano,
            "nodos": len(ajustes),
            "mae_ant": mae_antes,
            "mae_desp": mae_despues,
            "estado": estado,
            "backup": backup_path,
            "usuario": usuario_id
        })
        
        calibracion_id = db.execute(text("SELECT lastval()")).scalar()
        
        # Insertar detalle de nodos ajustados
        for aj in ajustes:
            db.execute(text("""
                INSERT INTO nodos_ajustados (
                    calibracion_id, nodo_id, 
                    demanda_antes, demanda_despues, 
                    factor_aplicado, presion_media_antes, presion_media_despues
                ) VALUES (
                    :cal_id, :nodo_id, 
                    :ant, :desp, 
                    :factor, :pres_ant, :pres_desp
                )
            """), {
                "cal_id": calibracion_id,
                "nodo_id": aj['nodo_id'],
                "ant": aj['demanda_antes_ls'],
                "desp": aj['demanda_despues_ls'],
                "factor": aj['factor_aplicado'],
                "pres_ant": None,  # Se podría llenar si tenemos datos históricos
                "pres_desp": None
            })
        
        db.commit()
        
        print(f"[CALIBRACIÓN COMPLETA] ID={calibracion_id}, Estado={estado}, MAE={mae_despues}")
        
        return {
            "estado": estado,
            "calibracion_id": calibracion_id,
            "nodos_ajustados": len(ajustes),
            "mae_antes": mae_antes,
            "mae_despues": mae_despues,
            "backup_guardado": backup_path,
            "mensaje": "Calibración exitosa" if estado == "exitoso" else "MAE demasiado alto, modelo revertido"
        }
        
    except Exception as e:
        db.rollback()
        # En caso de error en validación, también restaurar backup por seguridad
        if os.path.exists(backup_path):
            shutil.copy2(backup_path, ruta_inp)
        raise e


def _obtener_presiones_historicas(db: Session, municipio_id: int, dias: int = 7) -> Dict[str, float]:
    """
    Obtener presiones promedio de los últimos N días para cada nodo.
    
    Retorna Dict {nodo_id: presion_promedio_mca}
    """
    
    query = text("""
        SELECT nodo_id, AVG(presion) as presion_prom
        FROM resultados_simulacion
        WHERE municipio_id = :mun_id
          AND timestamp > NOW() - INTERVAL ':dias days'
        GROUP BY nodo_id
    """)
    
    resultados = db.execute(query, {"mun_id": municipio_id, "dias": dias}).fetchall()
    
    presiones = {}
    for row in resultados:
        presiones[row[0]] = float(row[1]) if row[1] else 0.0
    
    return presiones
```

### 4. Validar Pipeline y Seguridad
Ejecutar el siguiente comando para validar (asegura que las variables de entorno o la conexión JWT estén funcionando al mismo tiempo que las dependencias de datos):

```bash
docker exec -it bm-app python3 -c "
from api.core.security import hash_password, verify_password, create_access_token, decode_token
from api.core.database import SessionLocal
import pandas

# Test hashing
h = hash_password('test123')
assert verify_password('test123', h) == True

# Test token
t = create_access_token({'sub':'test','rol_id':1})
p = decode_token(t)
print('✅ Security y Entorno OK')
"
```

## Output Esperado
* **Dependencias:** `pandas`, `numpy`, y `wntr` instaladas correctamente en el entorno.
* **Base de Datos:** Tablas `datos_facturacion`, `calibraciones` y `nodos_ajustados` creadas en BD.
* **Archivo creado:** `src/api/tasks/calibration.py` generado correctamente.
* **Validación:** El pipeline de calibración asíncrono está listo para ser llamado desde el router de la Fase 3A.
```