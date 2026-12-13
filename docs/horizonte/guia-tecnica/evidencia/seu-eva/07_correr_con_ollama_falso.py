"""Corre UNA muestra del banco con el proveedor `ollama/` de inspect apuntando a un servidor falso local.

Uso: OLLAMA_BASE_URL=http://127.0.0.1:55440/v1 python 07_correr_con_ollama_falso.py
"""
import os
import socket
import sys
import time

CONEXIONES = []
_c = socket.socket.connect
socket.socket.connect = lambda self, a: (CONEXIONES.append(f"connect {a}"), _c(self, a))[1]

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from inspect_ai import Task, eval as inspect_eval  # noqa: E402
from inspect_ai.dataset import Sample  # noqa: E402
from inspect_ai.solver import generate, use_tools  # noqa: E402

from eva_spike import fidelidad_numerica, seleccion_herramienta, simular_red  # noqa: E402

t = time.perf_counter()
tarea = Task(dataset=[Sample(id="ollama-001", input="¿Cuál es la presión del nudo 105?",
                             metadata={"categoria": "norma", "herramientas_esperadas": ["simular_red"]})],
             solver=[use_tools([simular_red()]), generate()],
             scorer=[seleccion_herramienta(), fidelidad_numerica()])
log = inspect_eval(tarea, model="ollama/modelo-de-prueba", log_dir="logs_ollama", log_format="json",
                   display="none")[0]
print("OLLAMA_BASE_URL =", os.environ.get("OLLAMA_BASE_URL"))
print("estado:", log.status, "| error:", log.error.message if log.error else None)
if log.samples:
    s = log.samples[0]
    print("respuesta:", s.output.completion)
    print("puntajes:", {k: v.value for k, v in s.scores.items()})
print(f"tiempo: {time.perf_counter() - t:.2f} s")
print("conexiones salientes (socket.connect):", CONEXIONES)
