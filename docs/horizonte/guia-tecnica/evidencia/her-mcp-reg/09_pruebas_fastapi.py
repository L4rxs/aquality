"""Spike (b): pruebas contra el servidor de 08_fastapi_mcp.py.

Uso: python 09_pruebas_fastapi.py <base_url> <archivo_tokens>
"""
import asyncio
import json
import sys

import httpx
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

BASE, toks = sys.argv[1], json.load(open(sys.argv[2]))
URL = BASE + "/mcp/"
INIT = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
CAB = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json",
       "MCP-Protocol-Version": "2026-07-28"}


def cliente(tok):
    return Client(streamable_http_client(URL, http_client=httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {tok}"}, timeout=httpx2.Timeout(30, read=60))))


def crudo(titulo, **kw):
    r = httpx.post(kw.pop("url", URL), headers={**CAB, **kw.pop("headers", {})}, json=kw.pop("json", INIT),
                   follow_redirects=False, timeout=30)
    extra = {k: r.headers[k] for k in ("www-authenticate", "location", "retry-after") if k in r.headers}
    print(f"   {titulo}: HTTP {r.status_code} {extra} {r.text[:160]!r}")
    return r


async def main():
    print("1) La API FastAPI sigue respondiendo:", httpx.get(BASE + "/health").json())
    print("2) Autenticación y transporte (peticiones HTTP crudas):")
    crudo("sin Authorization")
    crudo("token inválido", headers={"Authorization": "Bearer no-es-un-token"})
    r = crudo("token válido (JSON-RPC sin _meta del protocolo 2026-07-28)", headers={"Authorization": f"Bearer {toks['orq-a']}"})
    print("      mensaje completo:", r.json()["error"]["message"])
    crudo("token sin el alcance requerido por el servidor (solo telemetria:escribir)",
          headers={"Authorization": f"Bearer {toks['solo-telemetria']}"})
    crudo("ruta sin barra final /mcp", url=BASE + "/mcp", headers={"Authorization": f"Bearer {toks['orq-a']}"})
    crudo("Host api:8000 (permitido)", headers={"Authorization": f"Bearer {toks['orq-a']}", "Host": "api:8000"})
    crudo("Host otro:8000 (no permitido)", headers={"Authorization": f"Bearer {toks['orq-a']}", "Host": "otro:8000"})
    crudo("cuerpo de 300 KiB (máximo 256 KiB)", headers={"Authorization": f"Bearer {toks['orq-a']}"},
          json={"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                "params": {"name": "consultar_norma", "arguments": {"codigo": "X" * 300_000}}})

    print("3) Cliente MCP del SDK por el montaje, con la cuenta de la organización 1:")
    async with cliente(toks["orq-a"]) as c:
        print("   tools/list:", [t.name for t in (await c.list_tools()).tools])
        r = await c.call_tool("simular_red", {"red": "Net3", "hora": 6, "presion_minima_mca": 15})
        print("   simular_red: is_error", r.is_error, "| presion_min_mca", r.structured_content["presion_min_mca"],
              "| nudos_bajo_minimo", r.structured_content["nudos_bajo_minimo"])
        r = await c.call_tool("eco_contexto", {"repetir": 5000})
        print("   salida demasiado grande: is_error", r.is_error, "|", r.content[0].text[:120])

    print("4) Contexto de organización por llamada: 20 llamadas concurrentes mezclando org 1 y org 2:")
    async with cliente(toks["orq-a"]) as ca, cliente(toks["orq-b"]) as cb:
        tareas = [(1, ca.call_tool("eco_contexto", {})) if i % 2 == 0 else (2, cb.call_tool("eco_contexto", {}))
                  for i in range(20)]
        res = await asyncio.gather(*(t for _, t in tareas))
        pares = [(esp, r.structured_content["organizacion_contexto"]) for (esp, _), r in zip(tareas, res)]
        print("   (esperada, vista):", pares, "| todas correctas:", all(a == b for a, b in pares))

    print("5) Alcances y revocación:")
    async with cliente(toks["lector-a"]) as c:
        r = await c.call_tool("simular_red", {"red": "Net3"})
        print("   cuenta solo 'leer' llama simular_red: is_error", r.is_error, "|", r.content[0].text[:110])
    print("   revocar 'a-revocar':", httpx.post(BASE + "/spike/revocar/a-revocar").json())
    crudo("token revocado", headers={"Authorization": f"Bearer {toks['a-revocar']}"})

    print("6) Límite de tasa (40 por minuto por token) con 'lector-a':")
    codigos = [crudo(f"petición {i}", headers={"Authorization": f"Bearer {toks['lector-a']}"}).status_code
               if i in (0, 44) else httpx.post(URL, headers={**CAB, "Authorization": f"Bearer {toks['lector-a']}"},
                                                json=INIT).status_code for i in range(45)]
    print("   códigos:", {c: codigos.count(c) for c in set(codigos)})


asyncio.run(main())
