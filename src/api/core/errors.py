# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Domain error of the services (F10a).

The services in ``api/services/`` do not depend on FastAPI: when a business rule prevents
going on, they raise :class:`DomainError` with the matching HTTP code, the message in
Spanish and the extra data the client already received (``error_code``, ``suggestion``…).
``api.core.problems`` turns it into the same RFC 9457 response the router's
``HTTPException`` used to give, so moving logic into a service does not change the API
contract.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.exc import DBAPIError

QUERY_CANCELED = "57014"  # SQLSTATE of a statement cut by statement_timeout (E0b)


class DomainError(Exception):
    """Broken business rule, with its HTTP code and its message for the person."""

    def __init__(
        self,
        status: int,
        detail: str,
        *,
        headers: dict[str, str] | None = None,
        **extra: Any,
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.headers = headers
        self.extra: dict[str, Any] = extra


def is_statement_timeout(exc: BaseException) -> bool:
    """True if the database cut the statement because of its time limit (`api.core.database.limit_statements`)."""
    return isinstance(exc, DBAPIError) and getattr(exc.orig, "sqlstate", None) == QUERY_CANCELED
