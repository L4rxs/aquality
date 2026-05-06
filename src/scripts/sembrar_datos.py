#!/usr/bin/env python3
"""
Siembra de datos históricos para entrenamiento de IA.
Ejecuta 720 simulaciones WNTR (30 días × 24 horas) con variación de demanda.

Ejecutar dentro del contenedor:
    docker exec -e PYTHONPATH=/app/src bm_app python -u src/scripts/sembrar_datos.py
"""
import os
import sys
import random
import warnings
import numpy as np
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Suprimir warnings de convergencia de WNTR (son normales para variaciones de demanda)
warnings.filterwarnings("ignore", message="Simulation did not converge")

# Agregar src al path para imports del proyecto
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import text
from api.core.database import SessionLocal

import wntr

# ─── Configuración ───────────────────────────────────────────────────────────
DIAS_A_SEMBRAR = 30
VARIACION_DEMANDA_PCT = 0.05  # ±5%
HORAS_DEMANDA_PICO = [7, 8, 12, 18, 19]  # Horas donde la variación es mayor

# Directorio de modelos INP (dentro del contenedor Docker)
INP_DIR = os.getenv("INP_DIR_DOCKER", os.getenv("INP_DIR", "/app/epanet/modelos"))
if ":" in INP_DIR:
    INP_DIR = "/app/epanet/modelos"

# Municipios activos (desde variable de entorno o valor por defecto)
MUNICIPIOS = os.getenv("MUNICIPIOS", "cerete,cienaga_de_oro,sahagun,san_carlos").split(",")


def obtener_ruta_inp(municipio_codigo: str) -> str:
    """Retorna la ruta al .inp activo del municipio."""
    carpeta = os.path.join(INP_DIR, municipio_codigo)
    if not os.path.isdir(carpeta):
        return None
    for nombre in os.listdir(carpeta):
        if nombre.endswith(".inp"):
            return os.path.join(carpeta, nombre)
    return None


def sembrar_municipio(municipio_codigo: str) -> int:
    """Ejecuta simulaciones WNTR para generar historial de un municipio."""
    inp_path = obtener_ruta_inp(municipio_codigo)

    if not inp_path or not os.path.exists(inp_path):
        print(f"❌ No encontrado INP para: {municipio_codigo}")
        return 0

    # Obtener municipio_id de la BD
    with SessionLocal() as db:
        mun_result = db.execute(text(
            "SELECT id FROM municipios WHERE codigo = :cod"
        ), {"cod": municipio_codigo}).fetchone()
        if not mun_result:
            print(f"❌ Municipio {municipio_codigo} no encontrado en BD")
            return 0
        municipio_id = mun_result[0]

    print(f"🔄 Sembrando {municipio_codigo} (id={municipio_id})...", flush=True)
    print(f"   INP: {inp_path}", flush=True)

    total_registros = 0
    ahora = datetime.now(timezone.utc)
    inicio = ahora - timedelta(days=DIAS_A_SEMBRAR)

    for dia in range(DIAS_A_SEMBRAR):
        for hora in range(24):
            timestamp = inicio + timedelta(days=dia, hours=hora)

            # Crear copia limpia del modelo para cada simulación
            wn_temp = wntr.network.WaterNetworkModel(inp_path)

            # Aplicar variación de demanda para simular comportamiento humano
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

            # Ejecutar simulación WNTR (WNTRSimulator es compatible con todos los .inp)
            try:
                sim = wntr.sim.WNTRSimulator(wn_temp)
                res = sim.run_sim()
            except Exception as e:
                print(f"  ⚠️ Error simulación día {dia+1} hora {hora}: {e}")
                continue

            presiones = res.node["pressure"]
            demandas = res.node["demand"]

            registros = []
            for nodo_id in presiones.columns:
                try:
                    p = float(presiones.iloc[0][nodo_id])
                    d = float(demandas.iloc[0][nodo_id]) * 1000  # m3/s → L/s
                except (IndexError, KeyError):
                    continue
                registros.append({
                    "municipio_id": municipio_id,
                    "nodo_id": nodo_id,
                    "timestamp": timestamp,
                    "presion": round(p, 4),
                    "demanda": round(d, 6),
                })

            # Insertar en BD en batches
            if registros:
                with SessionLocal() as db:
                    for i in range(0, len(registros), 5000):
                        batch = registros[i:i+5000]
                        db.execute(text("""
                            INSERT INTO resultados_simulacion 
                            (municipio_id, nodo_id, timestamp, presion, demanda)
                            VALUES (:municipio_id, :nodo_id, :timestamp, :presion, :demanda)
                            ON CONFLICT (municipio_id, nodo_id, timestamp) DO NOTHING
                        """), batch)
                    db.commit()

            total_registros += len(registros)

            # Progress cada día completado
            if hora == 23:
                print(f"  Día {dia+1}/{DIAS_A_SEMBRAR} — {timestamp.strftime('%Y-%m-%d')} — {len(registros)} nodos/hora", flush=True)

    print(f"✅ {municipio_codigo}: {total_registros:,} registros insertados")
    return total_registros


def main():
    print(f"🌍 Iniciando siembra: {DIAS_A_SEMBRAR} días para {len(MUNICIPIOS)} municipios")
    print(f"   Variación de demanda: ±{VARIACION_DEMANDA_PCT*100}%")
    print(f"   Total simulaciones estimadas: {DIAS_A_SEMBRAR * 24 * len(MUNICIPIOS)}")
    print()

    total_general = 0
    for mun in MUNICIPIOS:
        mun = mun.strip()
        total_general += sembrar_municipio(mun)

    print()
    print(f"🎯 TOTAL: {total_general:,} registros insertados")

    # Verificación final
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

        # Verificar nodos con suficientes registros para N-HiTS
        min_check = db.execute(text("""
            SELECT nodo_id, COUNT(*) as registros
            FROM resultados_simulacion
            GROUP BY nodo_id
            ORDER BY registros ASC
            LIMIT 5
        """)).fetchall()
        print(f"\n📋 Nodos con menos registros:")
        for row in min_check:
            suficiente = "✅" if row[1] >= 336 else "❌"
            print(f"   {suficiente} {row[0]}: {row[1]} registros")


if __name__ == "__main__":
    main()
