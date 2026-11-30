# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Errores de la API con un formato único: RFC 9457 (*problem details*). F10a.

Toda respuesta de error de la API es ``application/problem+json`` con:

- ``type``: ``about:blank`` (el código HTTP ya dice qué clase de error es);
- ``title``: el nombre del código HTTP en español ("No encontrado", …);
- ``status``: el mismo código HTTP de antes (no cambia ninguno);
- ``detail``: el mensaje en español para la persona (siempre texto);
- ``instance``: la ruta que falló;
- miembros de extensión cuando aplican: ``errores`` (lista de campos no válidos,
  en un 422), ``error_code`` y demás datos que un endpoint ya enviaba dentro de
  ``detail`` como diccionario.

Las cabeceras de la excepción se conservan (``Retry-After`` del límite de login,
``WWW-Authenticate``). Un error no controlado responde 500 con un mensaje
genérico y queda en el log con su traza; nunca se envía la traza al cliente.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.core.errores import ErrorDeDominio

logger = logging.getLogger(__name__)

TIPO_PROBLEMA = "application/problem+json"

TITULOS: dict[int, str] = {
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

# Mensajes de validación de pydantic más comunes, en español
MENSAJES_VALIDACION: dict[str, str] = {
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
    "json_invalid": "JSON no válido",
    "model_attributes_type": "Debe ser un objeto",
    "dict_type": "Debe ser un objeto",
    "list_type": "Debe ser una lista",
    "value_error": "Valor no válido",
    "url_parsing": "URL no válida",
}


def titulo(status: int) -> str:
    """Título en español del código HTTP."""
    return TITULOS.get(status, "Error del servidor" if status >= 500 else "Error de la solicitud")


def problema(
    request: Request | None,
    status: int,
    detail: str | None = None,
    *,
    headers: dict[str, str] | None = None,
    **extensiones: Any,
) -> JSONResponse:
    """Respuesta RFC 9457 con el código, el mensaje y las extensiones dados."""
    cuerpo: dict[str, Any] = {
        "type": "about:blank",
        "title": titulo(status),
        "status": status,
        "detail": detail or titulo(status),
    }
    if request is not None:
        cuerpo["instance"] = request.url.path
    for clave, valor in extensiones.items():
        if clave not in cuerpo and valor is not None:
            cuerpo[clave] = valor
    return JSONResponse(cuerpo, status_code=status, headers=headers, media_type=TIPO_PROBLEMA)


def _desde_detalle(detalle: Any) -> tuple[str | None, dict[str, Any]]:
    """Separa el mensaje de los datos extra cuando `detail` no es texto."""
    if detalle is None or isinstance(detalle, str):
        return detalle, {}
    if isinstance(detalle, dict):
        extra = dict(detalle)
        mensaje = extra.pop("detail", None) or extra.pop("mensaje", None) or extra.pop("message", None)
        return (str(mensaje) if mensaje is not None else None), extra
    if isinstance(detalle, list):
        return None, {"errores": detalle}
    return str(detalle), {}


def describir_validacion(errores: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """Mensaje y lista de campos no válidos (en español) de un error de validación."""
    campos: list[dict[str, Any]] = []
    for e in errores:
        ubicacion = [str(p) for p in e.get("loc", ()) if p not in ("body", "query", "path", "header")]
        tipo = str(e.get("type", ""))
        campos.append(
            {
                "campo": ".".join(ubicacion) or "(solicitud)",
                "mensaje": MENSAJES_VALIDACION.get(tipo, str(e.get("msg", "Valor no válido"))),
                "tipo": tipo,
            }
        )
    resumen = "; ".join(f"{c['campo']}: {c['mensaje']}" for c in campos[:5])
    if len(campos) > 5:
        resumen += f"; y {len(campos) - 5} más"
    return f"La solicitud tiene datos no válidos: {resumen}.", campos


async def manejar_http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """HTTPException de FastAPI o Starlette (404 de ruta, 405, los de los endpoints)."""
    mensaje, extra = _desde_detalle(exc.detail)
    return problema(request, exc.status_code, mensaje, headers=getattr(exc, "headers", None), **extra)


async def manejar_dominio(request: Request, exc: ErrorDeDominio) -> JSONResponse:
    """Error de dominio de un servicio: mismo formato que un HTTPException con `detail` diccionario."""
    return problema(request, exc.status, exc.detalle, headers=exc.headers, **exc.extra)


async def manejar_validacion(request: Request, exc: RequestValidationError) -> JSONResponse:
    """422 de validación de pydantic, con los campos en `errores`."""
    mensaje, campos = describir_validacion(list(exc.errors()))
    return problema(request, 422, mensaje, errores=campos)


async def manejar_no_controlada(request: Request, exc: Exception) -> JSONResponse:
    """500 sin detalles internos; la traza queda en el log."""
    logger.error("Error no controlado en %s %s", request.method, request.url.path, exc_info=exc)
    return problema(request, 500, "Error interno del servidor. El incidente quedó registrado en los logs.")


def registrar(app: FastAPI) -> None:
    """Instala los manejadores de error RFC 9457 en la aplicación."""
    app.add_exception_handler(StarletteHTTPException, manejar_http)  # type: ignore[arg-type]
    app.add_exception_handler(ErrorDeDominio, manejar_dominio)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, manejar_validacion)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, manejar_no_controlada)
