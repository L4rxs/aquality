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
        
        # Insertar 48 horas de KPIs simulados
        for i in range(48):
            dt = now - timedelta(hours=i)
            # Presiones promedio (48h)
            db.execute(text("""
                INSERT INTO lecturas_kpis (municipio_id, fecha, kpi_tipo, valor, detalles)
                VALUES (1, :dt, 'presion_promedio_48h', :val, '{"fuente": "seed_demo"}')
            """), {"dt": dt, "val": round(random.uniform(25.0, 45.0), 2)})
            
            # IANC por sector
            db.execute(text("""
                INSERT INTO lecturas_kpis (municipio_id, fecha, kpi_tipo, valor, detalles)
                VALUES (1, :dt, 'ianc_sector_norte', :val, '{"fuente": "seed_demo"}')
            """), {"dt": dt, "val": round(random.uniform(0.1, 0.4), 3)})
            
            db.execute(text("""
                INSERT INTO lecturas_kpis (municipio_id, fecha, kpi_tipo, valor, detalles)
                VALUES (1, :dt, 'ianc_sector_sur', :val, '{"fuente": "seed_demo"}')
            """), {"dt": dt, "val": round(random.uniform(0.05, 0.2), 3)})
        
        # Alertas críticas activas
        db.execute(text("""
            INSERT INTO alertas (municipio_id, fecha, severidad, tipo, mensaje, activa)
            VALUES (1, :dt, 'ALTA', 'presion_baja', 'Presión en Nodo J-14 por debajo de 10mca', TRUE)
        """), {"dt": now - timedelta(hours=1)})
        
        db.execute(text("""
            INSERT INTO alertas (municipio_id, fecha, severidad, tipo, mensaje, activa)
            VALUES (1, :dt, 'CRITICA', 'cloro_residual', 'Cloro < 0.3 mg/L en Tanque T-02', TRUE)
        """), {"dt": now - timedelta(minutes=30)})

        db.commit()
        print("✅ Datos demo insertados exitosamente.")
    except Exception as e:
        db.rollback()
        print(f"❌ Error insertando datos: {e}")
    finally:
        db.close()

if __name__ == '__main__':
    seed_demo_data()
