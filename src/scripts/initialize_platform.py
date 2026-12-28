#!/usr/bin/env python3
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Aquality — Production start-up step (init job).

The `init` service of docker-compose.prod.yml runs it before the API and the workers
start. It is idempotent: it can run on every deployment.

1. Migrates the schema with Alembic (F9), the only way to create or update it. It detects
   the case by itself:
   - empty database → `alembic upgrade head`;
   - database from before F9, without the Alembic table → completes the legacy chain if
     some file was missing, `alembic stamp 0001_esquema_base` and `upgrade head`;
   - already versioned database → `alembic upgrade head`.
   Then it ensures the monthly partitions of the coming months and applies the configured
   retention (F8; the same as the daily task), in case the platform was off.
   E0c2: this step connects as the owner of the database (MIGRATIONS_DATABASE_URL) and gives
   ``aquality_app_login`` the password in APP_DB_PASSWORD. The rest of the start-up connects
   as the application does.
   E0c: it also gives Grafana's read-only role (``grafana_bi``) the password in
   GRAFANA_BI_PASSWORD.
2. Creates the initial administrator if ADMIN_INICIAL_USUARIO and
   ADMIN_INICIAL_PASSWORD were set (they are never written in the repository) and that
   user does not exist yet.
3. F11: prepares the object storage, records the ``red_activa.inp`` of each network with
   no version as its first version (same SHA-256) and uploads to the storage the files of
   the earlier volumes (the signed PDFs, locked). See ``api.services.storage_migration``.
   F27b: if the volumes did not change since the previous start-up (mark in the storage),
   they are not read again; ``INIT_FORZAR_MIGRACION=1`` forces it.
4. Imports the active networks that have a model and no nodes yet, and simulates them for
   24 h so the map and the confidence have real data from the model. An already imported
   network is not touched. It never writes to the `.inp` files. E0e: the networks that come
   with the program are marked as demonstration, because they are not an operator's model.
5. E0c: refreshes the views of the reports, so Grafana has data without waiting for the
   hourly task.

E0e: before anything else, it refuses the example keys of .env.example, which are public.

Usage (inside the image):
    python -m scripts.initialize_platform                  # everything
    python -m scripts.initialize_platform --solo-esquema   # migrations only
    python -m scripts.migrations estado                    # what the database has
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import os
import sys
import time
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

# Project root (the folder that holds sql/ and src/)
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from api.core.connection import build_engine  # noqa: E402
from api.core.database import engine  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [init] %(message)s")
log = logging.getLogger("inicializar_plataforma")


# Text of the keys to fill in .env.example: it is published with the code
EXAMPLE_PREFIX = "GENERAR_"
SECRETS = ("SECRET_KEY", "ALMACEN_S3_ACCESS_KEY", "ALMACEN_S3_SECRET_KEY")

# Networks whose model comes with the program
SHIPPED_NETWORKS = ("cerete", "cienaga_de_oro", "sahagun", "san_carlos")


def refuse_example_secrets() -> None:
    """Stops the production start-up if a key still has the text of .env.example (E0e).

    PostgreSQL, Valkey and the passwords of the database roles are checked by their own service or
    step; the initial administrator's, when creating it.
    """
    if os.getenv("APP_ENV") != "production":
        return
    unset = [name for name in SECRETS if os.getenv(name, "").startswith(EXAMPLE_PREFIX)]
    if unset:
        raise SystemExit(
            f"En el .env, {', '.join(unset)} todavía tiene el texto del ejemplo, que es público. "
            "Genere cada valor con: openssl rand -hex 32"
        )


def apply_schema() -> str:
    """
    Takes the schema to the last Alembic revision (F9) and returns the path taken:
    "nueva" (empty database: upgrade head), "estampada" (database from before F9: the legacy
    chain is completed if something was missing, it is stamped and upgrade head) or
    "versionada" (it already had Alembic: upgrade head). See scripts/migrations.py.
    """
    from scripts.migrations import migrate_schema, owner_url

    return migrate_schema(owner_url())


def maintain_partitions() -> dict:
    """Coming monthly partitions and retention (F8), like the daily beat task."""
    from api.core.database import task_session
    from api.services import partitioning

    with task_session() as db:
        result = partitioning.keep_items(db)
    created = sum(len(v) for v in result["creadas"].values())
    log.info("Particiones mensuales: %d creadas, %d borradas por retención", created, sum(result["borradas"].values()))
    return result


def refresh_reports() -> None:
    """Refreshes the views of the reports (E0c). A failure is logged and does not stop the platform."""
    from api.core import bi_views

    failed = bi_views.refresh()
    if failed:
        log.error("Vistas de reportes sin refrescar: %s", ", ".join(failed))
    else:
        log.info("Vistas de reportes refrescadas")


def create_initial_admin() -> bool:
    """Creates the initial admin from environment variables. True if it created it."""
    user = os.getenv("ADMIN_INICIAL_USUARIO", "").strip()
    key = os.getenv("ADMIN_INICIAL_PASSWORD", "")
    if not user or not key:
        log.info("Admin inicial: ADMIN_INICIAL_USUARIO/ADMIN_INICIAL_PASSWORD sin definir; se omite")
        return False
    if len(key) < 12:
        raise SystemExit("ADMIN_INICIAL_PASSWORD debe tener al menos 12 caracteres")

    from api.core.security import hash_password

    email = os.getenv("ADMIN_INICIAL_EMAIL", f"{user}@localhost")
    with engine.begin() as conn:
        exists = conn.execute(text("SELECT 1 FROM users WHERE username = :u"), {"u": user}).first()
        if exists:
            log.info("Admin inicial: '%s' ya existe; no se modifica", user)
            return False
        if key.startswith(EXAMPLE_PREFIX):
            raise SystemExit(
                "ADMIN_INICIAL_PASSWORD todavía tiene el texto del ejemplo, que es público. "
                "Escriba en el .env una contraseña propia de al menos 12 caracteres"
            )
        conn.execute(
            text("""
                INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active)
                SELECT r.id, :u, :e, :n, :h, TRUE FROM roles r WHERE r.name = 'admin'
            """),
            {"u": user, "e": email, "n": "Administrador inicial", "h": hash_password(key)},
        )
    log.info("Admin inicial: creado '%s'", user)
    return True


def migrate_storage() -> dict:
    """F11: object storage, first version of each model and files of the volumes.

    In production the ``local`` storage is not accepted (a folder of the container: it would be
    lost and other servers do not see it), except with ``ALMACEN_LOCAL_PRODUCCION=1`` and
    ``ALMACEN_DIR`` in a volume.
    """
    import os

    from api.services.storage_migration import migrate

    kind = (os.getenv("ALMACEN_TIPO") or "local").strip().lower()
    if os.getenv("APP_ENV") == "production" and kind == "local" and os.getenv("ALMACEN_LOCAL_PRODUCCION") != "1":
        raise RuntimeError(
            "ALMACEN_TIPO=local no sirve en producción: use s3 (SeaweedFS propio o Amazon S3) o azure "
            "(ver .env.example y docs/adr/0015)"
        )
    return migrate(engine)


def seed_networks(simulate: bool = True) -> list[str]:
    """Imports and simulates the active networks that have an .inp and no nodes yet."""
    from epanet.importer import get_default_inp_path, import_network

    with engine.connect() as conn:
        rows = conn.execute(
            text("""
            SELECT m.id, m.code
            FROM networks m
            WHERE m.is_active = TRUE
              AND NOT EXISTS (SELECT 1 FROM nodes n WHERE n.network_id = m.id)
            ORDER BY m.id
        """)
        ).fetchall()

    imported: list[str] = []
    for network_id, code in rows:
        path = get_default_inp_path(code)
        if not path.exists():
            log.info("Red %s: sin .inp en %s; queda sin datos", code, path)
            continue
        fingerprint = hashlib.sha256(path.read_bytes()).hexdigest()
        import_network(str(path), code)
        if code in SHIPPED_NETWORKS:
            with engine.begin() as conn:
                conn.execute(text("UPDATE networks SET is_demo = TRUE WHERE id = :id"), {"id": network_id})
        assert hashlib.sha256(path.read_bytes()).hexdigest() == fingerprint, "el .inp no debe cambiar"
        imported.append(code)
        log.info("Red %s: importada", code)

    if imported and simulate:
        from epanet.simulator import simulate_all

        simulate_all(duration_hours=24)
        log.info("Simulación inicial de 24 h terminada")
        _recompute_confidence()
    return imported


def _recompute_confidence() -> None:
    from api.core.database import task_session
    from api.services.confidence import recompute_levels

    with task_session() as db:
        ids = [r[0] for r in db.execute(text("SELECT DISTINCT network_id FROM nodes ORDER BY 1"))]
        for network_id in ids:
            recompute_levels(db, network_id)
    log.info("Confianza recalculada en %d redes", len(ids))


def wait_for_database(attempts: int | None = None, pause_s: float | None = None) -> None:
    """
    Waits for the database to accept TCP connections, with a limit.

    With a new volume, the Postgres image initializes the database with a temporary server
    that only listens on the socket and then restarts it. If the healthcheck passed at that
    moment, the first TCP connection would fail with "Connection refused" (F0.5). The compose
    healthcheck already checks by TCP; this bounded retry covers the remaining start-up races.

    It connects as the owner: the user of the application may not exist yet.
    """
    from scripts.migrations import owner_url

    owner = build_engine(owner_url())
    try:
        _wait(owner, attempts, pause_s)
    finally:
        owner.dispose()


def _wait(owner: Engine, attempts: int | None, pause_s: float | None) -> None:
    attempts = attempts or int(os.getenv("INIT_DB_INTENTOS", "30"))
    pause_s = pause_s if pause_s is not None else float(os.getenv("INIT_DB_PAUSA_S", "2"))
    last: Exception | None = None
    for n in range(1, attempts + 1):
        try:
            with owner.connect() as conn:
                conn.execute(text("SELECT 1"))
            if n > 1:
                log.info("Base disponible después de %d intentos", n)
            return
        except (OperationalError, OSError) as exc:  # driver error wrapped by SQLAlchemy, or the socket
            last = exc
            if "password authentication failed" in str(exc):
                # PostgreSQL only reads POSTGRES_PASSWORD when it creates the volume: waiting does not help
                raise RuntimeError(
                    "La base rechaza POSTGRES_PASSWORD: el volumen de PostgreSQL se creó antes con otra contraseña. "
                    "Ver docs/operacion/GUIA_INSTALACION.md, sección 11."
                ) from exc
            if "does not exist" in str(exc) and "database" in str(exc):
                # F10a: the server answers but the database does not exist. The typical case is an installation from
                # before F10a (with the earlier database name) whose .env does not set POSTGRES_DB: the default became
                # `aquality`. Waiting does not help.
                raise RuntimeError(
                    f"La base indicada en MIGRATIONS_DATABASE_URL no existe ({str(exc).strip().splitlines()[0]}). "
                    "Si la instalación es anterior a F10a, ejecute `scripts/compat_nombres.sh --aplicar` "
                    "(fija en el .env el nombre anterior de la base) y vuelva a levantar la plataforma. "
                    "Ver docs/operacion/GUIA_BACKUP_RESTORE.md, sección 5.5."
                ) from exc
            log.warning(
                "Base no disponible (intento %d/%d): %s",
                n,
                attempts,
                str(exc).strip().splitlines()[0] if str(exc).strip() else exc,
            )
            owner.dispose()
            time.sleep(pause_s)
    raise RuntimeError(f"La base no respondió después de {attempts} intentos: {last}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Aquality — Paso de arranque (init job) de producción.")
    parser.add_argument("--solo-esquema", action="store_true", help="Solo migra el esquema (Alembic)")
    parser.add_argument("--sin-simular", action="store_true", help="Importa redes sin simular")
    args = parser.parse_args()

    # F13: the init works on the whole installation (system mode); the sample networks are loaded in the initial
    # organization (see seed_networks).
    from api.core import rls
    from scripts.migrations import activate_app_login, activate_bi_role, owner_url

    refuse_example_secrets()
    rls.use_defaults(rls.SYSTEM)
    wait_for_database()
    apply_schema()
    activate_app_login(owner_url())
    activate_bi_role(owner_url())
    maintain_partitions()
    if args.solo_esquema:
        return 0
    create_initial_admin()
    migrate_storage()
    if os.getenv("INICIALIZAR_REDES", "true").lower() in ("1", "true", "si", "sí"):
        seed_networks(simulate=not args.sin_simular)
    refresh_reports()
    log.info("Inicialización terminada")
    return 0


if __name__ == "__main__":
    sys.exit(main())
