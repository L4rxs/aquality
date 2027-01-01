# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Internal MCP server built from ``api.services.tools.registry`` (E2b, G-MCP-01..G-MCP-10).

Design invariants:
- Single source of truth: built directly from ``registry`` without duplicating schemas or logic.
- Stateless Streamable HTTP with JSON responses (``stateless_http=True, json_response=True``).
- Every tool call executes in a worker thread via ``registry.invoke(...)``, which enforces scope,
  strict Pydantic validation, organization RLS inside that thread, output size limit, anti-PII
  scanning, and fail-closed recording in ``agent_ledger``.
- Unknown tools and extra/invalid arguments are intercepted by MCP middleware so they are never
  silently dropped and always leave an ``error`` event in ``agent_ledger``.
- Synchronous timeout (default 30 s): signals ``aborted`` to the worker thread AND immediately
  records a ``timeout`` error event in ``agent_ledger`` before returning ``isError``; if the
  abandoned thread finishes later, ``registry.invoke`` records ``timeout_late_completion``
  (``is_error=True``) instead of a misleading success.
- The actor is a service account or a person who uses the assistant (E3a). For a person, every call is limited to their
  networks (RLS with ``user_id``), asks for the role of the equivalent route (``api.services.tools.access``) and is
  recorded with the execution of their question; ``tools/list`` only shows what their role may use.
- A tool with ``requires_approval`` only runs for a person, with an approval that is still valid, and once.
"""

from __future__ import annotations

import inspect
import threading
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Annotated, Any

import anyio
import structlog
from pydantic import AnyHttpUrl, Field, ValidationError
from starlette.types import ASGIApp

from api.core.service_accounts import READ_TOOLS
from api.mcp.auth import ServiceAccountTokenVerifier
from api.mcp.rate_limit import McpGuardMiddleware
from api.services import agent_ledger
from api.services.agent_ledger import AgentLedgerWriteError
from api.services.assistant import approvals
from api.services.tools import ToolDefinition, ToolRegistry
from api.services.tools import registry as default_registry
from api.services.tools.access import roles_of
from api.services.tools.base import ToolError as DomainToolError
from core.config import settings
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError as McpToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import CallToolResult, TextContent, ToolAnnotations

logger = structlog.get_logger(__name__)

MCP_SERVER_NAME = "aquality-tools"

# Name stored for a tool that does not exist: the client's text could hold personal data and the ledger is immutable.
UNKNOWN_TOOL_NAME = "desconocida"


def parse_allowed_hosts(raw_hosts: str) -> list[str]:
    """Splits comma-separated ``MCP_ALLOWED_HOSTS`` into a non-empty list of host patterns."""
    hosts = [h.strip() for h in raw_hosts.split(",") if h.strip()]
    return hosts or ["api:8000", "app:8000", "127.0.0.1:*"]


def _build_parameters(definition: ToolDefinition) -> list[inspect.Parameter]:
    params: list[inspect.Parameter] = []
    for field_name, field_info in definition.input_model.model_fields.items():
        if field_info.description:
            annotation: Any = Annotated[
                field_info.annotation, *field_info.metadata, Field(description=field_info.description)
            ]
        elif field_info.metadata:
            annotation = Annotated[field_info.annotation, *field_info.metadata]
        else:
            annotation = field_info.annotation
        default = inspect.Parameter.empty if field_info.is_required() else field_info.default
        params.append(
            inspect.Parameter(
                field_name,
                inspect.Parameter.KEYWORD_ONLY,
                default=default,
                annotation=annotation,
            )
        )
    return params


@dataclass(frozen=True)
class Actor:
    """Who calls: a service account, or a person in one execution of the assistant."""

    organization_id: int
    service_account_id: int | None = None
    user_id: int | None = None
    role: str | None = None
    # One per call for a service account; the one of the question for a person
    execution_id: str = field(default_factory=lambda: str(uuid.uuid4()))


def _extract_actor(token: AccessToken | None) -> Actor:
    if token is None or not token.claims:
        raise McpToolError("Sin cuenta de servicio autenticada.")
    claims = token.claims
    org_id = claims.get("organization_id")
    if org_id is not None and claims.get("service_account_id") is not None:
        return Actor(int(org_id), service_account_id=int(claims["service_account_id"]))
    if org_id is not None and claims.get("user_id") is not None:
        return Actor(
            int(org_id),
            user_id=int(claims["user_id"]),
            role=str(claims["role"]),
            execution_id=str(claims["execution_id"]),
        )
    raise McpToolError("La cuenta de servicio autenticada no incluye organización válida.")


def _record_unknown_tool_error(
    *,
    actor: Actor,
    tool_name: str,
    raw_args: Any,
    duration_ms: float,
) -> None:
    in_sha = agent_ledger.sha256_canonical(dict(raw_args)) if isinstance(raw_args, Mapping) else None
    agent_ledger.record_event(
        organization_id=actor.organization_id,
        execution_id=actor.execution_id,
        event_type=agent_ledger.EVENT_ERROR,
        user_id=actor.user_id,
        service_account_id=actor.service_account_id,
        tool_name=UNKNOWN_TOOL_NAME,
        input_sha256=in_sha,
        is_error=True,
        detail={
            "duration_ms": duration_ms,
            "error_code": "unknown_tool",
            "requested_name_sha256": agent_ledger.sha256_text(tool_name),
        },
    )


def _record_timeout_error(
    *,
    actor: Actor,
    definition: ToolDefinition,
    raw_args: Any,
    timeout_s: float,
    duration_ms: float,
) -> None:
    in_sha = agent_ledger.sha256_canonical(dict(raw_args)) if isinstance(raw_args, Mapping) else None
    agent_ledger.record_event(
        organization_id=actor.organization_id,
        execution_id=actor.execution_id,
        event_type=agent_ledger.EVENT_ERROR,
        user_id=actor.user_id,
        service_account_id=actor.service_account_id,
        tool_name=definition.name,
        tool_version=definition.version,
        input_sha256=in_sha,
        is_error=True,
        detail={
            "duration_ms": duration_ms,
            "error_code": "timeout",
            "timeout_s": timeout_s,
            "client_notified_error": True,
        },
    )


def _check_permission(actor: Actor, definition: ToolDefinition, raw_args: Mapping[str, Any]) -> None:
    """Role of the person and, if the tool asks for it, their approval. The refusal stays in the ledger."""
    if actor.user_id is not None and actor.role not in roles_of(definition.name):
        code, message = "role_not_allowed", f"Su rol no permite usar '{definition.name}'."
    elif definition.requires_approval and not (
        actor.user_id is not None
        and approvals.use(
            actor.organization_id,
            actor.user_id,
            actor.execution_id,
            tool_name=definition.name,
            arguments=raw_args,
            input_model=definition.input_model,
        )
    ):
        code, message = "approval_required", f"'{definition.name}' necesita una aprobación vigente de una persona."
    else:
        return
    agent_ledger.record_event(
        organization_id=actor.organization_id,
        execution_id=actor.execution_id,
        event_type=agent_ledger.EVENT_ERROR,
        user_id=actor.user_id,
        service_account_id=actor.service_account_id,
        tool_name=definition.name,
        tool_version=definition.version,
        input_sha256=agent_ledger.sha256_canonical(dict(raw_args)),
        is_error=True,
        detail={"error_code": code},
    )
    raise McpToolError(message)


async def _invoke_tool_in_thread(
    tool_registry: ToolRegistry,
    definition: ToolDefinition,
    raw_args: Mapping[str, Any],
    *,
    token: AccessToken | None,
    sync_timeout_s: float,
) -> Any:
    actor = _extract_actor(token)
    assert token is not None
    exec_id = actor.execution_id
    aborted = threading.Event()
    t0 = time.perf_counter()
    is_error = False

    def _run() -> Any:
        _check_permission(actor, definition, raw_args)
        return tool_registry.invoke(
            definition.name,
            raw_args,
            organization_id=actor.organization_id,
            granted_scopes=token.scopes,
            execution_id=exec_id,
            user_id=actor.user_id,
            service_account_id=actor.service_account_id,
            aborted=aborted,
        )

    try:
        try:
            with anyio.fail_after(sync_timeout_s):
                return await anyio.to_thread.run_sync(_run, abandon_on_cancel=True)
        except TimeoutError as exc:
            is_error = True
            aborted.set()
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            try:
                await anyio.to_thread.run_sync(
                    lambda: _record_timeout_error(
                        actor=actor,
                        definition=definition,
                        raw_args=raw_args,
                        timeout_s=sync_timeout_s,
                        duration_ms=duration_ms,
                    )
                )
            except AgentLedgerWriteError:
                logger.error("mcp_timeout_ledger_write_failed", tool=definition.name, execution_id=exec_id)
            raise McpToolError(
                f"La herramienta '{definition.name}' superó el tiempo máximo de {sync_timeout_s:g} s "
                f"(ejecución {exec_id})."
            ) from exc
    except DomainToolError as exc:
        is_error = True
        raise McpToolError(exc.message) from exc
    except AgentLedgerWriteError as exc:
        is_error = True
        raise McpToolError(
            "No se pudo registrar la llamada en la bitácora de agentes; por seguridad no se entrega el resultado."
        ) from exc
    except McpToolError:
        is_error = True
        raise
    except Exception as exc:  # noqa: BLE001 - never leak internal errors or SQL to MCP callers
        is_error = True
        logger.error(
            "mcp_tool_unexpected_error",
            tool=definition.name,
            execution_id=exec_id,
            error_type=type(exc).__name__,
        )
        raise McpToolError(
            f"No se pudo ejecutar '{definition.name}' por un error interno (ejecución {exec_id})."
        ) from exc
    finally:
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        logger.info(
            "tool_called",
            tool=definition.name,
            version=definition.version,
            service_account_id=actor.service_account_id,
            user_id=actor.user_id,
            organization_id=actor.organization_id,
            is_error=is_error,
            duration_ms=duration_ms,
        )


def _wrap_tool(
    tool_registry: ToolRegistry,
    definition: ToolDefinition,
    *,
    sync_timeout_s: float,
) -> Any:
    async def tool_handler(**kwargs: Any) -> Any:
        token = get_access_token()
        return await _invoke_tool_in_thread(
            tool_registry,
            definition,
            kwargs,
            token=token,
            sync_timeout_s=sync_timeout_s,
        )

    tool_handler.__name__ = definition.name
    tool_handler.__doc__ = definition.description
    tool_handler.__signature__ = inspect.Signature(  # type: ignore[attr-defined]
        _build_parameters(definition),
        return_annotation=definition.output_model,
    )
    return tool_handler


def _build_call_guard_middleware(tool_registry: ToolRegistry, *, sync_timeout_s: float) -> Any:
    """MCP SDK middleware (provisional in 2.x) ensuring unknown tools, extra arguments and invalid
    inputs are never silently dropped and always reach ``agent_ledger``.
    """

    async def call_guard(ctx: Any, call_next: Any) -> Any:
        if ctx.method == "tools/list":
            listed = await call_next(ctx)
            actor = _extract_actor(get_access_token())
            if actor.user_id is not None:
                # The SDK hands over the answer already turned into JSON
                return {**listed, "tools": [tool for tool in listed["tools"] if actor.role in roles_of(tool["name"])]}
            return listed
        if ctx.method != "tools/call" or not isinstance(ctx.params, dict):
            return await call_next(ctx)

        tool_name = str(ctx.params.get("name") or "")
        raw_args = ctx.params.get("arguments")
        if raw_args is None:
            raw_args = {}
        token = get_access_token()

        try:
            definition = tool_registry.get(tool_name)
        except KeyError:
            t0 = time.perf_counter()
            try:
                actor = _extract_actor(token)
            except McpToolError as exc:
                return CallToolResult(content=[TextContent(type="text", text=str(exc))], is_error=True)
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            try:
                await anyio.to_thread.run_sync(
                    lambda: _record_unknown_tool_error(
                        actor=actor,
                        tool_name=tool_name,
                        raw_args=raw_args,
                        duration_ms=duration_ms,
                    )
                )
            except AgentLedgerWriteError:
                return CallToolResult(
                    content=[
                        TextContent(
                            type="text",
                            text="No se pudo registrar el error de herramienta desconocida en la bitácora de agentes.",
                        )
                    ],
                    is_error=True,
                )
            return CallToolResult(
                content=[TextContent(type="text", text="Herramienta desconocida: consulte tools/list.")],
                is_error=True,
            )

        # If arguments are not a mapping, include unknown keys, or fail strict Pydantic validation,
        # route directly to registry.invoke(...) so it rejects and logs the event in agent_ledger
        # instead of letting the SDK silently strip extras or return before invoking our handler.
        needs_direct_invoke = not isinstance(raw_args, Mapping)
        if not needs_direct_invoke:
            assert isinstance(raw_args, Mapping)
            extra_keys = set(raw_args) - set(definition.input_model.model_fields)
            if extra_keys:
                needs_direct_invoke = True
            else:
                try:
                    definition.input_model.model_validate(dict(raw_args))
                except ValidationError:
                    needs_direct_invoke = True

        if needs_direct_invoke:
            safe_args: Mapping[str, Any] = dict(raw_args) if isinstance(raw_args, Mapping) else {}
            try:
                await _invoke_tool_in_thread(
                    tool_registry,
                    definition,
                    safe_args,
                    token=token,
                    sync_timeout_s=sync_timeout_s,
                )
            except McpToolError as exc:
                return CallToolResult(
                    content=[TextContent(type="text", text=str(exc))],
                    is_error=True,
                )

        return await call_next(ctx)

    return call_guard


def build_mcp_server(
    tool_registry: ToolRegistry = default_registry,
    *,
    api_version: str = "9.5.0",
    allowed_hosts: list[str] | None = None,
    max_body_bytes: int | None = None,
    calls_per_minute: int | None = None,
    sync_timeout_s: float | None = None,
    internal_issuer: str | None = None,
) -> tuple[MCPServer, ASGIApp]:
    """Constructs the ``MCPServer`` and its guarded Streamable HTTP ASGI app."""
    timeout = float(sync_timeout_s if sync_timeout_s is not None else settings.mcp_sync_timeout_s)
    issuer = internal_issuer or settings.mcp_internal_issuer
    body_limit = int(max_body_bytes if max_body_bytes is not None else settings.mcp_max_body_bytes)
    hosts = allowed_hosts if allowed_hosts is not None else parse_allowed_hosts(settings.mcp_allowed_hosts)

    verifier = ServiceAccountTokenVerifier(max_calls_per_minute=calls_per_minute)
    server = MCPServer(
        MCP_SERVER_NAME,
        version=api_version,
        instructions="Herramientas deterministas de solo lectura y cálculo hidráulico de Aquality.",
        token_verifier=verifier,
        auth=AuthSettings(
            issuer_url=AnyHttpUrl(issuer),
            resource_server_url=None,
            required_scopes=[READ_TOOLS],
        ),
        middleware=[_build_call_guard_middleware(tool_registry, sync_timeout_s=timeout)],
    )

    for definition in tool_registry.all():
        server.add_tool(
            _wrap_tool(tool_registry, definition, sync_timeout_s=timeout),
            name=definition.name,
            title=definition.title,
            description=definition.description,
            annotations=ToolAnnotations(
                read_only_hint=definition.read_only,
                idempotent_hint=True,
                destructive_hint=False,
                open_world_hint=False,
            ),
            meta={
                "aquality/version": definition.version,
                "aquality/level": definition.level,
                "aquality/scope": definition.scope,
                "aquality/mode": definition.mode,
                "aquality/requires_approval": definition.requires_approval,
            },
            structured_output=True,
        )
        # The SDK derives the schema from the signature and loses ``additionalProperties: false``: publish the
        # registry's own schema, which is what ``registry.invoke`` enforces.
        published = server._tool_manager.get_tool(definition.name)
        assert published is not None
        published.parameters = definition.input_model.model_json_schema()

    streamable_app = server.streamable_http_app(
        streamable_http_path="/",
        stateless_http=True,
        json_response=True,
        max_request_body_size=body_limit,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=hosts,
            allowed_origins=[],
        ),
    )
    return server, McpGuardMiddleware(streamable_app)


class McpMountApp:
    """ASGI mount wrapper that builds a fresh ``MCPServer`` session manager on each ``lifespan`` run.

    ``mcp`` 2.3.0's ``StreamableHTTPSessionManager.run()`` is single-use per instance. In production
    ``lifespan`` runs once per worker; in tests ``TestClient(app)`` enters and exits ``lifespan``
    repeatedly. Rebuilding the inner server per lifespan keeps both environments clean.
    """

    def __init__(self, *, api_version: str) -> None:
        self._api_version = api_version
        self._server, self._asgi_app = build_mcp_server(api_version=api_version)
        self._used = False

    def run(self) -> Any:
        if self._used:
            self._server, self._asgi_app = build_mcp_server(api_version=self._api_version)
        self._used = True
        return self._server.session_manager.run()

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        await self._asgi_app(scope, receive, send)
