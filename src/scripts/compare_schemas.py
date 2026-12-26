# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Schema comparison (F9): a new database with `alembic upgrade head` must be identical to
the one created with the legacy SQL chain (`sql/legacy/`).

It compares from the PostgreSQL catalogue, without depending on the `pg_dump` version:
- extensions and schemas;
- tables, views, materialized views and sequences, with their columns in order (type,
  nullability, default value, identity, generated columns);
- constraints, indexes, view definitions, functions and triggers;
- comments of tables and columns;
- sequences (parameters and current value);
- data of every table with rows (seeds: `roles`, `audit_rules`, `report_templates`,
  `networks`, …), row by row.

Left out on purpose:
- the objects of extensions (PostGIS, topology), created by the extension;
- `alembic_version` (only in the Alembic database) and `migraciones_sql` (record of the
  `init` from before F9);
- owners and privileges (they depend on the user of each installation);
- in the data, the columns whose default is `now()`: they store the moment of the
  installation and never match between two databases.

Usage (creates two temporary databases on the server, compares them and deletes them):
    python -m scripts.compare_schemas --url-admin postgresql://usuario:clave@host:5432/postgres
"""

from __future__ import annotations

import argparse
import logging
import sys
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection, make_url

from api.core.connection import build_engine

log = logging.getLogger("comparar_esquemas")

EXCLUDED = ("alembic_version", "migraciones_sql")

# Objects that belong to an extension (not compared: the extension creates them)
_NOT_EXTENSION = """
    NOT EXISTS (SELECT 1 FROM pg_depend d
                 WHERE d.classid = {cat}::regclass AND d.objid = {oid} AND d.deptype = 'e')
"""


def _rows(conn: Connection, sql: str, **params: Any) -> list[tuple]:
    return [tuple(r) for r in conn.execute(text(sql), params).fetchall()]


def snapshot(conn: Connection) -> dict[str, Any]:
    """Everything that defines the schema and the seeds, in a comparable structure."""
    rel_ok = _NOT_EXTENSION.format(cat="'pg_class'", oid="c.oid")
    user_schemas = "n.nspname NOT LIKE 'pg\\_%' AND n.nspname <> 'information_schema'"
    excluded = ", ".join(f"'{t}'" for t in EXCLUDED)
    photo: dict[str, Any] = {}

    photo["extensiones"] = _rows(conn, "SELECT extname, extversion FROM pg_extension ORDER BY 1")
    photo["esquemas"] = _rows(conn, f"SELECT n.nspname FROM pg_namespace n WHERE {user_schemas} ORDER BY 1")
    photo["relaciones"] = _rows(
        conn,
        f"""
        SELECT n.nspname, c.relname, c.relkind, c.relpersistence
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE {user_schemas} AND c.relkind IN ('r','p','v','m','S','f') AND {rel_ok}
           AND c.relname NOT IN ({excluded}) AND c.relname NOT LIKE '%alembic_version%'
         ORDER BY 1, 2
    """,
    )
    photo["columnas"] = _rows(
        conn,
        f"""
        SELECT n.nspname, c.relname, a.attnum, a.attname, format_type(a.atttypid, a.atttypmod),
               a.attnotnull, pg_get_expr(ad.adbin, ad.adrelid), a.attidentity, a.attgenerated
          FROM pg_attribute a
          JOIN pg_class c ON c.oid = a.attrelid JOIN pg_namespace n ON n.oid = c.relnamespace
          LEFT JOIN pg_attrdef ad ON ad.adrelid = a.attrelid AND ad.adnum = a.attnum
         WHERE {user_schemas} AND c.relkind IN ('r','p','v','m','f') AND {rel_ok}
           AND c.relname NOT IN ({excluded}) AND a.attnum > 0 AND NOT a.attisdropped
         ORDER BY 1, 2, 3
    """,
    )
    photo["restricciones"] = _rows(
        conn,
        f"""
        SELECT n.nspname, c.relname, k.conname, k.contype, pg_get_constraintdef(k.oid)
          FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE {user_schemas} AND {rel_ok} AND c.relname NOT IN ({excluded})
         ORDER BY 1, 2, 3
    """,
    )
    photo["indices"] = _rows(
        conn,
        f"""
        SELECT n.nspname, c.relname, pg_get_indexdef(i.indexrelid)
          FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE {user_schemas} AND {_NOT_EXTENSION.format(cat="'pg_class'", oid="i.indrelid")}
           AND i.indrelid::regclass::text NOT IN ({excluded})
         ORDER BY 1, 2
    """,
    )
    photo["vistas"] = _rows(
        conn,
        f"""
        SELECT n.nspname, c.relname, pg_get_viewdef(c.oid, true)
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE {user_schemas} AND c.relkind IN ('v','m') AND {rel_ok}
         ORDER BY 1, 2
    """,
    )
    photo["funciones"] = _rows(
        conn,
        f"""
        SELECT n.nspname, p.proname, pg_get_function_identity_arguments(p.oid), pg_get_functiondef(p.oid)
          FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
         WHERE {user_schemas} AND p.prokind IN ('f','p','w')
           AND {_NOT_EXTENSION.format(cat="'pg_proc'", oid="p.oid")}
         ORDER BY 1, 2, 3
    """,
    )
    photo["triggers"] = _rows(
        conn,
        f"""
        SELECT n.nspname, c.relname, t.tgname, pg_get_triggerdef(t.oid)
          FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE NOT t.tgisinternal AND {user_schemas} AND {rel_ok}
         ORDER BY 1, 2, 3
    """,
    )
    photo["comentarios"] = _rows(
        conn,
        f"""
        SELECT n.nspname, c.relname, d.objsubid, d.description
          FROM pg_description d JOIN pg_class c ON c.oid = d.objoid AND d.classoid = 'pg_class'::regclass
          JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE {user_schemas} AND {rel_ok}
         ORDER BY 1, 2, 3
    """,
    )
    photo["secuencias"] = _rows(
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
    photo["datos"] = data(conn)
    return photo


def tables_with_data(conn: Connection) -> list[tuple]:
    """User base tables (not from extensions) with at least one row: (schema, table)."""
    excluded = ", ".join(f"'{t}'" for t in EXCLUDED)
    tables = _rows(
        conn,
        f"""
        SELECT n.nspname, c.relname
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE c.relkind IN ('r','p') AND n.nspname NOT LIKE 'pg\\_%' AND n.nspname <> 'information_schema'
           AND {_NOT_EXTENSION.format(cat="'pg_class'", oid="c.oid")} AND c.relname NOT IN ({excluded})
           AND NOT c.relispartition
         ORDER BY 1, 2
    """,
    )
    with_rows: list[tuple] = []
    for schema, table in tables:
        found_count = conn.execute(text(f'SELECT EXISTS (SELECT 1 FROM "{schema}"."{table}")')).scalar()
        if found_count:
            with_rows.append((schema, table))
    return with_rows


def data_columns(conn: Connection, schema: str, table: str) -> list[tuple]:
    """Columns that are copied and compared: (name, type). Without generated ones or those with `now()` as default."""
    return _rows(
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
        e=schema,
        t=table,
    )


def data(conn: Connection) -> dict[str, Any]:
    """Rows of each table with data, as sorted text (without the `now()` columns)."""
    output: dict[str, Any] = {}
    for schema, table in tables_with_data(conn):
        cols = [c for c, _ in data_columns(conn, schema, table)]
        items = ", ".join(f'"{c}"' for c in cols)
        rows = (
            conn.execute(text(f'SELECT ROW({items})::text AS f FROM "{schema}"."{table}" ORDER BY 1')).scalars().all()
        )
        output[f"{schema}.{table}"] = {"columnas": cols, "filas": rows}
    return output


def differences(a: dict[str, Any], b: dict[str, Any], name_a: str = "legado", name_b: str = "alembic") -> list[str]:
    """Readable list of differences (empty if they are identical)."""
    output: list[str] = []
    for key in sorted(set(a) | set(b)):
        goes, vb = a.get(key), b.get(key)
        if goes == vb:
            continue
        if isinstance(goes, list) and isinstance(vb, list):
            sa, sb = set(goes), set(vb)
            for x in sorted(sa - sb, key=str)[:20]:
                output.append(f"{key}: solo en {name_a}: {x}")
            for x in sorted(sb - sa, key=str)[:20]:
                output.append(f"{key}: solo en {name_b}: {x}")
            if sa == sb:
                output.append(f"{key}: mismo contenido en distinto orden")
        elif isinstance(goes, dict) and isinstance(vb, dict):
            for t in sorted(set(goes) | set(vb)):
                if goes.get(t) != vb.get(t):
                    output.append(
                        f"{key}.{t}: difiere ({name_a}: {str(goes.get(t))[:200]} | {name_b}: {str(vb.get(t))[:200]})"
                    )
        else:
            output.append(f"{key}: difiere")
    return output


def _create_database(url_admin: str, name: str) -> str:
    admin = build_engine(url_admin, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    return make_url(url_admin).set(database=name).render_as_string(hide_password=False)


def _drop_database(url_admin: str, name: str) -> None:
    admin = build_engine(url_admin, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    admin.dispose()


def compare_new_databases(url_admin: str) -> list[str]:
    """Database with the legacy chain stamped + `upgrade head` against a new database with `upgrade head`."""
    from scripts.legacy_schema import apply_chain
    from scripts.migrations import stamp, update

    suffix = uuid.uuid4().hex[:8]
    legacy_count, alembic_count = f"aq_cmp_legado_{suffix}", f"aq_cmp_alembic_{suffix}"
    try:
        legacy_url = _create_database(url_admin, legacy_count)
        url_alembic = _create_database(url_admin, alembic_count)
        legacy_schema = build_engine(legacy_url)
        apply_chain(legacy_schema)
        # Path of a database from before F9 (the init's one): it is stamped at the base revision and goes on with the
        # new revisions (F10a: since there are revisions after the base, it is compared this way and not with the chain
        # alone).
        stamp(legacy_url)
        update(legacy_url)
        update(url_alembic)
        alembic_schema = build_engine(url_alembic)
        with legacy_schema.connect() as ca, alembic_schema.connect() as cb:
            diff = differences(snapshot(ca), snapshot(cb))
        legacy_schema.dispose()
        alembic_schema.dispose()
        return diff
    finally:
        _drop_database(url_admin, legacy_count)
        _drop_database(url_admin, alembic_count)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    p = argparse.ArgumentParser(description="Compara la cadena SQL legada con alembic upgrade head")
    p.add_argument(
        "--url-admin", required=True, help="URL con permiso para crear bases (p. ej. la base 'postgres' del servidor)"
    )
    args = p.parse_args()
    diff = compare_new_databases(args.url_admin)
    if diff:
        for d in diff:
            log.error("✗ %s", d)
        log.error("Los esquemas NO son idénticos (%d diferencias)", len(diff))
        return 1
    log.info(
        "✓ upgrade head es idéntico a la cadena legada estampada y actualizada (esquema, vistas, funciones, triggers, índices y semillas)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
