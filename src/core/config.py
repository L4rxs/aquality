# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """
    Global configuration of the application.
    Reads the environment variables from the .env file.
    """

    database_url: str
    redis_url: str = "redis://redis:6379/0"
    # E0b: longest a query of the API may run, in ms (0 = no limit). Only the API process applies it (api.main).
    db_statement_timeout_ms: int = Field(default=30_000, ge=0)
    # F13: `REDES`; `MUNICIPIOS` is accepted as a deprecated alias for one version
    redes: str = Field(default="cerete", validation_alias=AliasChoices("REDES", "MUNICIPIOS", "redes"))
    inp_dir: str = "/app/epanet/modelos"
    simulation_interval_hours: int = 1
    duration_hours: int = 24
    app_env: str = "production"
    # Sessions (F2): short access + rotating refresh token in an httpOnly cookie
    access_token_minutos: int = 30
    refresh_token_dias: int = 7
    # Login attempt limit (counters in Redis by IP and by user)
    login_max_fallos: int = 10
    login_bloqueo_minutos: int = 15
    # There is a worker consuming the `ml` queue (`ml` profile in production). If False, the beat does not schedule AI
    # tasks.
    ml_habilitado: bool = False
    # E1a and E1b: scheduled demand forecasts and leak detection (queue `simulation_batch`). Off until R-COMP-01 allows them in a pilot.
    analytics_enabled: bool = False
    # Monthly partitioning (F8). Months of partitions created in advance, and retention in full months besides the
    # current one (0 = no limit: nothing is deleted). Raw telemetry is also cleaned after 7 days
    # (``clean_raw_telemetry``).
    particiones_meses_adelante: int = 3
    retencion_resultados_simulacion_meses: int = 0
    retencion_telemetria_raw_meses: int = 1
    retencion_mediciones_campo_meses: int = 0
    # E2b (G-E2-09): internal MCP server mounted at /mcp/ inside the API process
    mcp_enabled: bool = True
    mcp_allowed_hosts: str = "api:8000,app:8000,127.0.0.1:*"
    mcp_max_body_bytes: int = Field(default=262_144, ge=1024)
    mcp_calls_per_minute: int = Field(default=60, ge=1)
    mcp_sync_timeout_s: float = Field(default=30.0, gt=0)
    mcp_internal_issuer: str = "http://api.interno"
    # E3a (ADR 0021): assistant. Off by default, and without a provider it answers that it is not available
    assistant_enabled: bool = False
    # "" (none) or "local": a model server of the operator's own network. There is no cloud provider nor a test one here
    assistant_provider: str = ""
    assistant_model_url: str = ""
    assistant_model_name: str = ""
    assistant_model_key: SecretStr = SecretStr("")
    # Internal label that goes into agent_ledger; never the name of a model
    assistant_model_profile: str = Field(default="perfil_local_1", pattern=r"^perfil_[a-z]+_[0-9]{1,3}$")
    assistant_mcp_url: str = "http://api:8000/mcp/"
    assistant_questions_per_hour: int = Field(default=30, ge=1)
    # Whole run, one request to the model, and how long a calculation may take
    assistant_run_timeout_s: float = Field(default=780.0, gt=0, le=840)
    assistant_model_timeout_s: float = Field(default=180.0, gt=0)
    assistant_task_timeout_s: float = Field(default=300.0, gt=0)

    model_config = {"env_file": ".env", "extra": "ignore"}


# Global settings instance
settings = Settings()

# =============================================================================
# LEGACY COMPATIBILITY WRAPPERS
# =============================================================================
# Kept so that older code that was not rewritten still works.

ROOT_DIR = Path(__file__).parent.parent.parent


def get_database_url():
    """Compatibility wrapper for older code."""
    return settings.database_url


def get_simulation_interval():
    """Compatibility wrapper for older code."""
    return settings.simulation_interval_hours
