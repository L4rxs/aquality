# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Materialized views of the reports in Grafana (E0c, revision ``0025_bi_views``).

They are refreshed every hour by beat, at minute 30, and by ``init`` on every start, so a new installation
or a restored backup does not wait for the hour. ``CONCURRENTLY`` keeps them readable meanwhile.

They have no RLS: only ``grafana_bi`` reads them, never the API.
"""

from __future__ import annotations

import logging

from sqlalchemy import text

from api.core.database import engine, system_session

logger = logging.getLogger(__name__)

BI_VIEWS = (
    "mv_network_pressure_daily",
    "mv_network_nrw_daily",
    "mv_water_quality_weekly",
    "mv_alerts_weekly",
    "mv_billed_consumption_monthly",
    "mv_network_pipes",
)


def refresh() -> list[str]:
    """Refreshes every view and returns the ones that failed; one that fails does not stop the others."""
    failed = []
    with system_session() as db:  # only their owner can refresh them
        for view in BI_VIEWS:  # fixed names from this list, never from the user
            try:
                db.execute(text(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {view}"))
                db.commit()
            except Exception:
                logger.exception("No se pudo refrescar la vista de reportes %s", view)
                db.rollback()
                failed.append(view)
    return failed


def vacuum() -> list[str]:
    """``VACUUM ANALYZE`` of every view; returns the ones that failed. It cannot run inside a transaction."""
    failed = []
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        for view in BI_VIEWS:
            try:
                conn.execute(text(f"VACUUM ANALYZE {view}"))
            except Exception:
                logger.exception("No se pudo hacer VACUUM ANALYZE de la vista %s", view)
                failed.append(view)
    return failed
