"""Spike 13: campos propuestos para Settings (src/core/config.py) del asistente E3, con pydantic-settings
2.16.4 (versión del lock). Comprueba valores por defecto (todo apagado) y lectura desde el entorno,
incluido un diccionario de perfiles de nube en JSON. Valores de ejemplo: marcadores, sin identificadores."""
import json, os
from pydantic import BaseModel
from pydantic_settings import BaseSettings


class PerfilModelo(BaseModel):
    base_url: str
    modelo: str          # referencia del modelo: SOLO en el entorno de la instalación, nunca en el repo
    clave_env: str | None = None  # nombre de la variable que guarda la clave (no la clave)


class SettingsAsistente(BaseSettings):
    asistente_habilitado: bool = False
    asistente_url_mcp: str = "http://api:8000/mcp"
    asistente_token_mcp: str | None = None
    asistente_perfil_local: PerfilModelo | None = None
    asistente_perfiles_nube: dict[str, PerfilModelo] = {}
    asistente_request_limit: int = 8
    asistente_tool_calls_limit: int = 6
    asistente_tool_timeout_s: float = 200.0
    asistente_aprobacion_horas: int = 24
    model_config = {"env_file": None, "extra": "ignore"}


s = SettingsAsistente()
print("por defecto:", s.model_dump())
os.environ.update({
    "ASISTENTE_HABILITADO": "true",
    "ASISTENTE_TOKEN_MCP": "cambiar-en-instalacion",
    "ASISTENTE_PERFIL_LOCAL": json.dumps({"base_url": "http://modelo:11434/v1", "modelo": "<modelo-redactado>"}),
    "ASISTENTE_PERFILES_NUBE": json.dumps({"perfil_nube_1": {"base_url": "https://proveedor.invalid/v1", "modelo": "<modelo-redactado>", "clave_env": "AQ_NUBE_1_CLAVE"}}),
})
s = SettingsAsistente()
print("desde entorno: habilitado=", s.asistente_habilitado, "| local=", s.asistente_perfil_local, "| perfiles nube=", list(s.asistente_perfiles_nube))
