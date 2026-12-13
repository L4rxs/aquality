# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-12
# Comando: python medir_tsdb_extra.py 55462
# Versiones: Python 3.14.6; psycopg 3.3.9; contenedores postgis/postgis:18-3.6 + pg_partman 5.5.1 (puerto 55461) y timescale/timescaledb-ha:pg18 = pg18.7-ts2.32.3 (puerto 55462), --memory 1g
# Origen en el spike: ser/medir_tsdb_extra.py
"""Spike SER (TimescaleDB, continuación de medir_ser.py tsdb): chunks y RLS, compresión sin RLS
con vista filtrada, agregado continuo, retención y funciones que exigen la licencia TSL.

Uso: python medir_tsdb_extra.py 55462   (sobre la base que dejó medir_ser.py tsdb)
Cifras de un contenedor de pruebas (--memory 1g), no del servidor del piloto. Datos sintéticos.
"""

from __future__ import annotations

import sys
import time
from datetime import UTC, datetime

import psycopg

DSN = f"postgresql://postgres:cambiar-en-instalacion@127.0.0.1:{int(sys.argv[1])}/spike"
SQL_CONTEXTO = (
    "SELECT set_config('role', %(rol)s, true), set_config('app.organizacion_id', %(org)s, true), "
    "set_config('app.usuario_id', %(usu)s, true)"
)


def p(*a: object) -> None:
    print(*a, flush=True)


def como_app(conn: psycopg.Connection, org: int | None, sql: str, params: dict | None = None) -> str:
    """Ejecuta como aquality_rls con la organización dada; devuelve el resultado o el error."""
    try:
        with conn.transaction(), conn.cursor() as c:
            c.execute(SQL_CONTEXTO, {"rol": "aquality_rls", "org": "" if org is None else str(org), "usu": ""})
            c.execute(sql, params or {})
            if c.description:
                return str(c.fetchall() if c.rowcount != 1 else c.fetchone())
            return f"ok rowcount={c.rowcount}"
    except psycopg.Error as e:
        return f"ERROR {type(e).__name__}: {str(e).splitlines()[0]}"


def mb(b: int) -> str:
    return f"{b / 1024 / 1024:.1f} MB"


def main() -> None:
    p(f"# Spike SER TimescaleDB (continuación) — {datetime.now(UTC).isoformat(timespec='seconds')}")
    conn = psycopg.connect(DSN, autocommit=True)
    cur = conn.cursor()
    cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'timescaledb'")
    p("timescaledb", cur.fetchone()[0])

    p("\n## A. Fuga por chunks con RLS en la hypertable")
    # el chunk de la semana más reciente con datos de las dos organizaciones
    cur.execute(
        "SELECT format('%I.%I', chunk_schema, chunk_name) FROM timescaledb_information.chunks "
        "WHERE hypertable_name = 'telemetria_raw' AND range_end <= TIMESTAMPTZ '2026-12-13' "
        "ORDER BY range_end DESC LIMIT 1"
    )
    chunk = cur.fetchone()[0]
    cur.execute(
        "SELECT format('%I.%I', chunk_schema, chunk_name) FROM timescaledb_information.chunks "
        "WHERE hypertable_name = 'telemetria_raw' ORDER BY range_start LIMIT 1"
    )
    otro_chunk = cur.fetchone()[0]
    cur.execute("SELECT relrowsecurity, relacl::text FROM pg_class WHERE oid = %s::regclass", (chunk,))
    p(f"{chunk}: relrowsecurity, relacl = {cur.fetchone()}")
    p("SELECT directo al chunk, org 1:", como_app(conn, 1, f"SELECT count(*), count(DISTINCT red_id) FROM {chunk}"))
    p("UPDATE directo al chunk de una fila de la org 2 con contexto org 1:",
      como_app(conn, 1, f"UPDATE {chunk} SET valor = valor WHERE red_id = 2 AND nodo_id = 'N001'"))
    # Mitigación 1: REVOKE en ese chunk (como aq_otorgar_rls hace con las particiones)
    cur.execute(f"REVOKE ALL ON {chunk} FROM aquality_rls")
    p("tras REVOKE ALL en el chunk -> SELECT directo:",
      como_app(conn, 1, f"SELECT count(*) FROM {chunk}"))
    p("tras REVOKE -> SELECT por la hypertable, org 1:",
      como_app(conn, 1, "SELECT count(*) FROM telemetria_raw WHERE \"timestamp\" > '2026-12-01'"))
    p("tras REVOKE -> INSERT por la hypertable en chunk existente, org 1:",
      como_app(conn, 1, "INSERT INTO telemetria_raw (red_id, nodo_id, \"timestamp\", tipo_sensor, valor) "
                        "VALUES (1, 'N001', '2026-12-10 00:01:00+00', 'cloro', 1.2) ON CONFLICT DO NOTHING"))
    p("INSERT que crea un chunk nuevo (2027-02), org 1:",
      como_app(conn, 1, "INSERT INTO telemetria_raw (red_id, nodo_id, \"timestamp\", tipo_sensor, valor) "
                        "VALUES (1, 'N001', '2027-02-10 00:00:00+00', 'cloro', 1.2)"))
    cur.execute(
        "SELECT format('%I.%I', chunk_schema, chunk_name) FROM timescaledb_information.chunks "
        "WHERE hypertable_name = 'telemetria_raw' ORDER BY range_end DESC LIMIT 1"
    )
    nuevo = cur.fetchone()[0]
    cur.execute("SELECT relrowsecurity, relacl::text FROM pg_class WHERE oid = %s::regclass", (nuevo,))
    p(f"chunk nuevo {nuevo}: relrowsecurity, relacl = {cur.fetchone()} (hereda los GRANT de la hypertable)")
    cur.execute("DELETE FROM telemetria_raw WHERE tipo_sensor = 'cloro'")
    cur.execute("SELECT drop_chunks('public.telemetria_raw', newer_than => TIMESTAMPTZ '2027-01-01')")

    p("\n## B. Compresión con RLS activa")
    try:
        cur.execute("ALTER TABLE telemetria_raw SET (timescaledb.enable_columnstore = true)")
        p("enable_columnstore con RLS: aceptado")
    except psycopg.Error as e:
        p(f"enable_columnstore con RLS: ERROR {type(e).__name__}: {str(e).splitlines()[0]}")

    p("\n## C. Variante sin RLS en la hypertable: acceso solo por vista filtrada (patrón security_barrier)")
    cur.execute("DROP POLICY aq_aislamiento ON telemetria_raw")
    cur.execute("ALTER TABLE telemetria_raw DISABLE ROW LEVEL SECURITY")
    cur.execute("REVOKE ALL ON telemetria_raw FROM aquality_rls")
    cur.execute(
        "CREATE VIEW telemetria_raw_visible WITH (security_barrier = true) AS "
        "SELECT * FROM telemetria_raw WHERE red_id = ANY ((SELECT aq_redes_visibles())::integer[]) "
        "WITH CASCADED CHECK OPTION"
    )
    cur.execute("GRANT SELECT, INSERT ON telemetria_raw_visible TO aquality_rls")
    cur.execute("SELECT relacl::text FROM pg_class WHERE oid = %s::regclass", (otro_chunk,))
    p(f"permisos de otro chunk ({otro_chunk}) tras REVOKE en la hypertable: {cur.fetchone()[0]}")
    for org in (1, 2, None):
        p(f"vista, org={org}:", como_app(conn, org, "SELECT count(*), count(DISTINCT red_id) FROM telemetria_raw_visible"))
    p("tabla directa, org 1:", como_app(conn, 1, "SELECT count(*) FROM telemetria_raw"))
    p("otro chunk directo, org 1:", como_app(conn, 1, f"SELECT count(*) FROM {otro_chunk}"))
    ins = ("INSERT INTO telemetria_raw_visible (red_id, nodo_id, \"timestamp\", tipo_sensor, valor) "
           "VALUES (%(r)s, 'N001', '2026-12-11 00:01:00+00', 'cloro', 1.1) "
           "ON CONFLICT (red_id, nodo_id, tipo_sensor, \"timestamp\") DO NOTHING")
    p("INSERT ... ON CONFLICT por la vista, red 1 con org 1:", como_app(conn, 1, ins, {"r": 1}))
    p("mismo INSERT repetido:", como_app(conn, 1, ins, {"r": 1}))
    p("INSERT por la vista en red 2 con org 1:", como_app(conn, 1, ins, {"r": 2}))

    p("\n## D. Compresión columnar (TSL) sin RLS")
    cur.execute("SELECT hypertable_size('public.telemetria_raw')")
    antes = cur.fetchone()[0]
    t0 = time.perf_counter()
    cur.execute(
        "ALTER TABLE telemetria_raw SET (timescaledb.enable_columnstore = true, "
        "timescaledb.segmentby = 'red_id, nodo_id, tipo_sensor', timescaledb.orderby = '\"timestamp\" DESC')"
    )
    cur.execute(
        "SELECT count(*) FROM (SELECT compress_chunk(c) FROM show_chunks('public.telemetria_raw', "
        "older_than => TIMESTAMPTZ '2026-12-05 00:00:00+00') c) s"
    )
    nc = cur.fetchone()[0]
    dt = time.perf_counter() - t0
    cur.execute("SELECT hypertable_size('public.telemetria_raw')")
    despues = cur.fetchone()[0]
    p(f"chunks comprimidos={nc} en {dt:.1f} s; tamaño {mb(antes)} -> {mb(despues)} ({antes / despues:.1f}x)")
    cur.execute(
        "SELECT total_chunks, number_compressed_chunks, before_compression_total_bytes, "
        "after_compression_total_bytes FROM hypertable_compression_stats('public.telemetria_raw')"
    )
    p("hypertable_compression_stats:", cur.fetchone())
    try:
        cur.execute("ALTER TABLE telemetria_raw ENABLE ROW LEVEL SECURITY")
        p("ENABLE ROW LEVEL SECURITY con columnstore activo: aceptado")
        cur.execute("ALTER TABLE telemetria_raw DISABLE ROW LEVEL SECURITY")
    except psycopg.Error as e:
        p(f"ENABLE ROW LEVEL SECURITY con columnstore activo: ERROR {str(e).splitlines()[0]}")
    for org in (1, 2, None):
        p(f"vista sobre chunks comprimidos (antes de agosto), org={org}:",
          como_app(conn, org, "SELECT count(*), count(DISTINCT red_id) FROM telemetria_raw_visible "
                              "WHERE \"timestamp\" < '2026-08-01'"))
    dup = ("INSERT INTO telemetria_raw_visible (red_id, nodo_id, \"timestamp\", tipo_sensor, valor) "
           "VALUES (1, 'N001', '2026-07-02 00:00:00+00', 'presion', 99) "
           "ON CONFLICT (red_id, nodo_id, tipo_sensor, \"timestamp\") DO NOTHING")
    p("reintento de una lectura ya guardada en chunk comprimido:", como_app(conn, 1, dup))
    p("valor guardado (no debe ser 99):",
      como_app(conn, 1, "SELECT valor FROM telemetria_raw_visible WHERE red_id = 1 AND nodo_id = 'N001' "
                        "AND tipo_sensor = 'presion' AND \"timestamp\" = '2026-07-02 00:00:00+00'"))
    q = ("SELECT date_bin('1 hour', \"timestamp\", TIMESTAMPTZ '2000-01-01 00:00:00+00') AS hora, avg(valor) "
         "FROM telemetria_raw_visible WHERE red_id = 1 AND nodo_id = 'N001' AND tipo_sensor = 'presion' "
         "AND \"timestamp\" >= '2026-07-01' AND \"timestamp\" < '2026-07-08' GROUP BY 1 ORDER BY 1")
    with conn.transaction(), conn.cursor() as c:
        c.execute(SQL_CONTEXTO, {"rol": "aquality_rls", "org": "1", "usu": ""})
        c.execute(q)
        t0 = time.perf_counter()
        c.execute(q)
        nh = len(c.fetchall())
        p(f"\n## D2. Promedio horario de julio (comprimido) por la vista: {nh} horas, "
          f"{(time.perf_counter() - t0) * 1000:.1f} ms (2.ª ejecución)")
        c.execute("EXPLAIN (ANALYZE, BUFFERS, COSTS OFF) " + q)
        for (linea,) in c.fetchall():
            p("   ", linea)

    p("\n## E. Agregado continuo horario (TSL) y aislamiento")
    t0 = time.perf_counter()
    cur.execute(
        """
        CREATE MATERIALIZED VIEW telemetria_horaria WITH (timescaledb.continuous) AS
        SELECT red_id, nodo_id, tipo_sensor, time_bucket(INTERVAL '1 hour', "timestamp") AS hora,
               avg(valor) AS valor_prom, min(valor) AS valor_min, max(valor) AS valor_max, count(*) AS muestras
          FROM telemetria_raw WHERE calidad_dato = 'valido'
         GROUP BY red_id, nodo_id, tipo_sensor, time_bucket(INTERVAL '1 hour', "timestamp")
        WITH DATA
        """
    )
    p(f"CREATE MATERIALIZED VIEW ... WITH (timescaledb.continuous) ... WITH DATA: {time.perf_counter() - t0:.1f} s")
    cur.execute("GRANT SELECT ON telemetria_horaria TO aquality_rls")
    for org in (1, 2):
        p(f"agregado con GRANT directo, org={org}:",
          como_app(conn, org, "SELECT count(*), count(DISTINCT red_id) FROM telemetria_horaria"))
    try:
        cur.execute("ALTER MATERIALIZED VIEW telemetria_horaria ENABLE ROW LEVEL SECURITY")
        p("RLS en el agregado continuo: aceptado")
    except psycopg.Error as e:
        p(f"RLS en el agregado continuo: ERROR {type(e).__name__}: {str(e).splitlines()[0]}")
    cur.execute("REVOKE SELECT ON telemetria_horaria FROM aquality_rls")
    cur.execute(
        "CREATE VIEW telemetria_horaria_visible WITH (security_barrier = true) AS "
        "SELECT * FROM telemetria_horaria WHERE red_id = ANY ((SELECT aq_redes_visibles())::integer[])"
    )
    cur.execute("GRANT SELECT ON telemetria_horaria_visible TO aquality_rls")
    for org in (1, 2, None):
        p(f"vista filtrada del agregado, org={org}:",
          como_app(conn, org, "SELECT count(*), count(DISTINCT red_id) FROM telemetria_horaria_visible"))
    p("agregado directo sin GRANT, org 1:", como_app(conn, 1, "SELECT count(*) FROM telemetria_horaria"))
    cur.execute(
        "SELECT add_continuous_aggregate_policy('telemetria_horaria', start_offset => INTERVAL '3 days', "
        "end_offset => INTERVAL '1 hour', schedule_interval => INTERVAL '5 minutes')"
    )
    p("add_continuous_aggregate_policy job_id =", cur.fetchone()[0])
    qa = ("SELECT hora, valor_prom FROM telemetria_horaria_visible WHERE red_id = 1 AND nodo_id = 'N001' "
          "AND tipo_sensor = 'presion' AND hora >= '2026-07-01' AND hora < '2026-07-08' ORDER BY hora")
    with conn.transaction(), conn.cursor() as c:
        c.execute(SQL_CONTEXTO, {"rol": "aquality_rls", "org": "1", "usu": ""})
        c.execute(qa)
        t0 = time.perf_counter()
        c.execute(qa)
        nh = len(c.fetchall())
        p(f"promedio horario de julio desde el agregado: {nh} horas, {(time.perf_counter() - t0) * 1000:.1f} ms")

    p("\n## F. Retención: drop_chunks anteriores a 2026-08-01 (y política)")
    cur.execute("SELECT count(*), min(\"timestamp\") FROM telemetria_raw")
    p("antes:", cur.fetchone())
    t0 = time.perf_counter()
    cur.execute("SELECT count(*) FROM drop_chunks('public.telemetria_raw', older_than => TIMESTAMPTZ '2026-08-01 00:00:00+00')")
    p(f"chunks borrados={cur.fetchone()[0]} en {(time.perf_counter() - t0) * 1000:.0f} ms")
    cur.execute("SELECT count(*), min(\"timestamp\") FROM telemetria_raw")
    p("después:", cur.fetchone())
    p("agregado continuo tras drop_chunks (conserva lo materializado):",
      como_app(conn, 1, "SELECT min(hora), count(*) FROM telemetria_horaria_visible"))
    cur.execute("SELECT add_retention_policy('telemetria_raw', drop_after => INTERVAL '13 months')")
    p("add_retention_policy job_id =", cur.fetchone()[0])
    cur.execute("CALL add_columnstore_policy('telemetria_raw', after => INTERVAL '7 days')")
    p("CALL add_columnstore_policy: ok")
    cur.execute("SELECT job_id, application_name, proc_name, schedule_interval::text FROM timescaledb_information.jobs ORDER BY 1")
    for fila in cur.fetchall():
        p("  job:", fila)
    cur.execute("SELECT hypertable_size('public.telemetria_raw')")
    p("tamaño final:", mb(cur.fetchone()[0]))

    p("\n## G. ¿Qué exige la licencia TSL? (timescaledb.license = 'apache')")
    cur.execute("ALTER SYSTEM SET timescaledb.license = 'apache'")
    cur.execute("SELECT pg_reload_conf()")
    conn.close()
    time.sleep(2)
    conn = psycopg.connect(DSN, autocommit=True)
    cur = conn.cursor()
    cur.execute("SHOW timescaledb.license")
    p("timescaledb.license =", cur.fetchone()[0])
    pruebas = [
        ("create_hypertable", "CREATE TABLE t_apache (ts timestamptz NOT NULL, v float); "
                              "SELECT create_hypertable('t_apache', by_range('ts', INTERVAL '1 day'))"),
        ("time_bucket", "SELECT time_bucket(INTERVAL '1 hour', now())"),
        ("drop_chunks", "SELECT drop_chunks('t_apache', older_than => INTERVAL '30 days')"),
        ("add_retention_policy", "SELECT add_retention_policy('t_apache', drop_after => INTERVAL '30 days')"),
        ("enable_columnstore", "ALTER TABLE t_apache SET (timescaledb.enable_columnstore = true)"),
        ("compress_chunk", "SELECT compress_chunk(c) FROM show_chunks('telemetria_raw') c LIMIT 1"),
        ("agregado continuo", "CREATE MATERIALIZED VIEW c_apache WITH (timescaledb.continuous) AS "
                              "SELECT time_bucket(INTERVAL '1 hour', ts) h, avg(v) FROM t_apache GROUP BY 1 WITH NO DATA"),
        ("leer agregado existente", "SELECT count(*) FROM telemetria_horaria"),
        ("leer chunk comprimido", "SELECT count(*) FROM telemetria_raw WHERE \"timestamp\" < '2026-09-01'"),
    ]
    for nombre, sql in pruebas:
        try:
            cur.execute(sql)
            p(f"  {nombre}: OK")
        except psycopg.Error as e:
            p(f"  {nombre}: ERROR {type(e).__name__}: {str(e).splitlines()[0]}")
    cur.execute("ALTER SYSTEM RESET timescaledb.license")
    cur.execute("SELECT pg_reload_conf()")
    conn.close()


if __name__ == "__main__":
    main()
