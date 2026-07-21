import sys
import time
import logging
from pathlib import Path

# Agregar raíz al path para las importaciones src.*
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.cli import parse_args, handle_args
from src.orchestrator.scheduler import SimulationScheduler
from src.db.database import check_database

# Configure root logger
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def main():
    args = parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    gemelo_scheduler = SimulationScheduler()
    
    # Manejar comandos que no inician el servicio completo
    if handle_args(args, gemelo_scheduler):
        sys.exit(0)

    # Modo completo - iniciar sistema
    print("\n" + "=" * 60)
    print("BLUEMETRICS - GEMELO DIGITAL HIDRAULICO")
    print("MVP Base - Fase 1")
    print("=" * 60)

    # 1. Verificar base de datos
    print("\n[1/3] Verificando base de datos...")
    if not check_database():
        print("ERROR: No se puede conectar a la base de datos")
        sys.exit(1)
    print("OK")

    # 4. Iniciar scheduler
    print("\n[2/3] Iniciando scheduler...")
    if args.no_scheduler:
        print("Scheduler deshabilitado (--no-scheduler)")
    else:
        gemelo_scheduler.start()
        print("OK - Simulacion automatica iniciada")

    print("\n" + "=" * 60)
    print("SISTEMA INICIADO")
    print("=" * 60)
    print("Comandos disponibles:")
    print("  Ctrl+C          - Detener")
    print("=" * 60 + "\n")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nDeteniendo sistema...")
        gemelo_scheduler.stop()
        print("Sistema detenido")

if __name__ == '__main__':
    main()
