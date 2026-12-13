# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-12
# Comando: python medir_ser.py partman 55461 | python medir_ser.py tsdb 55462
# Versiones: Python 3.14.6; psycopg 3.3.9; contenedores postgis/postgis:18-3.6 + pg_partman 5.5.1 (puerto 55461) y timescale/timescaledb-ha:pg18 = pg18.7-ts2.32.3 (puerto 55462), --memory 1g
# Origen en el spike: ser/medir_ser.py
"""Spike SER: carga sintética, tamaño, consulta típica, RLS, idempotencia, retención y compresión.

Uso: python medir_ser.py partman 55461   |   python medir_ser.py tsdb 55462
Las cifras son de un contenedor de pruebas (--memory 1g, 4 CPU compartidas), no del servidor del piloto.
Datos 100 % sintéticos (presión senoidal + ruido).
"""

from __future__ import annotations

import sys
import time
from datetime import UTC, datetime, timedelta

import psycopg

MOTOR, PUERTO = sys.argv[1], int(sys.argv[2])
DSN = f"postgresql://postgres:cambiar-en-instalacion@127.0.0.1:{PUERTO}/spike"
# El mismo SQL que src/api/core/rls.py (_SQL) usa para fijar el contexto de la transacción
SQL_CONTEXTO = (
    "SELECT set_config('role', %(rol)s, true), set_config('app.organizacion_id', %(org)s, true), "
    "set_config('app.usuario_id', %(usu)s, true)"
)
DESDE = "2026-05-12 00:00:00+00"
HASTA = "2026-12-12 21:55:00+00"


def p(*a: object) -> None:
    print(*a, flush=True)


def contexto(cur: psycopg.Cursor, org: int | None) -> None:
    cur.execute(SQL_CONTEXTO, {"rol": "aquality_rls", "org": "" if org is None else str(org), "usu": ""})


def tamano(cur: psycopg.Cursor) -> int:
    if MOTOR == "tsdb":
        cur.execute("SELECT hypertable_size('public.telemetria_raw')")
    else:
        cur.execute(
            "SELECT sum(pg_total_relation_size(inhrelid)) FROM pg_inherits "
            "WHERE inhparent = 'public.telemetria_raw'::regclass"
        )
    return int(cur.fetchone()[0])


def mb(b: int) -> str:
    return f"{b / 1024 / 1024:.1f} MB"


CONSULTA = """
SELECT date_bin('1 hour', "timestamp", TIMESTAMPTZ '2000-01-01 00:00:00+00') AS hora, avg(valor)
  FROM telemetria_raw
 WHERE red_id = 1 AND nodo_id = 'N001' AND tipo_sensor = 'presion'
   AND "timestamp" >= %(desde)s AND "timestamp" < %(hasta)s
 GROUP BY 1 ORDER BY 1
"""


def explicar(conn: psycopg.Connection, desde: datetime, hasta: datetime, titulo: str) -> None:
    with conn.transaction(), conn.cursor() as cur:
        contexto(cur, 1)
        cur.execute(CONSULTA, {"desde": desde, "hasta": hasta})  # calienta caché
        t0 = time.perf_counter()
        cur.execute(CONSULTA, {"desde": desde, "hasta": hasta})
        filas = cur.fetchall()
        dt = (time.perf_counter() - t0) * 1000
        p(f"\n## {titulo}: {len(filas)} horas, {dt:.1f} ms (cliente, 2.ª ejecución)")
        cur.execute("EXPLAIN (ANALYZE, BUFFERS, COSTS OFF) " + CONSULTA, {"desde": desde, "hasta": hasta})
        for (linea,) in cur.fetchall():
            p("   ", linea)


def main() -> None:
    p(f"# Spike SER — motor={MOTOR} puerto={PUERTO} fecha={datetime.now(UTC).isoformat(timespec='seconds')}")
    with psycopg.connect(DSN, autocommit=False) as conn:
        cur = conn.cursor()
        cur.execute("SELECT version()")
        p("PostgreSQL:", cur.fetchone()[0])
        cur.execute("SELECT string_agg(extname || ' ' || extversion, ', ' ORDER BY extname) FROM pg_extension")
        p("Extensiones:", cur.fetchone()[0])
        for g in ("shared_buffers", "work_mem", "effective_cache_size", "max_parallel_workers_per_gather"):
            cur.execute(f"SHOW {g}")
            p(f"{g} = {cur.fetchone()[0]}")
        conn.commit()

        # 1. Carga masiva (dueño de la tabla, sin RLS): 50 puntos de presión cada 5 min
        p("\n## 1. Carga masiva sintética (INSERT ... SELECT generate_series, como superusuario)")
        t0 = time.perf_counter()
        cur.execute("SELECT setseed(0.42)")
        cur.execute(
            """
            INSERT INTO telemetria_raw (red_id, nodo_id, "timestamp", tipo_sensor, valor, calidad_dato)
            SELECT n.red_id, n.id, ts, 'presion',
                   round((32 + 6 * sin(extract(epoch FROM ts) / 86400.0 * 2 * pi()) + random())::numeric, 4),
                   'valido'
              FROM nodos n, generate_series(%(d)s::timestamptz, %(h)s::timestamptz, interval '5 minutes') ts
            """,
            {"d": DESDE, "h": HASTA},
        )
        n = cur.rowcount
        conn.commit()
        dt = time.perf_counter() - t0
        p(f"filas={n} tiempo={dt:.1f} s ritmo={n / dt:,.0f} filas/s")
        t0 = time.perf_counter()
        cur.execute("ANALYZE telemetria_raw")
        conn.commit()
        p(f"ANALYZE {time.perf_counter() - t0:.1f} s; tamaño total (tabla + índices) = {mb(tamano(cur))}")
        if MOTOR == "tsdb":
            cur.execute("SELECT count(*) FROM show_chunks('public.telemetria_raw')")
            p("chunks:", cur.fetchone()[0])
        else:
            cur.execute("SELECT count(*) FROM pg_inherits WHERE inhparent = 'public.telemetria_raw'::regclass")
            p("particiones (incluida la de defecto):", cur.fetchone()[0])
            cur.execute("SELECT count(*) FROM ONLY telemetria_raw_default")
            p("filas en telemetria_raw_default:", cur.fetchone()[0])
        conn.commit()

        # 2. Ruta de la aplicación: rol aquality_rls + organización 1, lotes de 1000 con ON CONFLICT DO NOTHING
        p("\n## 2. Inserción por la ruta de la aplicación (aquality_rls, org 1, executemany de 1000 filas)")
        base = datetime(2026, 11, 1, tzinfo=UTC)
        filas = [
            (1, f"N{k:03d}", base + timedelta(minutes=5 * i), "caudal", 10.0 + (i % 50) / 10, "valido")
            for k in range(1, 26)
            for i in range(14 * 288)
        ]
        ins = (
            'INSERT INTO telemetria_raw (red_id, nodo_id, "timestamp", tipo_sensor, valor, calidad_dato) '
            "VALUES (%s, %s, %s, %s, %s, %s) "
            'ON CONFLICT (red_id, nodo_id, tipo_sensor, "timestamp") DO NOTHING'
        )

        def enviar() -> float:
            t = time.perf_counter()
            for j in range(0, len(filas), 1000):
                with conn.transaction(), conn.cursor() as c2:
                    contexto(c2, 1)
                    c2.executemany(ins, filas[j : j + 1000])
            return time.perf_counter() - t

        def contar_caudal() -> int:
            with conn.transaction(), conn.cursor() as c2:
                contexto(c2, 1)
                c2.execute("SELECT count(*) FROM telemetria_raw WHERE tipo_sensor = 'caudal'")
                return int(c2.fetchone()[0])

        conn.commit()
        dt = enviar()
        c1 = contar_caudal()
        p(f"1.er envío: {len(filas)} filas en {dt:.1f} s ({len(filas) / dt:,.0f} filas/s); filas de caudal = {c1}")
        dt = enviar()
        c2_ = contar_caudal()
        p(f"2.º envío idéntico (reintento): {dt:.1f} s; filas de caudal = {c2_} (duplicadas insertadas = {c2_ - c1})")

        # 3. RLS
        p("\n## 3. RLS con el rol de la aplicación")
        for org in (1, 2, None):
            with conn.transaction(), conn.cursor() as c2:
                contexto(c2, org)
                c2.execute("SELECT count(*), count(DISTINCT red_id), min(red_id), max(red_id) FROM telemetria_raw")
                p(f"org={org!s:>4}: filas, redes, min(red), max(red) = {c2.fetchone()}")
        try:
            with conn.transaction(), conn.cursor() as c2:
                contexto(c2, 1)
                c2.execute(
                    "INSERT INTO telemetria_raw (red_id, nodo_id, \"timestamp\", tipo_sensor, valor) "
                    "VALUES (2, 'N001', now(), 'presion', 30)"
                )
            p("INSERT en red de la org 2 con contexto org 1: ACEPTADO (FALLO DE AISLAMIENTO)")
        except psycopg.Error as e:
            p(f"INSERT en red de la org 2 con contexto org 1: rechazado -> {type(e).__name__}: {str(e).splitlines()[0]}")
        # acceso directo a una partición / chunk
        if MOTOR == "tsdb":
            cur.execute("SELECT c::text FROM show_chunks('public.telemetria_raw') c ORDER BY 1 DESC LIMIT 1")
        else:
            cur.execute(
                "SELECT inhrelid::regclass::text FROM pg_inherits WHERE inhparent = 'public.telemetria_raw'::regclass "
                "AND inhrelid::regclass::text <> 'telemetria_raw_default' ORDER BY 1 DESC LIMIT 1 OFFSET 3"
            )
        hija = cur.fetchone()[0]
        conn.commit()
        try:
            with conn.transaction(), conn.cursor() as c2:
                contexto(c2, 1)
                c2.execute(f"SELECT count(*), count(DISTINCT red_id) FROM {hija}")
                p(f"SELECT directo a {hija} como aquality_rls org 1: {c2.fetchone()} (filas, redes)")
        except psycopg.Error as e:
            p(f"SELECT directo a {hija} como aquality_rls org 1: rechazado -> {str(e).splitlines()[0]}")

        # 4. Consulta típica: promedio horario de un punto en 7 días
        fin = datetime(2026, 12, 12, 21, 0, tzinfo=UTC)
        explicar(conn, fin - timedelta(days=7), fin, "4. Promedio horario de un punto, últimos 7 días")
        explicar(
            conn,
            datetime(2026, 7, 1, tzinfo=UTC),
            datetime(2026, 7, 8, tzinfo=UTC),
            "4b. Promedio horario de un punto, 7 días de julio",
        )

        # 5. TimescaleDB: la compresión con RLS activa (lo demás sigue en medir_tsdb_extra.py)
        if MOTOR == "tsdb":
            p("\n## 5. Compresión columnar (TSL) con RLS activa en la hypertable")
            try:
                cur.execute("ALTER TABLE telemetria_raw SET (timescaledb.enable_columnstore = true)")
                p("aceptado")
            except psycopg.Error as e:
                p(f"ERROR {type(e).__name__}: {str(e).splitlines()[0]}")
            conn.rollback()
            p("(compresión, agregado continuo y retención: ver medir_tsdb_extra.py)")
            return

        # 7. Retención: borrar lo anterior a 2026-08-01
        p("\n## 7. Retención (borrar datos anteriores a 2026-08-01)")
        cur.execute("SELECT count(*), min(\"timestamp\") FROM telemetria_raw")
        p("antes: filas, mínimo =", cur.fetchone())
        conn.commit()
        t0 = time.perf_counter()
        if MOTOR == "tsdb":
            cur.execute(
                "SELECT count(*) FROM drop_chunks('public.telemetria_raw', older_than => TIMESTAMPTZ '2026-08-01 00:00:00+00')"
            )
            p("chunks borrados:", cur.fetchone()[0])
        else:
            cur.execute(
                "UPDATE partman.part_config SET retention = '4 months', retention_keep_table = false "
                "WHERE parent_table = 'public.telemetria_raw'"
            )
            conn.commit()
            cur.execute("SELECT count(*) FROM pg_inherits WHERE inhparent = 'public.telemetria_raw'::regclass")
            antes_p = cur.fetchone()[0]
            cur.execute("SELECT partman.run_maintenance('public.telemetria_raw')")
            cur.execute("SELECT count(*) FROM pg_inherits WHERE inhparent = 'public.telemetria_raw'::regclass")
            p(f"particiones {antes_p} -> {cur.fetchone()[0]} (retention = '4 months' desde now() = 2026-12-12)")
        conn.commit()
        p(f"tiempo: {(time.perf_counter() - t0) * 1000:.0f} ms")
        cur.execute("SELECT count(*), min(\"timestamp\") FROM telemetria_raw")
        p("después: filas, mínimo =", cur.fetchone())
        p(f"tamaño total final = {mb(tamano(cur))}")
        conn.commit()


if __name__ == "__main__":
    main()
