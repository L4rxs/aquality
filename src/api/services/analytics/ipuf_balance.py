# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Aggregate water balance for IPUF (E1c2).

Stores only period aggregates (never subscriber-level rows or PII). ``inflow_source`` accepts only
``'macromedicion'``. While the official CRA 1032/1038 formula text is not confirmed with a civil engineer,
``compute_ipuf`` returns ``(None, None)`` and every row keeps ``ipuf = None`` and ``formula_version = None``
with ``PENDING_FORMULA_MESSAGE``.

Corrections never mutate or delete prior rows: a new row points to the previous one via ``replaces_id``.
``query(...)`` is the read contract reused by stage E2 (`compute_ipuf_balance`).
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.schemas.analytics import IpufBalanceCreate
from api.services.hydraulic_network import require_network

PENDING_FORMULA_MESSAGE = "IPUF: fórmula pendiente de confirmar contra el texto oficial"
MIN_PERIOD_DATE = date(1990, 1, 1)
MAX_PERIOD_DATE = date(2100, 12, 31)

_SELECT_COLUMNS = """
    b.id,
    b.network_id,
    b.sector_id,
    s.name AS sector_name,
    b.period_start,
    b.period_end,
    b.inflow_m3,
    b.inflow_source,
    b.billed_m3,
    b.billed_subscribers,
    b.ipuf,
    b.formula_version,
    b.replaces_id,
    c.id AS replaced_by_id,
    (c.id IS NULL) AS is_current,
    b.note,
    b.created_by,
    b.created_at
"""

_FROM_CLAUSE = """
    FROM ipuf_balances b
    LEFT JOIN ipuf_balances c ON c.network_id = b.network_id AND c.replaces_id = b.id
    LEFT JOIN hydraulic_sectors s ON s.id = b.sector_id AND s.network_id = b.network_id
"""


def compute_ipuf(
    inflow_m3: float,
    billed_m3: float,
    billed_subscribers: int,
    period_start: date,
    period_end: date,
) -> tuple[float | None, str | None]:
    """Return ``(ipuf, formula_version)``.

    Until the official CRA 1032/1038 text is transcribed and confirmed by a civil engineer, no figure is
    computed or approximated.
    """
    _ = (inflow_m3, billed_m3, billed_subscribers, period_start, period_end)
    return None, None


def _validate_period(period_start: date, period_end: date) -> None:
    if period_start >= period_end:
        raise DomainError(422, "La fecha de fin del periodo debe ser posterior a la fecha de inicio")
    if period_start < MIN_PERIOD_DATE or period_end > MAX_PERIOD_DATE:
        raise DomainError(422, "Las fechas del periodo deben estar entre 1990 y 2100")


def _serialize(row: Any) -> dict[str, Any]:
    ipuf_value = float(row.ipuf) if row.ipuf is not None else None
    return {
        "id": int(row.id),
        "network_id": int(row.network_id),
        "sector_id": int(row.sector_id) if row.sector_id is not None else None,
        "sector_name": row.sector_name,
        "period_start": row.period_start,
        "period_end": row.period_end,
        "inflow_m3": float(row.inflow_m3),
        "inflow_source": row.inflow_source,
        "billed_m3": float(row.billed_m3),
        "billed_subscribers": int(row.billed_subscribers),
        "ipuf": ipuf_value,
        "formula_version": row.formula_version,
        "ipuf_reference": None,
        "reference_rule": None,
        "replaces_id": int(row.replaces_id) if row.replaces_id is not None else None,
        "replaced_by_id": int(row.replaced_by_id) if row.replaced_by_id is not None else None,
        "is_current": bool(row.is_current),
        "note": row.note,
        "created_by": int(row.created_by),
        "created_at": row.created_at,
        "message": PENDING_FORMULA_MESSAGE if ipuf_value is None else f"Fórmula aplicada: {row.formula_version}",
    }


def _fetch_one(db: Session, network_id: int, balance_id: int) -> dict[str, Any]:
    row = db.execute(
        text(f"SELECT {_SELECT_COLUMNS} {_FROM_CLAUSE} WHERE b.network_id = :network AND b.id = :id"),
        {"network": network_id, "id": balance_id},
    ).one()
    return _serialize(row)


def record(db: Session, entry: IpufBalanceCreate, user_id: int) -> dict[str, Any]:
    """Insert an aggregate period row into ``ipuf_balances`` (or a correction with ``replaces_id``)."""
    require_network(db, entry.network_id)
    _validate_period(entry.period_start, entry.period_end)
    if entry.inflow_source != "macromedicion":
        raise DomainError(422, "El origen del caudal de entrada solo admite 'macromedicion'")

    # Serialize concurrent requests for the same network so duplicate periods and double replacements are caught.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext('ipuf_balance'), :network)"),
        {"network": entry.network_id},
    )

    if entry.sector_id is not None:
        exists_sector = db.execute(
            text("SELECT 1 FROM hydraulic_sectors WHERE id = :sector AND network_id = :network"),
            {"sector": entry.sector_id, "network": entry.network_id},
        ).first()
        if exists_sector is None:
            raise DomainError(404, "El sector hidráulico no pertenece a esta red")

    if entry.replaces_id is not None:
        previous = db.execute(
            text("""
                SELECT b.id, EXISTS (
                    SELECT 1 FROM ipuf_balances c WHERE c.network_id = b.network_id AND c.replaces_id = b.id
                ) AS already_replaced
                  FROM ipuf_balances b
                 WHERE b.network_id = :network AND b.id = :replaces
            """),
            {"network": entry.network_id, "replaces": entry.replaces_id},
        ).first()
        if previous is None:
            raise DomainError(404, "El registro de balance que intenta corregir no existe en esta red")
        if previous.already_replaced:
            raise DomainError(
                409,
                "Ese registro ya fue corregido anteriormente; envíe replaces_id apuntando al registro vigente",
            )

    # The period may be free, or taken by the very row that is corrected, but never by another current one: a
    # correction that changes the dates could otherwise leave two current balances for the same period
    existing = db.execute(
        text("""
            SELECT b.id
              FROM ipuf_balances b
             WHERE b.network_id = :network
               AND b.sector_id IS NOT DISTINCT FROM CAST(:sector AS integer)
               AND b.period_start = :period_start
               AND b.period_end = :period_end
               AND b.id IS DISTINCT FROM CAST(:replaces AS bigint)
               AND NOT EXISTS (
                   SELECT 1 FROM ipuf_balances c WHERE c.network_id = b.network_id AND c.replaces_id = b.id
               )
             ORDER BY b.id DESC
             LIMIT 1
        """),
        {
            "network": entry.network_id,
            "sector": entry.sector_id,
            "period_start": entry.period_start,
            "period_end": entry.period_end,
            "replaces": entry.replaces_id,
        },
    ).scalar()
    if existing is not None:
        raise DomainError(
            409,
            f"Ya existe un balance registrado para ese periodo (#{existing}). "
            f"Para corregirlo sin borrar, indique replaces_id={existing}",
        )

    ipuf_value, formula_version = compute_ipuf(
        entry.inflow_m3,
        entry.billed_m3,
        entry.billed_subscribers,
        entry.period_start,
        entry.period_end,
    )
    note = entry.note.strip() if entry.note and entry.note.strip() else None

    try:
        new_id = db.execute(
            text("""
                INSERT INTO ipuf_balances (
                    network_id, sector_id, period_start, period_end,
                    inflow_m3, inflow_source, billed_m3, billed_subscribers,
                    ipuf, formula_version, replaces_id, note, created_by
                )
                VALUES (
                    :network, :sector, :period_start, :period_end,
                    :inflow_m3, :inflow_source, :billed_m3, :billed_subscribers,
                    :ipuf, :formula_version, :replaces_id, :note, :created_by
                )
                RETURNING id
            """),
            {
                "network": entry.network_id,
                "sector": entry.sector_id,
                "period_start": entry.period_start,
                "period_end": entry.period_end,
                "inflow_m3": entry.inflow_m3,
                "inflow_source": entry.inflow_source,
                "billed_m3": entry.billed_m3,
                "billed_subscribers": entry.billed_subscribers,
                "ipuf": ipuf_value,
                "formula_version": formula_version,
                "replaces_id": entry.replaces_id,
                "note": note,
                "created_by": user_id,
            },
        ).scalar_one()
    except IntegrityError as exc:
        db.rollback()
        raise DomainError(
            409,
            "No se pudo guardar el balance IPUF porque entra en conflicto con un registro existente del periodo",
        ) from exc

    db.commit()
    return _fetch_one(db, entry.network_id, int(new_id))


def query(
    db: Session,
    network_id: int,
    period_start: date | None = None,
    period_end: date | None = None,
    sector_id: int | None = None,
    *,
    include_replaced: bool = False,
) -> list[dict[str, Any]]:
    """Read aggregate IPUF balances for a network (and optional period/sector). Does not recompute."""
    require_network(db, network_id)
    if period_start is not None and period_end is not None and period_end < period_start:
        raise DomainError(422, "El fin del periodo debe ser igual o posterior al inicio")

    clauses = ["b.network_id = :network"]
    params: dict[str, Any] = {"network": network_id}
    if period_start is not None:
        clauses.append("b.period_end >= :period_start")
        params["period_start"] = period_start
    if period_end is not None:
        clauses.append("b.period_start <= :period_end")
        params["period_end"] = period_end
    if sector_id is not None:
        clauses.append("b.sector_id = :sector")
        params["sector"] = sector_id
    if not include_replaced:
        clauses.append("c.id IS NULL")

    rows = db.execute(
        text(f"""
            SELECT {_SELECT_COLUMNS}
            {_FROM_CLAUSE}
             WHERE {" AND ".join(clauses)}
             ORDER BY b.period_start DESC, b.id DESC
        """),
        params,
    ).all()
    return [_serialize(r) for r in rows]
