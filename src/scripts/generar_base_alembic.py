# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Genera `alembic/sql/0001_esquema_base.sql`, el SQL de la revisión base de
Alembic, a partir de una base creada con la cadena legada (F9).

No se corre en producción: se usó una vez para crear la revisión base y queda
para poder reproducirla o auditarla. La comparación de esquemas
(`scripts.comparar_esquemas`, en CI y en los tests) garantiza que el archivo
generado sigue siendo idéntico a la cadena.

Pasos:
1. Esquema con `pg_dump --schema-only --no-owner --no-privileges` (se pasa el
   comando, p. ej. por `docker exec` con la imagen postgis/postgis:15-3.3 (F26: 18-3.6) de los
   compose, para que el SQL sea de la misma versión de PostgreSQL).
2. Datos semilla: un INSERT por fila de cada tabla con datos, en orden de
   llaves foráneas, con cada valor en su texto y su tipo; las columnas con
   `now()` por defecto se omiten (toman la fecha de la instalación, como en la
   cadena).
3. Valor de cada secuencia (`setval`).
4. El `GRANT` condicional a `bmuser` de `011_tiles_views.sql` (pg_dump no lo
   copia con --no-privileges y en la cadena depende de que el rol exista).

Uso:
    PYTHONPATH=src python -m scripts.generar_base_alembic \\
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
from scripts.comparar_esquemas import columnas_de_datos, tablas_con_datos

RAIZ = Path(__file__).resolve().parents[2]
DESTINO = RAIZ / "alembic" / "sql" / "0001_esquema_base.sql"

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


# `col IN ('a', 'b')` sobre un varchar se guarda como
#   ((col)::text = ANY ((ARRAY['a'::character varying, ...])::text[]))
# pero pg_dump lo reescribe con esa forma y, al volver a cargarlo, PostgreSQL lo
# guarda como ANY (ARRAY[('a'::character varying)::text, ...]): mismo efecto,
# otro árbol. Se devuelve a la forma original para que el catálogo sea idéntico.
_ANY_VARCHAR = re.compile(
    r"\(\((\w+)\)::text = ANY \(\(ARRAY\[((?:'(?:[^']|'')*'::character varying(?:, )?)+)\]\)::text\[\]\)\)"
)


def _a_forma_in(m: re.Match[str]) -> str:
    literales = re.findall(r"'(?:[^']|'')*'(?=::character varying)", m.group(2))
    return f"({m.group(1)} IN ({', '.join(literales)}))"


def limpiar_volcado(sql: str) -> str:
    """Quita del volcado lo que no es SQL de servidor o depende de la máquina."""
    lineas = []
    for ln in sql.splitlines():
        # Metacomandos de psql de pg_dump recientes (\restrict, \unrestrict)
        if ln.startswith("\\"):
            continue
        # Versión de pg_dump/servidor: cambia con cada parche y no es esquema
        if ln.startswith("-- Dumped from database version") or ln.startswith("-- Dumped by pg_dump version"):
            continue
        lineas.append(ln)
    texto = _ANY_VARCHAR.sub(_a_forma_in, "\n".join(lineas))
    # La imagen postgis/postgis crea en su initdb las extensiones (y el esquema
    # `topology`) en la base del compose: como en la cadena (IF NOT EXISTS), no
    # debe fallar si ya existen.
    texto = re.sub(r"^CREATE SCHEMA (\w+);$", r"CREATE SCHEMA IF NOT EXISTS \1;", texto, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", texto).strip() + "\n"


def orden_por_llaves(conn: Connection, tablas: list[tuple]) -> list[tuple]:
    """Ordena las tablas para que cada una vaya después de las que referencia."""
    nombres = {f"{e}.{t}" for e, t in tablas}
    deps: dict[str, set[str]] = {n: set() for n in nombres}
    for hijo, padre in conn.execute(
        text("""
        SELECT cn.nspname || '.' || c.relname, pn.nspname || '.' || p.relname
          FROM pg_constraint k
          JOIN pg_class c ON c.oid = k.conrelid JOIN pg_namespace cn ON cn.oid = c.relnamespace
          JOIN pg_class p ON p.oid = k.confrelid JOIN pg_namespace pn ON pn.oid = p.relnamespace
         WHERE k.contype = 'f'
    """)
    ):
        if hijo in deps and padre in nombres and padre != hijo:
            deps[hijo].add(padre)
    orden: list[str] = []
    pendientes = dict(deps)
    while pendientes:
        listos = sorted(n for n, d in pendientes.items() if not (d - set(orden)))
        if not listos:
            raise RuntimeError(f"Ciclo de llaves foráneas entre {sorted(pendientes)}")
        orden.extend(listos)
        for n in listos:
            del pendientes[n]
    return [tuple(n.split(".", 1)) for n in orden]


def _literal(valor: object, tipo: str) -> str:
    if valor is None:
        return "NULL"
    return "'" + str(valor).replace("'", "''") + "'::" + tipo


def datos_semilla(conn: Connection) -> str:
    partes: list[str] = ["-- Datos semilla de la cadena legada (sin las columnas con now() por defecto)."]
    for esquema, tabla in orden_por_llaves(conn, tablas_con_datos(conn)):
        cols = columnas_de_datos(conn, esquema, tabla)
        identidad_siempre = conn.execute(
            text("""
            SELECT EXISTS (SELECT 1 FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
                            JOIN pg_namespace n ON n.oid = c.relnamespace
                           WHERE n.nspname = :e AND c.relname = :t AND a.attidentity = 'a')
        """),
            {"e": esquema, "t": tabla},
        ).scalar()
        lista = ", ".join(f'"{c}"' for c, _ in cols)
        texto_cols = ", ".join(f'"{c}"::text' for c, _ in cols)
        filas = conn.execute(
            text(f'SELECT {texto_cols} FROM "{esquema}"."{tabla}" ORDER BY ROW({lista})::text')
        ).fetchall()
        partes.append(f"\n-- {esquema}.{tabla}: {len(filas)} filas")
        sobre = " OVERRIDING SYSTEM VALUE" if identidad_siempre else ""
        for f in filas:
            valores = ", ".join(_literal(v, t) for v, (_, t) in zip(f, cols, strict=True))
            partes.append(f'INSERT INTO "{esquema}"."{tabla}" ({lista}){sobre} VALUES ({valores});')
    return "\n".join(partes) + "\n"


def secuencias(conn: Connection) -> str:
    filas = conn.execute(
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
    partes = ["-- Valor de cada secuencia al terminar la cadena legada."]
    for esquema, nombre, ultimo in filas:
        if ultimo is None:
            continue  # nunca usada: queda como la crea el esquema
        partes.append(f'SELECT pg_catalog.setval(\'"{esquema}"."{nombre}"\', {int(ultimo)}, true);')
    return "\n".join(partes) + "\n"


def generar(url: str, pg_dump: str) -> str:
    volcado = subprocess.run(
        shlex.split(pg_dump) + ["--schema-only", "--no-owner", "--no-privileges"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    engine = build_engine(url)
    with engine.connect() as conn:
        # Con search_path vacío, format_type() califica los tipos (public.geometry):
        # el volcado también corre con search_path vacío.
        conn.execute(text("SET search_path = ''"))
        datos = datos_semilla(conn)
        sec = secuencias(conn)
    engine.dispose()
    cabecera = (
        "-- Aquality — revisión base de Alembic (0001_esquema_base), F9.\n"
        "-- Generado por scripts/generar_base_alembic.py desde la cadena legada (sql/legacy/,\n"
        "-- schema.sql hasta 027_planes_visita.sql). No editar a mano: toda migración nueva\n"
        "-- es una revisión nueva en alembic/versions/.\n\n"
    )
    return cabecera + limpiar_volcado(volcado) + "\n" + datos + "\n" + sec + GRANT_BMUSER + "\nRESET ALL;\n"


def main() -> int:
    p = argparse.ArgumentParser(description="Genera el SQL de la revisión base de Alembic")
    p.add_argument("--url", required=True, help="Base creada con la cadena legada")
    p.add_argument("--pg-dump", required=True, help="Comando pg_dump contra esa misma base")
    p.add_argument("--destino", default=str(DESTINO))
    args = p.parse_args()
    Path(args.destino).write_text(generar(args.url, args.pg_dump), encoding="utf-8")
    print(f"Escrito {args.destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
