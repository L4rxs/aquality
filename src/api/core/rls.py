# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Contexto de organización para la Row-Level Security de PostgreSQL (F13, ADR 0016).

Cada transacción de la plataforma empieza fijando, con ``set_config(..., true)``
(local a la transacción, nunca se filtra a la siguiente petición que reutilice la
conexión del *pool*), uno de tres modos:

- **organización:** ``role = aquality_rls`` (sin BYPASSRLS),
  ``app.organizacion_id`` y ``app.usuario_id``. Las políticas solo dejan ver y
  escribir filas de esa organización (y, si el usuario tiene una lista de redes en
  ``usuarios_redes``, solo de esas redes).
- **sistema:** sin cambiar de rol (el dueño del esquema, que no está sujeto a RLS).
  Solo para el ``init``, las migraciones, las tareas programadas del *beat* que
  recorren todas las organizaciones y las búsquedas previas a conocer la
  organización (login, sesión, verificación pública de un documento por su huella,
  enlace de un plan de visita por su token), que devuelven solo lo suyo.
- **cerrado:** ``role = aquality_rls`` sin organización: cero filas y ninguna
  escritura. Es el modo por defecto en la API y en los workers: si un camino del
  código olvidó fijar el contexto, falla cerrado.

Dónde se fija:

- **API:** `api.core.security.usuario_desde_token` fija la organización del usuario
  autenticado (``get_current_user`` es asíncrona, así que el ``ContextVar`` llega a
  los endpoints síncronos, que Starlette corre con una copia del contexto).
- **Celery:** `core.tareas` copia el contexto a las cabeceras de cada tarea que se
  publica y lo restaura en el worker; las tareas del *beat* se declaran
  ``contexto_sistema=True``.
- **Scripts y ``init``:** `usar_por_defecto(SISTEMA)`.

Martin no pasa por aquí: lo protege Caddy con ``forward_auth`` contra
``/api/v1/auth/teselas`` (ver `api.services.teselas`).
"""

from __future__ import annotations

import contextvars
import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import Connection, Engine

logger = logging.getLogger(__name__)

ROL_RLS = "aquality_rls"


@dataclass(frozen=True)
class Contexto:
    """Modo de acceso de una transacción."""

    modo: str  # "organizacion" | "sistema" | "cerrado"
    organizacion_id: int | None = None
    usuario_id: int | None = None

    def cabeceras(self) -> dict[str, Any]:
        """Cabeceras de Celery que transportan este contexto."""
        return {
            "aq_modo": self.modo,
            "aq_organizacion_id": self.organizacion_id,
            "aq_usuario_id": self.usuario_id,
        }


SISTEMA = Contexto("sistema")
CERRADO = Contexto("cerrado")


def de_organizacion(organizacion_id: int, usuario_id: int | None = None) -> Contexto:
    """Contexto de una organización (y del usuario, para su lista de redes)."""
    return Contexto("organizacion", int(organizacion_id), int(usuario_id) if usuario_id is not None else None)


def desde_cabeceras(cabeceras: dict[str, Any] | None) -> Contexto | None:
    """Contexto que viajó en las cabeceras de una tarea; None si no hay."""
    if not cabeceras:
        return None
    modo = cabeceras.get("aq_modo")
    if modo == "organizacion" and cabeceras.get("aq_organizacion_id") is not None:
        return de_organizacion(cabeceras["aq_organizacion_id"], cabeceras.get("aq_usuario_id"))
    if modo == "sistema":
        return SISTEMA
    return None


def _por_defecto_inicial() -> Contexto:
    valor = os.getenv("RLS_POR_DEFECTO", "cerrado").strip().lower()
    return SISTEMA if valor == "sistema" else CERRADO


_por_defecto: Contexto = _por_defecto_inicial()
_actual: contextvars.ContextVar[Contexto | None] = contextvars.ContextVar("aq_contexto_rls", default=None)


def usar_por_defecto(contexto: Contexto) -> None:
    """Modo de las transacciones sin contexto explícito en este proceso."""
    global _por_defecto
    _por_defecto = contexto


def actual() -> Contexto:
    """Contexto vigente (el explícito o el del proceso)."""
    return _actual.get() or _por_defecto


def fijar(contexto: Contexto) -> contextvars.Token[Contexto | None]:
    """Fija el contexto hasta `restablecer` (o hasta que termine la tarea asíncrona)."""
    return _actual.set(contexto)


def restablecer(token: contextvars.Token[Contexto | None]) -> None:
    _actual.reset(token)


@contextmanager
def contexto(c: Contexto) -> Iterator[Contexto]:
    """Bloque con un contexto explícito: ``with rls.contexto(rls.SISTEMA): ...``."""
    token = _actual.set(c)
    try:
        yield c
    finally:
        _actual.reset(token)


@lru_cache(maxsize=1)
def organizacion_inicial() -> int | None:
    """Id de la organización que heredó los datos (y las claves del almacén) anteriores a F13."""
    from sqlalchemy import text

    from api.core.database import sesion_de_sistema

    with sesion_de_sistema() as db:
        return db.execute(text("SELECT id FROM organizaciones WHERE inicial")).scalar()


def organizacion_actual() -> int | None:
    """Organización del contexto vigente (None en sistema o cerrado)."""
    c = actual()
    return c.organizacion_id if c.modo == "organizacion" else None


_SQL = (
    "SELECT set_config('role', %(rol)s, true), "
    "set_config('app.organizacion_id', %(org)s, true), "
    "set_config('app.usuario_id', %(usu)s, true)"
)


def aplicar(conexion_dbapi: Any, c: Contexto) -> None:
    """Fija el contexto en la transacción en curso de una conexión psycopg."""
    if c.modo == "sistema":
        params = {"rol": "none", "org": "", "usu": ""}
    else:
        params = {
            "rol": ROL_RLS,
            "org": str(c.organizacion_id) if c.modo == "organizacion" else "",
            "usu": str(c.usuario_id) if c.usuario_id is not None else "",
        }
    with conexion_dbapi.cursor() as cur:
        cur.execute(_SQL, params)


def instalar(engine: Engine) -> None:
    """Fija el contexto vigente al empezar cada transacción del *engine*."""

    @event.listens_for(engine, "begin")
    def _al_empezar(conn: Connection) -> None:
        aplicar(conn.connection.dbapi_connection, actual())
