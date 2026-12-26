# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Contingency mode (E0m): request and responses."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from api.services.contingency import MAX_DURATION_H, MAX_ELEMENTS

ElementType = Literal["pump", "reservoir", "tank", "pipe"]
ElementId = Annotated[str, Field(min_length=1, max_length=50)]


class ContingencyRequest(BaseModel):
    """Falla que se quiere simular."""

    network_id: int = Field(..., ge=1, description="Id de la red")
    element_type: ElementType = Field(..., description="Bomba, captación (embalse), tanque o tubería")
    element_ids: list[ElementId] = Field(
        ..., min_length=1, max_length=MAX_ELEMENTS, description="Ids EPANET que fallan a la vez"
    )
    start_hour: int = Field(..., ge=0, le=23, description="Hora del día en que empieza la falla")
    duration_h: int = Field(..., ge=1, le=MAX_DURATION_H, description="Duración estimada, en horas")


class ContingencyQueued(BaseModel):
    task_id: str
    status: str
    network_id: int


class ContingencyElement(BaseModel):
    type: ElementType
    id: str


class ContingencyElements(BaseModel):
    network_id: int
    elements: list[ContingencyElement]
