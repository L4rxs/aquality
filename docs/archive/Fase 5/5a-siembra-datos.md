# 🌾 STEP 5A — Siembra de Datos Históricos

## Objetivo
Crear un script que genere 30 días de datos históricos realistas en `resultados_simulacion` para que N-HiTS tenga suficiente material de entrenamiento.

## Contexto Crítico
- La tabla `resultados_simulacion` tiene datos de simulación reales pero insuficientes (menos de 14 días continuos por nodo).
- N-HiTS requiere mínimo 336 registros por nodo (14 días × 24 horas).
- STUMPY requiere mínimo 7 días para calcular Matrix Profile con `m=24`.
- No podemos "inventar" datos al azar: deben ser hidráulicamente coherentes (la presión de un nodo afecta a sus vecinos).

## Solución
Ejecutar la simulación WNTR real 720 veces (30 días × 24 horas), cada vez con una pequeña variación de demanda (±5%) para simular comportamiento humano real. Esto genera datos 100% hidráulicamente coherentes porque salen del motor WNTR, no de un random.

## Archivo a Crear
`src/scripts/sembrar_datos.py`

## Código a Generar

```python
#!/usr/bin/env python3
"""
Siembra de datos históricos para entrenamiento de IA.
Ejecuta 720 simulaciones WNTR (30 días × 24 horas) con variación de demanda.
"""
import os
import sys
import random
import numpy as np
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Agregar src al path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import text
from src.core.database import SessionLocal
from src.core.config import settings

import wntr

# Configuración
DIAS_A_SEMBRAR = 30
VARIACION_DEMANDA_PCT = 0.05  # ±5%
HORAS_DEMANDA_PICO = [7, 8, 12, 18, 19]  # Horas donde la variación es mayor


def obtener_nodos_municipio(db, municipio_codigo: str):
    """Retorna lista de nodos del municipio."""
    result = db.execute(text("""
        SELECT n.id FROM nodos n
        JOIN municipios m ON n.municipio_id = m.id
        WHERE m.codigo = :cod AND n.activo = TRUE
    """), {"cod": municipio_codigo})
    return [row[0] for row in result]


def sembrar_municipio(municipio_codigo: str):
    """Ejecuta simulaciones WNTR para generar historial de un municipio."""
    inp_path = settings.ruta_inp(municipio_codigo)
    
    if not os.path.exists(inp_path):
        print(f"❌ No encontrado: {inp_path}")
        return 0

    print(f"🔄 Sembrando {municipio_codigo}...")
    wn = wntr.network.WaterNetworkModel(inp_path)
    
    # Obtener nodo_entrada para identificar municipio en BD
    with SessionLocal() as db:
        mun_result = db.execute(text(
            "SELECT id FROM municipios WHERE codigo = :cod"
        ), {"cod": municipio_codigo}).fetchone()
        if not mun_result:
            print(f"❌ Municipio {municipio_codigo} no en BD")
            return 0
        municipio_id = mun_result[0]

    total_registros = 0
    ahora = datetime.now(timezone.utc)
    inicio = ahora - timedelta(days=DIAS_A_SEMBRAR)

    for dia in range(DIAS_A_SEMBRAR):
        for hora in range(24):
            timestamp = inicio + timedelta(days=dia, hours=hora)
            
            # Crear copia limpia del modelo
            wn_temp = wntr.network.WaterNetworkModel(inp_path)
            
            # Aplicar variación de demanda
            for nombre in wn_temp.junction_name_list:
                nodo = wn_temp.get_node(nombre)
                if hasattr(nodo, 'demand_timeseries_list') and nodo.demand_timeseries_list:
                    base = float(nodo.demand_timeseries_list[0].base_value)
                    if base > 0:
                        # Variación mayor en horas pico
                        factor = 1.0 + random.uniform(-VARIACION_DEMANDA_PCT, VARIACION_DEMANDA_PCT)
                        if hora in HORAS_DEMANDA_PICO:
                            factor += random.uniform(0, 0.10)  # +0-10% extra en pico
                        nueva_demanda = base * factor
                        nodo.demand_timeseries_list[0].base_value = nueva_demanda
            
            # Simular
            sim = wntr.sim.EpanetSimulator(wn_temp)
            res = sim.run_sim()
            
            presiones = res.node["pressure"]
            demandas = res.node["demand"]
            
            registros = []
            for nodo_id in presiones.columns:
                p = float(presiones.iloc[hora][nodo_id])
                d = float(demandas.iloc[hora][nodo_id])
                registros.append({
                    "municipio_id": municipio_id,
                    "nodo_id": nodo_id,
                    "timestamp": timestamp,
                    "presion": p,
                    "demanda": d,
                })
            
            # Insertar en BD
            with SessionLocal() as db:
                for i in range(0, len(registros), 5000):
                    db.execute(text("""
                        INSERT INTO resultados_simulacion 
                        (municipio_id, nodo_id, timestamp, presion, demanda)
                        VALUES (:municipio_id, :nodo_id, :timestamp, :presion, :demanda)
                        ON CONFLICT DO NOTHING
                    """), registros[i:i+5000])
                db.commit()
            
            total_registros += len(registros)
            
            # Progress cada 24 horas
            if hora == 23:
                print(f"  Día {dia+1}/{DIAS_A_SEMBRAR} — {timestamp.strftime('%Y-%m-%d')} — {len(registros)} registros")

    print(f"✅ {municipio_codigo}: {total_registros:,} registros insertados")
    return total_registros


def main():
    municipios = settings.MUNICIPIOS
    total_general = 0
    
    print(f"🌍 Iniciando siembra: {DIAS_A_SEMBRAR} días para {len(municipios)} municipios")
    print(f"   Variación de demanda: ±{VARIACION_DEMANDA_PCT*100}%")
    print(f"   Total simulaciones: {DIAS_A_SEMBRAR * 24 * len(municipios)}")
    print()
    
    for mun in municipios:
        total_general += sembrar_municipio(mun)
    
    print()
    print(f"🎯 TOTAL: {total_general:,} registros insertados")
    
    # Verificación
    with SessionLocal() as db:
        stats = db.execute(text("""
            SELECT 
                COUNT(*) as total,
                COUNT(DISTINCT nodo_id) as nodos,
                MIN(timestamp) as desde,
                MAX(timestamp) as hasta
            FROM resultados_simulacion
        """)).fetchone()
        print(f"📊 BD: {stats[0]:,} registros, {stats[1]} nodos, {stats[2]} a {stats[3]}")


if __name__ == "__main__":
    main()
```

## Ejecución

```bash
# Dentro del contenedor API:
docker exec -e PYTHONPATH=/app/src bm_app python src/scripts/sembrar_datos.py

# O desde el host si tienes el venv activado:
python src/scripts/sembrar_datos.py
```

## Tiempo Estimado
- 1 simulación WNTR: ~0.5 segundos
- 720 simulaciones × 4 municipios = 2,880 simulaciones
- Total: ~25-30 minutos

## Verificación Post-Ejecución

```sql
-- Ejecutar en psql:
SELECT 
    COUNT(*) as total_registros,
    COUNT(DISTINCT nodo_id) as nodos_con_datos,
    MIN(timestamp) as fecha_minima,
    MAX(timestamp) as fecha_maxima,
    COUNT(DISTINCT timestamp) as horas_unicas
FROM resultados_simulacion;

-- Verificar que cada nodo tiene suficientes registros:
SELECT 
    nodo_id,
    COUNT(*) as registros,
    COUNT(*) >= 336 as suficientes_para_nhits
FROM resultados_simulacion
GROUP BY nodo_id
ORDER BY registros ASC
LIMIT 10;
```

## ⚠️ Errores Comunes

| Error | Causa | Fix |
|-------|-------|-----|
| `KeyError: 'pressure'` | WNTR no generó resultados | Verificar que el .inp tiene nodos con demanda > 0 |
| `ON CONFLICT DO NOTHING` no inserta | Ya hay datos en ese timestamp | Usar `TRUNCATE resultados_simulacion` antes de sembrar si quieres datos limpios |
| `conexion cerrada` | Muchos inserts sin commit | El batch de 5000 ya maneja esto |