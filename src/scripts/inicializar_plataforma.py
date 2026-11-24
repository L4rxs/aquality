#!/usr/bin/env python3
"""
Aquality — Paso de arranque (init job) de producción.

Lo ejecuta el servicio `init` de docker-compose.prod.yml antes de que arranquen
la API y los workers. Es idempotente: se puede correr en cada despliegue.

1. Aplica los archivos de `sql/` en el mismo orden que usa el entorno de
   desarrollo (docker-compose.yml) y registra cada uno en `migraciones_sql`.
   Un archivo ya registrado no se vuelve a ejecutar.
   Base existente sin registro (instalada con el `initdb` de desarrollo): se
   marcan como aplicados sin ejecutarlos.
   Es un puente hasta F9 (Alembic), que reemplaza este paso.
2. Crea el usuario administrador inicial si se definieron
   ADMIN_INICIAL_USUARIO y ADMIN_INICIAL_PASSWORD (nunca se escriben en el
   repositorio) y ese usuario no existe todavía.
3. Importa las redes activas cuyo `.inp` exista en INP_DIR y que aún no tengan
   nodos, y las simula 24 h para que el mapa y la confianza tengan datos reales
   del modelo. Una red ya importada no se toca. Nunca escribe en los `.inp`.

Uso (dentro de la imagen):
    python -m scripts.inicializar_plataforma            # todo
    python -m scripts.inicializar_plataforma --solo-esquema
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

# Raíz del proyecto (la carpeta que contiene sql/ y src/)
RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

from api.core.database import engine  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [init] %(message)s")
log = logging.getLogger("inicializar_plataforma")

# Mismo orden que los montajes de docker-entrypoint-initdb.d en docker-compose.yml.
# Se omiten 006 (PK ya compuesta en schema) y 010_bi_materialized_views y
# 011_bi_readonly_user (errores preexistentes / requieren rol externo).
ORDEN_SQL = [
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


def _dir_sql() -> Path:
    return Path(os.getenv("SQL_DIR", str(RAIZ / "sql")))


def aplicar_esquema() -> list[str]:
    """Aplica los archivos SQL pendientes. Devuelve los nombres aplicados."""
    dir_sql = _dir_sql()
    aplicados: list[str] = []
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS migraciones_sql (
                archivo     VARCHAR(120) PRIMARY KEY,
                sha256      CHAR(64)     NOT NULL,
                modo        VARCHAR(20)  NOT NULL,
                aplicada_en TIMESTAMPTZ  NOT NULL DEFAULT NOW()
            )
        """))
        ya = {r[0] for r in conn.execute(text("SELECT archivo FROM migraciones_sql"))}
        base_previa = not ya and conn.execute(
            text("SELECT to_regclass('public.municipios') IS NOT NULL")
        ).scalar()

    for nombre in ORDEN_SQL:
        if nombre in ya:
            continue
        ruta = dir_sql / nombre
        contenido = ruta.read_text(encoding="utf-8")
        huella = hashlib.sha256(contenido.encode("utf-8")).hexdigest()
        modo = "marcada" if base_previa else "ejecutada"
        with engine.begin() as conn:
            if not base_previa:
                # DDL completo del archivo, sin parámetros (no lleva datos del
                # usuario). Cursor del driver sin argumentos: así los '%' del
                # SQL no se interpretan como marcadores.
                with conn.connection.driver_connection.cursor() as cur:
                    cur.execute(contenido)
            conn.execute(
                text("INSERT INTO migraciones_sql (archivo, sha256, modo) VALUES (:a, :h, :m)"),
                {"a": nombre, "h": huella, "m": modo},
            )
        log.info("SQL %s: %s", modo, nombre)
        aplicados.append(nombre)

    if not aplicados:
        log.info("Esquema al día (%d archivos registrados)", len(ya))
    return aplicados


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
        existe = conn.execute(
            text("SELECT 1 FROM usuarios WHERE username = :u"), {"u": usuario}
        ).first()
        if existe:
            log.info("Admin inicial: '%s' ya existe; no se modifica", usuario)
            return False
        conn.execute(
            text("""
                INSERT INTO usuarios (rol_id, username, email, nombre_completo, hashed_password, activo)
                SELECT r.id, :u, :e, :n, :h, TRUE FROM roles r WHERE r.nombre = 'admin'
            """),
            {"u": usuario, "e": email, "n": "Administrador inicial", "h": hash_password(clave)},
        )
    log.info("Admin inicial: creado '%s'", usuario)
    return True


def sembrar_redes(simular: bool = True) -> list[str]:
    """Importa y simula las redes activas que tengan .inp y aún no tengan nodos."""
    from epanet.importer import get_default_inp_path, importar

    with engine.connect() as conn:
        filas = conn.execute(text("""
            SELECT m.id, m.codigo
            FROM municipios m
            WHERE m.activo = TRUE
              AND NOT EXISTS (SELECT 1 FROM nodos n WHERE n.municipio_id = m.id)
            ORDER BY m.id
        """)).fetchall()

    importadas: list[str] = []
    for red_id, codigo in filas:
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
    from api.core.database import SessionLocal
    from api.services.confianza import recalcular_niveles

    with SessionLocal() as db:
        ids = [r[0] for r in db.execute(text(
            "SELECT DISTINCT municipio_id FROM nodos ORDER BY 1"
        ))]
        for red_id in ids:
            recalcular_niveles(db, red_id)
        db.commit()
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
        except Exception as exc:  # OperationalError de psycopg2 envuelto por SQLAlchemy
            ultimo = exc
            log.warning("Base no disponible (intento %d/%d): %s", n, intentos,
                        str(exc).strip().splitlines()[0] if str(exc).strip() else exc)
            engine.dispose()
            time.sleep(pausa_s)
    raise RuntimeError(f"La base no respondió después de {intentos} intentos: {ultimo}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--solo-esquema", action="store_true", help="Solo aplica sql/")
    parser.add_argument("--sin-simular", action="store_true", help="Importa redes sin simular")
    args = parser.parse_args()

    esperar_base()
    aplicar_esquema()
    if args.solo_esquema:
        return 0
    crear_admin_inicial()
    if os.getenv("INICIALIZAR_REDES", "true").lower() in ("1", "true", "si", "sí"):
        sembrar_redes(simular=not args.sin_simular)
    log.info("Inicialización terminada")
    return 0


if __name__ == "__main__":
    sys.exit(main())
