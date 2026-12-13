# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-13
# Comando: python crear_cuenta.py crear|revocar (desde repo_e4/src)
# Versiones: Python 3.14.6; fastapi 0.165.1, starlette 1.10.0, pydantic 2.14.4, sqlalchemy 2.1.9, alembic 1.20.1, psycopg 3.3.9, pytest 9.2.0, httpx 0.29.0, uvicorn 0.55.0
# Origen en el spike: e2e/crear_cuenta.py
"""Crea (o revoca) la cuenta de servicio del conector en la copia repo_e4. Imprime el token solo en stdout."""
import sys
from sqlalchemy import text
from api.core import cuentas_servicio as cs, rls
from api.core.database import sesion_de_sistema, sesion_de_tarea

with sesion_de_sistema() as db:
    org, uid = db.execute(text("SELECT u.organizacion_id, u.id FROM usuarios u JOIN redes r ON r.organizacion_id=u.organizacion_id "
                               "WHERE r.codigo='cerete' ORDER BY u.id LIMIT 1")).one()
with rls.contexto(rls.de_organizacion(org, uid)), sesion_de_tarea() as db:
    if sys.argv[1] == "crear":
        c = cs.crear(db, nombre="spk-e2e-dmz", alcances=["telemetria:escribir"], creada_por=uid)
        print(c["token"])
    else:
        for f in cs.listar(db):
            if f["nombre"] == "spk-e2e-dmz" and not f.get("revocada_en"):
                cs.revocar(db, f["id"], uid, "fin del spike e2e")
        print("revocada")
