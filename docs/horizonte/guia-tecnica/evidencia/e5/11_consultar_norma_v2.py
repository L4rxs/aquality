"""Spike E5-11: entrada de `consultar_norma` 2.0.0 como unión discriminada.

E2 publica `consultar_norma` 1.0.0 con la entrada de una REGLA (`codigo` de auditoria_reglas,
patrón ^[A-Z0-9_]{3,40}$, evidencia/her-mcp-reg/04_herramientas_catalogo.py). E5 añade la consulta
del REGISTRO NORMATIVO (código de norma, artículo y fecha). Se prueba que una sola herramienta puede
aceptar las dos formas sin ambigüedad (campo `consulta`), que `extra="forbid"` sigue rechazando campos
sueltos y que el JSON Schema resultante es un `oneOf` con discriminador (lo que publica MCP en
inputSchema). Solo Pydantic; sin base de datos.
"""

from __future__ import annotations

import datetime as dt
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError


class ConsultaRegla(BaseModel):
    """Forma de E2 (1.0.0): una regla de auditoria_reglas por su código."""

    model_config = ConfigDict(extra="forbid")
    consulta: Literal["regla"]
    codigo: Annotated[str, Field(pattern=r"^[A-Z0-9_]{3,40}$")]


class ConsultaNorma(BaseModel):
    """Forma de E5: una norma del registro normativo, opcionalmente un artículo y una fecha."""

    model_config = ConfigDict(extra="forbid")
    consulta: Literal["norma"]
    codigo: Annotated[str, Field(pattern=r"^[A-Z]{2,6}(-[A-Z]{2,6})?-[0-9]{3,5}-[0-9]{4}$", max_length=40)]
    articulo: Annotated[str, Field(pattern=r"^Art\. [0-9]+[A-Z]?$")] | None = None
    fecha: dt.date | None = None


class EntradaConsultarNormaV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    peticion: Annotated[ConsultaRegla | ConsultaNorma, Field(discriminator="consulta")]


def probar(nombre: str, datos: dict) -> None:
    try:
        e = EntradaConsultarNormaV2.model_validate(datos)
        print(f"OK      | {nombre} | {type(e.peticion).__name__} {e.peticion.model_dump(mode='json')}")
    except ValidationError as ex:
        errs = "; ".join(f"{tuple(x['loc'])} {x['msg']}" for x in ex.errors())
        print(f"RECHAZO | {nombre} | {errs}")


probar("regla (forma E2)", {"peticion": {"consulta": "regla", "codigo": "P_MIN_DIN_HASTA_12500"}})
probar("norma con artículo", {"peticion": {"consulta": "norma", "codigo": "MVCT-RES-0330-2017", "articulo": "Art. 62"}})
probar("norma con fecha", {"peticion": {"consulta": "norma", "codigo": "CRA-RES-1032-2026", "fecha": "2026-12-12"}})
probar("sin discriminador", {"peticion": {"codigo": "MVCT-RES-0330-2017"}})
probar("código de norma en la forma regla", {"peticion": {"consulta": "regla", "codigo": "MVCT-RES-0330-2017"}})
probar("campo suelto", {"peticion": {"consulta": "norma", "codigo": "LEY-1581-2012", "texto": "x"}})
esquema = TypeAdapter(EntradaConsultarNormaV2).json_schema()
pet = esquema["properties"]["peticion"]
print("JSON Schema de peticion:", json.dumps({k: pet[k] for k in ("oneOf", "discriminator") if k in pet}, ensure_ascii=False))
