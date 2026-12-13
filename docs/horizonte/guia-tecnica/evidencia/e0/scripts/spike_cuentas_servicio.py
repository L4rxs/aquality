# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
E0.6 (R-EST-03.06), SPIKE: cuentas de servicio por organización (conectores, servidor MCP).

- El token se genera con ``secrets``, se muestra una sola vez y en la base solo queda
  su SHA-256 (``cuentas_servicio.token_sha256``).
- Una petición con ``Authorization: Bearer aqs_...`` se autentica buscando el hash en
  modo sistema (aún no se conoce la organización) y desde ahí fija la RLS en modo
  ``organizacion`` sin usuario, con el mismo mecanismo que `api.core.security`.
- Los fallos por IP se cuentan en Redis con el mismo guion Lua del login.
"""

from __future__ import annotations

import hashlib
import secrets
from collections.abc import Awaitable, Callable, Iterable
from datetime import datetime
from typing import Any

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core import rls, sesiones
from api.core.database import sesion_de_sistema
from api.core.errores import ErrorDeDominio

PREFIJO_TOKEN = "aqs_"
ALCANCES = frozenset({"telemetria:escribir", "herramientas:leer", "herramientas:calcular"})
MAX_FALLOS_IP = 20
VENTANA_FALLOS_S = 15 * 60
ULTIMO_USO_CADA_S = 60


def huella(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generar_token() -> tuple[str, str, str]:
    """(token en claro, su SHA-256, prefijo visible para reconocerlo en listados)."""
    token = PREFIJO_TOKEN + secrets.token_urlsafe(32)
    return token, huella(token), token[:12]


def crear(
    db: Session, *, nombre: str, alcances: Iterable[str], creada_por: int, expira_en: datetime | None = None
) -> dict[str, Any]:
    """Crea la cuenta en la organización del contexto vigente; devuelve el token una sola vez."""
    alcances = sorted(set(alcances))
    if not alcances or not set(alcances) <= ALCANCES:
        raise ErrorDeDominio(422, f"Alcances válidos: {', '.join(sorted(ALCANCES))}")
    token, sha, prefijo = generar_token()
    fila = db.execute(
        text("""
        INSERT INTO cuentas_servicio (nombre, alcances, token_sha256, token_prefijo, creada_por, expira_en)
        VALUES (:n, :a, :h, :p, :u, :e)
        RETURNING id, organizacion_id, nombre, alcances, token_prefijo, creada_en, expira_en
    """),
        {"n": nombre.strip(), "a": alcances, "h": sha, "p": prefijo, "u": creada_por, "e": expira_en},
    ).mappings().one()
    return {**fila, "token": token}


def listar(db: Session) -> list[dict[str, Any]]:
    """Cuentas de la organización vigente (la RLS filtra); nunca devuelve el hash."""
    return [
        dict(f)
        for f in db.execute(
            text("""
        SELECT id, nombre, alcances, token_prefijo, creada_por, creada_en, expira_en,
               revocada_en, revocada_por, motivo_revocacion, ultimo_uso_en
        FROM cuentas_servicio ORDER BY id
    """)
        ).mappings()
    ]


def revocar(db: Session, cuenta_id: int, revocada_por: int, motivo: str) -> dict[str, Any]:
    fila = db.execute(
        text("""
        UPDATE cuentas_servicio SET revocada_en = now(), revocada_por = :u, motivo_revocacion = :m
        WHERE id = :id AND revocada_en IS NULL
        RETURNING id, nombre, revocada_en
    """),
        {"id": cuenta_id, "u": revocada_por, "m": motivo.strip()},
    ).mappings().first()
    if fila is None:
        raise ErrorDeDominio(404, "Cuenta de servicio no encontrada o ya revocada")
    return dict(fila)


def autenticar(token: str | None) -> dict[str, Any]:
    """Cuenta vigente del token; 401 si no existe, está revocada, venció o su organización está inactiva."""
    if not token or not token.startswith(PREFIJO_TOKEN):
        raise ErrorDeDominio(401, "Credencial de servicio inválida")
    with sesion_de_sistema() as db:  # la organización aún no se conoce: solo esta fila
        fila = db.execute(
            text("""
            SELECT c.id, c.organizacion_id, c.nombre, c.alcances, c.ultimo_uso_en,
                   (c.ultimo_uso_en IS NULL OR c.ultimo_uso_en < now() - make_interval(secs => :cada)) AS anotar
            FROM cuentas_servicio c
            JOIN organizaciones o ON o.id = c.organizacion_id
            WHERE c.token_sha256 = :h AND c.revocada_en IS NULL
              AND (c.expira_en IS NULL OR c.expira_en > now()) AND o.activa
        """),
            {"h": huella(token), "cada": ULTIMO_USO_CADA_S},
        ).mappings().first()
        if fila is None:
            raise ErrorDeDominio(401, "Credencial de servicio inválida")
        if fila["anotar"]:
            db.execute(text("UPDATE cuentas_servicio SET ultimo_uso_en = now() WHERE id = :id"), {"id": fila["id"]})
    return {"id": fila["id"], "organizacion_id": fila["organizacion_id"], "nombre": fila["nombre"],
            "alcances": list(fila["alcances"])}


def _clave_fallos(ip: str) -> str:
    return f"{sesiones.PREFIJO}:servicio:fallos:ip:{ip}"


def requiere_cuenta_servicio(alcance: str) -> Callable[[Request], Awaitable[dict[str, Any]]]:
    """Dependencia de FastAPI: exige un Bearer de cuenta de servicio con ``alcance``.

    Es asíncrona, como ``get_current_user``, para que el ContextVar de la RLS llegue
    a los endpoints síncronos.
    """
    if alcance not in ALCANCES:
        raise ValueError(f"Alcance desconocido: {alcance}")

    async def dependencia(request: Request) -> dict[str, Any]:
        ip = request.client.host if request.client else "desconocida"
        cli = sesiones.cliente_redis()
        clave = _clave_fallos(ip)
        if int(cli.get(clave) or 0) >= MAX_FALLOS_IP:
            raise ErrorDeDominio(429, "Demasiados intentos con credenciales de servicio inválidas")
        cabecera = request.headers.get("Authorization", "")
        token = cabecera.split(" ", 1)[1] if cabecera.startswith("Bearer ") else None
        try:
            cuenta = autenticar(token)
        except ErrorDeDominio:
            cli.eval(sesiones._LUA_FALLO, 1, clave, MAX_FALLOS_IP, VENTANA_FALLOS_S)
            raise
        if alcance not in cuenta["alcances"]:
            raise ErrorDeDominio(403, f"La cuenta de servicio no tiene el alcance {alcance}")
        rls.fijar(rls.de_organizacion(cuenta["organizacion_id"], None))
        request.state.cuenta_servicio = cuenta
        return cuenta

    return dependencia
