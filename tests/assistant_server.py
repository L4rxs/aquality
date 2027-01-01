# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""The real API, with the test tool registered. ``python -m tests.assistant_server <port>``."""

from __future__ import annotations

import sys

import uvicorn

from tests import assistant_tool

if __name__ == "__main__":
    assistant_tool.install()
    from api.main import app

    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="info")
