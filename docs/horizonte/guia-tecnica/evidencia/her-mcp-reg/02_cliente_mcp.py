"""Spike (a): cliente MCP del mismo SDK (mcp 2.3.0) por Streamable HTTP con Bearer.

Uso: python 02_cliente_mcp.py <url> <archivo_token>
"""
import asyncio
import json
import sys

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

url, archivo_token = sys.argv[1], sys.argv[2]
token, token_lector = open(archivo_token).read().split()


def cliente(tok: str) -> Client:
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {tok}"}, timeout=httpx2.Timeout(30, read=120))
    return Client(streamable_http_client(url, http_client=http))


def mostrar(titulo, r):
    print(f"\n### {titulo}")
    print("is_error:", r.is_error)
    if r.structured_content is not None:
        print("structured_content:", json.dumps(r.structured_content, ensure_ascii=False, indent=1)[:2500])
    for c in r.content:
        if getattr(c, "type", "") == "text" and r.is_error:
            print("texto:", c.text[:600])


async def main():
    async with cliente(token) as c:
        print("protocolo negociado:", c.session.protocol_version if hasattr(c.session, "protocol_version") else "?")
        lt = await c.list_tools()
        print("### tools/list ->", [t.name for t in lt.tools])
        for t in lt.tools:
            if t.name == "simular_red":
                print("\n### Herramienta publicada (simular_red), JSON:")
                print(json.dumps(t.model_dump(mode="json", by_alias=True, exclude_none=True), ensure_ascii=False, indent=1))
        mostrar("simular_red OK", await c.call_tool("simular_red", {"red": "Net3", "duracion_horas": 24, "hora": 12, "presion_minima_mca": 15}))
        mostrar("simular_red error de esquema (duracion_horas=500)", await c.call_tool("simular_red", {"red": "Net3", "duracion_horas": 500}))
        mostrar("simular_red error de validador de modelo (hora>duracion)", await c.call_tool("simular_red", {"red": "Net3", "duracion_horas": 6, "hora": 10}))
        mostrar("simular_red campo desconocido", await c.call_tool("simular_red", {"red": "Net3", "cedula": "123"}))
        mostrar("consultar_norma", await c.call_tool("consultar_norma", {"codigo": "P_MIN_DIN_SINTETICA"}))
        r1 = await c.call_tool("analizar_cierre", {"red_id": 1, "tuberia_id": "P-118"})
        r2 = await c.call_tool("analizar_cierre", {"red_id": 1, "tuberia_id": "P-118"})
        r3 = await c.call_tool("analizar_cierre", {"red_id": 1, "tuberia_id": "P-119"})
        mostrar("analizar_cierre 1", r1)
        print("\n### idempotencia: mismo task_id en 1 y 2:", r1.structured_content["task_id"] == r2.structured_content["task_id"],
              "| reutilizada en 2:", r2.structured_content["reutilizada"],
              "| distinto en 3:", r3.structured_content["task_id"] != r1.structured_content["task_id"])
    async with cliente(token_lector) as c:
        mostrar("simular_red con cuenta solo 'herramientas:leer'", await c.call_tool("simular_red", {"red": "Net3"}))


asyncio.run(main())
