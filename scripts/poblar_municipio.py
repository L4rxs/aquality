"""Poblar un municipio con datos reales: simulacion WNTR + balance + STUMPY.

Uso: python /app/scripts/poblar_municipio.py <municipio_id> [horas]
Ejecutar dentro del worker wntr (tiene celery + wntr + acceso a BD):
  docker exec aq_celery_wntr python /app/scripts/poblar_municipio.py 1 72

72h => serie suficiente para STUMPY (ventana 24h, minimo 48 puntos).
"""
import sys
import time

sys.path.insert(0, "/app")
sys.path.insert(0, "/app/src")

MUNICIPIO_ID = int(sys.argv[1]) if len(sys.argv) > 1 else 1
HORAS = int(sys.argv[2]) if len(sys.argv) > 2 else 72
CON_STUMPY = "--sin-stumpy" not in sys.argv

from src.db_helpers.municipios import obtener_por_id
from src.epanet.simulator import simulate_municipio

muni = obtener_por_id(MUNICIPIO_ID)
print("Simulando %s (%dh)..." % (muni["codigo"], HORAS), flush=True)
result = simulate_municipio(muni["codigo"], duration_hours=HORAS)
print("SIM OK: %s" % result, flush=True)

from src.api.tasks.balance_tasks import calcular_balance_hidrico

print("Calculando balance hidrico...", flush=True)
print("BALANCE OK: %s" % calcular_balance_hidrico(), flush=True)

from src.api.tasks.ai_tasks import detectar_anomalias_stumpy

if CON_STUMPY:
    print("Detectando anomalias STUMPY...", flush=True)
    print("STUMPY OK: %s" % detectar_anomalias_stumpy(), flush=True)
else:
    print("STUMPY omitido (--sin-stumpy).", flush=True)
