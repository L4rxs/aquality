"""Spike REG: inserciones concurrentes en REPEATABLE READ: la cabeza con FOR UPDATE no bifurca la cadena;
las transacciones que pierden reciben 40001 (serialization_failure) y se reintentan.
Uso: python 15_concurrencia_repeatable_read.py <dsn>"""
import sys, threading, uuid
import psycopg
from psycopg import errors

DSN = sys.argv[1]
SQL_CONTEXTO = ("SELECT set_config('role', 'aquality_rls', true), set_config('app.organizacion_id', '2', true), "
                "set_config('app.usuario_id', '', true)")
conteo = {"ok": 0, "40001": 0}
cand = threading.Lock()

def trabajar(n):
    with psycopg.connect(DSN) as c:
        c.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        hechos = 0
        while hechos < n:
            try:
                with c.transaction(), c.cursor() as cur:
                    cur.execute(SQL_CONTEXTO)
                    cur.execute("SELECT 1 FROM registro_agente LIMIT 1")  # fija la instantánea antes del INSERT
                    cur.execute("INSERT INTO registro_agente (ejecucion_id, tipo_evento, cuenta_servicio_id, pregunta_sha256) "
                                "VALUES (%s, 'pregunta', 2, repeat('e',64))", (uuid.uuid4(),))
                hechos += 1
                with cand: conteo["ok"] += 1
            except errors.SerializationFailure:
                with cand: conteo["40001"] += 1

hs = [threading.Thread(target=trabajar, args=(25,)) for _ in range(4)]
[h.start() for h in hs]; [h.join() for h in hs]
print("insertadas:", conteo["ok"], "| reintentos por 40001:", conteo["40001"])
