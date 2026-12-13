"""Spike 05: OllamaProvider + OpenAIChatModel contra Ollama 0.40.22 REAL sin pesos (error esperado)."""
import os
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1"); os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
import sys
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.ollama import OllamaProvider
url = sys.argv[1]
agente = Agent(OpenAIChatModel("modelo-no-instalado", provider=OllamaProvider(base_url=url)))
try:
    agente.run_sync("hola")
except ModelHTTPError as e:
    print("ModelHTTPError status_code=", e.status_code, "| body=", str(e.body)[:200])
