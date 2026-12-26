# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
SQL chain from before Alembic (F9), frozen in `sql/legacy/`.

Until F9 the schema was created by applying the `sql/` files by hand in this order (the
production `init` service and the `docker-entrypoint-initdb.d` mounts of the development
compose file). Since F9 the only way is Alembic: the base revision `0001_esquema_base` is
the exact result of this chain.

This module is kept for three things, and nothing else:
- to take to the state of the base revision an old installation that does not have every
  file yet (`complete_legacy_database`), before stamping it;
- to recognize a database with the current schema but no Alembic (`is_legacy_database`);
- to build the reference database to compare schemas in CI and in the tests
  (`apply_chain`).

No new files are added here: every new migration is an Alembic revision (rule of section
1.1 of the plan).
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
LEGACY_DIR = ROOT / "sql" / "legacy"

# Historical order of the `init` and of the development compose file. Left out of the chain (and
# therefore of the current schema) since before F9:
# 006_fix_nodos_scope_por_municipio.sql (the composite key is already in schema),
# 010_bi_materialized_views.sql (earlier errors) and 011_bi_readonly_user.sql
# (it creates a role with a fixed password). See sql/legacy/README.md.
SQL_ORDER: list[str] = [
    "schema.sql",
    "013_usuarios_formal.sql",
    "003_calibracion_tables.sql",
    "004_escenarios_tables.sql",
    "005_balance_calidad_reportes.sql",
    "005_ensure_municipios_grafana.sql",
    "007_ia_stubs_tables.sql",
    "008_telemetria.sql",
    "009_tareas_async.sql",
    "010_reportes_inmutables.sql",
    "011_tiles_views.sql",
    "012_scada_control.sql",
    "014_compat_columnas_api.sql",
    "015_municipios_codigo_50.sql",
    "016_resultados_unique.sql",
    "017_tuberias_scope_por_municipio.sql",
    "018_calibracion_estado_solo_facturacion.sql",
    "019_calibracion_candidato_aprobacion.sql",
    "020_confianza_y_mediciones_campo.sql",
    "021_auditoria_proyectos.sql",
    "022_confirmar_reglas_auditoria.sql",
    "023_bitacora_accesos.sql",
    "024_tareas_rastreadas.sql",
    "025_ia_honesta_umbrales.sql",
    "026_calibracion_ui.sql",
    "027_planes_visita.sql",
]

LAST_LEGACY = SQL_ORDER[-1]

# Schema mark of the last legacy migration (027): without it, the database is not in the state of the base revision and
# cannot be stamped.
CURRENT_SCHEMA_MARKS = (
    "SELECT to_regclass('public.planes_visita_enlaces') IS NOT NULL",
    "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' "
    "AND table_name = 'mediciones_campo' AND column_name = 'plan_visita_id')",
)


def _execute_file(conn: Connection, content: str) -> None:
    """Full DDL of a file, through the driver cursor and with no parameters ('%' and ':' are literal)."""
    driver = conn.connection.driver_connection
    assert driver is not None, "conexión del driver no disponible"
    with driver.cursor() as cur:
        cur.execute(content)


def apply_chain(engine: Engine, folder: Path | None = None) -> None:
    """Applies the full chain on an empty database (reference database to compare)."""
    folder = folder or LEGACY_DIR
    for name in SQL_ORDER:
        with engine.begin() as conn:
            _execute_file(conn, (folder / name).read_text(encoding="utf-8"))


def has_schema(conn: Connection) -> bool:
    """Is there an Aquality schema (from before or after F9)?"""
    return bool(conn.execute(text("SELECT to_regclass('public.municipios') IS NOT NULL")).scalar())


def is_legacy_database(conn: Connection) -> bool:
    """Full current schema (up to 027) and no Alembic table."""
    if conn.execute(text("SELECT to_regclass('public.alembic_version') IS NOT NULL")).scalar():
        return False
    return has_schema(conn) and all(conn.execute(text(q)).scalar() for q in CURRENT_SCHEMA_MARKS)


def registered_files(conn: Connection) -> list[str]:
    """Legacy files recorded by the `init` from before F9 (`migraciones_sql`), if it exists."""
    if not conn.execute(text("SELECT to_regclass('public.migraciones_sql') IS NOT NULL")).scalar():
        return []
    return [r[0] for r in conn.execute(text("SELECT archivo FROM migraciones_sql"))]


def complete_legacy_database(engine: Engine, folder: Path | None = None) -> list[str]:
    """
    Applies the legacy files that are missing in a database installed with the `init` from
    before F9 (recorded in `migraciones_sql`), to leave it in the state of the base revision.
    Returns the applied ones.

    It only acts if the database has `migraciones_sql`: without that record it is not known what
    it has, and `is_legacy_database` decides.
    """
    folder = folder or LEGACY_DIR
    with engine.connect() as conn:
        already = set(registered_files(conn))
    if not already:
        return []
    applied: list[str] = []
    for name in SQL_ORDER:
        if name in already:
            continue
        content = (folder / name).read_text(encoding="utf-8")
        with engine.begin() as conn:
            _execute_file(conn, content)
            conn.execute(
                text("INSERT INTO migraciones_sql (archivo, sha256, modo) VALUES (:a, :h, 'ejecutada')"),
                {"a": name, "h": hashlib.sha256(content.encode("utf-8")).hexdigest()},
            )
        log.info("SQL legado aplicado antes de estampar: %s", name)
        applied.append(name)
    return applied


def known_migrations() -> list[str]:
    """Names of the chain (to validate backups from before F9)."""
    return list(SQL_ORDER)


def describe(conn: Connection) -> dict[str, Any]:
    """State of the database for the messages of the `init` and of the manual command."""
    version = None
    if conn.execute(text("SELECT to_regclass('public.alembic_version') IS NOT NULL")).scalar():
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    return {
        "alembic": version,
        "esquema": has_schema(conn),
        "legada_completa": is_legacy_database(conn),
        "registro_legado": len(registered_files(conn)),
    }
