# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Platform times: stored in UTC, shown in Colombian time.

F9 step 0 (F6 verification on the user's PC): `/calibrations` showed 16:57 instead of
11:57. Five inherited columns are `TIMESTAMP` without a zone (`calibrations.created_at`,
`completed_at` and `approved_at`, the load time of `billing_data` and
`adjusted_nodes.created_at`) and hold the `NOW()` of a server in UTC. The API sent them
without an offset ("2026-11-24T16:57:00") and the browser read them as local time.

- `iso_utc`: serializes a date for the API, always with its offset; a date without a zone
  is taken as UTC (that is how Postgres stores it in the container).
- `fmt_colombia`: text for PDFs and messages, in `America/Bogota`.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

COLOMBIA_TZ = ZoneInfo("America/Bogota")


def to_utc(v: datetime) -> datetime:
    """Date with a zone; if it has none, it is read as UTC."""
    return v.replace(tzinfo=UTC) if v.tzinfo is None else v


def iso_utc(v: Any) -> Any | None:
    """ISO 8601 with offset for a `datetime`; dates without a time and other values pass through."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return to_utc(v).isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return v


def fmt_colombia(v: datetime | None = None, format_name: str = "%d-%m-%Y %H:%M") -> str:
    """Date and time in `America/Bogota` (now by default)."""
    moment = to_utc(v) if v is not None else datetime.now(UTC)
    return moment.astimezone(COLOMBIA_TZ).strftime(format_name)
