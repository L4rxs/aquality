# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Esquemas de los planes de visita de campo (F12)."""

from datetime import datetime

from pydantic import BaseModel, Field

from api.services import visitas as svc


class PlanIn(BaseModel):
    """Plan nuevo: red, nombre, fecha prevista y nodos (o las sugerencias)."""

    red_id: int
    nombre: str = Field(..., min_length=3, max_length=160)
    fecha_visita: datetime = Field(..., description="Fecha y hora prevista, ISO 8601 con zona horaria")
    notas: str | None = Field(None, max_length=2000)
    nodos: list[str] | None = Field(
        None, max_length=svc.MAX_PUNTOS, description="Nodos elegidos; si se omite, se toman las sugerencias"
    )
    limite: int = Field(svc.SUGERENCIAS_POR_DEFECTO, ge=1, le=svc.MAX_PUNTOS)


class PlanPatch(BaseModel):
    """Cambios del plan: nombre, fecha prevista y notas."""

    nombre: str | None = Field(None, min_length=3, max_length=160)
    fecha_visita: datetime | None = None
    notas: str | None = Field(None, max_length=2000)


class PuntoIn(BaseModel):
    """Nodo agregado a mano al plan, con su acceso e instrumento."""

    nodo_id: str = Field(..., min_length=1, max_length=50)
    acceso: str | None = Field(None, max_length=500)
    instrumento: str | None = Field(None, max_length=120)


class PuntoPatch(BaseModel):
    """Acceso e instrumento de un punto del plan."""

    acceso: str | None = Field(None, max_length=500)
    instrumento: str | None = Field(None, max_length=120)


class EnlaceIn(BaseModel):
    """Días de vigencia del enlace de solo lectura."""

    dias: int = Field(svc.ENLACE_DIAS_POR_DEFECTO, ge=1, le=svc.ENLACE_DIAS_MAX)


class PdfIn(BaseModel):
    """Enlace a imprimir en el QR de la hoja del plan."""

    token: str | None = Field(None, max_length=200, description="Enlace vigente a usar en el QR; si no, uno nuevo")
    dias: int = Field(svc.ENLACE_DIAS_POR_DEFECTO, ge=1, le=svc.ENLACE_DIAS_MAX)


class CierreIn(BaseModel):
    """Cierre del plan (confirmar que se cierra con puntos pendientes)."""

    confirmar_pendientes: bool = False


class TokenIn(BaseModel):
    """Token del enlace público de un plan."""

    token: str = Field(..., min_length=10, max_length=200)
