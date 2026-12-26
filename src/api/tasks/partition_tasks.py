# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Daily maintenance of the monthly partitions (F8, daily beat, default queue).

Creates in advance the partitions of the coming months of ``simulation_results``, ``telemetry_raw``
and ``field_measurements``, applies the configured retention and logs whether any default partition
has rows. The logic is in `api.services.partitioning`.
"""

import logging
from typing import Any

from celery import shared_task

from api.core.database import task_session
from api.services import partitioning

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.partition_tasks.maintain_partitions")
def maintain_partitions() -> dict[str, Any]:
    """Ensures the future partitions and applies the retention; commits at the end."""
    with task_session() as db:
        result = partitioning.keep_items(db)
    created = sum(len(v) for v in result["creadas"].values())
    deleted = sum(result["borradas"].values())
    logger.info("Particiones: %d creadas, %d borradas por retención", created, deleted)
    return result
