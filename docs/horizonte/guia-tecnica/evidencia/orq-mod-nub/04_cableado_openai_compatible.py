"""Spike 04: OpenAIChatModel con OpenAIProvider y OllamaProvider apuntando a un stub local + MCP."""
import os
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1"); os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
import json, sys
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.ollama import OllamaProvider
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings
from agente_spike import LIMITES, toolset_mcp, verificar_fidelidad

url_stub, url_mcp, reg = sys.argv[1], sys.argv[2], sys.argv[3]
proveedores = {
    "OpenAIProvider": OpenAIProvider(base_url=url_stub, api_key="cambiar-en-instalacion"),
    "OllamaProvider": OllamaProvider(base_url=url_stub),
}
for nombre, prov in proveedores.items():
    open(reg, "w").close()
    modelo = OpenAIChatModel("modelo-local", provider=prov,
                             settings=ModelSettings(timeout=30, temperature=0.0, parallel_tool_calls=False))
    agente = Agent(modelo, toolsets=[toolset_mcp(url_mcp)], instructions="Toda cifra sale de una herramienta.")
    r = agente.run_sync("¿Qué pasa si cierro P-118 en la red 9?", usage_limits=LIMITES)
    print(f"== {nombre} ==")
    print("respuesta:", r.output)
    print("fidelidad:", verificar_fidelidad(r.all_messages(), r.output))
    peticiones = [json.loads(l) for l in open(reg)]
    p0 = peticiones[0]["cuerpo"]
    print("peticiones al stub:", len(peticiones), "| auth:", [p["auth"] for p in peticiones])
    print("claves del cuerpo:", sorted(p0.keys()))
    print("herramientas enviadas:", [t["function"]["name"] for t in p0.get("tools", [])])
    print("esquema enviado de analizar_cierre:", json.dumps(p0["tools"][0]["function"]["parameters"], ensure_ascii=False))
    print("roles 2.ª petición:", [m["role"] for m in peticiones[1]["cuerpo"]["messages"]])
