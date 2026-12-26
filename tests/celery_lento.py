"""
App Celery para la prueba de worker caído (F3). Solo la usa
tests/test_f03_celery_robusto.py, que la arranca como proceso aparte:

    celery -A tests.celery_lento worker -Q <cola de prueba> -c 1

Es la app real (core.celery_app) con una sola diferencia: la auditoría se
detiene al empezar el motor hasta que exista el archivo ``liberar`` en
``AQ_PRUEBA_DIR``. Así la prueba puede matar el worker con la auditoría en
curso (estado `ejecutando`). Cada intento deja ``inicio_<n>`` con el PID del
proceso que la ejecuta.
"""

import os
import time
from pathlib import Path

from api.services.audit import rules_engine
from core.celery_app import celery_app  # noqa: F401  (app que arranca el worker)

_auditar_real = rules_engine.run_audit


def _auditar_detenido(*args, **kwargs):
    carpeta = Path(os.environ["AQ_PRUEBA_DIR"])
    n = len(list(carpeta.glob("inicio_*"))) + 1
    (carpeta / f"inicio_{n}").write_text(str(os.getpid()))
    limite = time.monotonic() + 300
    while not (carpeta / "liberar").exists() and time.monotonic() < limite:
        time.sleep(0.2)
    return _auditar_real(*args, **kwargs)


rules_engine.run_audit = _auditar_detenido
app = celery_app
