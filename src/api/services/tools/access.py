# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Which roles may use each tool when a **person** asks (E3a, ADR 0021, question 15a).

The assistant gives no more permissions than the application: every tool asks for the roles of its equivalent route, and
``tests/test_e3_tool_roles.py`` compares this table with the real ``require_role`` of those routes. A tool that is not
here is not available to anybody. Service accounts do not use this table: they have scopes.
"""

from __future__ import annotations

from typing import NamedTuple

ADMIN, MANAGEMENT, ENGINEER, OPERATOR = "admin", "gerencia", "ingeniero", "operador"
EVERYONE = frozenset({ADMIN, MANAGEMENT, ENGINEER, OPERATOR})


class ToolAccess(NamedTuple):
    """Equivalent route and its roles."""

    method: str
    route: str
    roles: frozenset[str]


TOOL_ACCESS: dict[str, ToolAccess] = {
    "analyze_shutdown": ToolAccess("POST", "/api/v1/scenarios/shutdown", frozenset({ADMIN, ENGINEER, OPERATOR})),
    "audit_project": ToolAccess("GET", "/api/v1/audits/projects/{pid}", frozenset({ADMIN, ENGINEER, MANAGEMENT})),
    "compare_field_data": ToolAccess("GET", "/api/v1/field-measurements/metrics", EVERYONE),
    "compute_confidence_band": ToolAccess(
        "POST", "/api/v1/network-elements/confidence/recompute", frozenset({ADMIN, ENGINEER})
    ),
    "compute_ipuf_balance": ToolAccess(
        "GET", "/api/v1/analytics/ipuf-balance", frozenset({ADMIN, ENGINEER, MANAGEMENT})
    ),
    "import_report": ToolAccess("GET", "/api/v1/networks/imports/{import_id}", frozenset({ADMIN, ENGINEER})),
    "query_regulation": ToolAccess("GET", "/api/v1/audits/rules", frozenset({ADMIN, ENGINEER, MANAGEMENT})),
    "simulate_network": ToolAccess(
        "POST", "/api/v1/networks/{network_id}/simulate", frozenset({ADMIN, ENGINEER, MANAGEMENT})
    ),
    "suggest_field_visits": ToolAccess("GET", "/api/v1/visits/suggestions", frozenset({ADMIN, ENGINEER})),
    "task_status": ToolAccess("GET", "/api/v1/tasks/{task_id}", EVERYONE),
    # The cards of every sensor already include their hourly series
    "telemetry_series": ToolAccess("GET", "/api/v1/telemetry/sensors", EVERYONE),
    # Public route (the QR code of the document): any role has it
    "verify_signature": ToolAccess("GET", "/api/v1/audits/verify/{fingerprint}", EVERYONE),
}


def roles_of(tool_name: str) -> frozenset[str]:
    """Roles that may use the tool; none if it is not in the table."""
    access = TOOL_ACCESS.get(tool_name)
    return access.roles if access else frozenset()
