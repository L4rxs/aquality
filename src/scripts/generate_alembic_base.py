# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Generates `alembic/sql/0001_esquema_base.sql`, the SQL of the Alembic base revision,
from a database created with the legacy chain (F9).

It does not run in production: it was used once to create the base revision and stays so
it can be reproduced or audited. The schema comparison (`scripts.compare_schemas`, in CI
and in the tests) guarantees that the generated file is still identical to the chain.

Steps:
1. Schema with `pg_dump --schema-only --no-owner --no-privileges` (the command is passed
   in, e.g. through `docker exec` with the postgis/postgis:15-3.3 image (F26: 18-3.6) of
   the compose files, so the SQL is from the same PostgreSQL version).
2. Seed data: one INSERT per row of each table with data, in foreign key order, with each
   value in its text and its type; the columns with `now()` as default are left out (they
   take the date of the installation, as in the chain).
3. Value of each sequence (`setval`).
4. The conditional `GRANT` to `bmuser` of `011_tiles_views.sql` (pg_dump does not copy it
   with --no-privileges and in the chain it depends on the role existing).

Usage:
    PYTHONPATH=src python -m scripts.generate_alembic_base \\
        --url postgresql://usuario:clave@127.0.0.1:5434/cadena \\
        --pg-dump "docker exec aq_pg15 pg_dump -U usuario -d cadena"
"""

from __future__ import annotations

import argparse
import re
import shlex
import subprocess
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Connection

from api.core.connection import build_engine
from scripts.compare_schemas import data_columns, tables_with_data

ROOT = Path(__file__).resolve().parents[2]
DESTINATION = ROOT / "alembic" / "sql" / "0001_esquema_base.sql"

GRANT_BMUSER = """
-- Permisos para el rol histórico de desarrollo, solo si existe (de 011_tiles_views.sql).
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bmuser') THEN
        GRANT SELECT ON public.mvt_tuberias TO bmuser;
        GRANT SELECT ON public.mvt_nodos TO bmuser;
    END IF;
END $$;
"""


# `col IN ('a', 'b')` on a varchar is stored as
#   ((col)::text = ANY ((ARRAY['a'::character varying, ...])::text[]))
# but pg_dump rewrites it in that form and, when it is loaded again, PostgreSQL stores it as
# ANY (ARRAY[('a'::character varying)::text, ...]): same effect, another tree. It is put back
# in the original form so the catalogue is identical.
_ANY_VARCHAR = re.compile(
    r"\(\((\w+)\)::text = ANY \(\(ARRAY\[((?:'(?:[^']|'')*'::character varying(?:, )?)+)\]\)::text\[\]\)\)"
)


def _to_in_shape(m: re.Match[str]) -> str:
    literals = re.findall(r"'(?:[^']|'')*'(?=::character varying)", m.group(2))
    return f"({m.group(1)} IN ({', '.join(literals)}))"


def clean_dump(sql: str) -> str:
    """Removes from the dump what is not server SQL or depends on the machine."""
    lines = []
    for ln in sql.splitlines():
        # psql meta-commands of recent pg_dump versions (\restrict, \unrestrict)
        if ln.startswith("\\"):
            continue
        # pg_dump/server version: it changes with each patch and is not schema
        if ln.startswith("-- Dumped from database version") or ln.startswith("-- Dumped by pg_dump version"):
            continue
        lines.append(ln)
    text_value = _ANY_VARCHAR.sub(_to_in_shape, "\n".join(lines))
    # The postgis/postgis image creates the extensions (and the `topology` schema) in its initdb, in the database of
    # the compose file: as in the chain (IF NOT EXISTS), it must not fail if they already exist.
    text_value = re.sub(r"^CREATE SCHEMA (\w+);$", r"CREATE SCHEMA IF NOT EXISTS \1;", text_value, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", text_value).strip() + "\n"


def order_by_keys(conn: Connection, tables: list[tuple]) -> list[tuple]:
    """Sorts the tables so each one goes after those it references."""
    names = {f"{e}.{t}" for e, t in tables}
    deps: dict[str, set[str]] = {n: set() for n in names}
    for child, parent in conn.execute(
        text("""
        SELECT cn.nspname || '.' || c.relname, pn.nspname || '.' || p.relname
          FROM pg_constraint k
          JOIN pg_class c ON c.oid = k.conrelid JOIN pg_namespace cn ON cn.oid = c.relnamespace
          JOIN pg_class p ON p.oid = k.confrelid JOIN pg_namespace pn ON pn.oid = p.relnamespace
         WHERE k.contype = 'f'
    """)
    ):
        if child in deps and parent in names and parent != child:
            deps[child].add(parent)
    order: list[str] = []
    pending = dict(deps)
    while pending:
        ready = sorted(n for n, d in pending.items() if not (d - set(order)))
        if not ready:
            raise RuntimeError(f"Ciclo de llaves foráneas entre {sorted(pending)}")
        order.extend(ready)
        for n in ready:
            del pending[n]
    return [tuple(n.split(".", 1)) for n in order]


def _literal(value: object, kind: str) -> str:
    if value is None:
        return "NULL"
    return "'" + str(value).replace("'", "''") + "'::" + kind


def seed_data(conn: Connection) -> str:
    parts: list[str] = ["-- Datos semilla de la cadena legada (sin las columnas con now() por defecto)."]
    for schema, table in order_by_keys(conn, tables_with_data(conn)):
        cols = data_columns(conn, schema, table)
        always_identity = conn.execute(
            text("""
            SELECT EXISTS (SELECT 1 FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
                            JOIN pg_namespace n ON n.oid = c.relnamespace
                           WHERE n.nspname = :e AND c.relname = :t AND a.attidentity = 'a')
        """),
            {"e": schema, "t": table},
        ).scalar()
        items = ", ".join(f'"{c}"' for c, _ in cols)
        cols_text = ", ".join(f'"{c}"::text' for c, _ in cols)
        rows = conn.execute(
            text(f'SELECT {cols_text} FROM "{schema}"."{table}" ORDER BY ROW({items})::text')
        ).fetchall()
        parts.append(f"\n-- {schema}.{table}: {len(rows)} filas")
        about = " OVERRIDING SYSTEM VALUE" if always_identity else ""
        for f in rows:
            values = ", ".join(_literal(v, t) for v, (_, t) in zip(f, cols, strict=True))
            parts.append(f'INSERT INTO "{schema}"."{table}" ({items}){about} VALUES ({values});')
    return "\n".join(parts) + "\n"


def sequences(conn: Connection) -> str:
    rows = conn.execute(
        text("""
        SELECT schemaname, sequencename, last_value
          FROM pg_sequences s
         WHERE schemaname NOT LIKE 'pg\\_%' AND schemaname <> 'information_schema'
           AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass
                            AND d.objid = (quote_ident(s.schemaname) || '.' || quote_ident(s.sequencename))::regclass
                            AND d.deptype = 'e')
         ORDER BY 1, 2
    """)
    ).fetchall()
    parts = ["-- Valor de cada secuencia al terminar la cadena legada."]
    for schema, name, last in rows:
        if last is None:
            continue  # never used: it stays as the schema creates it
        parts.append(f'SELECT pg_catalog.setval(\'"{schema}"."{name}"\', {int(last)}, true);')
    return "\n".join(parts) + "\n"


def generate(url: str, pg_dump: str) -> str:
    dump = subprocess.run(
        shlex.split(pg_dump) + ["--schema-only", "--no-owner", "--no-privileges"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    engine = build_engine(url)
    with engine.connect() as conn:
        # With an empty search_path, format_type() qualifies the types (public.geometry): the dump also runs with an
        # empty search_path.
        conn.execute(text("SET search_path = ''"))
        data = seed_data(conn)
        sec = sequences(conn)
    engine.dispose()
    header = (
        "-- Aquality — revisión base de Alembic (0001_esquema_base), F9.\n"
        "-- Generado por scripts/generate_alembic_base.py desde la cadena legada (sql/legacy/,\n"
        "-- schema.sql hasta 027_planes_visita.sql). No editar a mano: toda migración nueva\n"
        "-- es una revisión nueva en alembic/versions/.\n\n"
    )
    return header + clean_dump(dump) + "\n" + data + "\n" + sec + GRANT_BMUSER + "\nRESET ALL;\n"


def main() -> int:
    p = argparse.ArgumentParser(description="Genera el SQL de la revisión base de Alembic")
    p.add_argument("--url", required=True, help="Base creada con la cadena legada")
    p.add_argument("--pg-dump", required=True, help="Comando pg_dump contra esa misma base")
    p.add_argument("--destino", default=str(DESTINATION))
    args = p.parse_args()
    Path(args.destino).write_text(generate(args.url, args.pg_dump), encoding="utf-8")
    print(f"Escrito {args.destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
