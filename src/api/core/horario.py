# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Horas de la plataforma: se guardan en UTC y se muestran en hora de Colombia.

Paso 0 de F9 (verificación de F6 en el PC del usuario): `/calibracion` mostraba
16:57 en vez de 11:57. Cinco columnas heredadas son `TIMESTAMP` sin zona
(`calibraciones.creado_en`, `completado_en` y `aprobado_en`,
`datos_facturacion.cargado_en` y `nodos_ajustados.creado_en`) y guardan
`NOW()` de un servidor en UTC. La API las enviaba sin desfase
("2026-11-24T16:57:00") y el navegador las leía como hora local.

- `iso_utc`: serializa una fecha para la API siempre con su desfase; una fecha
  sin zona se toma como UTC (así la guarda Postgres en el contenedor).
- `fmt_colombia`: texto para PDF y mensajes, en `America/Bogota`.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

ZONA_COLOMBIA = ZoneInfo("America/Bogota")


def a_utc(v: datetime) -> datetime:
    """Fecha con zona; si no la tiene, se interpreta como UTC."""
    return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v


def iso_utc(v: Any) -> Optional[Any]:
    """ISO 8601 con desfase para un `datetime`; las fechas sin hora y otros valores pasan igual."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return a_utc(v).isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return v


def fmt_colombia(v: Optional[datetime] = None, formato: str = "%d-%m-%Y %H:%M") -> str:
    """Fecha y hora en `America/Bogota` (por defecto, ahora)."""
    momento = a_utc(v) if v is not None else datetime.now(timezone.utc)
    return momento.astimezone(ZONA_COLOMBIA).strftime(formato)
