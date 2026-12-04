# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Mantenimiento de las tablas particionadas por mes (F8).

``resultados_simulacion`` y ``telemetria_raw`` (por ``timestamp``) y
``mediciones_campo`` (por ``fecha_hora``) son tablas particionadas por rango
mensual con el particionado nativo de PostgreSQL (revisión de Alembic
``0005_particionado_mensual``). Cada tabla tiene una partición por mes, con
límites en UTC (``<tabla>_pAAAAMM``), y una partición por defecto
(``<tabla>_pdefecto``) que recibe lo que no tenga partición, para que ninguna
inserción falle.

Este servicio, que llaman la tarea diaria ``mantener_particiones`` y el
``init``:

- crea las particiones del mes en curso y de los ``meses_adelante``
  siguientes (las funciones SQL de la revisión mueven a la partición nueva las
  filas de ese mes que hubieran caído en la de defecto);
- aplica la retención configurada (``RETENCION_*_MESES``; 0 = sin límite),
  borrando particiones completas en vez de filas;
- informa el estado (particiones, rango y filas en la partición por defecto,
  que en operación normal debe estar vacía).

No usa extensiones (``pg_partman``, ``pg_cron``): funciona igual en un
servidor propio y en PostgreSQL gestionado de AWS y Azure.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

TABLAS_PARTICIONADAS = ("resultados_simulacion", "telemetria_raw", "mediciones_campo")


def _sumar_meses(mes: date, n: int) -> date:
    total = mes.year * 12 + (mes.month - 1) + n
    return date(total // 12, total % 12 + 1, 1)


def meses_a_asegurar(hoy: date, meses_adelante: int) -> list[date]:
    """Primer día del mes en curso y de los ``meses_adelante`` siguientes."""
    if meses_adelante < 0:
        raise ValueError("meses_adelante no puede ser negativo")
    inicio = hoy.replace(day=1)
    return [_sumar_meses(inicio, n) for n in range(meses_adelante + 1)]


def asegurar_particiones(
    db: Session, meses_adelante: int, hoy: date | None = None, tablas: tuple[str, ...] = TABLAS_PARTICIONADAS
) -> dict[str, list[str]]:
    """
    Crea las particiones que falten del mes en curso y los siguientes.

    Devuelve, por tabla, los nombres de las particiones creadas. No confirma:
    la transacción es de quien llama.
    """
    hoy = hoy or datetime.now(UTC).date()
    creadas: dict[str, list[str]] = {}
    for tabla in tablas:
        _exigir_particionada(db, tabla)
        creadas[tabla] = []
        for mes in meses_a_asegurar(hoy, meses_adelante):
            if db.execute(text("SELECT public.aq_asegurar_particion_mes(:t, :m)"), {"t": tabla, "m": mes}).scalar_one():
                creadas[tabla].append(f"{tabla}_p{mes:%Y%m}")
    return creadas


def aplicar_retencion(db: Session, politica: dict[str, int]) -> dict[str, int]:
    """
    Borra las particiones más viejas que la retención de cada tabla.

    ``politica`` asocia tabla → meses completos que se conservan además del mes
    en curso; 0 (o menos) significa sin límite y no borra nada. Devuelve,
    por tabla, cuántas particiones borró. No confirma.
    """
    borradas: dict[str, int] = {}
    for tabla, meses in politica.items():
        if tabla not in TABLAS_PARTICIONADAS:
            raise ValueError(f"{tabla} no es una tabla particionada de la plataforma")
        if meses <= 0:
            borradas[tabla] = 0
            continue
        borradas[tabla] = int(
            db.execute(text("SELECT public.aq_retener_particiones(:t, :n)"), {"t": tabla, "n": meses}).scalar_one()
        )
        if borradas[tabla]:
            logger.info("Retención de %s (%d meses): %d particiones borradas", tabla, meses, borradas[tabla])
    return borradas


def politica_configurada() -> dict[str, int]:
    """Retención por tabla según la configuración (variables ``RETENCION_*_MESES``)."""
    from core.config import settings

    return {
        "resultados_simulacion": settings.retencion_resultados_simulacion_meses,
        "telemetria_raw": settings.retencion_telemetria_raw_meses,
        "mediciones_campo": settings.retencion_mediciones_campo_meses,
    }


def estado(db: Session) -> dict[str, dict[str, Any]]:
    """Particiones mensuales, primer y último mes y filas en la partición por defecto de cada tabla."""
    salida: dict[str, dict[str, Any]] = {}
    for tabla in TABLAS_PARTICIONADAS:
        _exigir_particionada(db, tabla)
        meses = [
            r[0]
            for r in db.execute(
                text("""
                SELECT right(c.relname, 6)
                  FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid
                 WHERE i.inhparent = CAST(:t AS regclass) AND c.relname ~ ('^' || :t || '_p[0-9]{6}$')
                 ORDER BY 1
            """),
                {"t": tabla},
            )
        ]
        defecto = db.execute(
            text("SELECT COUNT(*) FROM ONLY " + _defecto(tabla))  # nombre de una lista cerrada
        ).scalar_one()
        salida[tabla] = {
            "particiones": len(meses),
            "primer_mes": meses[0] if meses else None,
            "ultimo_mes": meses[-1] if meses else None,
            "filas_en_defecto": int(defecto),
        }
    return salida


def mantener(db: Session, meses_adelante: int | None = None, hoy: date | None = None) -> dict[str, Any]:
    """Asegura las particiones futuras, aplica la retención configurada e informa el estado. No confirma."""
    from core.config import settings

    adelante = settings.particiones_meses_adelante if meses_adelante is None else meses_adelante
    creadas = asegurar_particiones(db, adelante, hoy)
    borradas = aplicar_retencion(db, politica_configurada())
    situacion = estado(db)
    for tabla, e in situacion.items():
        if e["filas_en_defecto"]:
            logger.warning(
                "%s tiene %d filas en la partición por defecto (fechas sin partición mensual)",
                tabla,
                e["filas_en_defecto"],
            )
    return {"creadas": creadas, "borradas": borradas, "estado": situacion}


def _defecto(tabla: str) -> str:
    if tabla not in TABLAS_PARTICIONADAS:
        raise ValueError(f"{tabla} no es una tabla particionada de la plataforma")
    return f"public.{tabla}_pdefecto"


def _exigir_particionada(db: Session, tabla: str) -> None:
    if tabla not in TABLAS_PARTICIONADAS:
        raise ValueError(f"{tabla} no es una tabla particionada de la plataforma")
    if db.execute(text("SELECT public.aq_particion_columna(CAST(:t AS regclass))"), {"t": tabla}).scalar() is None:
        raise RuntimeError(f"{tabla} no está particionada: falta aplicar la revisión 0005 de Alembic")
