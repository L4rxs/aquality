# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""The Spanish → English schema glossary matches the real database, one to one."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from pathlib import Path

import pytest
from sqlalchemy import text

from api.main import app

GLOSSARY = Path(__file__).resolve().parent.parent / "docs/arquitectura/GLOSARIO_ESQUEMA_INGLES.md"
# Belongs to Alembic; its only column keeps its name
IGNORED_TABLES = {"alembic_version"}
# Records the downgrades of 0015 and 0016 read as they are
MIGRATION_RECORDS = {"aq_nombres_red_f13", "aq_renombres_f13"}
OWN = "NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = {oid} AND d.deptype = 'e')"  # not from an extension


def _section(title: str) -> str:
    content = GLOSSARY.read_text(encoding="utf-8")
    return re.split(r"^#+ ", content.split(f"# {title}\n", 1)[1], maxsplit=1, flags=re.MULTILINE)[0]


def _names(title: str) -> dict[str, str]:
    rows = re.findall(r"^\| `([^`]+)` \| (?:`([^`]+)`|sin cambio) \|$", _section(title), re.MULTILINE)
    assert rows and len(rows) == len({old for old, _ in rows}), f"filas repetidas en {title}"
    return {old: new or old for old, new in rows}


@pytest.fixture(scope="module")
def columns() -> dict[str, list[str]]:
    from api.core.database import engine

    with engine.connect() as conn:
        rows = conn.execute(
            text(f"""
            SELECT c.relname, a.attname
              FROM pg_class c
              JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
             WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p', 'v', 'm')
               AND NOT c.relispartition AND {OWN.format(oid="c.oid")}
        """)
        ).all()
    found = defaultdict(list)
    for table, column in rows:
        if table not in IGNORED_TABLES:
            found[table].append(column)
    return dict(found)


def test_every_table_has_one_name(columns):
    names = _names("Tablas y vistas")
    assert not [n for n, times in Counter(names.values()).items() if times > 1]
    assert set(names.values()) == columns.keys()


def test_every_column_has_one_name(columns):
    names = _names("Columnas")
    same = set(re.findall(r"`([^`]+)`", _section("Columnas que no cambian")))
    existing = {c for table, cols in columns.items() if table not in MIGRATION_RECORDS for c in cols}
    assert not names.keys() & same
    assert set(names.values()) | same == existing | {"version_num"}


def test_every_function_has_one_name():
    from api.core.database import engine

    with engine.connect() as conn:
        existing = set(
            conn.execute(
                text(f"""
                SELECT p.proname FROM pg_proc p
                 WHERE p.pronamespace = 'public'::regnamespace AND {OWN.format(oid="p.oid")}
            """)
            ).scalars()
        )
    names = _names("Funciones")
    assert set(names.values()) == existing
    assert len(set(names.values())) == len(names)


def test_every_route_group_has_one_name():
    groups = {p.split("/")[3] for p in app.openapi()["paths"] if p.startswith("/api/v1/")}
    names = _names("Rutas de la API (`/api/v1/…`)")
    # `auditoria` stays only for the verification address printed in the QR code of delivered documents
    printed = [p for p in app.openapi()["paths"] if p.startswith("/api/v1/auditoria/")]
    assert printed == ["/api/v1/auditoria/verificar/{huella}"]
    assert set(names.values()) == groups - {"auditoria"}
    assert len(set(names.values())) == len(names)
