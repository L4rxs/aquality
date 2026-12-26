# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Acceso de las conexiones largas (WebSocket) a los datos de una red (S0, P1-03).

Una petición HTTP comprueba la sesión, el rol y la red cada vez; un WebSocket puede durar horas,
así que aquí se comprueba al abrir (`autorizar`) y otra vez en cada envío (`consultar`). Son
funciones síncronas (Redis y PostgreSQL): el router las llama con ``asyncio.to_thread``.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from typing import Any

from fastapi import HTTPException, WebSocket
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core import rls, sesiones
from api.core.database import sesion_de_tarea
from api.core.security import rol_de_usuario, rol_vigente, usuario_de_websocket


def _contexto(usuario: dict[str, Any]) -> AbstractContextManager[rls.Contexto]:
    return rls.contexto(rls.de_organizacion(usuario["organizacion_id"], usuario["id"]))


def _red_visible(db: Session, red_id: int) -> bool:
    """True si la red existe en el contexto vigente (la RLS oculta las de otras organizaciones)."""
    return db.execute(text("SELECT 1 FROM networks WHERE id = :r"), {"r": red_id}).first() is not None


def autorizar(websocket: WebSocket, roles: Sequence[str], red_id: int) -> dict[str, Any]:
    """
    Usuario autorizado a seguir la red; HTTPException con el motivo si no.

    Aplica lo mismo que las rutas HTTP: sesión viva (401), contraseña inicial ya cambiada y rol
    permitido (403), y red de su organización y de su lista (404, sin decir si existe).
    """
    usuario = usuario_de_websocket(websocket)
    if usuario["debe_cambiar_password"]:
        raise HTTPException(status_code=403, detail="Debe cambiar la contraseña inicial antes de continuar")
    if rol_de_usuario(usuario["id"]) not in roles:
        raise HTTPException(status_code=403, detail="Tu rol no tiene acceso a estos datos")
    with _contexto(usuario), sesion_de_tarea() as db:
        if not _red_visible(db, red_id):
            raise HTTPException(status_code=404, detail="Red no encontrada")
    return usuario


def consultar(
    usuario: dict[str, Any],
    roles: Sequence[str],
    red_id: int,
    consulta: Callable[[Session, int], dict[str, Any]],
) -> dict[str, Any] | None:
    """
    Resultado de ``consulta(db, red_id)``; None si el usuario perdió el acceso y hay que cerrar.

    Cerrar sesión, cambiar la contraseña, desactivar la cuenta o la organización, cambiar el rol o
    quitar la red cortan el flujo. La sesión de base de datos es corta: no se retiene una conexión
    del *pool* mientras el WebSocket esté abierto.
    """
    if sesiones.usuario_de_sesion(usuario["sid"]) != usuario["id"]:
        return None
    with _contexto(usuario), sesion_de_tarea() as db:
        if rol_vigente(db, usuario["id"]) not in roles or not _red_visible(db, red_id):
            return None
        return consulta(db, red_id)
