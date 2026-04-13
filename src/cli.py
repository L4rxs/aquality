import argparse
import sys
from src.db.database import check_database, get_connection
from src.core.config import get_database_url
from src.epanet.importer import import_all, importar, get_default_inp_path
from src.epanet.simulator import simulate_all

def parse_args():
    parser = argparse.ArgumentParser(
        description='BlueMetrics - Orquestador del Gemelo Digital Hidraulico'
    )
    parser.add_argument('--check', action='store_true', help='Verificar BD')
    parser.add_argument('--status', action='store_true', help='Mostrar estado')
    parser.add_argument('--import', dest='import_muni', help='Importar un municipio')
    parser.add_argument('--simulate', action='store_true', help='Correr simulacion')
    parser.add_argument('--no-scheduler', action='store_true', help='Sin scheduler')
    parser.add_argument('--verbose', '-v', action='store_true', help='Modo verbose')
    return parser.parse_args()

def handle_args(args, scheduler):
    """Devuelve True si manejó un comando interactivo, False si se debe iniciar modo demonio"""
    if args.check:
        if check_database():
            print("\nVerificacion exitosa")
        else:
            sys.exit(1)
        return True

    if args.status:
        # Simplificado para mostrar el estado desde la DB
        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM municipios WHERE activo = TRUE")
            activos = cur.fetchone()[0]
            cur.close()
            conn.close()
            print(f"Estado de DB - OK. Municipios activos: {activos}")
            print(f"Scheduler corriendo: {'SI' if scheduler.is_running() else 'NO'}")
        except Exception as e:
            print(f"Error: {e}")
        return True

    if args.import_muni:
        try:
            result = importar(str(get_default_inp_path(args.import_muni)), args.import_muni)
            print(f"Importacion exitosa: {result}")
        except Exception as e:
            print(f"Error importando: {e}")
            sys.exit(1)
        return True

    if args.simulate:
        simulate_all(duration_hours=24)
        return True

    return False
