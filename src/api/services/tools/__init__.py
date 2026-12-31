# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Single registry of Aquality tools (E2a, ``G-HER-07``, ``G-HER-11``).

Registers the 11 domain tools plus the auxiliary ``task_status`` tool. Both the HTTP catalog
and the future MCP server (E2b) read from this same ``registry`` instance.
"""

from __future__ import annotations

from api.services.tools import (
    analyze_shutdown,
    audit_project,
    compare_field_data,
    compute_confidence_band,
    compute_ipuf_balance,
    import_report,
    query_regulation,
    simulate_network,
    suggest_field_visits,
    task_status,
    telemetry_series,
    verify_signature,
)
from api.services.tools.base import (
    AutonomyLevel,
    Classification,
    ExecutionMode,
    LaunchedTaskOutput,
    Provenance,
    ToolDefinition,
    ToolError,
    ToolInput,
    ToolOutput,
    ToolRegistry,
    ToolScope,
    deterministic_task_id,
    forbidden_fields_in_schema,
    idempotency_key,
    suspicious_values,
)

registry = ToolRegistry()

for _module in (
    simulate_network,
    analyze_shutdown,
    compute_confidence_band,
    audit_project,
    query_regulation,
    import_report,
    compare_field_data,
    telemetry_series,
    suggest_field_visits,
    verify_signature,
    compute_ipuf_balance,
    task_status,
):
    registry.register(_module.DEFINITION)

EXPECTED_TOOL_NAMES = frozenset(
    {
        "simulate_network",
        "analyze_shutdown",
        "compute_confidence_band",
        "audit_project",
        "query_regulation",
        "import_report",
        "compare_field_data",
        "telemetry_series",
        "suggest_field_visits",
        "verify_signature",
        "compute_ipuf_balance",
        "task_status",
    }
)

__all__ = [
    "AutonomyLevel",
    "Classification",
    "EXPECTED_TOOL_NAMES",
    "ExecutionMode",
    "LaunchedTaskOutput",
    "Provenance",
    "ToolDefinition",
    "ToolError",
    "ToolInput",
    "ToolOutput",
    "ToolRegistry",
    "ToolScope",
    "deterministic_task_id",
    "forbidden_fields_in_schema",
    "idempotency_key",
    "registry",
    "suspicious_values",
]
