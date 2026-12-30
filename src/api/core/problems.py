# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""API errors in a single format: RFC 9457 (*problem details*). F10a.

Every API error response is ``application/problem+json`` with:

- ``type``: ``about:blank`` (the HTTP code already says what kind of error it is);
- ``title``: the name of the HTTP code in Spanish ("No encontrado", …);
- ``status``: the same HTTP code as before (none changes);
- ``detail``: the message in Spanish for the person (always text);
- ``instance``: the path that failed;
- extension members when they apply: ``errors`` (list of invalid fields, in a 422),
  ``error_code`` and any other data an endpoint already sent inside ``detail`` as a
  dictionary.

The exception's headers are kept (``Retry-After`` of the login limit,
``WWW-Authenticate``). An unhandled error answers 500 with a generic message and its
traceback goes to the log; the traceback is never sent to the client.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.core.errors import DomainError, is_network_with_history, is_statement_timeout
from api.core.stored_json import to_api

logger = logging.getLogger(__name__)

PROBLEM_TYPE = "application/problem+json"

TIMEOUT_MESSAGE = (
    "La consulta tardó demasiado y se detuvo. Intente de nuevo o pida menos datos, por ejemplo un periodo más corto."
)
NETWORK_HISTORY_MESSAGE = (
    "No se puede borrar la red porque tiene historial de pronósticos, caudales nocturnos o balances IPUF, que se "
    "conserva como evidencia. "
    "Desactívela en lugar de borrarla."
)

TITLES: dict[int, str] = {
    400: "Solicitud incorrecta",
    401: "No autenticado",
    403: "Acceso denegado",
    404: "No encontrado",
    405: "Método no permitido",
    409: "Conflicto",
    410: "Ya no está disponible",
    413: "Contenido demasiado grande",
    415: "Tipo de contenido no admitido",
    422: "Datos no válidos",
    423: "Recurso bloqueado",
    429: "Demasiadas solicitudes",
    500: "Error interno del servidor",
    501: "No implementado",
    502: "Respuesta inválida de un servicio interno",
    503: "Servicio no disponible",
    504: "Un servicio interno no respondió a tiempo",
}

# Most common pydantic validation messages, in Spanish
VALIDATION_MESSAGES: dict[str, str] = {
    "missing": "Campo obligatorio",
    "string_type": "Debe ser texto",
    "int_type": "Debe ser un número entero",
    "int_parsing": "Debe ser un número entero",
    "float_type": "Debe ser un número",
    "float_parsing": "Debe ser un número",
    "bool_type": "Debe ser verdadero o falso",
    "bool_parsing": "Debe ser verdadero o falso",
    "greater_than": "Valor demasiado pequeño",
    "greater_than_equal": "Valor demasiado pequeño",
    "less_than": "Valor demasiado grande",
    "less_than_equal": "Valor demasiado grande",
    "string_too_short": "Texto demasiado corto",
    "string_too_long": "Texto demasiado largo",
    "too_short": "Faltan elementos",
    "too_long": "Sobran elementos",
    "literal_error": "Valor no permitido",
    "enum": "Valor no permitido",
    "datetime_parsing": "Fecha y hora no válidas",
    "datetime_from_date_parsing": "Fecha y hora no válidas",
    "date_parsing": "Fecha no válida",
    "timezone_aware": "Falta la zona horaria",
    "json_invalid": "JSON no válido",
    "model_attributes_type": "Debe ser un objeto",
    "dict_type": "Debe ser un objeto",
    "list_type": "Debe ser una lista",
    "value_error": "Valor no válido",
    "url_parsing": "URL no válida",
}


def title(status: int) -> str:
    """Title in Spanish of the HTTP code."""
    return TITLES.get(status, "Error del servidor" if status >= 500 else "Error de la solicitud")


def problem(
    request: Request | None,
    status: int,
    detail: str | None = None,
    *,
    headers: dict[str, str] | None = None,
    **extensions: Any,
) -> JSONResponse:
    """RFC 9457 response with the given code, message and extensions."""
    body: dict[str, Any] = {
        "type": "about:blank",
        "title": title(status),
        "status": status,
        "detail": detail or title(status),
    }
    if request is not None:
        body["instance"] = request.url.path
    for key, value in to_api(extensions).items():
        if key not in body and value is not None:
            body[key] = value
    return JSONResponse(body, status_code=status, headers=headers, media_type=PROBLEM_TYPE)


def _from_detail(detail: Any) -> tuple[str | None, dict[str, Any]]:
    """Splits the message from the extra data when `detail` is not text."""
    if detail is None or isinstance(detail, str):
        return detail, {}
    if isinstance(detail, dict):
        extra = dict(detail)
        message = extra.pop("detail", None) or extra.pop("message", None)
        return (str(message) if message is not None else None), extra
    if isinstance(detail, list):
        return None, {"errors": detail}
    return str(detail), {}


def describe_validation(errors: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """Message and list of invalid fields (in Spanish) of a validation error."""
    fields: list[dict[str, Any]] = []
    for e in errors:
        location = [str(p) for p in e.get("loc", ()) if p not in ("body", "query", "path", "header")]
        kind = str(e.get("type", ""))
        fields.append(
            {
                "field": ".".join(location) or "(solicitud)",
                "message": VALIDATION_MESSAGES.get(kind, str(e.get("msg", "Valor no válido"))),
                "type": kind,
            }
        )
    summary = "; ".join(f"{c['field']}: {c['message']}" for c in fields[:5])
    if len(fields) > 5:
        summary += f"; y {len(fields) - 5} más"
    return f"La solicitud tiene datos no válidos: {summary}.", fields


async def handle_http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """HTTPException from FastAPI or Starlette (404 of a route, 405, those of the endpoints)."""
    message, extra = _from_detail(exc.detail)
    return problem(request, exc.status_code, message, headers=getattr(exc, "headers", None), **extra)


async def handle_domain(request: Request, exc: DomainError) -> JSONResponse:
    """Domain error of a service: same format as an HTTPException whose `detail` is a dictionary."""
    return problem(request, exc.status, exc.detail, headers=exc.headers, **exc.extra)


async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
    """422 from pydantic validation, with the fields in `errors`."""
    message, fields = describe_validation(list(exc.errors()))
    return problem(request, 422, message, errors=fields)


async def handle_database(request: Request, exc: DBAPIError) -> JSONResponse:
    """503 if the query passed its time limit (E0b), 409 if it deletes a network with history; the rest is a 500."""
    if is_network_with_history(exc):
        return problem(request, 409, NETWORK_HISTORY_MESSAGE)
    if not is_statement_timeout(exc):
        raise exc
    logger.warning("Consulta cortada por tiempo en %s %s", request.method, request.url.path, exc_info=exc)
    return problem(request, 503, TIMEOUT_MESSAGE)


async def handle_unhandled(request: Request, exc: Exception) -> JSONResponse:
    """500 without internal details; the traceback goes to the log."""
    logger.error("Error no controlado en %s %s", request.method, request.url.path, exc_info=exc)
    return problem(request, 500, "Error interno del servidor. El incidente quedó registrado en los logs.")


def register(app: FastAPI) -> None:
    """Installs the RFC 9457 error handlers in the application."""
    app.add_exception_handler(StarletteHTTPException, handle_http)  # type: ignore[arg-type]
    app.add_exception_handler(DomainError, handle_domain)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, handle_validation)  # type: ignore[arg-type]
    app.add_exception_handler(DBAPIError, handle_database)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, handle_unhandled)
