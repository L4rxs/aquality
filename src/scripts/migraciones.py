# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Migraciones del esquema con Alembic (F9): el único camino para crear o
actualizar la base.

El `init` de producción llama a `migrar_esquema()`, que decide solo:
- base vacía → `alembic upgrade head`;
- base con el esquema anterior a F9 y sin tabla de Alembic → se completa la
  cadena legada si le falta algún archivo registrado (instalaciones con el
  `init` anterior), se estampa la revisión base (`alembic stamp`) y luego
  `upgrade head`;
- base ya versionada → `upgrade head`.

Comando manual (dentro de la imagen, en /app):
    python -m scripts.migraciones estado
    python -m scripts.migraciones migrar          # lo mismo que hace el init
    alembic upgrade head                          # base vacía o ya versionada
    alembic stamp 0001_esquema_base               # solo para una base legada completa
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.engine import Engine

from alembic import command
from api.core.conexion import crear_engine
from scripts import esquema_legado

log = logging.getLogger("migraciones")
# Alembic anuncia en INFO cada complemento que carga: ruido en el log del init
logging.getLogger("alembic.runtime.plugins").setLevel(logging.WARNING)

RAIZ = Path(__file__).resolve().parents[2]
REVISION_BASE = "0001_esquema_base"


class BaseNoReconocida(RuntimeError):
    """La base tiene tablas de Aquality pero no el esquema completo anterior a F9 ni Alembic."""


def configuracion(url: str | None = None) -> Config:
    """Configuración de Alembic con la URL de la base (por defecto, DATABASE_URL)."""
    cfg = Config(str(RAIZ / "alembic.ini"))
    # Desde Python manda el logging del proceso (init, tests): alembic/env.py no lo reconfigura
    cfg.attributes["sin_logging"] = True
    cfg.set_main_option("script_location", str(RAIZ / "alembic"))
    url = url or os.environ["DATABASE_URL"]
    # ConfigParser interpreta '%': se escapa para URLs con contraseñas codificadas
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


def revision_head() -> str:
    """Revisión más reciente del repositorio."""
    head = ScriptDirectory.from_config(configuracion("postgresql://x@localhost/x")).get_current_head()
    if head is None:
        raise RuntimeError("No hay revisiones de Alembic en alembic/versions")
    return head


def revisiones_conocidas() -> list[str]:
    """Todas las revisiones del repositorio (para validar respaldos)."""
    script = ScriptDirectory.from_config(configuracion("postgresql://x@localhost/x"))
    return [r.revision for r in script.walk_revisions()]


def version_actual(engine: Engine) -> str | None:
    with engine.connect() as conn:
        if not conn.execute(text("SELECT to_regclass('public.alembic_version') IS NOT NULL")).scalar():
            return None
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar()


def actualizar(url: str | None = None) -> None:
    """`alembic upgrade head`."""
    command.upgrade(configuracion(url), "head")


def estampar(url: str | None = None, revision: str = REVISION_BASE) -> None:
    """`alembic stamp <revision>` (no ejecuta nada: solo registra la versión)."""
    command.stamp(configuracion(url), revision)


def migrar_esquema(url: str | None = None) -> str:
    """
    Lleva la base a `head` decidiendo el camino (ver el módulo). Devuelve qué
    hizo: "nueva", "estampada" o "versionada".
    """
    url = url or os.environ["DATABASE_URL"]
    engine = crear_engine(url)
    try:
        if version_actual(engine) is not None:
            camino = "versionada"
        else:
            with engine.connect() as conn:
                hay_esquema = esquema_legado.tiene_esquema(conn)
            if not hay_esquema:
                camino = "nueva"
            else:
                faltaban = esquema_legado.completar_base_legada(engine)
                if faltaban:
                    log.info("Base anterior a F9: se aplicaron %d archivos legados pendientes", len(faltaban))
                with engine.connect() as conn:
                    completa = esquema_legado.es_base_legada(conn)
                if not completa:
                    raise BaseNoReconocida(
                        "La base tiene tablas de Aquality pero no el esquema completo anterior a F9 "
                        f"(hasta {esquema_legado.ULTIMO_LEGADO}) ni la tabla alembic_version. "
                        "Restaure un respaldo o complete la cadena de sql/legacy/ a mano y luego: "
                        f"alembic stamp {REVISION_BASE} && alembic upgrade head"
                    )
                estampar(url, REVISION_BASE)
                log.info("Base anterior a F9 estampada en %s", REVISION_BASE)
                camino = "estampada"
    finally:
        engine.dispose()
    actualizar(url)
    preparar_rls(url)
    log.info("Esquema en %s (base %s)", revision_head(), camino)
    return camino


# F13 (ADR 0016): el rol de la RLS es del servidor, no de la base. Al restaurar un
# respaldo en un servidor nuevo puede faltar, o faltarle los permisos: el `init` lo
# crea y los vuelve a otorgar en cada arranque (idempotente).
_ROL_RLS = """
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


def preparar_rls(url: str) -> bool:
    """Crea el rol ``aquality_rls`` si falta y le otorga los permisos. False si la base es anterior a F13."""
    engine = crear_engine(url)
    try:
        with engine.begin() as conn:
            if conn.execute(text("SELECT to_regprocedure('aq_otorgar_rls()')")).scalar() is None:
                return False
            conn.execute(text(_ROL_RLS))
            conn.execute(text("SELECT aq_otorgar_rls()"))
            conn.execute(text("REVOKE INSERT, UPDATE, DELETE ON organizaciones FROM aquality_rls"))
        return True
    finally:
        engine.dispose()


def main() -> int:
    from api.core import rls

    rls.usar_por_defecto(rls.SISTEMA)  # F13: herramienta del operador, recorre todas las organizaciones
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [migraciones] %(message)s")
    p = argparse.ArgumentParser(description="Migraciones del esquema con Alembic")
    p.add_argument("accion", choices=["estado", "migrar"], help="estado: qué tiene la base; migrar: llevarla a head")
    args = p.parse_args()
    if args.accion == "estado":
        engine = crear_engine(os.environ["DATABASE_URL"])
        with engine.connect() as conn:
            estado = esquema_legado.describir(conn)
        print(
            f"Alembic: {estado['alembic'] or 'sin versión'} · head del código: {revision_head()} · "
            f"esquema: {'sí' if estado['esquema'] else 'vacía'} · anterior a F9 sin estampar: "
            f"{'sí' if estado['legada_completa'] else 'no'} · registro legado: {estado['registro_legado']} archivos"
        )
        return 0
    migrar_esquema()
    return 0


if __name__ == "__main__":
    sys.exit(main())
