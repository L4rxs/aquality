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
from sqlalchemy.engine import Connection, Engine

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
    url = url or owner_url()
    # ConfigParser interprets '%': it is escaped for URLs with encoded passwords
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


def owner_url() -> str:
    """Connection of the owner of the database: only for migrations, roles, permissions and backups (ADR 0020).

    ``MIGRATIONS_DATABASE_URL`` in production, where only ``init`` has it. Without it, ``DATABASE_URL``: an
    installation with a single user, or a database that a test creates.
    """
    url = os.getenv("MIGRATIONS_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("Defina MIGRATIONS_DATABASE_URL (o DATABASE_URL) con el usuario dueño de la base")
    return url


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
    url = url or owner_url()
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


APP_LOGIN = "aquality_app_login"

# F13 (ADR 0016) and E0c2 (ADR 0020): the roles belong to the server, not to the database. When a backup is restored on
# a new server they may be missing, or lack their permissions: the `init` creates them and grants them again on every
# start-up (idempotent).
_APP_ROLES = """
DO $$
DECLARE
    role_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['aquality_rls', 'aquality_system'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format('CREATE ROLE %I NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE', role_name);
        END IF;
        IF NOT pg_has_role(current_user, role_name, 'MEMBER') THEN
            EXECUTE format('GRANT %I TO %I', role_name, current_user);
        END IF;
    END LOOP;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aquality_app_login') THEN
        CREATE ROLE aquality_app_login NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
    END IF;
    GRANT aquality_rls, aquality_system TO aquality_app_login WITH INHERIT FALSE, SET TRUE;
END $$
"""


# PostgreSQL lets any role store settings for itself (ALTER ROLE ... SET, also IN DATABASE), and they outlive a restart:
# one with `role = aquality_system` starts every connection of the application in the mode that sees every
# organization, and one with `statement_timeout = 0` takes Grafana's limit away. The init removes them all.
_ROLE_SETTINGS = """
    SELECT format('ALTER ROLE %I', r.rolname)
           || CASE WHEN s.setdatabase = 0 THEN '' ELSE format(' IN DATABASE %I', d.datname) END || ' RESET ALL'
      FROM pg_db_role_setting s
      JOIN pg_roles r ON r.oid = s.setrole
      LEFT JOIN pg_database d ON d.oid = s.setdatabase
     WHERE r.rolname = ANY (:roles)
"""


def _reset_role_settings(conn: Connection, roles: list[str]) -> None:
    """Removes the settings stored for ``roles``, for the whole server and for each database."""
    for statement in conn.execute(text(_ROLE_SETTINGS), {"roles": roles}).scalars().all():
        log.info("Ajustes guardados de un rol, retirados: %s", statement)
        conn.exec_driver_sql(statement)  # format() quoted the names in the server


def prepare_rls(url: str) -> bool:
    """Creates the roles of the application if they are missing, removes the settings stored for them and grants them
    the permissions. False if the database is from before F13. The password of ``aquality_app_login`` is another step: `activate_app_login`.
    """
    engine = build_engine(url)
    try:
        with engine.begin() as conn:
            if conn.execute(text("SELECT to_regprocedure('aq_grant_rls()')")).scalar() is None:
                return False
            conn.execute(text(_APP_ROLES))
            _reset_role_settings(conn, ["aquality_rls", "aquality_system", APP_LOGIN])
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
    """Creates the role ``grafana_bi`` if it is missing, leaves only its own limits (read only and 5 s) and grants it
    its read permissions. False if the database is from before E0c. Its password is another step: `activate_bi_role`.
    """
    engine = build_engine(url)
    try:
        with engine.begin() as conn:
            if conn.execute(text("SELECT to_regprocedure('aq_grant_bi()')")).scalar() is None:
                return False
            conn.execute(text(_BI_ROLE))
            _reset_role_settings(conn, ["grafana_bi"])
            conn.execute(text("SELECT aq_grant_bi()"))  # it also puts back read only and the limit of 5 s
        return True
    finally:
        engine.dispose()


MIN_ROLE_PASSWORD = 16


def _activate_role(url: str, role: str, variable: str, password: str) -> None:
    """Lets ``role`` log in with ``password``, the value of ``variable``.

    Only the SCRAM verifier reaches the server, so the password does not stay in its logs.
    """
    if len(password) < MIN_ROLE_PASSWORD or password.startswith("GENERAR_"):
        raise SystemExit(
            f"{variable} debe tener al menos {MIN_ROLE_PASSWORD} caracteres; genérela con: openssl rand -hex 32"
        )
    engine = build_engine(url)
    try:
        if password == engine.url.password:
            raise SystemExit(f"{variable} debe ser distinta de POSTGRES_PASSWORD")
        with engine.begin() as conn:
            driver: Any = conn.connection.dbapi_connection
            verifier = driver.pgconn.encrypt_password(password.encode(), role.encode(), b"scram-sha-256").decode()
            # ALTER ROLE takes no parameters: format() quotes the name and the verifier in the server
            statement = conn.execute(
                text("SELECT format('ALTER ROLE %I LOGIN PASSWORD %L', CAST(:r AS text), CAST(:v AS text))"),
                {"r": role, "v": verifier},
            ).scalar_one()
            conn.exec_driver_sql(statement)
    finally:
        engine.dispose()


def activate_app_login(url: str) -> bool:
    """Lets ``aquality_app_login`` log in with APP_DB_PASSWORD (E0c2). Without the variable it changes nothing."""
    password = os.getenv("APP_DB_PASSWORD", "").strip()
    if not password:
        log.warning("APP_DB_PASSWORD sin definir: el usuario de la aplicación queda como estaba")
        return False
    if password == os.getenv("GRAFANA_BI_PASSWORD", "").strip():
        raise SystemExit("APP_DB_PASSWORD debe ser distinta de GRAFANA_BI_PASSWORD")
    _activate_role(url, APP_LOGIN, "APP_DB_PASSWORD", password)
    log.info("Usuario de la aplicación (%s): listo", APP_LOGIN)
    return True


def activate_bi_role(url: str) -> bool:
    """Lets ``grafana_bi`` log in with GRAFANA_BI_PASSWORD (E0c). Without the variable it changes nothing."""
    password = os.getenv("GRAFANA_BI_PASSWORD", "").strip()
    if not password:
        log.warning("GRAFANA_BI_PASSWORD sin definir: el rol de lectura de Grafana queda como estaba")
        return False
    _activate_role(url, "grafana_bi", "GRAFANA_BI_PASSWORD", password)
    log.info("Rol de lectura de Grafana (grafana_bi): listo")
    return True


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [migraciones] %(message)s")
    p = argparse.ArgumentParser(description="Migraciones del esquema con Alembic")
    p.add_argument("accion", choices=["estado", "migrar"], help="estado: qué tiene la base; migrar: llevarla a head")
    args = p.parse_args()
    if args.accion == "estado":
        engine = build_engine(owner_url())
        with engine.connect() as conn:
            status = legacy_schema.describe(conn)
        print(
            f"Alembic: {status['alembic'] or 'sin versión'} · head del código: {revision_head()} · "
            f"esquema: {'sí' if status['esquema'] else 'vacía'} · anterior a F9 sin estampar: "
            f"{'sí' if status['legada_completa'] else 'no'} · registro legado: {status['registro_legado']} archivos"
        )
        return 0
    migrate_schema()
    activate_app_login(owner_url())
    activate_bi_role(owner_url())
    return 0


if __name__ == "__main__":
    sys.exit(main())
