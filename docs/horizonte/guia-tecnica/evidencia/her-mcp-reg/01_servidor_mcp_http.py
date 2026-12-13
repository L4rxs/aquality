"""Spike (a): servidor MCP propio (mcp 2.3.0) por Streamable HTTP, sin estado y con respuestas JSON.

Uso: python 01_servidor_mcp_http.py <puerto> <archivo_token>
Crea una cuenta de servicio sintética (organización 1, alcances leer+calcular), escribe su token
en <archivo_token> (fuera de la evidencia) y sirve /mcp con uvicorn en 127.0.0.1:<puerto>.
"""
import sys
sys.path.insert(0, "/home/claude/spikes/her-mcp-reg")

import uvicorn
from mcp.server.auth.settings import AuthSettings

from herramientas.catalogo import registro
from herramientas.cuentas import AlmacenCuentas, VerificadorCuentaServicio
from herramientas.mcp_servidor import construir_servidor

puerto, archivo_token = int(sys.argv[1]), sys.argv[2]
almacen = AlmacenCuentas()
_, token = almacen.crear(1, "orquestador-spike", ["herramientas:leer", "herramientas:calcular"])
_, token_lector = almacen.crear(1, "lector-spike", ["herramientas:leer"])
with open(archivo_token, "w") as f:
    f.write(token + "\n" + token_lector + "\n")

mcp = construir_servidor(
    registro,
    token_verifier=VerificadorCuentaServicio(almacen),
    # issuer_url es obligatorio en AuthSettings; sin resource_server_url no se publica metadata OAuth.
    auth=AuthSettings(issuer_url="http://api.interno", resource_server_url=None,
                      required_scopes=["herramientas:leer"]),
)
app = mcp.streamable_http_app(stateless_http=True, json_response=True)
uvicorn.run(app, host="127.0.0.1", port=puerto, log_level="warning")
