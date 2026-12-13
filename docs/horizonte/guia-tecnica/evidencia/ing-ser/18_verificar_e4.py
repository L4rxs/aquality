# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-13
# Comando: python verificar_e4.py partman 55461 | python verificar_e4.py tsdb 55462
# Versiones: Python 3.14.6; alembic 1.20.1, sqlalchemy 2.1.9, psycopg 3.3.9
# Origen en el spike: alembic_e4/verificar_e4.py
"""Spike E4: verifica las migraciones {{MIG:E4:1}} y {{MIG:E4:2}} aplicadas sobre la cadena real 0001–0020.

Uso: python verificar_e4.py partman 55461 | python verificar_e4.py tsdb 55462   (base 'aq')
Ejecuta como el rol de la aplicación con el mismo SQL de contexto que src/api/core/rls.py.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime, timedelta

import psycopg

MOTOR, PUERTO = sys.argv[1], int(sys.argv[2])
DSN = f"postgresql://postgres:cambiar-en-instalacion@127.0.0.1:{PUERTO}/aq"
SQL_CONTEXTO = (
    "SELECT set_config('role', %(rol)s, true), set_config('app.organizacion_id', %(org)s, true), "
    "set_config('app.usuario_id', %(usu)s, true)"
)
INS = (
    'INSERT INTO telemetria_raw (red_id, nodo_id, "timestamp", tipo_sensor, valor, calidad_dato, calidad_origen) '
    "VALUES (%s, %s, %s, %s, %s, %s, %s) "
    'ON CONFLICT (red_id, nodo_id, tipo_sensor, "timestamp") DO NOTHING'
)
AGREGAR = """
WITH ventanas AS (
    SELECT DISTINCT red_id, nodo_id, tipo_sensor,
           date_bin('5 minutes', "timestamp", TIMESTAMPTZ '2000-01-01 00:00:00+00') AS v_ini
      FROM telemetria_raw
     WHERE recibido_en > now() - INTERVAL '10 minutes'
)
INSERT INTO telemetria_promedios
    (red_id, nodo_id, ventana_inicio, ventana_fin, tipo_sensor, valor_prom, valor_min, valor_max, muestras)
SELECT t.red_id, t.nodo_id, v.v_ini, v.v_ini + INTERVAL '5 minutes', t.tipo_sensor,
       avg(t.valor), min(t.valor), max(t.valor), count(*)
  FROM ventanas v
  JOIN telemetria_raw t
    ON t.red_id = v.red_id AND t.nodo_id = v.nodo_id AND t.tipo_sensor = v.tipo_sensor
   AND t."timestamp" >= v.v_ini AND t."timestamp" < v.v_ini + INTERVAL '5 minutes'
 WHERE t.calidad_dato = 'valido'
 GROUP BY t.red_id, t.nodo_id, v.v_ini, t.tipo_sensor
ON CONFLICT (red_id, nodo_id, tipo_sensor, ventana_inicio) DO UPDATE SET
    valor_prom = EXCLUDED.valor_prom, valor_min = EXCLUDED.valor_min,
    valor_max = EXCLUDED.valor_max, muestras = EXCLUDED.muestras
"""


def p(*a: object) -> None:
    print(*a, flush=True)


def app(conn: psycopg.Connection, org: int | None, sql: str, params=None, muchos=None) -> str:
    try:
        with conn.transaction(), conn.cursor() as c:
            c.execute(SQL_CONTEXTO, {"rol": "aquality_rls", "org": "" if org is None else str(org), "usu": ""})
            if muchos is not None:
                c.executemany(sql, muchos)
                return "ok"
            c.execute(sql, params or {})
            if c.description:
                return str(c.fetchall())
            return f"ok rowcount={c.rowcount}"
    except psycopg.Error as e:
        return f"ERROR {type(e).__name__}: {str(e).splitlines()[0]}"


def sistema(conn: psycopg.Connection, sql: str, params=None) -> str:
    with conn.transaction(), conn.cursor() as c:
        c.execute(SQL_CONTEXTO, {"rol": "none", "org": "", "usu": ""})
        c.execute(sql, params or {})
        return str(c.fetchall()) if c.description else f"ok rowcount={c.rowcount}"


def main() -> None:
    p(f"# Verificación E4 — ruta={MOTOR} — {datetime.now(UTC).isoformat(timespec='seconds')}")
    conn = psycopg.connect(DSN, autocommit=True)
    cur = conn.cursor()
    cur.execute("SELECT version_num FROM alembic_version")
    p("alembic_version:", cur.fetchone()[0])

    p("\n## Puntos y lotes (RLS por red / organización)")
    p("org 1 crea punto en red 101:", app(conn, 1,
      "INSERT INTO puntos_telemetria (red_id, nodo_id, tipo_sensor, codigo, unidad_origen, rango_min, rango_max, salto_max) "
      "VALUES (101, 'N1', 'presion', 'PT-101', 'bar', 0, 120, 20)"))
    p("org 1 crea punto en red 102 (de la org 2):", app(conn, 1,
      "INSERT INTO puntos_telemetria (red_id, nodo_id, tipo_sensor, codigo, unidad_origen) VALUES (102, 'N1', 'presion', 'X', 'mca')"))
    p("org 2 ve puntos:", app(conn, 2, "SELECT count(*) FROM puntos_telemetria"))
    p("org 1 registra lote:", app(conn, 1,
      "INSERT INTO telemetria_lotes (red_id, id_lote, conector, lecturas, aceptadas, duplicadas, rechazadas) "
      "VALUES (101, '6f1c1c8e-6d0a-4a39-9d2f-0a7e2d5b9c11', 'lector-opcua/0.1', 3, 3, 0, 0) RETURNING organizacion_id"))
    p("mismo id_lote otra vez:", app(conn, 1,
      "INSERT INTO telemetria_lotes (red_id, id_lote, lecturas, aceptadas, duplicadas, rechazadas) "
      "VALUES (101, '6f1c1c8e-6d0a-4a39-9d2f-0a7e2d5b9c11', 3, 0, 3, 0)"))
    p("org 2 ve lotes:", app(conn, 2, "SELECT count(*) FROM telemetria_lotes"))
    p("org 1 corrige un lote (aq_permisos_rls = SELECT, INSERT):", app(conn, 1,
      "UPDATE telemetria_lotes SET aceptadas = 0"))

    p("\n## Lecturas por la ruta de la aplicación (INSERT … ON CONFLICT DO NOTHING en telemetria_raw)")
    ahora = datetime.now(UTC).replace(second=0, microsecond=0)
    lote = [(101, "N2", ahora - timedelta(minutes=5 * i), "presion", 31.5 + i / 10, "valido", 0) for i in range(12)]
    tardia = [(101, "N2", ahora - timedelta(days=3), "presion", 28.0, "valido", 0)]
    p("1.er envío (12 lecturas + 1 de hace 3 días):", app(conn, 1, INS, muchos=lote + tardia))
    p("reenvío idéntico:", app(conn, 1, INS, muchos=lote + tardia))
    p("filas del punto (deben ser 13):", app(conn, 1,
      "SELECT count(*) FROM telemetria_raw WHERE red_id = 101 AND nodo_id = 'N2'"))
    p("org 1 escribe en red 102:", app(conn, 1, INS, muchos=[(102, "N2", ahora, "presion", 30, "valido", None)]))
    p("calidad no admitida:", app(conn, 1, INS, muchos=[(101, "N3", ahora, "presion", 30, "raro", None)]))
    for org in (1, 2, None):
        p(f"telemetria_raw visible para org={org}:", app(conn, org,
          "SELECT count(*), array_agg(DISTINCT red_id) FROM telemetria_raw"))
    p("modo sistema (beat) ve todas las redes:", sistema(conn,
      "SELECT count(*), array_agg(DISTINCT red_id) FROM telemetria_raw"))

    p("\n## Promedios de 5 min")
    if MOTOR == "partman":
        p("agregación por ventanas tocadas por lo recibido (modo sistema):", sistema(conn, AGREGAR))
        p("ventana de hace 3 días agregada (dato tardío):", app(conn, 1,
          "SELECT count(*) FROM telemetria_promedios WHERE red_id = 101 AND nodo_id = 'N2' "
          "AND ventana_inicio < now() - INTERVAL '2 days'"))
    else:
        cur.execute("CALL refresh_continuous_aggregate('telemetria_5min', NULL, NULL)")
        p("refresh_continuous_aggregate: ok")
        p("vista telemetria_promedios org 1:", app(conn, 1,
          "SELECT count(*), array_agg(DISTINCT red_id) FROM telemetria_promedios"))
        p("vista telemetria_promedios org 2:", app(conn, 2,
          "SELECT count(*), array_agg(DISTINCT red_id) FROM telemetria_promedios"))
        p("columnas de la vista:", app(conn, 1,
          "SELECT red_id, nodo_id, ventana_inicio, ventana_fin, tipo_sensor, valor_prom, valor_min, valor_max, muestras "
          "FROM telemetria_promedios WHERE nodo_id = 'N2' ORDER BY ventana_inicio DESC LIMIT 1"))
        p("UPSERT de la tarea actual sobre la vista:", app(conn, 1,
          "INSERT INTO telemetria_promedios (red_id, nodo_id, ventana_inicio, ventana_fin, tipo_sensor, valor_prom) "
          "VALUES (101, 'N2', now(), now(), 'presion', 1)"))
        for rel in ("telemetria_lecturas", "telemetria_5min"):
            p(f"SELECT directo a {rel} como aquality_rls:", app(conn, 1, f"SELECT count(*) FROM {rel}"))
        cur.execute("SELECT aq_otorgar_rls()")
        p("tras aq_otorgar_rls() (lo que hace el init en cada arranque):")
        for rel in ("telemetria_lecturas", "telemetria_5min"):
            p(f"  SELECT directo a {rel}:", app(conn, 1, f"SELECT count(*) FROM {rel}"))
        cur.execute(
            "SELECT count(*) FROM (SELECT compress_chunk(c) FROM show_chunks('telemetria_lecturas', "
            "older_than => now() - INTERVAL '1 day') c) s"
        )
        p("chunks comprimidos:", cur.fetchone()[0])
        p("reenvío del dato de hace 3 días (chunk comprimido):", app(conn, 1, INS, muchos=tardia))
        p("filas del punto (deben seguir 13):", app(conn, 1,
          "SELECT count(*) FROM telemetria_raw WHERE red_id = 101 AND nodo_id = 'N2'"))
        cur.execute(
            "SELECT format('%I.%I', chunk_schema, chunk_name) FROM timescaledb_information.chunks "
            "WHERE hypertable_name = 'telemetria_lecturas' ORDER BY range_end DESC LIMIT 1"
        )
        ch = cur.fetchone()[0]
        p(f"SELECT directo al chunk {ch}:", app(conn, 1, f"SELECT count(*) FROM {ch}"))

    p("\n## Alertas A3 con evidencia y cierre con motivo (R-AUT-02.07)")
    evidencia = {
        "serie": {"red_id": 101, "nodo_id": "N2", "tipo_sensor": "presion",
                  "desde": (ahora - timedelta(hours=1)).isoformat(), "hasta": ahora.isoformat(), "muestras": 12},
        "herramienta": "calidad_telemetria", "version": "e4-spike", "regla": "salto_max", "parametros": {"salto_max": 20},
    }
    r = app(conn, 1,
            "INSERT INTO alertas (red_id, nodo_id, tipo, severidad, descripcion, origen, detalle) "
            "VALUES (101, 'N2', 'calidad_dato', 'warning', 'Salto mayor al máximo configurado', 'telemetria', %(d)s::jsonb) "
            "RETURNING id", {"d": json.dumps(evidencia)})
    p("alerta calidad_dato creada:", r)
    aid = int(r.strip("[]()").split(",")[0])
    cur.execute("SELECT id FROM usuarios ORDER BY id LIMIT 1")
    fila = cur.fetchone()
    uid = fila[0] if fila else None
    if uid is None:
        cur.execute(
            "INSERT INTO usuarios (username, email, hashed_password, rol_id, organizacion_id) "
            "SELECT 'ing_spike', 'ing_spike@ejemplo.invalid', 'x', id, 1 FROM roles ORDER BY id LIMIT 1 RETURNING id"
        )
        uid = cur.fetchone()[0]
    p("cerrar sin motivo:", app(conn, 1, "UPDATE alertas SET atendida_en = now() WHERE id = %(i)s", {"i": aid}))
    p("cerrar con resultado y persona pero motivo NULL:", app(conn, 1,
      "UPDATE alertas SET atendida_en = now(), cierre_resultado = 'descartada', cerrada_por_id = %(u)s "
      "WHERE id = %(i)s", {"i": aid, "u": uid}))
    p("cerrar con motivo de 9 caracteres:", app(conn, 1,
      "UPDATE alertas SET atendida_en = now(), cierre_resultado = 'descartada', cierre_motivo = 'corto 9c.', "
      "cerrada_por_id = %(u)s WHERE id = %(i)s", {"i": aid, "u": uid}))
    p("cerrar con resultado, motivo y persona:", app(conn, 1,
      "UPDATE alertas SET atendida_en = now(), cierre_resultado = 'falsa_alarma', "
      "cierre_motivo = 'Mantenimiento del transmisor', cerrada_por_id = %(u)s WHERE id = %(i)s", {"i": aid, "u": uid}))
    try:
        with conn.transaction():
            cur.execute("DELETE FROM usuarios WHERE id = %(u)s", {"u": uid})
            p("borrar a la persona que cerró la alerta: ok (no debería)")
            raise RuntimeError("deshacer")
    except psycopg.Error as e:
        p(f"borrar a la persona que cerró la alerta: ERROR {type(e).__name__}: {str(e).splitlines()[0]}")
    except RuntimeError:
        pass
    p("tipo nuevo ingesta_detenida admitido:", app(conn, 1,
      "INSERT INTO alertas (red_id, tipo, severidad, descripcion, origen) "
      "VALUES (101, 'ingesta_detenida', 'warning', 'Sin lotes del conector en 15 min', 'telemetria')"))

    if MOTOR == "partman":
        p("\n## Mantenimiento de pg_partman + aq_otorgar_rls()")
        cur.execute("UPDATE partman.part_config SET premake = 5 WHERE parent_table = 'public.telemetria_raw'")
        cur.execute("SELECT partman.run_maintenance('public.telemetria_raw')")
        cur.execute(
            "SELECT c.relname, c.relrowsecurity, has_table_privilege('aquality_rls', c.oid, 'SELECT') "
            "FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid "
            "WHERE i.inhparent = 'public.telemetria_raw'::regclass ORDER BY 1 DESC LIMIT 2"
        )
        for f in cur.fetchall():
            p("  partición nueva tras run_maintenance, ANTES de aq_otorgar_rls():", f)
        cur.execute("SELECT aq_otorgar_rls()")
        cur.execute(
            "SELECT c.relname, c.relrowsecurity, has_table_privilege('aquality_rls', c.oid, 'SELECT') "
            "FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid "
            "WHERE i.inhparent = 'public.telemetria_raw'::regclass ORDER BY 1"
        )
        for f in cur.fetchall():
            p("  partición:", f)
        p("SELECT directo a una partición:", app(conn, 1, "SELECT count(*) FROM telemetria_raw_p20261201"))
        cur.execute("SELECT premake, infinite_time_partitions, retention, retention_keep_table FROM partman.part_config")
        p("part_config:", cur.fetchone())


if __name__ == "__main__":
    main()
