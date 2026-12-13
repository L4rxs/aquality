"""Spike REG: aplica el SQL, inserta filas concurrentes con el rol aquality_rls y prueba la inmutabilidad.

Uso: python 13_prueba_reg.py <dsn_superusuario>
"""
import json
import subprocess
import sys
import threading
import uuid
from pathlib import Path

import psycopg

DSN = sys.argv[1]
AQUI = Path(__file__).parent
PY = sys.executable
# El mismo SQL con que api.core.rls.aplicar() fija el contexto (src/api/core/rls.py, _SQL)
SQL_CONTEXTO = ("SELECT set_config('role', %(rol)s, true), set_config('app.organizacion_id', %(org)s, true), "
                "set_config('app.usuario_id', %(usu)s, true)")


def ejecutar_sql(archivo):
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute(Path(archivo).read_text())
    print(f"aplicado {Path(archivo).name}")


def contexto(cur, org=None, sistema=False):
    if sistema:
        cur.execute(SQL_CONTEXTO, {"rol": "none", "org": "", "usu": ""})
    else:
        cur.execute(SQL_CONTEXTO, {"rol": "aquality_rls", "org": str(org) if org else "", "usu": ""})


def intento(titulo, fn):
    try:
        r = fn()
        print(f"   {titulo}: SIN ERROR -> {r}")
    except psycopg.Error as e:
        print(f"   {titulo}: ERROR {e.sqlstate} {str(e).splitlines()[0]}")


def insertar(org, cuenta, n, eje, errores):
    try:
        with psycopg.connect(DSN) as c:
            for i in range(n):
                with c.transaction(), c.cursor() as cur:
                    contexto(cur, org)
                    cur.execute(
                        "INSERT INTO registro_agente (organizacion_id, ejecucion_id, tipo_evento, cuenta_servicio_id, "
                        "herramienta, version_herramienta, entrada_sha256, salida_sha256, configuracion_modelo, detalle) "
                        "VALUES (%s, %s, 'llamada_herramienta', %s, 'simular_red', '1.0.0', %s, %s, "
                        "'local-pequeno-apache2-v1', %s)",
                        (org, eje, cuenta, "a" * 64, "b" * 64, json.dumps({"i": i, "duracion_ms": 12.5, "nota": "ñandú"})),
                    )
    except Exception as e:  # noqa: BLE001
        errores.append(repr(e))


ejecutar_sql(AQUI / "10_base_simulada.sql")
ejecutar_sql(AQUI / "11_registro_agente.sql")
with psycopg.connect(DSN, autocommit=True) as c:
    c.execute("INSERT INTO organizaciones (codigo, nombre) VALUES ('org_a', 'Org A sintética'), ('org_b', 'Org B sintética')")
    c.execute("INSERT INTO usuarios (organizacion_id, username) VALUES (1, 'ingeniero_a'), (2, 'ingeniero_b')")
    c.execute("INSERT INTO cuentas_servicio (organizacion_id, nombre, alcances, token_sha256) VALUES "
              "(1, 'orq-a', '{herramientas:leer,herramientas:calcular}', repeat('1',64)), "
              "(2, 'orq-b', '{herramientas:leer}', repeat('2',64))")

print("\n1) Permisos tras aq_otorgar_rls() SIN el REVOKE nuevo (UPDATE/DELETE otorgados al rol):")
with psycopg.connect(DSN, autocommit=True) as c:
    c.execute("SELECT aq_otorgar_rls()")
with psycopg.connect(DSN) as c:
    with c.transaction(), c.cursor() as cur:
        contexto(cur, 1)
        cur.execute("INSERT INTO registro_agente (ejecucion_id, tipo_evento, cuenta_servicio_id, pregunta_sha256) "
                    "VALUES (%s, 'pregunta', 1, %s)", (uuid.uuid4(), "c" * 64))
    for sql in ("UPDATE registro_agente SET es_error = true", "DELETE FROM registro_agente"):
        def f(sql=sql):
            with c.transaction(), c.cursor() as cur:
                contexto(cur, 1)
                cur.execute(sql)
                return f"{cur.rowcount} filas (sin política de UPDATE/DELETE: 0 filas visibles)"
        intento(f"aquality_rls {sql.split()[0]}", f)

ejecutar_sql(AQUI / "12_permisos.sql")

print("\n2) 400 inserciones concurrentes: 2 organizaciones x 4 hilos x 50, cada una en su transacción")
errores = []
hilos = [threading.Thread(target=insertar, args=(org, org, 50, uuid.uuid4(), errores)) for org in (1, 2) for _ in range(4)]
[h.start() for h in hilos]
[h.join() for h in hilos]
print("   errores:", errores or "ninguno")
with psycopg.connect(DSN) as c, c.cursor() as cur:
    cur.execute("SELECT organizacion_id, count(*), min(secuencia), max(secuencia), count(DISTINCT secuencia) "
                "FROM registro_agente GROUP BY 1 ORDER BY 1")
    for r in cur.fetchall():
        print(f"   org {r[0]}: filas={r[1]} secuencia {r[2]}..{r[3]} distintas={r[4]}")

print("\n3) Inmutabilidad y aislamiento")
with psycopg.connect(DSN) as c:
    def como(org=None, sistema=False, sql="", params=None):
        def f():
            with c.transaction(), c.cursor() as cur:
                contexto(cur, org, sistema)
                cur.execute(sql, params)
                return cur.fetchall() if cur.description else f"{cur.rowcount} filas"
        return f
    intento("aquality_rls org1 UPDATE", como(1, sql="UPDATE registro_agente SET es_error = true"))
    intento("aquality_rls org1 DELETE", como(1, sql="DELETE FROM registro_agente"))
    intento("aquality_rls org1 TRUNCATE", como(1, sql="TRUNCATE registro_agente"))
    intento("dueño (modo sistema) UPDATE", como(sistema=True, sql="UPDATE registro_agente SET es_error = true WHERE secuencia = 3"))
    intento("dueño (modo sistema) DELETE", como(sistema=True, sql="DELETE FROM registro_agente WHERE secuencia = 3"))
    intento("dueño (modo sistema) TRUNCATE", como(sistema=True, sql="TRUNCATE registro_agente"))
    intento("dueño DELETE en la cabeza", como(sistema=True, sql="DELETE FROM registro_agente_cabeza"))
    intento("aquality_rls org1 lee la cabeza", como(1, sql="SELECT * FROM registro_agente_cabeza"))
    intento("aquality_rls org1 inserta fila de org2", como(1, sql=(
        "INSERT INTO registro_agente (organizacion_id, ejecucion_id, tipo_evento, cuenta_servicio_id, pregunta_sha256) "
        "VALUES (2, gen_random_uuid(), 'pregunta', 1, repeat('d',64))")))
    intento("aquality_rls org1 cuenta lo que ve", como(1, sql="SELECT organizacion_id, count(*) FROM registro_agente GROUP BY 1"))
    intento("aquality_rls sin organización (modo cerrado) cuenta", como(None, sql="SELECT count(*) FROM registro_agente"))
    intento("aprobación sin reautenticación", como(1, sql=(
        "INSERT INTO registro_agente (ejecucion_id, tipo_evento, usuario_id, aprobacion) "
        "VALUES (gen_random_uuid(), 'aprobacion', 1, '{\"reautenticado\": false}')")))
    intento("aprobación con reautenticación", como(1, sql=(
        "INSERT INTO registro_agente (ejecucion_id, tipo_evento, usuario_id, aprobacion) "
        "VALUES (gen_random_uuid(), 'aprobacion', 1, '{\"reautenticado\": true, \"decision\": \"aprobada\"}') "
        "RETURNING secuencia")))

print("\n4) Verificación de la cadena íntegra (y ancla externa guardada)")
r = subprocess.run([PY, AQUI / "14_verificar_cadena.py", DSN, "--guardar-ancla", "/tmp/spk_her_ancla.json"],
                   capture_output=True, text=True)
print(r.stdout, "código de salida:", r.returncode)

print("5) Superusuario altera filas saltándose los disparadores (session_replication_role = replica)")
with psycopg.connect(DSN, autocommit=True) as c:
    c.execute("SET session_replication_role = replica")
    c.execute("UPDATE registro_agente SET detalle = '{\"i\": 999}' WHERE organizacion_id = 1 AND secuencia = 17")
    c.execute("DELETE FROM registro_agente WHERE organizacion_id = 2 AND secuencia = 30")
    print("   alterada org1 secuencia 17 (detalle) y borrada org2 secuencia 30")
r = subprocess.run([PY, AQUI / "14_verificar_cadena.py", DSN], capture_output=True, text=True)
print(r.stdout, "código de salida:", r.returncode)

print("6) Superusuario reescribe TODA la cadena de org1 recalculando los hashes (ataque de reescritura)")
with psycopg.connect(DSN, autocommit=True) as c:
    c.execute("SET session_replication_role = replica")
    c.execute("""
    DO $$
    DECLARE r registro_agente; previo char(64) := repeat('0', 64);
    BEGIN
      FOR r IN SELECT * FROM registro_agente WHERE organizacion_id = 1 ORDER BY secuencia LOOP
        r.hash_anterior := previo;
        r.hash_fila := aq_registro_agente_hash(r);
        UPDATE registro_agente SET hash_anterior = r.hash_anterior, hash_fila = r.hash_fila WHERE id = r.id;
        previo := r.hash_fila;
      END LOOP;
      UPDATE registro_agente_cabeza SET hash_fila = previo WHERE organizacion_id = 1;
    END $$;""")
r = subprocess.run([PY, AQUI / "14_verificar_cadena.py", DSN], capture_output=True, text=True)
print("   sin ancla externa:\n", r.stdout, "código de salida:", r.returncode)
r = subprocess.run([PY, AQUI / "14_verificar_cadena.py", DSN, "--ancla", "/tmp/spk_her_ancla.json"], capture_output=True, text=True)
print("   con el ancla externa del paso 4:\n", r.stdout, "código de salida:", r.returncode)

print("7) Comprobación transversal copiada de tests/test_f13_organizaciones.py:321 (RLS y política en toda tabla con organizacion_id)")
with psycopg.connect(DSN, autocommit=True) as c:
    filas = c.execute("""
        SELECT c.relname, c.relrowsecurity, (SELECT count(*) FROM pg_policy p WHERE p.polrelid = c.oid) AS politicas
          FROM pg_class c
         WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p') AND c.relname LIKE 'registro_agente%'
           AND EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid AND NOT a.attisdropped
                       AND a.attname IN ('red_id', 'organizacion_id', 'red_objetivo_id'))
         ORDER BY 1""").fetchall()
    for f in filas:
        print(f"   {f[0]}: rls={f[1]} politicas={f[2]} -> {'OK' if f[1] and f[2] > 0 else 'FALLA'}")
