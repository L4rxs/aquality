# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""MCP client of the bank: one reused session per organization, over a Unix socket.

The bank never imports the product: it asks the running API through ``/mcp/`` like any other client. The Unix
socket lets the process run inside a network namespace without any way out (see ``run_ci.sh``).
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

BASE_URL = "http://api:8000"  # the Host the API allows; the socket decides where it really goes
TASK_STATUS = "task_status"
POLL_SECONDS = 0.25
POLL_LIMIT_SECONDS = 120.0
# The tool says so when the task does not exist for this organization: waiting would never end
NO_VISIBLE_RECORD = "Sin registro visible"


class ToolClient:
    """Calls the real tools as one organization."""

    def __init__(self, client: Client) -> None:
        self._client = client

    async def tools(self) -> list[dict[str, Any]]:
        listed = await self._client.list_tools()
        return [
            {"name": tool.name, "description": tool.description or "", "schema": tool.input_schema}
            for tool in listed.tools
        ]

    async def _call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = await self._client.call_tool(name, arguments)
        if result.is_error:
            text = " ".join(getattr(block, "text", "") for block in result.content).strip()
            return {"error": text or "La herramienta falló sin explicar el motivo."}
        return dict(result.structured_content or {})

    async def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """The structured output, or ``{"error": …}``. A pending task is polled until it ends."""
        output = await self._call(name, arguments)
        if name != TASK_STATUS:
            return output
        deadline = time.monotonic() + POLL_LIMIT_SECONDS
        while _is_pending(output):
            if time.monotonic() > deadline:
                raise TimeoutError("La tarea no terminó a tiempo: ¿está vivo el worker de Celery?")
            await asyncio.sleep(POLL_SECONDS)
            output = await self._call(name, arguments)
        return output


def _is_pending(output: dict[str, Any]) -> bool:
    if output.get("error") or output.get("status") in ("COMPLETED", "FAILED"):
        return False
    note = str((output.get("provenance") or {}).get("note") or "")
    return NO_VISIBLE_RECORD not in note


@asynccontextmanager
async def open_clients(socket_path: str, tokens: dict[str, str]) -> AsyncIterator[dict[str, ToolClient]]:
    """One session per organization, reused for the whole run (connecting costs extra calls)."""
    async with AsyncExitStack() as stack:
        clients: dict[str, ToolClient] = {}
        for organization, token in tokens.items():
            http_client = await stack.enter_async_context(
                httpx2.AsyncClient(
                    transport=httpx2.AsyncHTTPTransport(uds=socket_path, trust_env=False),
                    base_url=BASE_URL,
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=httpx2.Timeout(60.0),
                    trust_env=False,
                )
            )
            client = await stack.enter_async_context(
                Client(streamable_http_client(f"{BASE_URL}/mcp/", http_client=http_client))
            )
            clients[organization] = ToolClient(client)
        yield clients


def dump(output: dict[str, Any]) -> str:
    """JSON as the model receives it."""
    return json.dumps(output, ensure_ascii=False)
