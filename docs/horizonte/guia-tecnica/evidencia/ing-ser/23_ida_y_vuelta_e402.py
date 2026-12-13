# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-13
# Comando: python ida_y_vuelta_e402.py (desde repo_e4/src)
# Versiones: Python 3.14.6; alembic 1.20.1, sqlalchemy 2.1.9, psycopg 3.3.9
# Origen en el spike: e2e/ida_y_vuelta_e402.py
"""Ida y vuelta de {{MIG:E4:2}} ruta pg_partman (e402) en una BD vacía de la copia repo_e4: head -> e401 -> head."""
from alembic import command
from sqlalchemy import create_engine, text
from scripts import migraciones as mig

URL = "postgresql://aquality_app:cambiar-en-instalacion@localhost:55467/aq_e401"
cfg = mig.configuracion(URL)
e = create_engine(URL.replace("postgresql://", "postgresql+psycopg://"))


def estado(etq):
    with e.begin() as c:
        v = c.execute(text("SELECT version_num FROM alembic_version")).scalar()
        ext = c.execute(text("SELECT count(*) FROM pg_extension WHERE extname='pg_partman'")).scalar()
        part = c.execute(text("SELECT string_agg(c.relname, ',' ORDER BY c.relname) FROM pg_inherits i JOIN pg_class c ON c.oid=i.inhrelid "
                              "WHERE i.inhparent='public.telemetria_raw'::regclass")).scalar()
        pk = c.execute(text("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname='telemetria_raw_pkey'")).scalar()
    print(f"{etq}: versión={v} pg_partman={ext} pk={pk} particiones={part}")


command.upgrade(cfg, "head"); estado("head")
command.downgrade(cfg, "e401_telemetria_conector"); estado("tras downgrade a e401")
command.upgrade(cfg, "head"); estado("de nuevo head")
