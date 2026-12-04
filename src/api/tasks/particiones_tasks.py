# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Mantenimiento diario de las particiones mensuales (F8, beat diario, cola general).

Crea por adelantado las particiones de los próximos meses de
``resultados_simulacion``, ``telemetria_raw`` y ``mediciones_campo``, aplica la
retención configurada y deja en el log si alguna partición por defecto tiene
filas. La lógica está en `api.services.particionado`.
"""

import logging
from typing import Any

from celery import shared_task

from api.core.database import sesion_de_tarea
from api.services import particionado

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.particiones_tasks.mantener_particiones")
def mantener_particiones() -> dict[str, Any]:
    """Asegura las particiones futuras y aplica la retención; confirma al terminar."""
    with sesion_de_tarea() as db:
        resultado = particionado.mantener(db)
    creadas = sum(len(v) for v in resultado["creadas"].values())
    borradas = sum(resultado["borradas"].values())
    logger.info("Particiones: %d creadas, %d borradas por retención", creadas, borradas)
    return resultado
