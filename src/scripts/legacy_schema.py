# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Cadena SQL anterior a Alembic (F9), congelada en `sql/legacy/`.

Hasta F9 el esquema se creaba aplicando a mano los archivos de `sql/` en este
orden (servicio `init` de producción y montajes de `docker-entrypoint-initdb.d`
del compose de desarrollo). Desde F9 el único camino es Alembic: la revisión
base `0001_esquema_base` es el resultado exacto de esta cadena.

Este módulo se conserva para tres cosas, y nada más:
- llevar al estado de la revisión base una instalación vieja que todavía no
  tiene todos los archivos (`completar_base_legada`), antes de estamparla;
- reconocer una base con el esquema actual pero sin Alembic (`es_base_legada`);
- construir la base de referencia para comparar esquemas en CI y en los tests
  (`aplicar_cadena`).

No se agregan archivos nuevos aquí: toda migración nueva es una revisión de
Alembic (regla de la sección 1.1 del plan).
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

log = logging.getLogger(__name__)

RAIZ = Path(__file__).resolve().parents[2]
DIR_LEGADO = RAIZ / "sql" / "legacy"

# Orden histórico del `init` y del compose de desarrollo. Fuera de la cadena (y
# por eso fuera del esquema actual) quedaron, desde antes de F9:
# 006_fix_nodos_scope_por_municipio.sql (la llave compuesta ya está en schema),
# 010_bi_materialized_views.sql (errores previos) y 011_bi_readonly_user.sql
# (crea un rol con contraseña fija). Ver sql/legacy/README.md.
ORDEN_SQL: list[str] = [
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

ULTIMO_LEGADO = ORDEN_SQL[-1]

# Huella del esquema de la última migración legada (027): sin ella, la base no
# está en el estado de la revisión base y no se puede estampar.
MARCAS_ESQUEMA_ACTUAL = (
    "SELECT to_regclass('public.planes_visita_enlaces') IS NOT NULL",
    "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' "
    "AND table_name = 'mediciones_campo' AND column_name = 'plan_visita_id')",
)


def _ejecutar_archivo(conn: Connection, contenido: str) -> None:
    """DDL completo de un archivo, por el cursor del driver y sin parámetros (los '%' y ':' son literales)."""
    driver = conn.connection.driver_connection
    assert driver is not None, "conexión del driver no disponible"
    with driver.cursor() as cur:
        cur.execute(contenido)


def aplicar_cadena(engine: Engine, carpeta: Path | None = None) -> None:
    """Aplica la cadena completa sobre una base vacía (base de referencia para comparar)."""
    carpeta = carpeta or DIR_LEGADO
    for nombre in ORDEN_SQL:
        with engine.begin() as conn:
            _ejecutar_archivo(conn, (carpeta / nombre).read_text(encoding="utf-8"))


def tiene_esquema(conn: Connection) -> bool:
    """¿Hay un esquema de Aquality (anterior o posterior a F9)?"""
    return bool(conn.execute(text("SELECT to_regclass('public.municipios') IS NOT NULL")).scalar())


def es_base_legada(conn: Connection) -> bool:
    """Esquema actual completo (hasta la 027) y sin tabla de Alembic."""
    if conn.execute(text("SELECT to_regclass('public.alembic_version') IS NOT NULL")).scalar():
        return False
    return tiene_esquema(conn) and all(conn.execute(text(q)).scalar() for q in MARCAS_ESQUEMA_ACTUAL)


def archivos_registrados(conn: Connection) -> list[str]:
    """Archivos legados registrados por el `init` anterior a F9 (`migraciones_sql`), si existe."""
    if not conn.execute(text("SELECT to_regclass('public.migraciones_sql') IS NOT NULL")).scalar():
        return []
    return [r[0] for r in conn.execute(text("SELECT archivo FROM migraciones_sql"))]


def completar_base_legada(engine: Engine, carpeta: Path | None = None) -> list[str]:
    """
    Aplica los archivos legados que le faltan a una base instalada con el `init`
    anterior a F9 (registrados en `migraciones_sql`), para dejarla en el estado
    de la revisión base. Devuelve los aplicados.

    Solo actúa si la base tiene `migraciones_sql`: sin ese registro no se sabe
    qué tiene, y se decide con `es_base_legada`.
    """
    carpeta = carpeta or DIR_LEGADO
    with engine.connect() as conn:
        ya = set(archivos_registrados(conn))
    if not ya:
        return []
    aplicados: list[str] = []
    for nombre in ORDEN_SQL:
        if nombre in ya:
            continue
        contenido = (carpeta / nombre).read_text(encoding="utf-8")
        with engine.begin() as conn:
            _ejecutar_archivo(conn, contenido)
            conn.execute(
                text("INSERT INTO migraciones_sql (archivo, sha256, modo) VALUES (:a, :h, 'ejecutada')"),
                {"a": nombre, "h": hashlib.sha256(contenido.encode("utf-8")).hexdigest()},
            )
        log.info("SQL legado aplicado antes de estampar: %s", nombre)
        aplicados.append(nombre)
    return aplicados


def migraciones_conocidas() -> list[str]:
    """Nombres de la cadena (para validar respaldos anteriores a F9)."""
    return list(ORDEN_SQL)


def describir(conn: Connection) -> dict[str, Any]:
    """Estado de la base para los mensajes del `init` y del comando manual."""
    version = None
    if conn.execute(text("SELECT to_regclass('public.alembic_version') IS NOT NULL")).scalar():
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    return {
        "alembic": version,
        "esquema": tiene_esquema(conn),
        "legada_completa": es_base_legada(conn),
        "registro_legado": len(archivos_registrados(conn)),
    }
