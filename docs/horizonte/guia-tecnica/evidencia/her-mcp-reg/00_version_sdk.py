"""Spike: versión del SDK mcp instalada, versiones de protocolo que habla y renombre FastMCP -> MCPServer."""
import importlib.metadata as m
import mcp_types.version as v
print("mcp", m.version("mcp"), "| mcp-types", m.version("mcp-types"))
for nombre in dir(v):
    if "VERSION" in nombre.upper():
        print(" ", nombre, "=", getattr(v, nombre))
try:
    import mcp.server.fastmcp  # noqa: F401
except ModuleNotFoundError as e:
    print("import mcp.server.fastmcp ->", type(e).__name__, ":", str(e)[:200])
from mcp.server.mcpserver import MCPServer
print("from mcp.server.mcpserver import MCPServer ->", MCPServer.__module__)
from mcp.server.auth.provider import TokenVerifier, AccessToken
print("TokenVerifier/AccessToken en mcp.server.auth.provider: OK")
