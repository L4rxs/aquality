# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Schema migrations with Alembic (F9): the only way to create or update the database.

The production `init` calls `migrate_schema()`, which decides by itself:
- empty database → `alembic upgrade head`;
- database with the schema from before F9 and no Alembic table → the legacy chain is
  completed if some recorded file is missing (installations with the earlier `init`), the
  base revision is stamped (`alembic stamp`) and then `upgrade head`;
- already versioned database → `upgrade head`.

Manual command (inside the image, in /app):
    python -m scripts.migrations estado
    python -m scripts.migrations migrar          # the same the init does
    alembic upgrade head                          # empty or already versioned database
    alembic stamp 0001_esquema_base               # only for a complete legacy database
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Any

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.engine import Engine

from alembic import command
from api.core.connection import build_engine
from scripts import legacy_schema

log = logging.getLogger("migraciones")
# Alembic announces in INFO each plugin it loads: noise in the init log
logging.getLogger("alembic.runtime.plugins").setLevel(logging.WARNING)

ROOT = Path(__file__).resolve().parents[2]
REVISION_BASE = "0001_esquema_base"


class UnrecognizedDatabase(RuntimeError):
    """The database has Aquality tables, but neither the full schema from before F9 nor Alembic."""


def configuration(url: str | None = None) -> Config:
    """Alembic configuration with the database URL (DATABASE_URL by default)."""
    cfg = Config(str(ROOT / "alembic.ini"))
    # From Python the logging of the process rules (init, tests): alembic/env.py does not reconfigure it
    cfg.attributes["sin_logging"] = True
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    url = url or os.environ["DATABASE_URL"]
    # ConfigParser interprets '%': it is escaped for URLs with encoded passwords
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


def revision_head() -> str:
    """Latest revision of the repository."""
    head = ScriptDirectory.from_config(configuration("postgresql://x@localhost/x")).get_current_head()
    if head is None:
        raise RuntimeError("No hay revisiones de Alembic en alembic/versions")
    return head


def known_revisions() -> list[str]:
    """Every revision of the repository (to validate backups)."""
    script = ScriptDirectory.from_config(configuration("postgresql://x@localhost/x"))
    return [r.revision for r in script.walk_revisions()]


def current_version(engine: Engine) -> str | None:
    with engine.connect() as conn:
        if not conn.execute(text("SELECT to_regclass('public.alembic_version') IS NOT NULL")).scalar():
            return None
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar()


def update(url: str | None = None) -> None:
    """`alembic upgrade head`."""
    command.upgrade(configuration(url), "head")


def stamp(url: str | None = None, revision: str = REVISION_BASE) -> None:
    """`alembic stamp <revision>` (it runs nothing: it only records the version)."""
    command.stamp(configuration(url), revision)


def migrate_schema(url: str | None = None) -> str:
    """
    Takes the database to `head`, deciding the path (see the module). Returns what it
    did: "nueva", "estampada" or "versionada".
    """
    url = url or os.environ["DATABASE_URL"]
    engine = build_engine(url)
    try:
        if current_version(engine) is not None:
            path = "versionada"
        else:
            with engine.connect() as conn:
                has_schema = legacy_schema.has_schema(conn)
            if not has_schema:
                path = "nueva"
            else:
                were_missing = legacy_schema.complete_legacy_database(engine)
                if were_missing:
                    log.info("Base anterior a F9: se aplicaron %d archivos legados pendientes", len(were_missing))
                with engine.connect() as conn:
                    complete = legacy_schema.is_legacy_database(conn)
                if not complete:
                    raise UnrecognizedDatabase(
                        "La base tiene tablas de Aquality pero no el esquema completo anterior a F9 "
                        f"(hasta {legacy_schema.LAST_LEGACY}) ni la tabla alembic_version. "
                        "Restaure un respaldo o complete la cadena de sql/legacy/ a mano y luego: "
                        f"alembic stamp {REVISION_BASE} && alembic upgrade head"
                    )
                stamp(url, REVISION_BASE)
                log.info("Base anterior a F9 estampada en %s", REVISION_BASE)
                path = "estampada"
    finally:
        engine.dispose()
    update(url)
    prepare_rls(url)
    prepare_bi(url)
    log.info("Esquema en %s (base %s)", revision_head(), path)
    return path


# F13 (ADR 0016): the RLS role belongs to the server, not to the database. When a backup is restored on a new server it
# may be missing, or lack its permissions: the `init` creates it and grants them again on every start-up (idempotent).
_RLS_ROLE = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aquality_rls') THEN
        CREATE ROLE aquality_rls NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
    END IF;
    IF NOT pg_has_role(current_user, 'aquality_rls', 'MEMBER') THEN
        EXECUTE format('GRANT aquality_rls TO %I', current_user);
    END IF;
END $$
"""


def prepare_rls(url: str) -> bool:
    """Creates the role ``aquality_rls`` if it is missing and grants it the permissions. False if the database is from
    before F13.
    """
    engine = build_engine(url)
    try:
        with engine.begin() as conn:
            if conn.execute(text("SELECT to_regprocedure('aq_grant_rls()')")).scalar() is None:
                return False
            conn.execute(text(_RLS_ROLE))
            conn.execute(text("SELECT aq_grant_rls()"))
        return True
    finally:
        engine.dispose()


# E0c (0025): the read-only role of Grafana. The same goes for it, and restore.sh creates it before the backup's policies
_BI_ROLE = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'grafana_bi') THEN
        CREATE ROLE grafana_bi NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
    END IF;
END $$
"""


def prepare_bi(url: str) -> bool:
    """Creates the role ``grafana_bi`` if it is missing and grants it its read permissions. False if the database is
    from before E0c. Its password is another step: `activate_bi_role`.
    """
    engine = build_engine(url)
    try:
        with engine.begin() as conn:
            if conn.execute(text("SELECT to_regprocedure('aq_grant_bi()')")).scalar() is None:
                return False
            conn.execute(text(_BI_ROLE))
            conn.execute(text("SELECT aq_grant_bi()"))
        return True
    finally:
        engine.dispose()


MIN_BI_PASSWORD = 16


def activate_bi_role(url: str) -> bool:
    """Lets ``grafana_bi`` log in with GRAFANA_BI_PASSWORD (E0c). Without the variable it changes nothing.

    Only the SCRAM verifier reaches the server, so the password does not stay in its logs.
    """
    password = os.getenv("GRAFANA_BI_PASSWORD", "").strip()
    engine = build_engine(url)
    try:
        if not password:
            log.warning("GRAFANA_BI_PASSWORD sin definir: el rol de lectura de Grafana queda como estaba")
            return False
        if len(password) < MIN_BI_PASSWORD or password.startswith("GENERAR_"):
            raise SystemExit(
                f"GRAFANA_BI_PASSWORD debe tener al menos {MIN_BI_PASSWORD} caracteres; "
                "genérela con: openssl rand -hex 32"
            )
        if password == engine.url.password:
            raise SystemExit("GRAFANA_BI_PASSWORD debe ser distinta de POSTGRES_PASSWORD")
        with engine.begin() as conn:
            driver: Any = conn.connection.dbapi_connection
            verifier = driver.pgconn.encrypt_password(password.encode(), b"grafana_bi", b"scram-sha-256").decode()
            # ALTER ROLE takes no parameters: format(%L) quotes the verifier in the server
            statement = conn.execute(
                text("SELECT format('ALTER ROLE grafana_bi LOGIN PASSWORD %L', CAST(:v AS text))"), {"v": verifier}
            ).scalar_one()
            conn.exec_driver_sql(statement)
    finally:
        engine.dispose()
    log.info("Rol de lectura de Grafana (grafana_bi): listo")
    return True


def main() -> int:
    from api.core import rls

    rls.use_defaults(rls.SYSTEM)  # F13: operator tool, it goes through every organization
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [migraciones] %(message)s")
    p = argparse.ArgumentParser(description="Migraciones del esquema con Alembic")
    p.add_argument("accion", choices=["estado", "migrar"], help="estado: qué tiene la base; migrar: llevarla a head")
    args = p.parse_args()
    if args.accion == "estado":
        engine = build_engine(os.environ["DATABASE_URL"])
        with engine.connect() as conn:
            status = legacy_schema.describe(conn)
        print(
            f"Alembic: {status['alembic'] or 'sin versión'} · head del código: {revision_head()} · "
            f"esquema: {'sí' if status['esquema'] else 'vacía'} · anterior a F9 sin estampar: "
            f"{'sí' if status['legada_completa'] else 'no'} · registro legado: {status['registro_legado']} archivos"
        )
        return 0
    migrate_schema()
    activate_bi_role(os.environ["DATABASE_URL"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
