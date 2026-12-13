"""Corre el banco del spike con el modelo de prueba sin red (mockllm) y resume en texto.

Uso: python 05_correr_eva.py  (desde /home/claude/spikes/seu-eva/eva)
"""
import json
import os
import socket
import sys
import time

CONEXIONES = []
_c = socket.socket.connect
_g = socket.getaddrinfo
socket.socket.connect = lambda self, a: (CONEXIONES.append(f"connect {a}"), _c(self, a))[1]
socket.getaddrinfo = lambda h, *a, **k: (CONEXIONES.append(f"getaddrinfo {h}"), _g(h, *a, **k))[1]

t0 = time.perf_counter()
from inspect_ai import eval as inspect_eval  # noqa: E402
from inspect_ai.model import get_model  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eva_spike import asistente_falso, banco_aquality_spike  # noqa: E402

t_import = time.perf_counter() - t0
modelo = get_model("mockllm/model", custom_outputs=asistente_falso)
t1 = time.perf_counter()
logs = inspect_eval(banco_aquality_spike(), model=modelo, log_dir="logs", log_format="json", display="none")
t_eval = time.perf_counter() - t1
log = logs[0]
print("estado:", log.status, "| muestras:", len(log.samples), "| formato log: json en", log.location)
for sc in log.results.scores:
    print(f"scorer {sc.name}:", {k: round(v.value, 3) for k, v in sc.metrics.items()})
print("--- por muestra")
for s in log.samples:
    llamadas = [c.function for m in s.messages if getattr(m, "tool_calls", None) for c in m.tool_calls]
    print(s.id, "| herramientas:", llamadas, "| puntajes:", {k: v.value for k, v in s.scores.items()})
    print("   respuesta:", json.loads(s.output.completion)["texto"][:200])
    if s.scores["fidelidad_numerica"].value != "C":
        print("   fidelidad:", s.scores["fidelidad_numerica"].explanation)
print(f"--- tiempos: importar {t_import:.2f} s; eval de 6 muestras {t_eval:.2f} s")
print("conexiones de red durante la corrida:", CONEXIONES)
