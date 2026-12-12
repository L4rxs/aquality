# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """
    Configuración global de la aplicación.
    Lee automáticamente las variables de entorno del archivo .env
    """

    database_url: str
    redis_url: str = "redis://redis:6379/0"
    # F13: `REDES`; `MUNICIPIOS` se acepta como alias obsoleto durante una versión
    redes: str = Field(default="cerete", validation_alias=AliasChoices("REDES", "MUNICIPIOS", "redes"))
    inp_dir: str = "/app/epanet/modelos"
    simulation_interval_hours: int = 1
    duration_hours: int = 24
    app_env: str = "production"
    # Sesiones (F2): acceso corto + refresh rotativo en cookie httpOnly
    access_token_minutos: int = 30
    refresh_token_dias: int = 7
    # Límite de intentos de login (contadores en Redis por IP y por usuario)
    login_max_fallos: int = 10
    login_bloqueo_minutos: int = 15
    # Hay un worker que consume la cola `ml` (perfil `ml` en producción).
    # Si es False, el beat no programa tareas de IA.
    ml_habilitado: bool = False
    # Particionado mensual (F8). Meses de particiones que se crean por
    # adelantado y retención en meses completos además del mes en curso
    # (0 = sin límite: no se borra nada). La telemetría cruda además se
    # limpia a los 7 días (``limpiar_telemetria_raw``).
    particiones_meses_adelante: int = 3
    retencion_resultados_simulacion_meses: int = 0
    retencion_telemetria_raw_meses: int = 1
    retencion_mediciones_campo_meses: int = 0

    model_config = {"env_file": ".env", "extra": "ignore"}


# Instancia global de las configuraciones
settings = Settings()

# =============================================================================
# LEGACY COMPATIBILITY WRAPPERS
# =============================================================================
# Funciones añadidas para evitar romper el código antiguo existente no reescrito.

ROOT_DIR = Path(__file__).parent.parent.parent


def get_database_url():
    """Legacy compatibility wrapper para código clásico."""
    return settings.database_url


def get_simulation_interval():
    """Legacy compatibility wrapper para código clásico."""
    return settings.simulation_interval_hours
