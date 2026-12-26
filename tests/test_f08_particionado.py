"""
F8 — Particionado mensual y simulación incremental.

- La revisión ``0005_particionado_mensual`` convierte ``resultados_simulacion``,
  ``telemetria_raw`` y ``mediciones_campo`` en tablas particionadas por mes
  **con sus datos**: mismas filas, mismos ids, misma secuencia, mismas vistas,
  comentarios y claves foráneas; sin la restricción única duplicada; BRIN en
  la telemetría. Se prueba sobre una base en 0004 con datos y sobre la
  restauración de un respaldo (``pg_dump``) anterior a F8.
- Sin extensiones: funciona igual en un servidor propio, RDS y Azure.
- Mantenimiento: particiones futuras, filas de la partición por defecto
  movidas a su mes, retención configurable (0 = sin límite).
- Poda de particiones en las consultas de series, con un volumen **sintético
  generado solo dentro del test** (se revierte; nunca toca datos reales).
- Simulación incremental: la corrida horaria escribe solo la hora nueva (24
  veces menos filas); si el modelo cambia se reescribe la ventana, y el
  ``ON CONFLICT`` actualiza también ``calidad`` y ``edad_agua``.

Las bases temporales se crean y borran en el servidor de DATABASE_URL.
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
from api.core.conexion import crear_engine
from api.services import particionado
from epanet import simulator
from scripts import comparar_esquemas as cmp
from scripts import migraciones as mig

RAIZ = Path(__file__).resolve().parent.parent
REVISION = RAIZ / "alembic" / "versions" / "0005_particionado_mensual.py"
ANTERIOR = "0004_reglas_hidrantes_y_avisos"
TABLAS = ("simulation_results", "telemetry_raw", "field_measurements")
TABLAS_ANTERIORES = ("resultados_simulacion", "telemetria_raw", "mediciones_campo")
COLUMNA = {"simulation_results": "timestamp", "telemetry_raw": "timestamp", "field_measurements": "measured_at"}


# ─── Bases temporales ────────────────────────────────────────────────────────


@pytest.fixture
def base_temporal():
    """Crea bases vacías en el servidor de pruebas y las borra al terminar."""
    url_admin = make_url(os.environ["DATABASE_URL"]).set(database="postgres").render_as_string(hide_password=False)
    creadas: list[str] = []

    def crear() -> str:
        nombre = f"aq_f08_{uuid.uuid4().hex[:10]}"
        url = cmp._crear_base(url_admin, nombre)
        creadas.append(nombre)
        return url

    yield crear
    for nombre in creadas:
        cmp._borrar_base(url_admin, nombre)


# Datos sintéticos de prueba (no son datos reales): varios meses, un dato viejo
# y uno futuro, para que la migración cree particiones dispersas.
DATOS_PREVIOS = """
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


def _ejecutar(url: str, sql: str) -> None:
    engine = crear_engine(url)
    with engine.begin() as conn:
        for s in [x.strip() for x in sql.split(";\n") if x.strip()]:
            conn.execute(text(s))
    engine.dispose()


# Columnas que añaden revisiones posteriores a F8 (F11: versión del modelo); no forman
# parte de la huella de los datos convertidos.
COLUMNAS_POSTERIORES = frozenset({"modelo_version_id", "model_version_id"})
VISTAS = {
    "vista_ultimos_resultados": "latest_results_view",
    "vista_nodos_criticos": "critical_nodes_view",
    "vista_resumen_municipio": "network_summary_view",
}


def _foto(url: str) -> dict:
    """Huella del contenido de las tablas, sus secuencias y la salida de las vistas.

    E0i2 cambió los nombres: la huella usa los valores en su orden, así que es la misma antes y después.
    """
    engine = crear_engine(url)
    foto: dict = {}
    with engine.connect() as conn:

        def vigente(anterior: str, actual: str) -> str:
            return anterior if conn.execute(text("SELECT to_regclass(:v)"), {"v": anterior}).scalar() else actual

        for t, anterior in zip(TABLAS, TABLAS_ANTERIORES, strict=True):
            tabla = vigente(anterior, t)
            columnas = list(
                conn.execute(
                    text("""
                    SELECT column_name FROM information_schema.columns
                     WHERE table_schema = 'public' AND table_name = :t ORDER BY ordinal_position
                """),
                    {"t": tabla},
                ).scalars()
            )
            propias = ", ".join(f"x.{c}" for c in columnas if c not in COLUMNAS_POSTERIORES)
            foto[t] = conn.execute(
                text(
                    f"SELECT COUNT(*), MAX(id), md5(string_agg(ROW({propias})::text, '|' ORDER BY x.id)) "  # noqa: S608
                    f"FROM {tabla} x"
                )
            ).one()
            # Las columnas añadidas por revisiones posteriores nacen vacías en los datos anteriores
            for c in COLUMNAS_POSTERIORES & set(columnas):
                assert conn.execute(text(f"SELECT COUNT({c}) FROM {tabla}")).scalar() == 0, (t, c)  # noqa: S608
            foto[t + "_seq"] = conn.execute(text(f"SELECT last_value FROM {tabla}_id_seq")).scalar()  # noqa: S608
        for v, actual in VISTAS.items():
            foto[v] = conn.execute(
                text(f"SELECT md5(string_agg(x::text, '|' ORDER BY x::text)) FROM {vigente(v, actual)} x")  # noqa: S608
            ).scalar()
        foto["comentario_tabla"] = conn.execute(
            text("SELECT obj_description(CAST(:t AS regclass), 'pg_class')"),
            {"t": vigente("telemetria_raw", "telemetry_raw")},
        ).scalar()
        foto["comentario_columna"] = conn.execute(
            text("SELECT col_description(CAST(:t AS regclass), 4)"),
            {"t": vigente("mediciones_campo", "field_measurements")},
        ).scalar()
    engine.dispose()
    return foto


@pytest.fixture
def base_previa_con_datos(base_temporal):
    """Base en la revisión anterior a F8 con datos sintéticos de prueba."""
    url = base_temporal()
    command.upgrade(mig.configuracion(url), ANTERIOR)
    _ejecutar(url, DATOS_PREVIOS)
    return url


def _particiones(conn, tabla: str) -> list[str]:
    return list(
        conn.execute(
            text("""
            SELECT c.relname FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid
             WHERE i.inhparent = CAST(:t AS regclass) ORDER BY 1
        """),
            {"t": tabla},
        ).scalars()
    )


class TestMigracionConDatos:
    def test_convierte_y_conserva_todo(self, base_previa_con_datos):
        url = base_previa_con_datos
        antes = _foto(url)
        assert antes["simulation_results"][0] > 0 and antes["field_measurements"][0] == 31

        command.upgrade(mig.configuracion(url), "head")
        despues = _foto(url)
        assert despues == antes, "la conversión cambió filas, ids, secuencias, vistas o comentarios"

        engine = crear_engine(url)
        with engine.connect() as conn:
            for t in TABLAS:
                relkind = conn.execute(text("SELECT relkind FROM pg_class WHERE oid = CAST(:t AS regclass)"), {"t": t})
                assert relkind.scalar() == "p", f"{t} no quedó particionada"
                assert (
                    conn.execute(text("SELECT public.aq_partition_column(CAST(:t AS regclass))"), {"t": t}).scalar()
                    == COLUMNA[t]
                )
                assert t + "_pdefault" in _particiones(conn, t)
                assert conn.execute(text(f"SELECT COUNT(*) FROM ONLY {t}_pdefault")).scalar() == 0  # noqa: S608
                assert conn.execute(text("SELECT to_regclass(:t)"), {"t": t + "_previa_f8"}).scalar() is None
            partes = _particiones(conn, "simulation_results")
            for mes in ("201903", "202606", "202607", "202608", "203101"):
                assert f"simulation_results_p{mes}" in partes
            # Cada fila quedó en la partición de su mes
            mal_ubicadas = conn.execute(
                text("""
                SELECT COUNT(*) FROM simulation_results
                 WHERE tableoid::regclass::text <> 'simulation_results_p' || to_char(timestamp AT TIME ZONE 'UTC', 'YYYYMM')
            """)
            ).scalar()
            assert mal_ubicadas == 0

            # Restricción única duplicada (F10b) eliminada; la que usa ON CONFLICT sigue
            unicas = conn.execute(
                text("""
                SELECT conname FROM pg_constraint
                 WHERE conrelid = 'simulation_results'::regclass AND contype = 'u'
            """)
            ).scalars()
            assert list(unicas) == ["uq_simulation_results_red_node_ts"]
            indices = set(
                conn.execute(text("SELECT indexname FROM pg_indexes WHERE tablename = 'telemetry_raw'")).scalars()
            )
            assert "idx_telemetry_raw_ts_brin" in indices and "idx_telemetry_raw_ts" not in indices
            metodo = conn.execute(
                text("""
                SELECT am.amname FROM pg_class c JOIN pg_am am ON am.oid = c.relam WHERE c.relname = 'idx_telemetry_raw_ts_brin'
            """)
            ).scalar()
            assert metodo == "brin"
            foraneas = set(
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
            } <= foraneas
            assert (
                conn.execute(text("SELECT pg_get_serial_sequence('simulation_results', 'id')")).scalar()
                == "public.simulation_results_id_seq"
            )

        with engine.begin() as conn:
            # Un id nuevo sigue la secuencia (ningún id se repite) y cae en su partición
            nuevo = conn.execute(
                text("""
                INSERT INTO simulation_results (network_id, node_id, timestamp, pressure)
                VALUES (901, 'N3', '2026-07-10 05:00+00', 9.9) RETURNING id, tableoid::regclass::text
            """)
            ).one()
            assert nuevo[0] > antes["simulation_results"][1] and nuevo[1] == "simulation_results_p202607"
            # ON CONFLICT sobre la única de la tabla particionada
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
            # Único parcial de los data-logger, ahora sobre la tabla particionada
            conn.execute(
                text("""
                INSERT INTO field_measurements (network_id, node_id, measured_at, pressure_mwc, capture_type, instrument_code)
                SELECT network_id, node_id, measured_at, 1, capture_type, instrument_code
                  FROM field_measurements WHERE capture_type = 'datalogger_csv' LIMIT 1
            """)
            )
        engine.dispose()

    def test_base_vacia_queda_igual_que_la_actualizada(self, base_temporal):
        """Base nueva con upgrade head: particiones del mes anterior a tres meses adelante y la de defecto."""
        url = base_temporal()
        command.upgrade(mig.configuracion(url), "head")
        engine = crear_engine(url)
        with engine.connect() as conn:
            hoy = conn.execute(text("SELECT (now() AT TIME ZONE 'UTC')::date")).scalar()
            esperadas = {
                f"simulation_results_p{m:%Y%m}"
                for m in [particionado._sumar_meses(hoy.replace(day=1), n) for n in range(-1, 4)]
            } | {"simulation_results_pdefault"}
            assert set(_particiones(conn, "simulation_results")) == esperadas
        engine.dispose()

    @pytest.mark.skipif(shutil.which("pg_dump") is None, reason="sin pg_dump/pg_restore en el entorno de pruebas")
    def test_restauracion_de_respaldo_anterior_a_f8(self, base_previa_con_datos, base_temporal):
        """pg_dump de una base en 0004 con datos → base nueva → init (Alembic): llega a head sin perder nada."""
        origen = base_previa_con_datos
        antes = _foto(origen)
        volcado = subprocess.run(
            ["pg_dump", "-Fc", "--no-owner", "--no-privileges", "-d", origen], capture_output=True, check=True
        ).stdout
        destino = base_temporal()
        subprocess.run(
            ["pg_restore", "--no-owner", "--no-privileges", "--single-transaction", "-d", destino],
            input=volcado,
            capture_output=True,
            check=True,
        )
        assert mig.migrar_esquema(destino) == "versionada"
        assert mig.version_actual(crear_engine(destino)) == mig.revision_head()
        assert _foto(destino) == antes
        engine = crear_engine(destino)
        with engine.connect() as conn:
            assert (
                conn.execute(text("SELECT relkind FROM pg_class WHERE relname = 'field_measurements'")).scalar() == "p"
            )
        engine.dispose()

    @pytest.mark.skipif(shutil.which("pg_dump") is None, reason="sin pg_dump/pg_restore en el entorno de pruebas")
    def test_respaldo_de_f8_se_restaura_con_sus_particiones(self, base_previa_con_datos, base_temporal):
        """Un respaldo hecho después de F8 restaura las tablas particionadas tal cual."""
        origen = base_previa_con_datos
        command.upgrade(mig.configuracion(origen), "head")
        antes = _foto(origen)
        volcado = subprocess.run(
            ["pg_dump", "-Fc", "--no-owner", "--no-privileges", "-d", origen], capture_output=True, check=True
        ).stdout
        destino = base_temporal()
        subprocess.run(
            ["pg_restore", "--no-owner", "--no-privileges", "--single-transaction", "-d", destino],
            input=volcado,
            capture_output=True,
            check=True,
        )
        assert mig.migrar_esquema(destino) == "versionada"
        assert _foto(destino) == antes
        engine = crear_engine(destino)
        with engine.connect() as conn:
            assert "simulation_results_p202607" in _particiones(conn, "simulation_results")
        engine.dispose()


class TestPortabilidad:
    def test_sin_extensiones_ni_servicios_exclusivos(self):
        """Particionado nativo y PL/pgSQL: nada que RDS o Azure Flexible Server no ofrezcan."""
        fuente = REVISION.read_text(encoding="utf-8")
        codigo = re.sub(r'"""[\s\S]*?"""', "", fuente, count=1)  # sin el docstring
        for prohibido in ("CREATE EXTENSION", "pg_partman", "pg_cron", "timescaledb"):
            assert prohibido.lower() not in codigo.lower(), prohibido
        assert "PARTITION BY RANGE" in fuente and "LANGUAGE plpgsql" in fuente

    def test_revision_solo_avanza(self):
        fuente = REVISION.read_text(encoding="utf-8")
        assert 'down_revision = "0004_reglas_hidrantes_y_avisos"' in fuente
        assert "NotImplementedError" in fuente
        # Las revisiones posteriores (F27: 0006, 0007) cuelgan de esta
        assert mig.revision_head()[:4] >= "0005"


# ─── Mantenimiento (sobre la base de pruebas, cada test se revierte) ─────────


class TestMantenimiento:
    def test_meses_a_asegurar_cruza_el_anio(self):
        assert particionado.meses_a_asegurar(date(2026, 11, 20), 3) == [
            date(2026, 11, 1),
            date(2026, 12, 1),
            date(2027, 1, 1),
            date(2027, 2, 1),
        ]
        with pytest.raises(ValueError):
            particionado.meses_a_asegurar(date(2026, 1, 1), -1)

    def test_asegura_particiones_futuras_idempotente(self, db):
        try:
            creadas = particionado.asegurar_particiones(db, 2, hoy=date(2040, 11, 3))
            assert creadas["simulation_results"] == [
                "simulation_results_p204011",
                "simulation_results_p204012",
                "simulation_results_p204101",
            ]
            assert creadas["field_measurements"][0] == "field_measurements_p204011"
            otra_vez = particionado.asegurar_particiones(db, 2, hoy=date(2040, 11, 3))
            assert all(v == [] for v in otra_vez.values())
            limites = db.execute(
                text("SELECT pg_get_expr(relpartbound, oid) FROM pg_class WHERE relname = 'telemetry_raw_p204012'")
            ).scalar()
            assert "2040-12-01" in limites and "2041-01-01" in limites
        finally:
            db.rollback()

    def test_filas_de_la_particion_por_defecto_pasan_a_su_mes(self, db):
        try:
            # Otras pruebas (p. ej. test_fase7) pueden dejar filas confirmadas en la de defecto
            previas = db.execute(text("SELECT COUNT(*) FROM ONLY telemetry_raw_pdefault")).scalar()
            db.execute(
                text("""
                INSERT INTO telemetry_raw (network_id, node_id, timestamp, sensor_type, value)
                VALUES (1, 'X', '2041-05-10 12:00+00', 'presion', 1), (1, 'X', '2041-06-10 12:00+00', 'presion', 2)
            """)
            )
            assert db.execute(text("SELECT COUNT(*) FROM ONLY telemetry_raw_pdefault")).scalar() == previas + 2
            particionado.asegurar_particiones(db, 0, hoy=date(2041, 5, 1), tablas=("telemetry_raw",))
            ubicacion = dict(
                db.execute(
                    text("""
                    SELECT value::int AS valor, tableoid::regclass::text FROM telemetry_raw WHERE timestamp >= '2041-01-01'
                """)
                ).all()
            )
            assert ubicacion == {1: "telemetry_raw_p204105", 2: "telemetry_raw_pdefault"}
            assert particionado.estado(db)["telemetry_raw"]["filas_en_defecto"] >= 1
        finally:
            db.rollback()

    def test_retencion_borra_particiones_viejas_y_respeta_sin_limite(self, db):
        try:
            for mes in ("2001-01-01", "2001-02-01"):
                db.execute(
                    text("SELECT public.aq_ensure_month_partition(:t, CAST(:m AS date))"),
                    {"t": "telemetry_raw", "m": mes},
                )
                db.execute(
                    text("SELECT public.aq_ensure_month_partition(:t, CAST(:m AS date))"),
                    {"t": "field_measurements", "m": mes},
                )
            db.execute(
                text("""
                INSERT INTO telemetry_raw (network_id, node_id, timestamp, sensor_type, value)
                VALUES (1, 'X', '2001-01-15 00:00+00', 'presion', 1), (1, 'X', '2000-06-15 00:00+00', 'presion', 1)
            """)
            )
            borradas = particionado.aplicar_retencion(db, {"telemetry_raw": 1, "field_measurements": 0})
            assert borradas["field_measurements"] == 0
            assert borradas["telemetry_raw"] >= 2
            assert db.execute(text("SELECT to_regclass('telemetry_raw_p200101')")).scalar() is None
            assert db.execute(text("SELECT to_regclass('field_measurements_p200101')")).scalar() is not None
            # La fila vieja que estaba en la partición por defecto también se fue
            assert db.execute(text("SELECT COUNT(*) FROM telemetry_raw WHERE timestamp < '2002-01-01'")).scalar() == 0
            # Nunca se borran el mes en curso ni el anterior con retención 1
            hoy = date.today().replace(day=1)
            for m in (hoy, particionado._sumar_meses(hoy, -1)):
                nombre = f"telemetry_raw_p{m:%Y%m}"
                db.execute(text("SELECT public.aq_ensure_month_partition('telemetry_raw', :m)"), {"m": m})
                particionado.aplicar_retencion(db, {"telemetry_raw": 1})
                assert db.execute(text("SELECT to_regclass(:n)"), {"n": nombre}).scalar() is not None
        finally:
            db.rollback()

    def test_retencion_rechaza_valores_invalidos(self, db):
        with pytest.raises(ValueError):
            particionado.aplicar_retencion(db, {"nodes": 1})
        try:
            with pytest.raises(Exception, match="al menos 1 mes"):
                db.execute(text("SELECT public.aq_retain_partitions('telemetry_raw', 0)"))
        finally:
            db.rollback()

    def test_configuracion_por_defecto(self):
        from core.config import Settings

        s = Settings(database_url="postgresql://x/y")
        assert s.particiones_meses_adelante == 3
        assert s.retencion_resultados_simulacion_meses == 0  # sin límite: no se borra la historia
        assert s.retencion_mediciones_campo_meses == 0  # las lecturas de campo son evidencia
        assert s.retencion_telemetria_raw_meses == 1

    def test_tarea_diaria_registrada(self):
        from core.celery_app import LIMITES, TASK_ROUTES, celery_app

        nombre = "api.tasks.particiones_tasks.mantener_particiones"
        assert nombre in LIMITES
        assert TASK_ROUTES["api.tasks.particiones_tasks.*"] == {"queue": "general"}
        assert any(e["task"] == nombre for e in celery_app.conf.beat_schedule.values())

    def test_tarea_y_mantener_en_la_base(self, db):
        try:
            r = particionado.mantener(db, meses_adelante=1)
            assert set(r["estado"]) == set(TABLAS)
            for t in TABLAS:
                assert r["estado"][t]["particiones"] >= 2
        finally:
            db.rollback()


# ─── Poda de particiones con volumen sintético (solo dentro del test) ────────


def _plan(db, sql: str, params: dict) -> list[str]:
    return [r[0] for r in db.execute(text("EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF) " + sql), params)]


def _relaciones(plan: list[str], tabla: str) -> set[str]:
    return {m for linea in plan for m in re.findall(rf" on ({tabla}_p\w+)", linea)}


class TestPodaConVolumenSintetico:
    @pytest.fixture
    def volumen(self, db):
        """~200 000 resultados sintéticos en 6 meses de 2039 en una red de prueba; todo se revierte."""
        red = db.execute(
            text(
                "INSERT INTO networks (code, name, is_active) VALUES ('f08_volumen', 'F8 volumen', FALSE) RETURNING id"
            )
        ).scalar_one()
        db.execute(
            text(
                "INSERT INTO nodes (id, network_id, type) SELECT 'V' || g, :r, 'junction' FROM generate_series(1, 48) g"
            ),
            {"r": red},
        )
        for t in TABLAS:
            for m in range(1, 7):
                db.execute(text("SELECT public.aq_ensure_month_partition(:t, :m)"), {"t": t, "m": date(2039, m, 1)})
        db.execute(
            text("""
            INSERT INTO simulation_results (network_id, node_id, timestamp, pressure, demand)
            SELECT :r, 'V' || n, h, 20 + n % 7, 0.1
              FROM generate_series('2039-01-01 00:00+00'::timestamptz, '2039-06-30 23:00+00', '1 hour') h,
                   generate_series(1, 48) n
        """),
            {"r": red},
        )
        db.execute(
            text("""
            INSERT INTO telemetry_raw (network_id, node_id, timestamp, sensor_type, value)
            SELECT :r, 'V' || (g % 48 + 1), '2039-01-01 00:00+00'::timestamptz + g * INTERVAL '5 minutes', 'presion', 30
              FROM generate_series(0, 50000) g
        """),
            {"r": red},
        )
        db.execute(text("ANALYZE simulation_results"))
        db.execute(text("ANALYZE telemetry_raw"))
        try:
            yield red
        finally:
            db.rollback()

    def test_volumen_generado(self, db, volumen):
        n = db.execute(text("SELECT COUNT(*) FROM simulation_results WHERE network_id = :r"), {"r": volumen})
        assert n.scalar() == 181 * 24 * 48

    def test_serie_de_un_nodo_lee_una_particion(self, db, volumen):
        hasta = datetime.fromisoformat("2039-03-15T12:00:00+00:00")
        plan = _plan(
            db,
            """SELECT timestamp, pressure AS presion FROM simulation_results
                WHERE network_id = :m AND node_id = :n AND timestamp > :d AND timestamp <= :h ORDER BY timestamp""",
            {"m": volumen, "n": "V7", "d": hasta - timedelta(hours=24), "h": hasta},
        )
        assert _relaciones(plan, "simulation_results") == {"simulation_results_p203903"}

    def test_ventana_de_alertas_que_cruza_el_mes_lee_dos(self, db, volumen):
        desde = datetime.fromisoformat("2039-04-30T18:00:00+00:00")
        plan = _plan(
            db,
            """SELECT r.node_id AS nodo_id, MIN(r.pressure) FROM simulation_results r
                 JOIN nodes n ON n.network_id = r.network_id AND n.id = r.node_id
                WHERE r.network_id = :m AND r.timestamp >= :d AND r.timestamp < :h GROUP BY r.node_id""",
            {"m": volumen, "d": desde, "h": desde + timedelta(hours=24)},
        )
        assert _relaciones(plan, "simulation_results") == {
            "simulation_results_p203904",
            "simulation_results_p203905",
        }

    def test_serie_del_servicio_lee_solo_el_mes(self, db, volumen):
        """`red_hidraulica.serie_nodo` consulta con el rango fijo: poda en el plan."""
        from api.services import red_hidraulica

        r = red_hidraulica.serie_nodo(db, volumen, "V3", 24)
        assert len(r["puntos"]) == 24
        assert r["puntos"][-1]["timestamp"].startswith("2039-06-30T")

    def test_telemetria_por_rango_poda_y_usa_brin(self, db, volumen):
        hasta = datetime.fromisoformat("2039-02-10T00:00:00+00:00")
        plan = _plan(
            db,
            """SELECT node_id AS nodo_id, AVG(value) FROM telemetry_raw
                WHERE timestamp >= :d AND timestamp < :h AND data_quality = 'valido' GROUP BY node_id""",
            {"d": hasta - timedelta(minutes=10), "h": hasta},
        )
        assert _relaciones(plan, "telemetry_raw") == {"telemetry_raw_p203902"}

    def test_consulta_con_now_poda_al_ejecutar(self, db, volumen):
        """La agregación de telemetría usa NOW(): la poda se hace al iniciar la ejecución."""
        plan = _plan(
            db,
            "SELECT COUNT(*) FROM telemetry_raw WHERE timestamp > NOW() - INTERVAL '10 minutes'",
            {},
        )
        assert any("Subplans Removed" in linea for linea in plan)
        # Los meses ya terminados se descartan; quedan el actual, los futuros y la de defecto
        mes_actual = db.execute(text("SELECT to_char(now() AT TIME ZONE 'UTC', 'YYYYMM')")).scalar()
        leidas = _relaciones(plan, "telemetry_raw") - {"telemetry_raw_pdefault"}
        assert leidas and all(r.removeprefix("telemetry_raw_p") >= mes_actual for r in leidas)


# ─── Simulación incremental ──────────────────────────────────────────────────


def _horas(n: int, desde: datetime) -> list[tuple[datetime, list[dict]]]:
    return [(desde + timedelta(hours=h), [{"nodo_id": "A"}]) for h in range(n)]


class TestHorasPorEscribir:
    BASE = datetime(2030, 1, 1, tzinfo=simulator.COL_TZ)

    def test_mismo_modelo_solo_horas_nuevas_y_huecos(self):
        horas = _horas(24, self.BASE)
        guardadas = {ts for ts, _ in horas[:23]} - {horas[5][0]}
        escribir, modo = simulator.horas_por_escribir(horas, guardadas, "abc", "abc")
        assert modo == "incremental"
        assert [ts for ts, _ in escribir] == [horas[5][0], horas[23][0]]

    @pytest.mark.parametrize(
        ("actual", "anterior", "incremental"), [("b", "a", True), ("a", None, True), ("a", "a", False)]
    )
    def test_ventana_completa(self, actual, anterior, incremental):
        horas = _horas(24, self.BASE)
        escribir, modo = simulator.horas_por_escribir(horas, {ts for ts, _ in horas}, actual, anterior, incremental)
        assert modo == "ventana_completa" and len(escribir) == 24


def _escritas(db) -> int:
    fila = db.execute(
        text("""
        SELECT COALESCE(SUM(n_tup_ins + n_tup_upd), 0) FROM pg_stat_xact_user_tables
         WHERE relname LIKE 'simulation\\_results\\_p%'
    """)
    ).scalar()
    return int(fila)


class TestSimulacionIncremental:
    # Hora fija lejos de los datos de la base de pruebas; todo se revierte.
    T = datetime(2038, 3, 10, 10, 30, tzinfo=simulator.COL_TZ)

    def test_corrida_horaria_escribe_24_veces_menos(self, db):
        try:
            mid = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar_one()
            nodos = db.execute(text("SELECT COUNT(*) FROM nodes WHERE network_id = :m"), {"m": mid}).scalar_one()
            primero = simulator.simulate_red("cerete", now=self.T, db=db, incremental=False)
            assert primero["escritura"] == "ventana_completa" and primero["registros"] == 24 * nodos

            antes = _escritas(db)
            horaria = simulator.simulate_red("cerete", now=self.T + timedelta(hours=1), db=db)
            escritas = _escritas(db) - antes
            assert horaria["escritura"] == "incremental" and horaria["horas_escritas"] == 1
            assert horaria["registros"] == nodos == escritas
            assert primero["registros"] / escritas == 24

            # La ventana sigue completa (24 h) para las alertas y la serie
            v = simulator.calcular_ventana(self.T + timedelta(hours=1))
            horas = simulator.horas_guardadas(db, mid, v["base"], v["base"] + timedelta(hours=24))
            assert len(horas) == 24

            # Misma hora otra vez: nada que escribir
            repetida = simulator.simulate_red("cerete", now=self.T + timedelta(hours=1), db=db)
            assert repetida["registros"] == 0 and repetida["horas_escritas"] == 0

            # El registro guarda la huella del modelo y el modo de escritura
            p = db.execute(
                text("SELECT parameters AS parametros FROM simulations WHERE id = :s"), {"s": horaria["simulacion_id"]}
            ).scalar_one()
            assert p["escritura"] == "incremental" and len(p["modelo_sha256"]) == 64
        finally:
            db.rollback()

    def test_hueco_del_beat_se_rellena(self, db):
        try:
            simulator.simulate_red("cerete", now=self.T, db=db, incremental=False)
            r = simulator.simulate_red("cerete", now=self.T + timedelta(hours=3), db=db)
            assert r["escritura"] == "incremental" and r["horas_escritas"] == 3
        finally:
            db.rollback()

    def test_modelo_cambiado_reescribe_la_ventana(self, db, monkeypatch):
        try:
            simulator.simulate_red("cerete", now=self.T, db=db, incremental=False)
            monkeypatch.setattr(simulator, "_sha256_archivo", lambda _ruta: "f" * 64)
            r = simulator.simulate_red("cerete", now=self.T + timedelta(hours=1), db=db)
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

    def test_on_conflict_actualiza_calidad_y_edad(self, db):
        try:
            mid = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar_one()
            nodo = db.execute(text("SELECT id FROM nodes WHERE network_id = :m LIMIT 1"), {"m": mid}).scalar_one()
            ts = datetime(2038, 3, 10, 5, tzinfo=simulator.COL_TZ)
            s1 = simulator.create_simulation_record(db, mid, ts, 1, "x.inp", 1)
            s2 = simulator.create_simulation_record(db, mid, ts, 1, "x.inp", 1)
            fila = {"nodo_id": nodo, "presion": 10.0, "demanda": 1.0, "calidad": 0.5, "edad_agua": 2.0}
            simulator.guardar_resultados(db, mid, s1, [(ts, [fila])])
            simulator.guardar_resultados(
                db, mid, s2, [(ts, [{**fila, "presion": 11.0, "calidad": 0.7, "edad_agua": 3.5}])]
            )
            r = db.execute(
                text("""
                SELECT simulation_id AS simulacion_id, pressure AS presion, quality AS calidad, water_age AS edad_agua FROM simulation_results
                 WHERE network_id = :m AND node_id = :n AND timestamp = :t
            """),
                {"m": mid, "n": nodo, "t": ts},
            ).one()
            assert (r[0], float(r[1]), float(r[2]), float(r[3])) == (s2, 11.0, 0.7, 3.5)
        finally:
            db.rollback()
