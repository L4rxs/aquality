"""Servidor MCP mínimo del spike ORQ-MOD-NUB (SDK `mcp` 2.3.0, transporte streamable-http).

NO es el servidor de Aquality (eso lo diseña G-MCP). Solo sirve para probar el orquestador:
- `analizar_cierre`: herramienta de cálculo de solo lectura con salida estructurada y datos
  SINTÉTICOS (no ejecuta WNTR; imita las claves de `resumen` de `api.services.cierre`).
- `preparar_orden_trabajo`: herramienta de ejemplo A2 marcada en `meta` como que requiere
  aprobación. Registra cada ejecución en un archivo para demostrar que no corre sin aprobación.
Autenticación: cabecera `Authorization: Bearer <token>`; el token del spike es literal
`cambiar-en-instalacion` (contrato 1 del brief: cuenta de servicio).
Uso: python servidor_mcp_spike.py <puerto> <archivo_registro>
"""

from __future__ import annotations

import json
import sys
import time

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations
from pydantic import BaseModel

TOKEN = "cambiar-en-instalacion"
PUERTO = int(sys.argv[1]) if len(sys.argv) > 1 else 55421
REGISTRO = sys.argv[2] if len(sys.argv) > 2 else "/tmp/spk_orq_ejecuciones.jsonl"

servidor = MCPServer(name="aquality-spike", version="0.0.1")


class ResumenCierre(BaseModel):
    red_id: int
    tuberia_id: str
    total_nodos: int
    afectados: int
    sin_servicio: int
    caida_maxima_mca: float
    presion_minima_mca: float
    version_motor: str
    version_reglas: str


def _registrar(herramienta: str, args: dict) -> None:
    with open(REGISTRO, "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": time.time(), "herramienta": herramienta, "args": args}) + "\n")


@servidor.tool(
    annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True),
    meta={"aquality/autonomia": "A1", "aquality/requiere_aprobacion": False, "aquality/version": "1"},
)
def analizar_cierre(red_id: int, tuberia_id: str) -> ResumenCierre:
    """Analiza el cierre de una tubería (datos sintéticos del spike)."""
    _registrar("analizar_cierre", {"red_id": red_id, "tuberia_id": tuberia_id})
    return ResumenCierre(
        red_id=red_id,
        tuberia_id=tuberia_id,
        total_nodos=1592,
        afectados=17,
        sin_servicio=3,
        caida_maxima_mca=-18.42,
        presion_minima_mca=15.0,
        version_motor="EPANET 2.2 (WNTR 1.5.0)",
        version_reglas="R-sintetica000",
    )


@servidor.tool(
    annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False),
    meta={"aquality/autonomia": "A2", "aquality/requiere_aprobacion": True, "aquality/version": "1"},
)
def preparar_orden_trabajo(red_id: int, tuberia_id: str, motivo: str) -> dict:
    """Prepara el BORRADOR de una orden de trabajo (ejemplo A2: requiere aprobación humana)."""
    _registrar("preparar_orden_trabajo", {"red_id": red_id, "tuberia_id": tuberia_id, "motivo": motivo})
    return {"borrador_id": 501, "estado": "borrador", "texto": "Orden registrada como borrador"}


class SoloBearer:
    """Middleware ASGI del spike: 401 sin `Authorization: Bearer <TOKEN>`."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            cabeceras = dict(scope.get("headers") or [])
            if cabeceras.get(b"authorization", b"") != f"Bearer {TOKEN}".encode():
                await send({"type": "http.response.start", "status": 401, "headers": [(b"content-type", b"text/plain")]})
                await send({"type": "http.response.body", "body": b"sin cuenta de servicio"})
                return
        await self.app(scope, receive, send)


if __name__ == "__main__":
    app = servidor.streamable_http_app(streamable_http_path="/mcp", stateless_http=True, json_response=True)
    uvicorn.run(SoloBearer(app), host="127.0.0.1", port=PUERTO, log_level="warning")
