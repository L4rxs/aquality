# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Comparación de esquemas (F9): una base nueva con `alembic upgrade head` debe ser
idéntica a la creada con la cadena SQL legada (`sql/legacy/`).

Se compara desde el catálogo de PostgreSQL, sin depender de la versión de
`pg_dump`:
- extensiones y esquemas;
- tablas, vistas, vistas materializadas y secuencias, con sus columnas en orden
  (tipo, nulidad, valor por defecto, identidad, columnas generadas);
- restricciones, índices, definiciones de vistas, funciones y triggers;
- comentarios de tablas y columnas;
- secuencias (parámetros y valor actual);
- datos de todas las tablas con filas (semillas: `roles`, `audit_rules`,
  `plantillas_reportes`, `municipios`, …), fila por fila.

Fuera de la comparación, a propósito:
- los objetos de extensiones (PostGIS, topology), que los crea la extensión;
- `alembic_version` (solo en la base de Alembic) y `migraciones_sql` (registro
  del `init` anterior a F9);
- dueños y privilegios (dependen del usuario de cada instalación);
- en los datos, las columnas cuyo valor por defecto es `now()`: guardan el
  momento de la instalación y nunca coinciden entre dos bases.

Uso (crea dos bases temporales en el servidor, compara y las borra):
    python -m scripts.comparar_esquemas --url-admin postgresql://usuario:clave@host:5432/postgres
"""

from __future__ import annotations

import argparse
import logging
import sys
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection, make_url

from api.core.conexion import crear_engine

log = logging.getLogger("comparar_esquemas")

EXCLUIDAS = ("alembic_version", "migraciones_sql")

# Objetos que pertenecen a una extensión (no se comparan: los crea la extensión)
_NO_EXTENSION = """
    NOT EXISTS (SELECT 1 FROM pg_depend d
                 WHERE d.classid = {cat}::regclass AND d.objid = {oid} AND d.deptype = 'e')
"""


def _filas(conn: Connection, sql: str, **params: Any) -> list[tuple]:
    return [tuple(r) for r in conn.execute(text(sql), params).fetchall()]


def instantanea(conn: Connection) -> dict[str, Any]:
    """Todo lo que define el esquema y las semillas, en una estructura comparable."""
    rel_ok = _NO_EXTENSION.format(cat="'pg_class'", oid="c.oid")
    esquemas_usuario = "n.nspname NOT LIKE 'pg\\_%' AND n.nspname <> 'information_schema'"
    excluidas = ", ".join(f"'{t}'" for t in EXCLUIDAS)
    foto: dict[str, Any] = {}

    foto["extensiones"] = _filas(conn, "SELECT extname, extversion FROM pg_extension ORDER BY 1")
    foto["esquemas"] = _filas(conn, f"SELECT n.nspname FROM pg_namespace n WHERE {esquemas_usuario} ORDER BY 1")
    foto["relaciones"] = _filas(
        conn,
        f"""
        SELECT n.nspname, c.relname, c.relkind, c.relpersistence
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE {esquemas_usuario} AND c.relkind IN ('r','p','v','m','S','f') AND {rel_ok}
           AND c.relname NOT IN ({excluidas}) AND c.relname NOT LIKE '%alembic_version%'
         ORDER BY 1, 2
    """,
    )
    foto["columnas"] = _filas(
        conn,
        f"""
        SELECT n.nspname, c.relname, a.attnum, a.attname, format_type(a.atttypid, a.atttypmod),
               a.attnotnull, pg_get_expr(ad.adbin, ad.adrelid), a.attidentity, a.attgenerated
          FROM pg_attribute a
          JOIN pg_class c ON c.oid = a.attrelid JOIN pg_namespace n ON n.oid = c.relnamespace
          LEFT JOIN pg_attrdef ad ON ad.adrelid = a.attrelid AND ad.adnum = a.attnum
         WHERE {esquemas_usuario} AND c.relkind IN ('r','p','v','m','f') AND {rel_ok}
           AND c.relname NOT IN ({excluidas}) AND a.attnum > 0 AND NOT a.attisdropped
         ORDER BY 1, 2, 3
    """,
    )
    foto["restricciones"] = _filas(
        conn,
        f"""
        SELECT n.nspname, c.relname, k.conname, k.contype, pg_get_constraintdef(k.oid)
          FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE {esquemas_usuario} AND {rel_ok} AND c.relname NOT IN ({excluidas})
         ORDER BY 1, 2, 3
    """,
    )
    foto["indices"] = _filas(
        conn,
        f"""
        SELECT n.nspname, c.relname, pg_get_indexdef(i.indexrelid)
          FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE {esquemas_usuario} AND {_NO_EXTENSION.format(cat="'pg_class'", oid="i.indrelid")}
           AND i.indrelid::regclass::text NOT IN ({excluidas})
         ORDER BY 1, 2
    """,
    )
    foto["vistas"] = _filas(
        conn,
        f"""
        SELECT n.nspname, c.relname, pg_get_viewdef(c.oid, true)
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE {esquemas_usuario} AND c.relkind IN ('v','m') AND {rel_ok}
         ORDER BY 1, 2
    """,
    )
    foto["funciones"] = _filas(
        conn,
        f"""
        SELECT n.nspname, p.proname, pg_get_function_identity_arguments(p.oid), pg_get_functiondef(p.oid)
          FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
         WHERE {esquemas_usuario} AND p.prokind IN ('f','p','w')
           AND {_NO_EXTENSION.format(cat="'pg_proc'", oid="p.oid")}
         ORDER BY 1, 2, 3
    """,
    )
    foto["triggers"] = _filas(
        conn,
        f"""
        SELECT n.nspname, c.relname, t.tgname, pg_get_triggerdef(t.oid)
          FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE NOT t.tgisinternal AND {esquemas_usuario} AND {rel_ok}
         ORDER BY 1, 2, 3
    """,
    )
    foto["comentarios"] = _filas(
        conn,
        f"""
        SELECT n.nspname, c.relname, d.objsubid, d.description
          FROM pg_description d JOIN pg_class c ON c.oid = d.objoid AND d.classoid = 'pg_class'::regclass
          JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE {esquemas_usuario} AND {rel_ok}
         ORDER BY 1, 2, 3
    """,
    )
    foto["secuencias"] = _filas(
        conn,
        """
        SELECT s.schemaname, s.sequencename, s.data_type::text, s.start_value, s.increment_by, s.max_value,
               s.min_value, s.cycle, s.last_value
          FROM pg_sequences s
         WHERE s.schemaname NOT LIKE 'pg\\_%' AND s.schemaname <> 'information_schema'
           AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass
                            AND d.objid = (quote_ident(s.schemaname) || '.' || quote_ident(s.sequencename))::regclass
                            AND d.deptype = 'e')
         ORDER BY 1, 2
    """,
    )
    foto["datos"] = datos(conn)
    return foto


def tablas_con_datos(conn: Connection) -> list[tuple]:
    """Tablas base de usuario (no de extensiones) con al menos una fila: (esquema, tabla)."""
    excluidas = ", ".join(f"'{t}'" for t in EXCLUIDAS)
    tablas = _filas(
        conn,
        f"""
        SELECT n.nspname, c.relname
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE c.relkind IN ('r','p') AND n.nspname NOT LIKE 'pg\\_%' AND n.nspname <> 'information_schema'
           AND {_NO_EXTENSION.format(cat="'pg_class'", oid="c.oid")} AND c.relname NOT IN ({excluidas})
           AND NOT c.relispartition
         ORDER BY 1, 2
    """,
    )
    con: list[tuple] = []
    for esquema, tabla in tablas:
        hay = conn.execute(text(f'SELECT EXISTS (SELECT 1 FROM "{esquema}"."{tabla}")')).scalar()
        if hay:
            con.append((esquema, tabla))
    return con


def columnas_de_datos(conn: Connection, esquema: str, tabla: str) -> list[tuple]:
    """Columnas que se copian y comparan: (nombre, tipo). Sin generadas ni las de `now()` por defecto."""
    return _filas(
        conn,
        """
        SELECT a.attname, format_type(a.atttypid, a.atttypmod)
          FROM pg_attribute a
          JOIN pg_class c ON c.oid = a.attrelid JOIN pg_namespace n ON n.oid = c.relnamespace
          LEFT JOIN pg_attrdef ad ON ad.adrelid = a.attrelid AND ad.adnum = a.attnum
         WHERE n.nspname = :e AND c.relname = :t AND a.attnum > 0 AND NOT a.attisdropped AND a.attgenerated = ''
           AND COALESCE(lower(pg_get_expr(ad.adbin, ad.adrelid)), '') NOT SIMILAR TO '%(now\\(\\)|current_timestamp)%'
         ORDER BY a.attnum
    """,
        e=esquema,
        t=tabla,
    )


def datos(conn: Connection) -> dict[str, Any]:
    """Filas de cada tabla con datos, como texto ordenado (sin las columnas de `now()`)."""
    salida: dict[str, Any] = {}
    for esquema, tabla in tablas_con_datos(conn):
        cols = [c for c, _ in columnas_de_datos(conn, esquema, tabla)]
        lista = ", ".join(f'"{c}"' for c in cols)
        filas = (
            conn.execute(text(f'SELECT ROW({lista})::text AS f FROM "{esquema}"."{tabla}" ORDER BY 1')).scalars().all()
        )
        salida[f"{esquema}.{tabla}"] = {"columnas": cols, "filas": filas}
    return salida


def diferencias(a: dict[str, Any], b: dict[str, Any], nombre_a: str = "legado", nombre_b: str = "alembic") -> list[str]:
    """Lista legible de diferencias (vacía si son idénticas)."""
    salida: list[str] = []
    for clave in sorted(set(a) | set(b)):
        va, vb = a.get(clave), b.get(clave)
        if va == vb:
            continue
        if isinstance(va, list) and isinstance(vb, list):
            sa, sb = set(va), set(vb)
            for x in sorted(sa - sb, key=str)[:20]:
                salida.append(f"{clave}: solo en {nombre_a}: {x}")
            for x in sorted(sb - sa, key=str)[:20]:
                salida.append(f"{clave}: solo en {nombre_b}: {x}")
            if sa == sb:
                salida.append(f"{clave}: mismo contenido en distinto orden")
        elif isinstance(va, dict) and isinstance(vb, dict):
            for t in sorted(set(va) | set(vb)):
                if va.get(t) != vb.get(t):
                    salida.append(
                        f"{clave}.{t}: difiere ({nombre_a}: {str(va.get(t))[:200]} | "
                        f"{nombre_b}: {str(vb.get(t))[:200]})"
                    )
        else:
            salida.append(f"{clave}: difiere")
    return salida


def _crear_base(url_admin: str, nombre: str) -> str:
    admin = crear_engine(url_admin, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{nombre}"'))
    admin.dispose()
    return make_url(url_admin).set(database=nombre).render_as_string(hide_password=False)


def _borrar_base(url_admin: str, nombre: str) -> None:
    admin = crear_engine(url_admin, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{nombre}" WITH (FORCE)'))
    admin.dispose()


def comparar_bases_nuevas(url_admin: str) -> list[str]:
    """Base con la cadena legada estampada + `upgrade head` contra una base nueva con `upgrade head`."""
    from scripts.esquema_legado import aplicar_cadena
    from scripts.migraciones import actualizar, estampar

    sufijo = uuid.uuid4().hex[:8]
    n_legado, n_alembic = f"aq_cmp_legado_{sufijo}", f"aq_cmp_alembic_{sufijo}"
    try:
        url_legado = _crear_base(url_admin, n_legado)
        url_alembic = _crear_base(url_admin, n_alembic)
        e_legado = crear_engine(url_legado)
        aplicar_cadena(e_legado)
        # Camino de una base anterior a F9 (el del init): se estampa en la
        # revisión base y sigue con las revisiones nuevas (F10a: desde que hay
        # revisiones después de la base, se compara así y no la cadena sola).
        estampar(url_legado)
        actualizar(url_legado)
        actualizar(url_alembic)
        e_alembic = crear_engine(url_alembic)
        with e_legado.connect() as ca, e_alembic.connect() as cb:
            dif = diferencias(instantanea(ca), instantanea(cb))
        e_legado.dispose()
        e_alembic.dispose()
        return dif
    finally:
        _borrar_base(url_admin, n_legado)
        _borrar_base(url_admin, n_alembic)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    p = argparse.ArgumentParser(description="Compara la cadena SQL legada con alembic upgrade head")
    p.add_argument(
        "--url-admin", required=True, help="URL con permiso para crear bases (p. ej. la base 'postgres' del servidor)"
    )
    args = p.parse_args()
    dif = comparar_bases_nuevas(args.url_admin)
    if dif:
        for d in dif:
            log.error("✗ %s", d)
        log.error("Los esquemas NO son idénticos (%d diferencias)", len(dif))
        return 1
    log.info(
        "✓ upgrade head es idéntico a la cadena legada estampada y actualizada (esquema, vistas, funciones, triggers, índices y semillas)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
