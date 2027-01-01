# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""The real ``agents`` worker with a scripted model. ``celery -A tests.assistant_worker worker --queues=agents``.

The product has no way to turn this model on: it is not in ``src/`` and no variable selects it.
"""

from __future__ import annotations

from pydantic_ai import models
from pydantic_ai.models.function import FunctionModel

from api.services.assistant import orchestrator
from core.celery_app import celery_app
from tests import assistant_tool
from tests.assistant_script import by_keyword

models.ALLOW_MODEL_REQUESTS = False
assistant_tool.install()
orchestrator.runtime.build_model = lambda: FunctionModel(by_keyword)
orchestrator.runtime.allowed_tools = orchestrator.ALLOWED_TOOLS | {assistant_tool.NAME}
orchestrator.runtime.poll_steps_s = (0.3, 1.0)

__all__ = ["celery_app"]
