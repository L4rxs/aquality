#!/usr/bin/env python3
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Aquality — Paso de arranque (init job) de producción.

Lo ejecuta el servicio `init` de docker-compose.prod.yml antes de que arranquen
la API y los workers. Es idempotente: se puede correr en cada despliegue.

1. Migra el esquema con Alembic (F9), el único camino para crearlo o
   actualizarlo. Detecta el caso solo:
   - base vacía → `alembic upgrade head`;
   - base anterior a F9, sin tabla de Alembic → completa la cadena legada si
     le faltaba algún archivo, `alembic stamp 0001_esquema_base` y
     `upgrade head`;
   - base ya versionada → `alembic upgrade head`.
   Después asegura las particiones mensuales de los próximos meses y aplica
   la retención configurada (F8; lo mismo que la tarea diaria), por si la
   plataforma estuvo apagada.
2. Crea el usuario administrador inicial si se definieron
   ADMIN_INICIAL_USUARIO y ADMIN_INICIAL_PASSWORD (nunca se escriben en el
   repositorio) y ese usuario no existe todavía.
3. F11: prepara el almacén de objetos, registra el ``red_activa.inp`` de cada
   red sin versión como su primera versión (mismo SHA-256) y sube al almacén
   los archivos de los volúmenes anteriores (los PDF firmados con bloqueo de
   objeto). Ver ``api.services.migracion_almacen``. F27b: si los volúmenes
   no cambiaron desde el arranque anterior (marca en el almacén), no se
   vuelven a leer; ``INIT_FORZAR_MIGRACION=1`` lo fuerza.
4. Importa las redes activas que tengan modelo y que aún no tengan nodos, y
   las simula 24 h para que el mapa y la confianza tengan datos reales del
   modelo. Una red ya importada no se toca. Nunca escribe en los `.inp`.

Uso (dentro de la imagen):
    python -m scripts.inicializar_plataforma            # todo
    python -m scripts.inicializar_plataforma --solo-esquema   # solo migraciones
    python -m scripts.migraciones estado                      # qué tiene la base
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
from sqlalchemy.exc import OperationalError

# Raíz del proyecto (la carpeta que contiene sql/ y src/)
RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

from api.core.database import engine  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [init] %(message)s")
log = logging.getLogger("inicializar_plataforma")


def aplicar_esquema() -> str:
    """
    Lleva el esquema a la última revisión de Alembic (F9) y devuelve el camino:
    "nueva" (base vacía: upgrade head), "estampada" (base anterior a F9: se
    completa la cadena legada si faltaba algo, se estampa y upgrade head) o
    "versionada" (ya tenía Alembic: upgrade head). Ver scripts/migraciones.py.
    """
    from scripts.migraciones import migrar_esquema

    return migrar_esquema(os.environ["DATABASE_URL"])


def mantener_particiones() -> dict:
    """Particiones mensuales futuras y retención (F8), como la tarea diaria del beat."""
    from api.core.database import sesion_de_tarea
    from api.services import particionado

    with sesion_de_tarea() as db:
        resultado = particionado.mantener(db)
    creadas = sum(len(v) for v in resultado["creadas"].values())
    log.info(
        "Particiones mensuales: %d creadas, %d borradas por retención", creadas, sum(resultado["borradas"].values())
    )
    return resultado


def crear_admin_inicial() -> bool:
    """Crea el admin inicial desde variables de entorno. True si lo creó."""
    usuario = os.getenv("ADMIN_INICIAL_USUARIO", "").strip()
    clave = os.getenv("ADMIN_INICIAL_PASSWORD", "")
    if not usuario or not clave:
        log.info("Admin inicial: ADMIN_INICIAL_USUARIO/ADMIN_INICIAL_PASSWORD sin definir; se omite")
        return False
    if len(clave) < 12:
        raise SystemExit("ADMIN_INICIAL_PASSWORD debe tener al menos 12 caracteres")

    from api.core.security import hash_password

    email = os.getenv("ADMIN_INICIAL_EMAIL", f"{usuario}@localhost")
    with engine.begin() as conn:
        existe = conn.execute(text("SELECT 1 FROM users WHERE username = :u"), {"u": usuario}).first()
        if existe:
            log.info("Admin inicial: '%s' ya existe; no se modifica", usuario)
            return False
        conn.execute(
            text("""
                INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active)
                SELECT r.id, :u, :e, :n, :h, TRUE FROM roles r WHERE r.name = 'admin'
            """),
            {"u": usuario, "e": email, "n": "Administrador inicial", "h": hash_password(clave)},
        )
    log.info("Admin inicial: creado '%s'", usuario)
    return True


def migrar_almacen() -> dict:
    """F11: almacén de objetos, primera versión de cada modelo y archivos de los volúmenes.

    En producción no se acepta el almacén ``local`` (una carpeta del contenedor:
    se perdería y no la ven otros servidores), salvo ``ALMACEN_LOCAL_PRODUCCION=1``
    con ``ALMACEN_DIR`` en un volumen.
    """
    import os

    from api.services.migracion_almacen import migrar

    tipo = (os.getenv("ALMACEN_TIPO") or "local").strip().lower()
    if os.getenv("APP_ENV") == "production" and tipo == "local" and os.getenv("ALMACEN_LOCAL_PRODUCCION") != "1":
        raise RuntimeError(
            "ALMACEN_TIPO=local no sirve en producción: use s3 (SeaweedFS propio o Amazon S3) o azure "
            "(ver .env.example y docs/adr/0015)"
        )
    return migrar(engine)


def sembrar_redes(simular: bool = True) -> list[str]:
    """Importa y simula las redes activas que tengan .inp y aún no tengan nodos."""
    from epanet.importer import get_default_inp_path, importar

    with engine.connect() as conn:
        filas = conn.execute(
            text("""
            SELECT m.id, m.code AS codigo
            FROM networks m
            WHERE m.is_active = TRUE
              AND NOT EXISTS (SELECT 1 FROM nodes n WHERE n.network_id = m.id)
            ORDER BY m.id
        """)
        ).fetchall()

    importadas: list[str] = []
    for _red_id, codigo in filas:
        ruta = get_default_inp_path(codigo)
        if not ruta.exists():
            log.info("Red %s: sin .inp en %s; queda sin datos", codigo, ruta)
            continue
        huella = hashlib.sha256(ruta.read_bytes()).hexdigest()
        importar(str(ruta), codigo)
        assert hashlib.sha256(ruta.read_bytes()).hexdigest() == huella, "el .inp no debe cambiar"
        importadas.append(codigo)
        log.info("Red %s: importada", codigo)

    if importadas and simular:
        from epanet.simulator import simulate_all

        simulate_all(duration_hours=24)
        log.info("Simulación inicial de 24 h terminada")
        _recalcular_confianza()
    return importadas


def _recalcular_confianza() -> None:
    from api.core.database import sesion_de_tarea
    from api.services.confianza import recalcular_niveles

    with sesion_de_tarea() as db:
        ids = [r[0] for r in db.execute(text("SELECT DISTINCT network_id AS red_id FROM nodes ORDER BY 1"))]
        for red_id in ids:
            recalcular_niveles(db, red_id)
    log.info("Confianza recalculada en %d redes", len(ids))


def esperar_base(intentos: int | None = None, pausa_s: float | None = None) -> None:
    """
    Espera a que la base acepte conexiones por TCP, con un límite.

    Con un volumen nuevo, la imagen de Postgres inicializa la base con un
    servidor temporal que solo escucha en el socket y después lo reinicia. Si
    el healthcheck pasara en ese momento, la primera conexión por TCP fallaría
    con "Connection refused" (F0.5). El healthcheck del compose ya comprueba
    por TCP; este reintento acotado cubre el resto de carreras de arranque.
    """
    intentos = intentos or int(os.getenv("INIT_DB_INTENTOS", "30"))
    pausa_s = pausa_s if pausa_s is not None else float(os.getenv("INIT_DB_PAUSA_S", "2"))
    ultimo: Exception | None = None
    for n in range(1, intentos + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            if n > 1:
                log.info("Base disponible después de %d intentos", n)
            return
        except (OperationalError, OSError) as exc:  # error del driver envuelto por SQLAlchemy, o el socket
            ultimo = exc
            if "does not exist" in str(exc) and "database" in str(exc):
                # F10a: el servidor responde pero la base no existe. Lo típico es una
                # instalación anterior a F10a (con el nombre anterior de la base) cuyo .env no fija
                # POSTGRES_DB: el valor por defecto pasó a `aquality`. Esperar no sirve.
                raise RuntimeError(
                    f"La base indicada en DATABASE_URL no existe ({str(exc).strip().splitlines()[0]}). "
                    "Si la instalación es anterior a F10a, ejecute `scripts/compat_nombres.sh --aplicar` "
                    "(fija en el .env el nombre anterior de la base) y vuelva a levantar la plataforma. "
                    "Ver docs/operacion/GUIA_BACKUP_RESTORE.md, sección 5.5."
                ) from exc
            log.warning(
                "Base no disponible (intento %d/%d): %s",
                n,
                intentos,
                str(exc).strip().splitlines()[0] if str(exc).strip() else exc,
            )
            engine.dispose()
            time.sleep(pausa_s)
    raise RuntimeError(f"La base no respondió después de {intentos} intentos: {ultimo}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--solo-esquema", action="store_true", help="Solo migra el esquema (Alembic)")
    parser.add_argument("--sin-simular", action="store_true", help="Importa redes sin simular")
    args = parser.parse_args()

    # F13: el init trabaja sobre toda la instalación (sin RLS); las redes de ejemplo
    # se cargan en la organización inicial (ver sembrar_redes).
    from api.core import rls

    rls.usar_por_defecto(rls.SISTEMA)
    esperar_base()
    aplicar_esquema()
    mantener_particiones()
    if args.solo_esquema:
        return 0
    crear_admin_inicial()
    migrar_almacen()
    if os.getenv("INICIALIZAR_REDES", "true").lower() in ("1", "true", "si", "sí"):
        sembrar_redes(simular=not args.sin_simular)
    log.info("Inicialización terminada")
    return 0


if __name__ == "__main__":
    sys.exit(main())
