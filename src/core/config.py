import os
import logging
from pathlib import Path
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Try to find the .env file in the root directory (parent of src)
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
ENV_PATH = ROOT_DIR / '.env'

def load_environment():
    """Carga las variables de entorno desde .env"""
    if ENV_PATH.exists():
        load_dotenv(ENV_PATH)
        logger.info(f"Variables de entorno cargadas desde {ENV_PATH}")
    else:
        logger.warning(f"Archivo .env no encontrado en {ENV_PATH}")

def get_database_url() -> str:
    """Obtiene la URL de conexion a la base de datos"""
    db_url = os.getenv('DATABASE_URL_HOST') or os.getenv('DATABASE_URL')
    if not db_url:
        raise ValueError(
            "DATABASE_URL_HOST o DATABASE_URL no esta configurada. "
            "Verifica el archivo .env"
        )
    return db_url

def get_simulation_interval() -> int:
    """Obtiene el intervalo de simulacion en horas"""
    return int(os.getenv('SIMULATION_INTERVAL_HOURS', 1))

# Cargar automáticamente al importar el módulo de config
load_environment()
