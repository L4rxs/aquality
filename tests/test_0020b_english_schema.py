# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0i2: the schema changes its names to English without touching a single row."""

from __future__ import annotations

import contextlib
import shutil
import subprocess
from datetime import date

import pytest
from sqlalchemy import text

from alembic import command
from api.core.connection import build_engine
from api.services import partitioning, signature
from scripts import backup
from scripts import compare_schemas as cmp
from scripts import migrations as mig
from tests.schema_names import english_row, migration

BEFORE = "0020a_flow_zones"
AFTER = "0020b_english_schema"
SIGNED = "SELECT * FROM {} WHERE id = 9401"

DATA = """
INSERT INTO redes (id, codigo, nombre, activo) VALUES (901, 'e0i2', 'Red E0i2', TRUE);
INSERT INTO nodos (id, red_id, tipo, geom) VALUES
    ('N1', 901, 'junction', ST_SetSRID(ST_MakePoint(-75.8, 8.88), 4326)),
    ('N2', 901, 'junction', ST_SetSRID(ST_MakePoint(-75.799, 8.881), 4326));
INSERT INTO tuberias (id, red_id, nodo_inicio, nodo_fin, tipo, geom) VALUES
    ('P1', 901, 'N1', 'N2', 'pipe', ST_SetSRID(ST_MakeLine(ST_MakePoint(-75.8, 8.88), ST_MakePoint(-75.799, 8.881)), 4326));
INSERT INTO resultados_simulacion (red_id, nodo_id, timestamp, presion) VALUES (901, 'N1', '2026-07-10 05:00+00', 9.9);
INSERT INTO usuarios (id, rol_id, username, email, hashed_password, activo)
    VALUES (9901, (SELECT id FROM roles WHERE nombre = 'admin'), 'e0i2', 'e0i2@prueba.invalid', 'x', TRUE);
INSERT INTO perfiles_profesionales (id, usuario_id, nombre_completo, profesion, matricula, matricula_expedida,
    consentimiento_en, finalidad_version) VALUES (9902, 9901, 'Firmante ficticio', 'Ingeniería civil',
    'PRUEBA-0001-FICT', '2020-01-01', NOW(), 'v1');
INSERT INTO reportes_generados (id, red_id, periodo_inicio, periodo_fin, ruta_archivo)
    VALUES (9301, 901, '2026-01-01', '2026-01-07', 'obj:reportes/e0i2.pdf');
INSERT INTO documentos_firmados (id, tipo, referencia_id, titulo, estado, huella_contenido, datos_render,
    pdf_base_ruta, pdf_base_sha256, firmante_id, perfil_id, firmante, declaracion, firma_tipo, huella_firma,
    pdf_firmado_ruta, pdf_firmado_sha256, firmado_en)
    VALUES (9401, 'reporte_regulatorio', 9301, 'Reporte E0i2', 'firmado', repeat('a', 64),
    '{"red_id": 901}', 'obj:reportes/e0i2.pdf', repeat('b', 64), 9901, 9902,
    '{"nombre": "Firmante ficticio", "profesion": "Ingeniería civil", "matricula": "PRUEBA-0001-FICT"}',
    'Declaro', 'electronica', repeat('c', 64), 'obj:documentos/e0i2.pdf', repeat('d', 64), NOW())
"""


@pytest.fixture
def new_database():
    from tests.test_f09_alembic import temporary_database

    maker = temporary_database.__wrapped__()
    yield next(maker)
    with contextlib.suppress(StopIteration):
        next(maker)


@pytest.fixture
def spanish_database(new_database):
    """Database at the revision before the rename, with a signed document."""
    url = new_database()
    command.upgrade(mig.configuration(url), BEFORE)
    engine = build_engine(url)
    with engine.begin() as conn:
        for statement in DATA.split(";\n"):
            conn.execute(text(statement))
    engine.dispose()
    return url


def _snapshot(url: str) -> dict:
    engine = build_engine(url)
    with engine.connect() as conn:
        found = cmp.snapshot(conn)
    engine.dispose()
    return found


def _contents(conn) -> dict[str, tuple]:
    """Rows and fingerprint of every table, under its English name; values in order, without names."""
    tables = conn.execute(
        text("""
        SELECT c.relname FROM pg_class c
         WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p') AND NOT c.relispartition
           AND c.relname NOT IN ('alembic_version', 'spatial_ref_sys', 'aq_schema_renames_0020b')
    """)
    ).scalars()
    english = migration().TABLES
    return {
        english.get(t, t): tuple(
            conn.execute(
                text(f"SELECT count(*), md5(string_agg(x::text, '|' ORDER BY x::text)) FROM {t} x")  # noqa: S608
            ).one()
        )
        for t in tables
    }


def test_rows_and_signatures_survive_both_ways(spanish_database):
    config = mig.configuration(spanish_database)
    engine = build_engine(spanish_database)
    schema = _snapshot(spanish_database)
    with engine.connect() as conn:
        rows = _contents(conn)
        signed = dict(conn.execute(text(SIGNED.format("documentos_firmados"))).mappings().one())
        file_nodes = conn.execute(text("SELECT pg_relation_filenode('nodos')")).scalar()
    assert rows["signed_documents"][0] == 1 and rows["nodes"][0] == 2

    command.upgrade(config, AFTER)
    with engine.connect() as conn:
        assert _contents(conn) == rows
        assert dict(conn.execute(text(SIGNED.format("signed_documents"))).mappings().one()) == english_row(signed)
        assert conn.execute(text("SELECT pg_relation_filenode('nodes')")).scalar() == file_nodes  # nothing copied
        found = signature.verify(conn, "c" * 64)
        assert found and found["is_valid"] and found["pdf_sha256"] == "d" * 64
    # A month created while in English also goes back to its old name
    with engine.begin() as conn:
        conn.execute(text("SELECT aq_ensure_month_partition('telemetry_raw', DATE '2043-01-01')"))

    command.downgrade(config, BEFORE)
    with engine.connect() as conn:
        assert _contents(conn) == rows
        assert dict(conn.execute(text(SIGNED.format("documentos_firmados"))).mappings().one()) == signed
        assert conn.execute(text("SELECT to_regclass('telemetria_raw_p204301')")).scalar() == "telemetria_raw_p204301"
        assert conn.execute(text("SELECT to_regclass('aq_schema_renames_0020b')")).scalar() is None
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE telemetria_raw_p204301"))
    engine.dispose()
    assert cmp.differences(schema, _snapshot(spanish_database)) == []


def test_every_trigger_finds_the_organization_of_the_parent_row(spanish_database):
    """R-ING-01: the triggers get table and column names as text, which RENAME does not change."""
    command.upgrade(mig.configuration(spanish_database), AFTER)
    engine = build_engine(spanish_database)
    with engine.begin() as conn:
        # Two organizations: with only one, the trigger would use it without looking at the parent
        conn.execute(text("INSERT INTO organizations (id, code, name) VALUES (2, 'otra', 'Otra')"))
        triggers = [
            (table, *arguments.split("|"))
            for table, arguments in conn.execute(
                text(r"""
                SELECT c.relname, replace(rtrim(encode(t.tgargs, 'escape'), '\000'), '\000', '|')
                  FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid JOIN pg_proc p ON p.oid = t.tgfoid
                 WHERE p.proname = 'aq_fill_organization' AND t.tgparentid = 0 AND t.tgnargs > 0
                """)
            )
        ]
        assert len(triggers) == 17
        # Only the link to the parent matters here
        for table, column in conn.execute(
            text("""
            SELECT c.relname, a.attname FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
             WHERE c.relname = ANY(:t) AND a.attnotnull AND a.attnum > 0 AND a.attname <> 'id' AND a.attidentity = ''
               AND c.relnamespace = 'public'::regnamespace
        """),
            {"t": list({t[0] for t in triggers} | {t[2] for t in triggers})},
        ).all():
            conn.execute(text(f"ALTER TABLE {table} ALTER COLUMN {column} DROP NOT NULL"))
        conn.execute(text("SET LOCAL session_replication_role = replica"))
        for parent in sorted({t[2] for t in triggers}):
            owner = "organization_id" if parent != "calibrations" and parent != "visit_plans" else "network_id"
            value = 2 if owner == "organization_id" else 77
            conn.execute(text(f"INSERT INTO {parent} (id, {owner}) VALUES (77, {value})"))  # noqa: S608
        conn.execute(text("SET LOCAL session_replication_role = origin"))
        for table, column, parent, _ in triggers:
            key = "" if table not in {"async_tasks"} else ", id"
            found = conn.execute(
                text(f"INSERT INTO {table} ({column}{key}) VALUES (77{key and ", 'e0i2'"}) RETURNING organization_id")  # noqa: S608
            ).scalar()
            assert found == 2, (table, column, parent)
    engine.dispose()


def test_partitions_tiles_and_row_security_work_in_english(spanish_database):
    command.upgrade(mig.configuration(spanish_database), AFTER)
    engine = build_engine(spanish_database)
    with engine.begin() as conn:
        created = partitioning.ensure_partitions(conn, 1, today=date(2042, 3, 5))
        assert created["telemetry_raw"] == ["telemetry_raw_p204203", "telemetry_raw_p204204"]
        # partitioning.status() needs 0025a_app_role: it is tested in test_f08 and test_e0c2
        made = "SELECT count(*) FROM pg_inherits WHERE inhparent = 'simulation_results'::regclass"
        assert conn.execute(text(made)).scalar() >= 3  # two months and the default one
        assert conn.execute(text("SELECT to_regclass('simulation_results_pdefault')")).scalar()

        # Tile functions: a tile with data, with the layer and attributes the map already uses (R-ING-03)
        for function, layer in (("mvt_network_nodes", b"nodos"), ("mvt_network_pipes", b"tuberias")):
            tile = bytes(
                conn.execute(
                    text(f"""
                    SELECT {function}(15, floor((-75.8 + 180) / 360 * 32768)::int,
                        floor((1 - ln(tan(radians(8.88)) + 1 / cos(radians(8.88))) / pi()) / 2 * 32768)::int,
                        json_build_object('red', 901))
                """)
                ).scalar()
            )
            assert layer in tile and b"red_id" in tile, function
        # Row level security reads the new session variables (R-ING-02)
        organization = conn.execute(text("SELECT organization_id FROM networks WHERE id = 901")).scalar()
        for setting, expected in ((str(organization), 1), ("999", 0)):
            conn.execute(
                text("SELECT set_config('role', 'aquality_rls', true), set_config('app.org_id', :o, true)"),
                {"o": setting},
            )
            assert conn.execute(text("SELECT count(*) FROM networks WHERE id = 901")).scalar() == expected
            conn.execute(text("SELECT set_config('role', 'none', true)"))
    engine.dispose()


@pytest.mark.skipif(shutil.which("pg_dump") is None, reason="sin pg_dump/pg_restore en el entorno de pruebas")
def test_a_backup_from_before_the_rename_still_restores(spanish_database, new_database, monkeypatch):
    """R-ING-05: what ``scripts/restore.sh`` does with a backup whose names are in Spanish."""
    old = build_engine(spanish_database)
    with old.connect() as conn:
        rows = _contents(conn)
    old.dispose()
    dump = subprocess.run(
        ["pg_dump", "-Fc", "--no-owner", "--no-privileges", "-d", spanish_database], capture_output=True, check=True
    ).stdout
    restored = new_database()
    subprocess.run(
        ["pg_restore", "--no-owner", "--no-privileges", "--single-transaction", "-d", restored],
        input=dump,
        capture_output=True,
        check=True,
    )
    assert mig.migrate_schema(restored) == "versionada"
    engine = build_engine(restored)
    with engine.begin() as conn:
        # Later revisions add tables of their own, 0027 six rules, 0028 three and 0029 three: without exactly those, every row is the same
        added = conn.begin_nested()
        conn.execute(text("ALTER TABLE water_balance DROP COLUMN nrw_source CASCADE"))  # 0029
        seeded = (
            *("CUSUM_K", "CUSUM_H", "CUSUM_H_RESIDUO", "MNF_VENTANA", "MNF_HORAS_MIN", "DESVIACION_TELEMETRIA_PCT"),
            *("RUGOSIDAD_FACTOR", "RUGOSIDAD_C_HW", "RUIDO_MANOMETRO"),
            *("IANC_TECNICO_CRITICO", "IANC_TECNICO_ELEVADO", "PERDIDAS_REALES_TECNICO"),
        )
        deleted = conn.execute(text("DELETE FROM audit_rules WHERE code = ANY(:codes)"), {"codes": list(seeded)})
        assert deleted.rowcount == len(seeded) == 12
        found = _contents(conn)
        added.rollback()
        assert {table: found.get(table) for table in rows} == rows
        # The replaced database was still in Spanish: no number it gave may be used again
        before = {"secuencias": {"public.auditoria_corridas_id_seq": 77, "public.reportes_generados_id_seq": 9500}}
        advanced = backup.advance_sequences(conn, before)
        assert advanced == {"public.audit_runs_id_seq": 77, "public.generated_reports_id_seq": 9500}
        assert conn.execute(text("SELECT nextval('audit_runs_id_seq')")).scalar() == 78
        # Signed documents are still among what the restore verifies
        assert [d["id"] for d in backup._signed_items(conn)] == [9401]
    engine.dispose()


def test_the_counts_of_an_old_manifest_find_their_table():
    assert backup.current_name("auditoria_corridas") == "audit_runs"
    assert backup.current_name("audit_runs") == "audit_runs"
    english = set(migration().TABLES.values())
    assert set(backup.COUNTED_TABLES) <= english
