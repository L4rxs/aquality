import os
import sys
from datetime import datetime, timedelta
import random

# Agregar el directorio raíz al path para poder importar src
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))

from sqlalchemy.orm import Session
from api.deps import SessionLocal
from sqlalchemy import text

def seed_demo_data():
    db = SessionLocal()
    try:
        # Asegurar que existan lecturas_kpis recientes para que Dashboard no muestre ceros
        print("Insertando KPIs recientes para dashboard (últimas 48h)...")
        now = datetime.now()
        
        # Telemetria demo 48h: presiones en nodos de Cereté (municipio 1)
        nodos = [r[0] for r in db.execute(text(
            "SELECT id FROM nodos WHERE municipio_id = 1 AND tipo = 'junction' LIMIT 5"
        )).fetchall()] or ['J-001']
        for i in range(48):
            dt = now - timedelta(hours=i)
            for nid in nodos:
                db.execute(text("""
                    INSERT INTO telemetria_raw (municipio_id, nodo_id, timestamp, tipo_sensor, valor, calidad_dato)
                    VALUES (1, :nid, :dt, 'presion', :val, 'valido')
                    ON CONFLICT DO NOTHING
                """), {"nid": nid, "dt": dt, "val": round(random.uniform(25.0, 45.0), 2)})

        # Alertas demo activas (esquema vigente)
        db.execute(text("""
            INSERT INTO alertas (municipio_id, nodo_id, tipo, severidad, valor_actual, descripcion, activa)
            VALUES (1, 'J-14', 'presion_baja', 'alta', 8.5, 'Presión en Nodo J-14 por debajo de 10mca', TRUE)
        """))

        db.execute(text("""
            INSERT INTO alertas (municipio_id, nodo_id, tipo, severidad, valor_actual, descripcion, activa)
            VALUES (1, 'T-02', 'calidad', 'critical', 0.2, 'Cloro < 0.3 mg/L en Tanque T-02', TRUE)
        """))

        db.commit()
        print("✅ Datos demo insertados exitosamente.")
    except Exception as e:
        db.rollback()
        print(f"❌ Error insertando datos: {e}")
    finally:
        db.close()

if __name__ == '__main__':
    seed_demo_data()
