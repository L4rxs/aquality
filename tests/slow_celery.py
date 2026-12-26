"""
Celery app for the dead worker test (F3). Only tests/test_f03_robust_celery.py uses it,
starting it as a separate process:

    celery -A tests.slow_celery worker -Q <test queue> -c 1

It is the real app (core.celery_app) with a single difference: the audit stops when the engine
starts until the file ``liberar`` exists in ``AQ_PRUEBA_DIR``. That lets the test kill the worker
with the audit running (status `ejecutando`). Each attempt leaves ``inicio_<n>`` with the PID of
the process that runs it.
"""

import os
import time
from pathlib import Path

from api.services.audit import rules_engine
from core.celery_app import celery_app  # noqa: F401  (app started by the worker)

_audit_real = rules_engine.run_audit


def _audit_paused(*args, **kwargs):
    folder = Path(os.environ["AQ_PRUEBA_DIR"])
    n = len(list(folder.glob("inicio_*"))) + 1
    (folder / f"inicio_{n}").write_text(str(os.getpid()))
    limit = time.monotonic() + 300
    while not (folder / "liberar").exists() and time.monotonic() < limit:
        time.sleep(0.2)
    return _audit_real(*args, **kwargs)


rules_engine.run_audit = _audit_paused
app = celery_app
