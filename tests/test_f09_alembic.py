"""
F9 — Alembic: versioned migrations of the schema.

- The base revision `0001_esquema_base` is identical to the legacy chain (sql/legacy/, from
  schema.sql to 027): schema, views, functions, triggers, indexes and seed data (schema
  comparison on temporary databases).
- The `init` decides by itself: empty database → upgrade head; database from before F9 without
  Alembic → (complete the chain if something was missing) stamp + upgrade head; versioned
  database → upgrade head. An unrecognizable database is not touched.
- Backups: the manifest carries `alembic_version`; a backup from before F9 is compatible and is
  stamped when restored.
- Removals: no docker-entrypoint-initdb.d mounts, no manual order in run-migrations.sh, sql/ in
  sql/legacy/ with a README; the new rule in the plan.

The test databases are created and deleted on the same DATABASE_URL server (the test user can
create databases, as in CI).
"""

import json
import os
import subprocess
import uuid
from pathlib import Path

import pytest
import yaml
from sqlalchemy import text
from sqlalchemy.engine import make_url

from api.core.connection import build_engine
from scripts import compare_schemas as cmp
from scripts import legacy_schema
from scripts import migrations as mig

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def temporary_database():
    """Creates empty databases on the test server and deletes them at the end."""
    url_admin = make_url(os.environ["DATABASE_URL"]).set(database="postgres").render_as_string(hide_password=False)
    created = []

    def create() -> str:
        name = f"aq_f09_{uuid.uuid4().hex[:10]}"
        url = cmp._create_database(url_admin, name)
        created.append(name)
        return url

    yield create
    for name in created:
        cmp._drop_database(url_admin, name)


def _photo(url: str) -> dict:
    engine = build_engine(url)
    with engine.connect() as conn:
        photo = cmp.snapshot(conn)
    engine.dispose()
    return photo


def _chain(url: str, until: int = len(legacy_schema.SQL_ORDER), with_log: bool = False) -> None:
    """Applies the legacy chain (up to file N) and, if asked, the record of the init from before F9."""
    engine = build_engine(url)
    for name in legacy_schema.SQL_ORDER[:until]:
        with engine.begin() as conn:
            legacy_schema._execute_file(conn, (legacy_schema.LEGACY_DIR / name).read_text(encoding="utf-8"))
    if with_log:
        with engine.begin() as conn:
            conn.execute(
                text("""
                CREATE TABLE migraciones_sql (archivo VARCHAR(120) PRIMARY KEY, sha256 CHAR(64) NOT NULL,
                    modo VARCHAR(20) NOT NULL, aplicada_en TIMESTAMPTZ NOT NULL DEFAULT NOW())
            """)
            )
            for name in legacy_schema.SQL_ORDER[:until]:
                conn.execute(
                    text("INSERT INTO migraciones_sql VALUES (:a, :h, 'ejecutada')"), {"a": name, "h": "0" * 64}
                )
    engine.dispose()


# ─────────────────────────── Base revision ──────────────────────────────────


class TestBaseRevision:
    def test_a_single_head_and_a_base_without_parent(self):
        from alembic.script import ScriptDirectory

        script = ScriptDirectory.from_config(mig.configuration("postgresql://x@localhost/x"))
        assert len(script.get_heads()) == 1
        base = script.get_revision(mig.REVISION_BASE)
        assert base.down_revision is None

    def test_head_identical_to_the_legacy_chain(self, temporary_database):
        """The F9 criterion: a new database with upgrade head is identical to the chain."""
        legacy, alembic = temporary_database(), temporary_database()
        _chain(legacy)
        # F10a: with revisions after the base, the legacy path is the init's one (stamp at the base and upgrade head)
        mig.stamp(legacy)
        mig.update(legacy)
        mig.update(alembic)
        a, b = _photo(legacy), _photo(alembic)
        assert cmp.differences(a, b) == []
        # The comparison does look at what matters (it does not compare two empty ones)
        names = {r[1] for r in a["relaciones"]}
        assert {"networks", "nodes", "visit_plan_links", "audit_rules", "mvt_nodes"} <= names
        assert any(f[1] == "trg_prevent_locked_change" for f in a["funciones"])
        assert any(t[2] == "trigger_generated_reports_immutable" for t in a["triggers"])
        for seed in ("public.roles", "public.audit_rules", "public.report_templates"):
            assert a["datos"][seed]["filas"], seed
        assert len(a["datos"]["public.roles"]["filas"]) == 4

    def test_the_comparison_detects_differences(self, temporary_database):
        legacy, alembic = temporary_database(), temporary_database()
        _chain(legacy)
        mig.stamp(legacy)
        mig.update(legacy)
        mig.update(alembic)
        engine = build_engine(alembic)
        with engine.begin() as conn:
            conn.execute(text("UPDATE audit_rules SET note = 'cambiada' WHERE code = 'P_MAX_EST'"))
            conn.execute(text("CREATE INDEX idx_prueba_f09 ON nodes (type)"))
        engine.dispose()
        diff = cmp.differences(_photo(legacy), _photo(alembic))
        assert any("audit_rules" in d for d in diff)
        assert any("idx_prueba_f09" in d for d in diff)

    def test_base_sql_without_metacommands_or_dump_version(self):
        sql = (ROOT / "alembic" / "sql" / "0001_esquema_base.sql").read_text(encoding="utf-8")
        assert not any(ln.startswith("\\") for ln in sql.splitlines())
        assert "Dumped by pg_dump version" not in sql
        assert sql.rstrip().endswith("RESET ALL;")
        assert "OWNER TO" not in sql and "GRANT SELECT ON public.mvt_nodos TO bmuser" in sql


# ─────────────────────────── init: the three paths ──────────────────────────


class TestInitDetects:
    def test_empty_database_upgrade_head(self, temporary_database):
        url = temporary_database()
        assert mig.migrate_schema(url) == "nueva"
        assert mig.current_version(build_engine(url)) == mig.revision_head()

    def test_complete_legacy_database_is_stamped(self, temporary_database):
        url, ref = temporary_database(), temporary_database()
        _chain(url)
        engine = build_engine(url)
        with engine.connect() as conn:
            assert legacy_schema.is_legacy_database(conn)
        assert mig.migrate_schema(url) == "estampada"
        assert mig.current_version(engine) == mig.revision_head()
        engine.dispose()
        mig.update(ref)
        assert cmp.differences(_photo(ref), _photo(url)) == []

    def test_incomplete_legacy_database_with_a_log_is_completed_and_stamped(self, temporary_database):
        """Installation with the earlier init that did not reach 026 and 027."""
        url, ref = temporary_database(), temporary_database()
        _chain(url, until=len(legacy_schema.SQL_ORDER) - 2, with_log=True)
        assert mig.migrate_schema(url) == "estampada"
        engine = build_engine(url)
        with engine.connect() as conn:
            registered_items = set(legacy_schema.registered_files(conn))
        engine.dispose()
        assert set(legacy_schema.SQL_ORDER) <= registered_items
        mig.update(ref)
        # Same as a new database (migraciones_sql stays as a historical record, out of the comparison)
        assert cmp.differences(_photo(ref), _photo(url)) == []

    def test_database_with_the_postgis_image_extensions(self, temporary_database):
        """The postgis/postgis image creates in its initdb postgis, postgis_topology (and its schema),
        fuzzystrmatch and the TIGER geocoder in the compose database: the base revision must not fail
        because of that (check with new volumes).
        """
        legacy, alembic = temporary_database(), temporary_database()
        for url in (legacy, alembic):
            engine = build_engine(url)
            with engine.begin() as conn:
                for ext in ("postgis", "postgis_topology", "fuzzystrmatch", "postgis_tiger_geocoder"):
                    available = conn.execute(
                        text("SELECT 1 FROM pg_available_extensions WHERE name = :n"), {"n": ext}
                    ).scalar()
                    if available:
                        conn.execute(text(f'CREATE EXTENSION IF NOT EXISTS "{ext}"'))
            engine.dispose()
        _chain(legacy)
        mig.stamp(legacy)  # F10a: path of the init for the legacy database
        mig.update(legacy)
        assert mig.migrate_schema(alembic) == "nueva"
        assert cmp.differences(_photo(legacy), _photo(alembic)) == []

    def test_versioned_database_upgrade_head(self, temporary_database):
        url = temporary_database()
        mig.update(url)
        assert mig.migrate_schema(url) == "versionada"

    def test_unrecognizable_database_is_not_touched(self, temporary_database):
        url = temporary_database()
        _chain(url, until=5)  # half a schema and no record
        with pytest.raises(mig.UnrecognizedDatabase, match="alembic stamp 0001_esquema_base"):
            mig.migrate_schema(url)
        assert mig.current_version(build_engine(url)) is None

    def test_init_uses_alembic(self):
        source = (ROOT / "src" / "scripts" / "initialize_platform.py").read_text(encoding="utf-8")
        assert "migrate_schema" in source and "SQL_ORDER" not in source and "migraciones_sql (" not in source


# ─────────────────────────── Respaldos (F7) ─────────────────────────────────


class TestBackups:
    def _compat(self, tmp_path, manifest: dict):
        path = tmp_path / "manifiesto.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        r = subprocess.run(
            ["python3", str(ROOT / "src" / "scripts" / "backup_compat.py"), str(path), str(ROOT)],
            capture_output=True,
            text=True,
            check=True,
        )
        missing, kind = r.stdout.split("\n")[:2]
        return missing.split(), kind

    def test_backup_before_f9_is_compatible(self, tmp_path):
        assert self._compat(tmp_path, {"migraciones": legacy_schema.SQL_ORDER}) == ([], "legado")

    def test_backup_with_known_and_unknown_alembic(self, tmp_path):
        assert self._compat(tmp_path, {"alembic_version": mig.REVISION_BASE, "migraciones": []}) == ([], "alembic")
        missing, _ = self._compat(tmp_path, {"alembic_version": "9999_futura", "migraciones": ["999_x.sql"]})
        assert missing == ["alembic:9999_futura", "999_x.sql"]

    def test_restore_uses_the_check(self):
        restore = (ROOT / "scripts" / "restore.sh").read_text(encoding="utf-8")
        assert "backup_compat.py" in restore and "estampará la base restaurada" in restore
        assert '"$RAIZ_REPO/sql"' not in restore

    def test_restoring_a_database_before_f9_ends_at_head(self, temporary_database):
        """pg_dump of a database from before F9 → new database → init: it stamps and reaches head."""
        if subprocess.run(["which", "pg_dump"], capture_output=True).returncode != 0:
            pytest.skip("sin pg_dump/pg_restore en el entorno de pruebas")
        source, destination = temporary_database(), temporary_database()
        _chain(source, with_log=True)
        dump = subprocess.run(
            ["pg_dump", "-Fc", "--no-owner", "--no-privileges", "-d", source], capture_output=True, check=True
        ).stdout
        subprocess.run(
            ["pg_restore", "--no-owner", "--no-privileges", "--single-transaction", "-d", destination],
            input=dump,
            capture_output=True,
            check=True,
        )
        assert mig.migrate_schema(destination) == "estampada"
        assert mig.current_version(build_engine(destination)) == mig.revision_head()


# ─────────────────────────── Removals and rules ─────────────────────────────


class TestRemovalsAndRules:
    def test_without_initdb_in_the_compose_files(self):
        for file in ("docker-compose.yml", "docker-compose.prod.yml"):
            data = yaml.safe_load((ROOT / file).read_text(encoding="utf-8"))
            for vol in data["services"]["postgres"].get("volumes", []):
                assert "docker-entrypoint-initdb.d" not in str(vol), (file, vol)

    def test_development_compose_migrates_before_the_api(self):
        data = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
        assert data["services"]["migraciones"]["command"] == ["python", "-m", "scripts.migrations", "migrar"]
        assert data["services"]["app"]["depends_on"]["migraciones"]["condition"] == "service_completed_successfully"

    def test_run_migrations_without_manual_order(self):
        script = (ROOT / "scripts" / "run-migrations.sh").read_text(encoding="utf-8")
        assert ".sql" not in script.split("set -euo pipefail", 1)[1]
        assert "scripts.initialize_platform --solo-esquema" in script

    def test_sql_in_legacy_with_a_readme_and_nothing_loose(self):
        assert not list((ROOT / "sql").glob("*.sql"))
        assert (ROOT / "sql" / "legacy" / "README.md").exists()
        legacy_items = {p.name for p in (ROOT / "sql" / "legacy").glob("*.sql")}
        outside = {"006_fix_nodos_scope_por_municipio.sql", "010_bi_materialized_views.sql", "011_bi_readonly_user.sql"}
        # Frozen: no new file (new migrations go in alembic/versions)
        assert legacy_items == set(legacy_schema.SQL_ORDER) | outside

    def test_images_carry_alembic(self):
        for file in ("Dockerfile", "Dockerfile.prod"):
            df = (ROOT / file).read_text(encoding="utf-8")
            assert "COPY alembic.ini ./" in df and "COPY alembic/ ./alembic/" in df, file
        # F26: range in the source file and exact version with hash in the image lock
        assert any(ln.startswith("alembic") for ln in (ROOT / "requirements-core.txt").read_text().splitlines())
        assert any(ln.startswith("alembic==") for ln in (ROOT / "requirements-api.lock").read_text().splitlines())

    def test_ci_compares_schemas(self):
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        assert "python -m scripts.compare_schemas" in ci

    def test_rule_in_the_plan(self):
        plan = (ROOT / "docs" / "proximos-pasos" / "PLAN_MAESTRO.md").read_text(encoding="utf-8")
        assert "Toda migración del esquema se hace con Alembic" in plan
        assert "python -m scripts.migrations" in plan
