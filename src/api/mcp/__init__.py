# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Internal MCP server package for Aquality (E2b, G-MCP-01..G-MCP-10)."""

from api.mcp.server import MCP_SERVER_NAME, build_mcp_server, parse_allowed_hosts

__all__ = ["MCP_SERVER_NAME", "build_mcp_server", "parse_allowed_hosts"]
