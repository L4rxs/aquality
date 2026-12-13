"""Spike E0.6: statement_timeout por conexión con crear_engine (psycopg 3, ClientCursor)."""
import os, time
from sqlalchemy import text
from api.core.conexion import crear_engine
from api.core import rls

url = os.environ["DATABASE_URL"]
eng = crear_engine(url, connect_args={"options": "-c statement_timeout=1500"})
rls.instalar(eng)

def probar(etiqueta, ctx, sql, local=None):
    with rls.contexto(ctx):
        with eng.connect() as c:
            t = time.monotonic()
            try:
                if local:
                    c.execute(text(local))
                fila = c.execute(text("SELECT current_user, current_setting('statement_timeout')")).one()
                c.execute(text(sql))
                print(f"{etiqueta}: rol={fila[0]} timeout={fila[1]} -> terminó en {time.monotonic()-t:.2f}s")
            except Exception as e:
                print(f"{etiqueta}: rol={fila[0]} timeout={fila[1]} -> {type(e.orig).__name__} tras {time.monotonic()-t:.2f}s: {str(e.orig).splitlines()[0]}")

probar("modo sistema (dueño)", rls.SISTEMA, "SELECT pg_sleep(3)")
probar("modo organización (aquality_rls)", rls.de_organizacion(1, None), "SELECT pg_sleep(3)")
probar("SET LOCAL statement_timeout=0 (tarea larga)", rls.SISTEMA, "SELECT pg_sleep(2)", local="SET LOCAL statement_timeout = 0")

# ALTER ROLE ... SET no aplica a SET ROLE (solo al rol con que se inicia la sesión)
eng2 = crear_engine(url)
with rls.contexto(rls.SISTEMA), eng2.begin() as c:
    c.execute(text("ALTER ROLE aquality_rls SET statement_timeout = '1s'"))
rls.instalar(eng2)
probar_eng = eng
eng = eng2
probar("sin options, con ALTER ROLE aquality_rls SET 1s, en modo organización", rls.de_organizacion(1, None), "SELECT pg_sleep(1.5)")
with rls.contexto(rls.SISTEMA), eng2.begin() as c:
    c.execute(text("ALTER ROLE aquality_rls RESET statement_timeout"))
