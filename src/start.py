#!/usr/bin/env python3
"""
================================================================================
BlueMetrics - Orquestador Principal (start.py)
================================================================================
MVP Base - Fase 0 "Core Digital Twin Local"

Este script orquesta el gemelo digital hidraulico:
1. Verifica conexion a la base de datos
2. Ejecuta importaciones pendientes si hay archivos .inp nuevos
3. Inicia el scheduler de simulaciones horarias
4. Proporciona interfaz de comandos

Uso:
    python3 start.py                      # Iniciar todo el sistema
    python3 start.py --check            # Solo verificar BD
    python3 start.py --import cerete    # Importar un municipio
    python3 start.py --simulate        # Correr simulacion una vez
    python3 start.py --status          # Ver estado del sistema

================================================================================
"""

import os
import sys
import time
import logging
import argparse
import threading
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Any

# Agregar raiz al path para que 'from src...' funcione correctamente
sys.path.insert(0, str(Path(__file__).parent.parent))

# Configuracion de logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


class GemeloHidraulico:
    """
    Clase principal que orquesta el gemelo digital hidraulico
    """

    def __init__(self):
        self.running = False
        self.simulation_thread = None
        self.stop_event = threading.Event()

        # Cargar entorno
        self.load_environment()

        # Configuracion
        self.simulation_interval = int(os.getenv('SIMULATION_INTERVAL_HOURS', 1))
        self.db_url = os.getenv('DATABASE_URL_HOST') or os.getenv('DATABASE_URL')

    def load_environment(self):
        """Carga las variables de entorno desde .env"""
        env_path = Path(__file__).parent.parent / '.env'
        if env_path.exists():
            from dotenv import load_dotenv
            load_dotenv(env_path)
            logger.info(f"Variables de entorno cargadas desde {env_path}")
        else:
            logger.warning(f"Archivo .env no encontrado en {env_path}")

    def check_database(self) -> bool:
        """Verifica la conexion a la base de datos"""
        try:
            import psycopg2

            conn = psycopg2.connect(self.db_url)
            cur = conn.cursor()

            # Verificar PostGIS
            cur.execute("SELECT PostGIS_Version()")
            postgis_version = cur.fetchone()[0]
            logger.info(f"PostGIS: {postgis_version}")

            # Verificar tablas
            cur.execute("""
                SELECT COUNT(*) FROM information_schema.tables
                WHERE table_schema = 'public'
                AND table_name IN ('municipios', 'nodos', 'tuberias')
            """)
            tables_count = cur.fetchone()[0]
            logger.info(f"Tablas del sistema: {tables_count}/3")

            # Verificar municipios
            cur.execute("SELECT COUNT(*) FROM municipios WHERE activo = TRUE")
            muni_count = cur.fetchone()[0]
            logger.info(f"Municipios activos: {muni_count}")

            # Verificar nodos
            cur.execute("SELECT COUNT(*) FROM nodos")
            nodos_count = cur.fetchone()[0]
            logger.info(f"Nodos en base de datos: {nodos_count}")

            # Verificar simulaciones recientes
            cur.execute("""
                SELECT MAX(timestamp) FROM resultados_simulacion
            """)
            last_sim = cur.fetchone()[0]
            if last_sim:
                logger.info(f"Ultima simulacion: {last_sim}")
            else:
                logger.warning("No hay simulaciones en la base de datos")

            cur.close()
            conn.close()

            return True

        except ImportError:
            logger.error("psycopg2 no esta instalado. Ejecuta: pip install psycopg2-binary")
            return False

        except Exception as e:
            logger.error(f"Error conectando a la base de datos: {e}")
            return False

    def check_inp_files(self) -> Dict[str, Path]:
        """Verifica que archivos .inp existen por municipio"""
        script_dir = Path(__file__).parent.parent
        modelos_dir = script_dir / 'epanet' / 'modelos'

        available = {}

        if not modelos_dir.exists():
            logger.warning(f"Directorio de modelos no encontrado: {modelos_dir}")
            return available

        for muni_dir in modelos_dir.iterdir():
            if muni_dir.is_dir():
                inp_file = muni_dir / 'red_activa.inp'
                if inp_file.exists():
                    available[muni_dir.name] = inp_file
                    logger.info(f"Archivo encontrado: {inp_file}")
                else:
                    logger.debug(f"No hay .inp en: {muni_dir}")

        return available

    def import_pending_files(self) -> List[str]:
        """Importa archivos .inp que no esten en la base de datos"""
        imported = []

        try:
            import psycopg2

            available_files = self.check_inp_files()

            if not available_files:
                logger.info("No hay archivos .inp pendientes por importar")
                return imported

            conn = psycopg2.connect(self.db_url)
            cur = conn.cursor()

            for muni_code, inp_path in available_files.items():
                # Verificar si ya esta importado
                cur.execute("""
                    SELECT COUNT(*) FROM nodos
                    WHERE municipio_id = (
                        SELECT id FROM municipios WHERE codigo = %s
                    )
                """, (muni_code,))

                count = cur.fetchone()[0]

                if count == 0:
                    logger.info(f"Importando {muni_code}...")
                    try:
                        # Importar usando el script
                        from src.importar_red import importar
                        result = importar(str(inp_path), muni_code)
                        if result['success']:
                            imported.append(muni_code)
                            logger.info(f"Importacion exitosa: {result['nodos']} nodos")
                    except Exception as e:
                        logger.error(f"Error importando {muni_code}: {e}")
                else:
                    logger.debug(f"{muni_code} ya esta importado ({count} nodos)")

            cur.close()
            conn.close()

        except Exception as e:
            logger.error(f"Error en importacion: {e}")

        return imported

    def run_simulation(self):
        """Ejecuta una simulacion para todos los municipios"""
        try:
            from src.simular import simulate_all

            logger.info("=" * 60)
            logger.info("INICIANDO SIMULACION")
            logger.info("=" * 60)

            results = simulate_all(duration_hours=24, test_mode=False)

            logger.info("=" * 60)
            logger.info("RESULTADOS DE SIMULACION")
            logger.info("=" * 60)

            for r in results:
                if r.get('success'):
                    logger.info(
                        f"{r['municipio']}: {r['nodos']} nodos, "
                        f"{r['registros']} registros, {r['tiempo_segundos']}s"
                    )
                else:
                    logger.error(f"{r['municipio']}: {r.get('error')}")

        except Exception as e:
            logger.error(f"Error en simulacion: {e}")

    def simulation_loop(self):
        """Bucle de simulacion que corre cada hora"""
        logger.info(f"Scheduler iniciado - intervalo: {self.simulation_interval} hora(s)")

        while not self.stop_event.is_set():
            try:
                self.run_simulation()

                # Dormir hasta la proxima simulacion
                # Calcular tiempo hasta la siguiente hora
                now = datetime.now(timezone.utc)
                next_hour = now.replace(minute=0, second=0, microsecond=0)
                next_hour += timezone(timedelta(hours=self.simulation_interval))

                sleep_seconds = (next_hour - now).total_seconds()
                logger.info(f"Proxima simulacion en {sleep_seconds/3600:.1f} horas")

                # Dormir en intervalos para poder detener rapidamente
                for _ in range(int(sleep_seconds)):
                    if self.stop_event.is_set():
                        break
                    time.sleep(1)

            except KeyboardInterrupt:
                logger.info("Interrumpido por usuario")
                break
            except Exception as e:
                logger.error(f"Error en bucle de simulacion: {e}")
                time.sleep(60)  # Esperar 1 minuto antes de reintentar

        logger.info("Scheduler detenido")

    def start_scheduler(self):
        """Inicia el scheduler de simulaciones en un hilo separado"""
        if self.simulation_thread and self.simulation_thread.is_alive():
            logger.warning("Scheduler ya esta corriendo")
            return

        self.stop_event.clear()
        self.simulation_thread = threading.Thread(
            target=self.simulation_loop,
            daemon=True,
            name="SimulationScheduler"
        )
        self.simulation_thread.start()
        logger.info("Scheduler iniciado en segundo plano")

    def stop_scheduler(self):
        """Detiene el scheduler de simulaciones"""
        if self.simulation_thread and self.simulation_thread.is_alive():
            logger.info("Deteniendo scheduler...")
            self.stop_event.set()
            self.simulation_thread.join(timeout=10)
            logger.info("Scheduler detenido")

    def get_status(self) -> Dict[str, Any]:
        """Obtiene el estado actual del sistema"""
        status = {
            'database': False,
            'municipios_activos': 0,
            'nodos_totales': 0,
            'ultima_simulacion': None,
            'archivos_inp': 0,
            'scheduler_running': False
        }

        try:
            import psycopg2

            conn = psycopg2.connect(self.db_url)
            cur = conn.cursor()

            # Database
            status['database'] = True

            # Municipios
            cur.execute("SELECT COUNT(*) FROM municipios WHERE activo = TRUE")
            status['municipios_activos'] = cur.fetchone()[0]

            # Nodos
            cur.execute("SELECT COUNT(*) FROM nodos")
            status['nodos_totales'] = cur.fetchone()[0]

            # Ultima simulacion
            cur.execute("SELECT MAX(timestamp) FROM resultados_simulacion")
            last_sim = cur.fetchone()[0]
            status['ultima_simulacion'] = str(last_sim) if last_sim else None

            cur.close()
            conn.close()

        except Exception as e:
            logger.error(f"Error obteniendo status: {e}")

        status['archivos_inp'] = len(self.check_inp_files())
        status['scheduler_running'] = (
            self.simulation_thread is not None and
            self.simulation_thread.is_alive()
        )

        return status

    def print_status(self):
        """Imprime el estado del sistema"""
        status = self.get_status()

        print("\n" + "=" * 60)
        print("ESTADO DEL GEMELO DIGITAL HIDRAULICO")
        print("=" * 60)

        print(f"Base de datos:        {'OK' if status['database'] else 'ERROR'}")
        print(f"Municipios activos:   {status['municipios_activos']}")
        print(f"Nodos totales:        {status['nodos_totales']}")
        print(f"Archivos .inp:        {status['archivos_inp']}")
        print(f"Scheduler corriendo:  {'SI' if status['scheduler_running'] else 'NO'}")
        print(f"Ultima simulacion:    {status['ultima_simulacion'] or 'NUNCA'}")

        print("=" * 60)


def main():
    """Funcion principal"""
    parser = argparse.ArgumentParser(
        description='BlueMetrics - Orquestador del Gemelo Digital Hidraulico',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
    python3 start.py                  # Iniciar sistema completo
    python3 start.py --check        # Verificar BD
    python3 start.py --status       # Ver estado
    python3 start.py --import cerete # Importar municipio
    python3 start.py --simulate     # Correr simulacion una vez
    python3 start.py --no-scheduler  # Iniciar sin scheduler
        """
    )

    parser.add_argument(
        '--check',
        action='store_true',
        help='Solo verificar conexion a la base de datos'
    )

    parser.add_argument(
        '--status',
        action='store_true',
        help='Mostrar estado del sistema'
    )

    parser.add_argument(
        '--import',
        dest='import_muni',
        help='Importar un municipio especifico'
    )

    parser.add_argument(
        '--simulate',
        action='store_true',
        help='Correr simulacion una vez'
    )

    parser.add_argument(
        '--no-scheduler',
        action='store_true',
        help='No iniciar el scheduler automatico'
    )

    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Modo verbose'
    )

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # Crear instancia del orquestador
    gemelo = GemeloHidraulico()

    # Modo verificacion
    if args.check:
        if gemelo.check_database():
            print("\nVerificacion exitosa - Base de datos OK")
            sys.exit(0)
        else:
            print("\nError en verificacion - Revisar logs")
            sys.exit(1)

    # Modo estado
    if args.status:
        gemelo.print_status()
        sys.exit(0)

    # Modo importacion
    if args.import_muni:
        inp_files = gemelo.check_inp_files()
        if args.import_muni in inp_files:
            try:
                from src.importar_red import importar
                result = importar(str(inp_files[args.import_muni]), args.import_muni)
                print(f"\nImportacion exitosa:")
                print(f"  Nodos: {result['nodos']}")
                print(f"  Tuberias: {result['tuberias']}")
            except Exception as e:
                print(f"\nError importando: {e}")
                sys.exit(1)
        else:
            print(f"\nArchivo .inp no encontrado para: {args.import_muni}")
            sys.exit(1)
        sys.exit(0)

    # Modo simulacion unica
    if args.simulate:
        gemelo.run_simulation()
        sys.exit(0)

    # Modo completo - iniciar sistema
    print("\n" + "=" * 60)
    print("BLUEMETRICS - GEMELO DIGITAL HIDRAULICO")
    print("MVP Base - Fase 0")
    print("=" * 60)

    # 1. Verificar base de datos
    print("\n[1/4] Verificando base de datos...")
    if not gemelo.check_database():
        print("ERROR: No se puede conectar a la base de datos")
        print("Verifica que PostgreSQL este corriendo y las credenciales sean correctas")
        sys.exit(1)
    print("OK")

    # 2. Verificar archivos .inp
    print("\n[2/4] Verificando archivos .inp...")
    inp_files = gemelo.check_inp_files()
    print(f"Archivos encontrados: {len(inp_files)}")
    for muni, path in inp_files.items():
        print(f"  - {muni}: {path}")

    # 3. Importar pendientes
    print("\n[3/4] Importando archivos pendientes...")
    imported = gemelo.import_pending_files()
    if imported:
        print(f"Importados: {', '.join(imported)}")
    else:
        print("No hay archivos pendientes por importar")

    # 4. Iniciar scheduler
    print("\n[4/4] Iniciando scheduler...")
    if args.no_scheduler:
        print("Scheduler deshabilitado (--no-scheduler)")
    else:
        gemelo.start_scheduler()
        print("OK - Simulacion automatica cada hora")

    # Imprimir estado final
    gemelo.print_status()

    # Mensaje de continuacion
    print("\n" + "=" * 60)
    print("SISTEMA INICIADO")
    print("=" * 60)
    print("Comandos disponibles:")
    print("  Ctrl+C          - Detener")
    print("  python3 start.py --status  - Ver estado")
    print("  python3 start.py --simulate - Correr simulacion ahora")
    print("=" * 60 + "\n")

    # Mantener el proceso corriendo
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nDeteniendo sistema...")
        gemelo.stop_scheduler()
        print("Sistema detenido")


if __name__ == '__main__':
    main()
