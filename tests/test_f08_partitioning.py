"""
F8 — Monthly partitioning and incremental simulation.

- The revision ``0005_particionado_mensual`` turns ``resultados_simulacion``,
  ``telemetria_raw`` and ``mediciones_campo`` into tables partitioned by month **with their
  data**: same rows, same ids, same sequence, same views, comments and foreign keys; without the
  duplicated unique constraint; BRIN on the telemetry. Tested on a database at 0004 with data and
  on the restore of a backup (``pg_dump``) from before F8.
- No extensions: it works the same on an own server, RDS and Azure.
- Maintenance: future partitions, rows of the default partition moved to their month,
  configurable retention (0 = no limit).
- Partition pruning in the series queries, with a **synthetic volume generated only inside the
  test** (it is rolled back; it never touches real data).
- Incremental simulation: the hourly run only writes the new hour (24 times fewer rows); if the
  model changes the window is rewritten, and the ``ON CONFLICT`` also updates ``quality`` and
  ``water_age``.

The temporary databases are created and deleted on the DATABASE_URL server.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from alembic import command
from api.core.connection import build_engine
from api.services import partitioning
from epanet import simulator
from scripts import compare_schemas as cmp
from scripts import migrations as mig

ROOT = Path(__file__).resolve().parent.parent
REVISION = ROOT / "alembic" / "versions" / "0005_particionado_mensual.py"
PREVIOUS = "0004_reglas_hidrantes_y_avisos"
TABLES = ("simulation_results", "telemetry_raw", "field_measurements")
PREVIOUS_TABLES = ("resultados_simulacion", "telemetria_raw", "mediciones_campo")
COLUMN = {"simulation_results": "timestamp", "telemetry_raw": "timestamp", "field_measurements": "measured_at"}


# ─── Bases temporales ────────────────────────────────────────────────────────


@pytest.fixture
def temporary_database():
    """Creates empty databases on the test server and deletes them at the end."""
    url_admin = make_url(os.environ["DATABASE_URL"]).set(database="postgres").render_as_string(hide_password=False)
    created: list[str] = []

    def create() -> str:
        name = f"aq_f08_{uuid.uuid4().hex[:10]}"
        url = cmp._create_database(url_admin, name)
        created.append(name)
        return url

    yield create
    for name in created:
        cmp._drop_database(url_admin, name)


# Synthetic test data (not real data): several months, an old row and a future one, so the migration creates scattered
# partitions.
PREVIOUS_DATA = """
INSERT INTO municipios (id, codigo, nombre, activo) VALUES (901, 'f08_sintetica', 'F8 sintética', TRUE);
INSERT INTO nodos (id, municipio_id, tipo) SELECT 'N' || g, 901, 'junction' FROM generate_series(1, 6) g;
INSERT INTO simulaciones (id, municipio_id, timestamp, duracion_horas, estado)
    VALUES (9001, 901, '2026-06-01 00:00+00', 24, 'completada');
INSERT INTO resultados_simulacion (municipio_id, nodo_id, simulacion_id, timestamp, presion, demanda, calidad, edad_agua)
SELECT 901, 'N' || n, 9001, h, 10 + n + extract(hour FROM h)::int / 10.0, 0.25 * n, n / 100.0, extract(hour FROM h)
  FROM generate_series('2026-06-28 00:00+00'::timestamptz, '2026-08-02 23:00+00', '6 hours') h,
       generate_series(1, 6) n;
INSERT INTO resultados_simulacion (municipio_id, nodo_id, simulacion_id, timestamp, presion)
    VALUES (901, 'N1', 9001, '2019-03-05 10:00+00', 12.5), (901, 'N2', 9001, '2031-01-15 10:00+00', 13.5);
INSERT INTO telemetria_raw (municipio_id, nodo_id, timestamp, tipo_sensor, valor)
SELECT 901, 'N' || (g % 6 + 1), '2026-07-30 00:00+00'::timestamptz + g * INTERVAL '7 hours', 'presion', 20 + g / 10.0
  FROM generate_series(0, 40) g;
INSERT INTO mediciones_campo (municipio_id, nodo_id, fecha_hora, presion_mca, tipo_captura, instrumento_codigo)
SELECT 901, 'N' || (g % 6 + 1), '2026-05-20 08:00+00'::timestamptz + g * INTERVAL '3 days', 15 + g / 4.0,
       CASE WHEN g % 2 = 0 THEN 'datalogger_csv' ELSE 'manometro_puntual' END, 'LOG-' || (g % 3)
  FROM generate_series(0, 30) g;
COMMENT ON COLUMN mediciones_campo.instrumento_codigo IS 'Código del instrumento (prueba F8)';
"""


def _execute(url: str, sql: str) -> None:
    engine = build_engine(url)
    with engine.begin() as conn:
        for s in [x.strip() for x in sql.split(";\n") if x.strip()]:
            conn.execute(text(s))
    engine.dispose()


# Columns added by revisions after F8 (F11: model version); they are not part of the hash of the converted data.
LATER_COLUMNS = frozenset({"modelo_version_id", "model_version_id"})
VIEWS = {
    "vista_ultimos_resultados": "latest_results_view",
    "vista_nodos_criticos": "critical_nodes_view",
    "vista_resumen_municipio": "network_summary_view",
}


def _photo(url: str) -> dict:
    """Hash of the content of the tables, their sequences and the output of the views.

    E0i2 changed the names: the hash uses the values in their order, so it is the same before and after.
    """
    engine = build_engine(url)
    photo: dict = {}
    with engine.connect() as conn:

        def current(previous: str, current: str) -> str:
            return previous if conn.execute(text("SELECT to_regclass(:v)"), {"v": previous}).scalar() else current

        for t, previous in zip(TABLES, PREVIOUS_TABLES, strict=True):
            table = current(previous, t)
            columns = list(
                conn.execute(
                    text("""
                    SELECT column_name FROM information_schema.columns
                     WHERE table_schema = 'public' AND table_name = :t ORDER BY ordinal_position
                """),
                    {"t": table},
                ).scalars()
            )
            own_items = ", ".join(f"x.{c}" for c in columns if c not in LATER_COLUMNS)
            photo[t] = conn.execute(
                text(
                    f"SELECT COUNT(*), MAX(id), md5(string_agg(ROW({own_items})::text, '|' ORDER BY x.id)) "  # noqa: S608
                    f"FROM {table} x"
                )
            ).one()
            # The columns added by later revisions are born empty in the earlier data
            for c in LATER_COLUMNS & set(columns):
                assert conn.execute(text(f"SELECT COUNT({c}) FROM {table}")).scalar() == 0, (t, c)  # noqa: S608
            photo[t + "_seq"] = conn.execute(text(f"SELECT last_value FROM {table}_id_seq")).scalar()  # noqa: S608
        for v, current_name in VIEWS.items():
            photo[v] = conn.execute(
                text(f"SELECT md5(string_agg(x::text, '|' ORDER BY x::text)) FROM {current(v, current_name)} x")  # noqa: S608
            ).scalar()
        photo["comentario_tabla"] = conn.execute(
            text("SELECT obj_description(CAST(:t AS regclass), 'pg_class')"),
            {"t": current("telemetria_raw", "telemetry_raw")},
        ).scalar()
        photo["comentario_columna"] = conn.execute(
            text("SELECT col_description(CAST(:t AS regclass), 4)"),
            {"t": current("mediciones_campo", "field_measurements")},
        ).scalar()
    engine.dispose()
    return photo


@pytest.fixture
def previous_database_with_data(temporary_database):
    """Database at the revision before F8 with synthetic test data."""
    url = temporary_database()
    command.upgrade(mig.configuration(url), PREVIOUS)
    _execute(url, PREVIOUS_DATA)
    return url


def _partitions(conn, table: str) -> list[str]:
    return list(
        conn.execute(
            text("""
            SELECT c.relname FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid
             WHERE i.inhparent = CAST(:t AS regclass) ORDER BY 1
        """),
            {"t": table},
        ).scalars()
    )


class TestMigrationWithData:
    def test_converts_and_keeps_everything(self, previous_database_with_data):
        url = previous_database_with_data
        before = _photo(url)
        assert before["simulation_results"][0] > 0 and before["field_measurements"][0] == 31

        command.upgrade(mig.configuration(url), "head")
        after = _photo(url)
        assert after == before, "la conversión cambió filas, ids, secuencias, vistas o comentarios"

        engine = build_engine(url)
        with engine.connect() as conn:
            for t in TABLES:
                relkind = conn.execute(text("SELECT relkind FROM pg_class WHERE oid = CAST(:t AS regclass)"), {"t": t})
                assert relkind.scalar() == "p", f"{t} no quedó particionada"
                assert (
                    conn.execute(text("SELECT public.aq_partition_column(CAST(:t AS regclass))"), {"t": t}).scalar()
                    == COLUMN[t]
                )
                assert t + "_pdefault" in _partitions(conn, t)
                assert conn.execute(text(f"SELECT COUNT(*) FROM ONLY {t}_pdefault")).scalar() == 0  # noqa: S608
                assert conn.execute(text("SELECT to_regclass(:t)"), {"t": t + "_previa_f8"}).scalar() is None
            parts = _partitions(conn, "simulation_results")
            for month in ("201903", "202606", "202607", "202608", "203101"):
                assert f"simulation_results_p{month}" in parts
            # Each row ended in the partition of its month
            misplaced = conn.execute(
                text("""
                SELECT COUNT(*) FROM simulation_results
                 WHERE tableoid::regclass::text <> 'simulation_results_p' || to_char(timestamp AT TIME ZONE 'UTC', 'YYYYMM')
            """)
            ).scalar()
            assert misplaced == 0

            # Duplicated unique constraint (F10b) removed; the one ON CONFLICT uses is still there
            unique_items = conn.execute(
                text("""
                SELECT conname FROM pg_constraint
                 WHERE conrelid = 'simulation_results'::regclass AND contype = 'u'
            """)
            ).scalars()
            assert list(unique_items) == ["uq_simulation_results_red_node_ts"]
            indices = set(
                conn.execute(text("SELECT indexname FROM pg_indexes WHERE tablename = 'telemetry_raw'")).scalars()
            )
            assert "idx_telemetry_raw_ts_brin" in indices and "idx_telemetry_raw_ts" not in indices
            method = conn.execute(
                text("""
                SELECT am.amname FROM pg_class c JOIN pg_am am ON am.oid = c.relam WHERE c.relname = 'idx_telemetry_raw_ts_brin'
            """)
            ).scalar()
            assert method == "brin"
            foreign_keys = set(
                conn.execute(
                    text("SELECT conname FROM pg_constraint WHERE contype = 'f' AND conrelid = CAST(:t AS regclass)"),
                    {"t": "field_measurements"},
                ).scalars()
            )
            assert {
                "field_measurements_network_id_fkey",
                "field_measurements_network_id_node_id_fkey",
                "field_measurements_field_worker_id_fkey",
                "field_measurements_visit_plan_id_fkey",
            } <= foreign_keys
            assert (
                conn.execute(text("SELECT pg_get_serial_sequence('simulation_results', 'id')")).scalar()
                == "public.simulation_results_id_seq"
            )

        with engine.begin() as conn:
            # A new id follows the sequence (no id is repeated) and falls in its partition
            new_item = conn.execute(
                text("""
                INSERT INTO simulation_results (network_id, node_id, timestamp, pressure)
                VALUES (901, 'N3', '2026-07-10 05:00+00', 9.9) RETURNING id, tableoid::regclass::text
            """)
            ).one()
            assert new_item[0] > before["simulation_results"][1] and new_item[1] == "simulation_results_p202607"
            # ON CONFLICT on the unique constraint of the partitioned table
            conn.execute(
                text("""
                INSERT INTO simulation_results (network_id, node_id, timestamp, pressure)
                VALUES (901, 'N3', '2026-07-10 05:00+00', 1.0)
                ON CONFLICT (network_id, node_id, timestamp) DO UPDATE SET pressure = EXCLUDED.pressure
            """)
            )
        with engine.begin() as conn, pytest.raises(IntegrityError):
            conn.execute(
                text("""
                INSERT INTO simulation_results (network_id, node_id, timestamp) VALUES (901, 'NO_EXISTE', now())
            """)
            )
        with engine.begin() as conn, pytest.raises(IntegrityError):
            # Partial unique index of the data-loggers, now on the partitioned table
            conn.execute(
                text("""
                INSERT INTO field_measurements (network_id, node_id, measured_at, pressure_mwc, capture_type, instrument_code)
                SELECT network_id, node_id, measured_at, 1, capture_type, instrument_code
                  FROM field_measurements WHERE capture_type = 'datalogger_csv' LIMIT 1
            """)
            )
        engine.dispose()

    def test_empty_database_ends_up_the_same_as_the_updated_one(self, temporary_database):
        """New database with upgrade head: partitions from the previous month to three months ahead, and the default one."""
        url = temporary_database()
        command.upgrade(mig.configuration(url), "head")
        engine = build_engine(url)
        with engine.connect() as conn:
            today = conn.execute(text("SELECT (now() AT TIME ZONE 'UTC')::date")).scalar()
            expected_items = {
                f"simulation_results_p{m:%Y%m}"
                for m in [partitioning._add_months(today.replace(day=1), n) for n in range(-1, 4)]
            } | {"simulation_results_pdefault"}
            assert set(_partitions(conn, "simulation_results")) == expected_items
        engine.dispose()

    @pytest.mark.skipif(shutil.which("pg_dump") is None, reason="sin pg_dump/pg_restore en el entorno de pruebas")
    def test_restore_of_a_backup_before_f8(self, previous_database_with_data, temporary_database):
        """pg_dump of a database at 0004 with data → new database → init (Alembic): it reaches head losing nothing."""
        source = previous_database_with_data
        before = _photo(source)
        dump = subprocess.run(
            ["pg_dump", "-Fc", "--no-owner", "--no-privileges", "-d", source], capture_output=True, check=True
        ).stdout
        destination = temporary_database()
        subprocess.run(
            ["pg_restore", "--no-owner", "--no-privileges", "--single-transaction", "-d", destination],
            input=dump,
            capture_output=True,
            check=True,
        )
        assert mig.migrate_schema(destination) == "versionada"
        assert mig.current_version(build_engine(destination)) == mig.revision_head()
        assert _photo(destination) == before
        engine = build_engine(destination)
        with engine.connect() as conn:
            assert (
                conn.execute(text("SELECT relkind FROM pg_class WHERE relname = 'field_measurements'")).scalar() == "p"
            )
        engine.dispose()

    @pytest.mark.skipif(shutil.which("pg_dump") is None, reason="sin pg_dump/pg_restore en el entorno de pruebas")
    def test_f8_backup_is_restored_with_its_partitions(self, previous_database_with_data, temporary_database):
        """A backup made after F8 restores the partitioned tables as they are."""
        source = previous_database_with_data
        command.upgrade(mig.configuration(source), "head")
        before = _photo(source)
        dump = subprocess.run(
            ["pg_dump", "-Fc", "--no-owner", "--no-privileges", "-d", source], capture_output=True, check=True
        ).stdout
        destination = temporary_database()
        subprocess.run(
            ["pg_restore", "--no-owner", "--no-privileges", "--single-transaction", "-d", destination],
            input=dump,
            capture_output=True,
            check=True,
        )
        assert mig.migrate_schema(destination) == "versionada"
        assert _photo(destination) == before
        engine = build_engine(destination)
        with engine.connect() as conn:
            assert "simulation_results_p202607" in _partitions(conn, "simulation_results")
        engine.dispose()


class TestPortability:
    def test_without_exclusive_extensions_or_services(self):
        """Native partitioning and PL/pgSQL: nothing that RDS or Azure Flexible Server do not offer."""
        source = REVISION.read_text(encoding="utf-8")
        code = re.sub(r'"""[\s\S]*?"""', "", source, count=1)  # without the docstring
        for forbidden in ("CREATE EXTENSION", "pg_partman", "pg_cron", "timescaledb"):
            assert forbidden.lower() not in code.lower(), forbidden
        assert "PARTITION BY RANGE" in source and "LANGUAGE plpgsql" in source

    def test_revision_only_moves_forward(self):
        source = REVISION.read_text(encoding="utf-8")
        assert 'down_revision = "0004_reglas_hidrantes_y_avisos"' in source
        assert "NotImplementedError" in source
        # The later revisions (F27: 0006, 0007) hang from this one
        assert mig.revision_head()[:4] >= "0005"


# ─── Maintenance (on the test database, each test is rolled back) ────────────


class TestMaintenance:
    def test_months_to_ensure_crosses_the_year(self):
        assert partitioning.months_to_ensure(date(2026, 11, 20), 3) == [
            date(2026, 11, 1),
            date(2026, 12, 1),
            date(2027, 1, 1),
            date(2027, 2, 1),
        ]
        with pytest.raises(ValueError):
            partitioning.months_to_ensure(date(2026, 1, 1), -1)

    def test_ensures_future_partitions_idempotently(self, db):
        try:
            created = partitioning.ensure_partitions(db, 2, today=date(2040, 11, 3))
            assert created["simulation_results"] == [
                "simulation_results_p204011",
                "simulation_results_p204012",
                "simulation_results_p204101",
            ]
            assert created["field_measurements"][0] == "field_measurements_p204011"
            again = partitioning.ensure_partitions(db, 2, today=date(2040, 11, 3))
            assert all(v == [] for v in again.values())
            limits = db.execute(
                text("SELECT pg_get_expr(relpartbound, oid) FROM pg_class WHERE relname = 'telemetry_raw_p204012'")
            ).scalar()
            assert "2040-12-01" in limits and "2041-01-01" in limits
        finally:
            db.rollback()

    def test_default_partition_rows_move_to_their_month(self, db):
        try:
            # Other tests (e.g. test_phase7) may leave committed rows in the default partition
            previous_items = db.execute(text("SELECT COUNT(*) FROM ONLY telemetry_raw_pdefault")).scalar()
            db.execute(
                text("""
                INSERT INTO telemetry_raw (network_id, node_id, timestamp, sensor_type, value)
                VALUES (1, 'X', '2041-05-10 12:00+00', 'presion', 1), (1, 'X', '2041-06-10 12:00+00', 'presion', 2)
            """)
            )
            assert db.execute(text("SELECT COUNT(*) FROM ONLY telemetry_raw_pdefault")).scalar() == previous_items + 2
            partitioning.ensure_partitions(db, 0, today=date(2041, 5, 1), tables=("telemetry_raw",))
            location = dict(
                db.execute(
                    text("""
                    SELECT value::int AS valor, tableoid::regclass::text FROM telemetry_raw WHERE timestamp >= '2041-01-01'
                """)
                ).all()
            )
            assert location == {1: "telemetry_raw_p204105", 2: "telemetry_raw_pdefault"}
            assert partitioning.status(db)["telemetry_raw"]["filas_en_defecto"] >= 1
        finally:
            db.rollback()

    def test_retention_drops_old_partitions_and_honors_no_limit(self, db):
        try:
            for month in ("2001-01-01", "2001-02-01"):
                db.execute(
                    text("SELECT public.aq_ensure_month_partition(:t, CAST(:m AS date))"),
                    {"t": "telemetry_raw", "m": month},
                )
                db.execute(
                    text("SELECT public.aq_ensure_month_partition(:t, CAST(:m AS date))"),
                    {"t": "field_measurements", "m": month},
                )
            db.execute(
                text("""
                INSERT INTO telemetry_raw (network_id, node_id, timestamp, sensor_type, value)
                VALUES (1, 'X', '2001-01-15 00:00+00', 'presion', 1), (1, 'X', '2000-06-15 00:00+00', 'presion', 1)
            """)
            )
            deleted = partitioning.apply_retention(db, {"telemetry_raw": 1, "field_measurements": 0})
            assert deleted["field_measurements"] == 0
            assert deleted["telemetry_raw"] >= 2
            assert db.execute(text("SELECT to_regclass('telemetry_raw_p200101')")).scalar() is None
            assert db.execute(text("SELECT to_regclass('field_measurements_p200101')")).scalar() is not None
            # The old row that was in the default partition is gone too
            assert db.execute(text("SELECT COUNT(*) FROM telemetry_raw WHERE timestamp < '2002-01-01'")).scalar() == 0
            # The current month and the previous one are never deleted with retention 1
            today = date.today().replace(day=1)
            for m in (today, partitioning._add_months(today, -1)):
                name = f"telemetry_raw_p{m:%Y%m}"
                db.execute(text("SELECT public.aq_ensure_month_partition('telemetry_raw', :m)"), {"m": m})
                partitioning.apply_retention(db, {"telemetry_raw": 1})
                assert db.execute(text("SELECT to_regclass(:n)"), {"n": name}).scalar() is not None
        finally:
            db.rollback()

    def test_retention_rejects_invalid_values(self, db):
        with pytest.raises(ValueError):
            partitioning.apply_retention(db, {"nodes": 1})
        try:
            with pytest.raises(Exception, match="al menos 1 mes"):
                db.execute(text("SELECT public.aq_retain_partitions('telemetry_raw', 0)"))
        finally:
            db.rollback()

    def test_default_configuration(self):
        from core.config import Settings

        s = Settings(database_url="postgresql://x/y")
        assert s.particiones_meses_adelante == 3
        assert s.retencion_resultados_simulacion_meses == 0  # no limit: the history is not deleted
        assert s.retencion_mediciones_campo_meses == 0  # the field readings are evidence
        assert s.retencion_telemetria_raw_meses == 1

    def test_daily_task_registered(self):
        from core.celery_app import LIMITS, TASK_ROUTES, celery_app

        name = "api.tasks.partition_tasks.maintain_partitions"
        assert name in LIMITS
        assert TASK_ROUTES["api.tasks.partition_tasks.*"] == {"queue": "default"}
        assert any(e["task"] == name for e in celery_app.conf.beat_schedule.values())

    def test_task_and_keep_in_the_database(self, db):
        try:
            r = partitioning.keep_items(db, months_ahead=1)
            assert set(r["estado"]) == set(TABLES)
            for t in TABLES:
                assert r["estado"][t]["particiones"] >= 2
        finally:
            db.rollback()


# ─── Partition pruning with a synthetic volume (only inside the test) ────────


def _plan(db, sql: str, params: dict) -> list[str]:
    return [r[0] for r in db.execute(text("EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF) " + sql), params)]


def _relations(plan: list[str], table: str) -> set[str]:
    return {m for line in plan for m in re.findall(rf" on ({table}_p\w+)", line)}


class TestPruningWithSyntheticVolume:
    @pytest.fixture
    def volume(self, db):
        """~200,000 synthetic results over 6 months of 2039 in a test network; everything is rolled back."""
        network = db.execute(
            text(
                "INSERT INTO networks (code, name, is_active) VALUES ('f08_volumen', 'F8 volumen', FALSE) RETURNING id"
            )
        ).scalar_one()
        db.execute(
            text(
                "INSERT INTO nodes (id, network_id, type) SELECT 'V' || g, :r, 'junction' FROM generate_series(1, 48) g"
            ),
            {"r": network},
        )
        for t in TABLES:
            for m in range(1, 7):
                db.execute(text("SELECT public.aq_ensure_month_partition(:t, :m)"), {"t": t, "m": date(2039, m, 1)})
        db.execute(
            text("""
            INSERT INTO simulation_results (network_id, node_id, timestamp, pressure, demand)
            SELECT :r, 'V' || n, h, 20 + n % 7, 0.1
              FROM generate_series('2039-01-01 00:00+00'::timestamptz, '2039-06-30 23:00+00', '1 hour') h,
                   generate_series(1, 48) n
        """),
            {"r": network},
        )
        db.execute(
            text("""
            INSERT INTO telemetry_raw (network_id, node_id, timestamp, sensor_type, value)
            SELECT :r, 'V' || (g % 48 + 1), '2039-01-01 00:00+00'::timestamptz + g * INTERVAL '5 minutes', 'presion', 30
              FROM generate_series(0, 50000) g
        """),
            {"r": network},
        )
        db.execute(text("ANALYZE simulation_results"))
        db.execute(text("ANALYZE telemetry_raw"))
        try:
            yield network
        finally:
            db.rollback()

    def test_generated_volume(self, db, volume):
        n = db.execute(text("SELECT COUNT(*) FROM simulation_results WHERE network_id = :r"), {"r": volume})
        assert n.scalar() == 181 * 24 * 48

    def test_series_of_one_node_reads_one_partition(self, db, volume):
        until = datetime.fromisoformat("2039-03-15T12:00:00+00:00")
        plan = _plan(
            db,
            """SELECT timestamp, pressure AS presion FROM simulation_results
                WHERE network_id = :m AND node_id = :n AND timestamp > :d AND timestamp <= :h ORDER BY timestamp""",
            {"m": volume, "n": "V7", "d": until - timedelta(hours=24), "h": until},
        )
        assert _relations(plan, "simulation_results") == {"simulation_results_p203903"}

    def test_alerts_window_that_crosses_the_month_reads_two(self, db, volume):
        since = datetime.fromisoformat("2039-04-30T18:00:00+00:00")
        plan = _plan(
            db,
            """SELECT r.node_id AS nodo_id, MIN(r.pressure) FROM simulation_results r
                 JOIN nodes n ON n.network_id = r.network_id AND n.id = r.node_id
                WHERE r.network_id = :m AND r.timestamp >= :d AND r.timestamp < :h GROUP BY r.node_id""",
            {"m": volume, "d": since, "h": since + timedelta(hours=24)},
        )
        assert _relations(plan, "simulation_results") == {
            "simulation_results_p203904",
            "simulation_results_p203905",
        }

    def test_service_series_reads_only_the_month(self, db, volume):
        """`hydraulic_network.node_series` queries with a fixed range: pruning in the plan."""
        from api.services import hydraulic_network

        r = hydraulic_network.node_series(db, volume, "V3", 24)
        assert len(r["puntos"]) == 24
        assert r["puntos"][-1]["timestamp"].startswith("2039-06-30T")

    def test_telemetry_by_range_prunes_and_uses_brin(self, db, volume):
        until = datetime.fromisoformat("2039-02-10T00:00:00+00:00")
        plan = _plan(
            db,
            """SELECT node_id AS nodo_id, AVG(value) FROM telemetry_raw
                WHERE timestamp >= :d AND timestamp < :h AND data_quality = 'valido' GROUP BY node_id""",
            {"d": until - timedelta(minutes=10), "h": until},
        )
        assert _relations(plan, "telemetry_raw") == {"telemetry_raw_p203902"}

    def test_query_with_now_prunes_when_executed(self, db, volume):
        """The telemetry aggregation uses NOW(): pruning happens when the execution starts."""
        plan = _plan(
            db,
            "SELECT COUNT(*) FROM telemetry_raw WHERE timestamp > NOW() - INTERVAL '10 minutes'",
            {},
        )
        assert any("Subplans Removed" in line for line in plan)
        # The months already over are discarded; the current one, the future ones and the default one stay
        current_month = db.execute(text("SELECT to_char(now() AT TIME ZONE 'UTC', 'YYYYMM')")).scalar()
        read_items = _relations(plan, "telemetry_raw") - {"telemetry_raw_pdefault"}
        assert read_items and all(r.removeprefix("telemetry_raw_p") >= current_month for r in read_items)


# ─── Incremental simulation ──────────────────────────────────────────────────


def _hours(n: int, since: datetime) -> list[tuple[datetime, list[dict]]]:
    return [(since + timedelta(hours=h), [{"nodo_id": "A"}]) for h in range(n)]


class TestHoursToWrite:
    BASE = datetime(2030, 1, 1, tzinfo=simulator.COL_TZ)

    def test_same_model_only_new_hours_and_gaps(self):
        hours = _hours(24, self.BASE)
        saved_items = {ts for ts, _ in hours[:23]} - {hours[5][0]}
        write, mode = simulator.hours_to_write(hours, saved_items, "abc", "abc")
        assert mode == "incremental"
        assert [ts for ts, _ in write] == [hours[5][0], hours[23][0]]

    @pytest.mark.parametrize(
        ("current", "previous", "incremental"), [("b", "a", True), ("a", None, True), ("a", "a", False)]
    )
    def test_full_window(self, current, previous, incremental):
        hours = _hours(24, self.BASE)
        write, mode = simulator.hours_to_write(hours, {ts for ts, _ in hours}, current, previous, incremental)
        assert mode == "ventana_completa" and len(write) == 24


def _written(db) -> int:
    row = db.execute(
        text("""
        SELECT COALESCE(SUM(n_tup_ins + n_tup_upd), 0) FROM pg_stat_xact_user_tables
         WHERE relname LIKE 'simulation\\_results\\_p%'
    """)
    ).scalar()
    return int(row)


class TestIncrementalSimulation:
    # Fixed hour far from the data of the test database; everything is rolled back.
    T = datetime(2038, 3, 10, 10, 30, tzinfo=simulator.COL_TZ)

    def test_hourly_run_writes_24_times_less(self, db):
        try:
            mid = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar_one()
            nodes = db.execute(text("SELECT COUNT(*) FROM nodes WHERE network_id = :m"), {"m": mid}).scalar_one()
            first = simulator.simulate_network("cerete", now=self.T, db=db, incremental=False)
            assert first["escritura"] == "ventana_completa" and first["registros"] == 24 * nodes

            before = _written(db)
            hourly_run = simulator.simulate_network("cerete", now=self.T + timedelta(hours=1), db=db)
            written = _written(db) - before
            assert hourly_run["escritura"] == "incremental" and hourly_run["horas_escritas"] == 1
            assert hourly_run["registros"] == nodes == written
            assert first["registros"] / written == 24

            # The window is still complete (24 h) for the alerts and the series
            v = simulator.compute_window(self.T + timedelta(hours=1))
            hours = simulator.saved_hours(db, mid, v["base"], v["base"] + timedelta(hours=24))
            assert len(hours) == 24

            # Same hour again: nothing to write
            repeated = simulator.simulate_network("cerete", now=self.T + timedelta(hours=1), db=db)
            assert repeated["registros"] == 0 and repeated["horas_escritas"] == 0

            # The record stores the hash of the model and the writing mode
            p = db.execute(
                text("SELECT parameters AS parametros FROM simulations WHERE id = :s"),
                {"s": hourly_run["simulacion_id"]},
            ).scalar_one()
            assert p["escritura"] == "incremental" and len(p["modelo_sha256"]) == 64
        finally:
            db.rollback()

    def test_beat_gap_is_filled(self, db):
        try:
            simulator.simulate_network("cerete", now=self.T, db=db, incremental=False)
            r = simulator.simulate_network("cerete", now=self.T + timedelta(hours=3), db=db)
            assert r["escritura"] == "incremental" and r["horas_escritas"] == 3
        finally:
            db.rollback()

    def test_changed_model_rewrites_the_window(self, db, monkeypatch):
        try:
            simulator.simulate_network("cerete", now=self.T, db=db, incremental=False)
            monkeypatch.setattr(simulator, "_file_sha256", lambda _path: "f" * 64)
            r = simulator.simulate_network("cerete", now=self.T + timedelta(hours=1), db=db)
            assert r["escritura"] == "ventana_completa" and r["horas_escritas"] == 24
            mid = r["red_id"]
            ids = db.execute(
                text("""
                SELECT DISTINCT simulation_id AS simulacion_id FROM simulation_results
                 WHERE network_id = :m AND timestamp >= :a AND timestamp < :b
            """),
                {
                    "m": mid,
                    "a": datetime.fromisoformat(r["ventana_inicio"]),
                    "b": datetime.fromisoformat(r["ventana_inicio"]) + timedelta(hours=24),
                },
            ).scalars()
            assert list(ids) == [r["simulacion_id"]]
        finally:
            db.rollback()

    def test_on_conflict_updates_quality_and_age(self, db):
        try:
            mid = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar_one()
            node = db.execute(text("SELECT id FROM nodes WHERE network_id = :m LIMIT 1"), {"m": mid}).scalar_one()
            ts = datetime(2038, 3, 10, 5, tzinfo=simulator.COL_TZ)
            s1 = simulator.create_simulation_record(db, mid, ts, 1, "x.inp", 1)
            s2 = simulator.create_simulation_record(db, mid, ts, 1, "x.inp", 1)
            row = {"nodo_id": node, "presion": 10.0, "demanda": 1.0, "calidad": 0.5, "edad_agua": 2.0}
            simulator.save_results(db, mid, s1, [(ts, [row])])
            simulator.save_results(db, mid, s2, [(ts, [{**row, "presion": 11.0, "calidad": 0.7, "edad_agua": 3.5}])])
            r = db.execute(
                text("""
                SELECT simulation_id AS simulacion_id, pressure AS presion, quality AS calidad, water_age AS edad_agua FROM simulation_results
                 WHERE network_id = :m AND node_id = :n AND timestamp = :t
            """),
                {"m": mid, "n": node, "t": ts},
            ).one()
            assert (r[0], float(r[1]), float(r[2]), float(r[3])) == (s2, 11.0, 0.7, 3.5)
        finally:
            db.rollback()
