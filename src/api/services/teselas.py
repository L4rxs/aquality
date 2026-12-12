# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Autorización de las teselas de Martin por organización (F13, ADR 0016).

Martin sirve las teselas con una conexión propia y no puede fijar la organización
de cada petición, así que no pasa por la RLS. Caddy pregunta antes a la API
(``forward_auth`` contra ``/api/v1/auth/teselas``) con la URI original, y aquí se
decide:

- solo se publican las funciones ``mvt_red_nodos`` y ``mvt_red_tuberias``; las
  vistas de todas las redes (``mvt_nodos``, ``mvt_tuberias``) ya no están en la
  configuración de Martin y aquí se rechazan;
- una tesela (``/<función>/{z}/{x}/{y}``) necesita ``red=<id>`` de una red visible
  para el usuario (las de su organización, o su lista de ``usuarios_redes``) u
  ``org=<id>`` de su propia organización (vista de todas sus redes), esta última
  solo si el usuario no tiene la lista limitada;
- el TileJSON de esas funciones, ``/catalog`` y ``/health`` no traen datos de
  ninguna red y se dejan pasar.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urlsplit

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core import rls
from api.core.errores import ErrorDeDominio

FUNCIONES = frozenset({"mvt_red_nodos", "mvt_red_tuberias"})
SIN_DATOS = frozenset({"catalog", "health"})


def _entero(valores: list[str] | None) -> int | None:
    if not valores or len(valores) != 1:
        return None
    try:
        return int(valores[0])
    except ValueError:
        return None


def autorizar(db: Session, usuario: dict[str, Any], uri: str) -> None:
    """Lanza 403 si la URI de Martin no es de una red visible para el usuario."""
    partes = urlsplit(uri or "")
    segmentos = [s for s in partes.path.split("/") if s]
    if segmentos and segmentos[0] == "tiles":
        segmentos = segmentos[1:]
    if not segmentos:
        raise ErrorDeDominio(403, "Fuente de teselas no permitida")
    fuente = segmentos[0]
    if fuente in SIN_DATOS and len(segmentos) == 1:
        return
    if fuente not in FUNCIONES:
        raise ErrorDeDominio(403, "Fuente de teselas no permitida")
    if len(segmentos) == 1:  # TileJSON: describe la fuente, no trae geometrías
        return
    consulta = parse_qs(partes.query)
    red = _entero(consulta.get("red"))
    org = _entero(consulta.get("org"))
    # La sesión ya está en el contexto de la organización del usuario (RLS)
    visibles = set(db.execute(text("SELECT unnest(aq_redes_visibles())")).scalars())
    if red is not None:
        if red in visibles:
            return
        raise ErrorDeDominio(403, "La red pedida no es de su organización")
    if org is not None and org == rls.organizacion_actual():
        limitado = db.execute(
            text("SELECT EXISTS (SELECT 1 FROM usuarios_redes WHERE usuario_id = :u)"), {"u": usuario["id"]}
        ).scalar()
        if not limitado:
            return
    raise ErrorDeDominio(403, "Las teselas necesitan una red o la organización del usuario")
