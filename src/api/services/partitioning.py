# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Maintenance of the tables partitioned by month (F8).

``simulation_results`` and ``telemetry_raw`` (by ``timestamp``) and ``field_measurements``
(by ``measured_at``) are partitioned by monthly range with PostgreSQL's native partitioning
(Alembic revision ``0005_particionado_mensual``). Each table has one partition per month,
with limits in UTC (``<table>_pYYYYMM``), and a default partition (``<table>_pdefault``) that
receives whatever has no partition, so no insert fails.

This service, called by the daily task ``maintain_partitions`` and by ``init``:

- creates the partitions of the current month and the next ``months_ahead`` ones (the SQL
  functions of the revision move to the new partition the rows of that month that had fallen
  in the default one);
- applies the configured retention (``RETENCION_*_MESES``; 0 = no limit), dropping whole
  partitions instead of rows;
- reports the status (partitions, range and rows in the default partition, which should be
  empty in normal operation).

It uses no extensions (``pg_partman``, ``pg_cron``): it works the same on your own server and
on managed PostgreSQL in AWS and Azure.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

PARTITIONED_TABLES = ("simulation_results", "telemetry_raw", "field_measurements")


def _add_months(month: date, n: int) -> date:
    total = month.year * 12 + (month.month - 1) + n
    return date(total // 12, total % 12 + 1, 1)


def months_to_ensure(today: date, months_ahead: int) -> list[date]:
    """First day of the current month and of the next ``months_ahead`` ones."""
    if months_ahead < 0:
        raise ValueError("meses_adelante no puede ser negativo")
    start = today.replace(day=1)
    return [_add_months(start, n) for n in range(months_ahead + 1)]


def ensure_partitions(
    db: Session, months_ahead: int, today: date | None = None, tables: tuple[str, ...] = PARTITIONED_TABLES
) -> dict[str, list[str]]:
    """
    Creates the missing partitions of the current month and the next ones.

    Returns, per table, the names of the partitions created. It does not commit: the transaction
    belongs to the caller.
    """
    today = today or datetime.now(UTC).date()
    created: dict[str, list[str]] = {}
    for table in tables:
        _require_partitioned(db, table)
        created[table] = []
        for month in months_to_ensure(today, months_ahead):
            if db.execute(
                text("SELECT public.aq_ensure_month_partition(:t, :m)"), {"t": table, "m": month}
            ).scalar_one():
                created[table].append(f"{table}_p{month:%Y%m}")
    return created


def apply_retention(db: Session, policy: dict[str, int]) -> dict[str, int]:
    """
    Drops the partitions older than each table's retention.

    ``policy`` maps table → full months kept besides the current one; 0 (or less) means no limit
    and drops nothing. Returns how many partitions it dropped per table. It does not commit.
    """
    deleted: dict[str, int] = {}
    for table, months in policy.items():
        if table not in PARTITIONED_TABLES:
            raise ValueError(f"{table} no es una tabla particionada de la plataforma")
        if months <= 0:
            deleted[table] = 0
            continue
        deleted[table] = int(
            db.execute(text("SELECT public.aq_retain_partitions(:t, :n)"), {"t": table, "n": months}).scalar_one()
        )
        if deleted[table]:
            logger.info("Retención de %s (%d meses): %d particiones borradas", table, months, deleted[table])
    return deleted


def configured_policy() -> dict[str, int]:
    """Retention per table from the configuration (variables ``RETENCION_*_MESES``)."""
    from core.config import settings

    return {
        "simulation_results": settings.retencion_resultados_simulacion_meses,
        "telemetry_raw": settings.retencion_telemetria_raw_meses,
        "field_measurements": settings.retencion_mediciones_campo_meses,
    }


def status(db: Session) -> dict[str, dict[str, Any]]:
    """Monthly partitions, first and last month and rows in each table's default partition."""
    output: dict[str, dict[str, Any]] = {}
    for table in PARTITIONED_TABLES:
        _require_partitioned(db, table)
        months = [
            r[0]
            for r in db.execute(
                text("""
                SELECT right(c.relname, 6)
                  FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid
                 WHERE i.inhparent = CAST(:t AS regclass) AND c.relname ~ ('^' || :t || '_p[0-9]{6}$')
                 ORDER BY 1
            """),
                {"t": table},
            )
        ]
        default = db.execute(
            text("SELECT COUNT(*) FROM ONLY " + _default(table))  # name from a closed list
        ).scalar_one()
        output[table] = {
            "particiones": len(months),
            "primer_mes": months[0] if months else None,
            "ultimo_mes": months[-1] if months else None,
            "filas_en_defecto": int(default),
        }
    return output


def keep_items(db: Session, months_ahead: int | None = None, today: date | None = None) -> dict[str, Any]:
    """Ensures the future partitions, applies the configured retention and reports the status. It does not commit."""
    from core.config import settings

    ahead = settings.particiones_meses_adelante if months_ahead is None else months_ahead
    created = ensure_partitions(db, ahead, today)
    deleted = apply_retention(db, configured_policy())
    situation = status(db)
    for table, e in situation.items():
        if e["filas_en_defecto"]:
            logger.warning(
                "%s tiene %d filas en la partición por defecto (fechas sin partición mensual)",
                table,
                e["filas_en_defecto"],
            )
    return {"creadas": created, "borradas": deleted, "estado": situation}


def _default(table: str) -> str:
    if table not in PARTITIONED_TABLES:
        raise ValueError(f"{table} no es una tabla particionada de la plataforma")
    return f"public.{table}_pdefault"


def _require_partitioned(db: Session, table: str) -> None:
    if table not in PARTITIONED_TABLES:
        raise ValueError(f"{table} no es una tabla particionada de la plataforma")
    if db.execute(text("SELECT public.aq_partition_column(CAST(:t AS regclass))"), {"t": table}).scalar() is None:
        raise RuntimeError(f"{table} no está particionada: falta aplicar la revisión 0005 de Alembic")
