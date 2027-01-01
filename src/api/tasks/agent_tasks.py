# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tasks of the assistant (E3a).

``answer_question`` runs in the ``agents`` queue. Its parameter is the identifier of the question and its result, the final
status: neither carries the text, because both are stored in Valkey and in ``async_tasks``. The deletion of what expired
runs in ``maintenance_tasks``, in the default queue, so that it works with this worker turned off.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from celery import shared_task

from api.core import rls
from api.services.assistant import sessions

logger = logging.getLogger(__name__)

# They only work before the library is imported, which happens in the first question
for _name, _value in (
    ("PYDANTIC_AI_NO_VERSION_CHECK", "1"),
    ("PYDANTIC_AI_NO_BANNER", "1"),
    ("FASTMCP_CHECK_FOR_UPDATES", "off"),
):
    os.environ.setdefault(_name, _value)


@shared_task(name=sessions.ANSWER_TASK, bind=True)
def answer_question(self: Any, message_id: str) -> dict[str, str]:
    person = rls.current()
    if person.organization_id is None or person.user_id is None:
        raise RuntimeError("La pregunta llegó sin la persona que la hizo")
    redelivered = bool((self.request.delivery_info or {}).get("redelivered"))
    run = sessions.claim(
        person.organization_id, person.user_id, message_id, str(self.request.id), redelivered=redelivered
    )
    if run is None:
        logger.info("[ASISTENTE] La pregunta %s ya no está en la cola: no se responde", message_id)
        return {"question_status": "descartada"}
    from api.services.assistant import orchestrator

    return {"question_status": orchestrator.answer_question(run)}
