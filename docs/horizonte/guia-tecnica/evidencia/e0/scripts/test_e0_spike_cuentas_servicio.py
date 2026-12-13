# SPIKE E0.6: cuentas de servicio de extremo a extremo con TestClient (no es una prueba del repo).
from __future__ import annotations

from typing import Any

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from api.core import cuentas_servicio as cs
from api.core import rls
from api.core.database import get_db, sesion_de_sistema, sesion_de_tarea
from api.core.errores import ErrorDeDominio
from api.core.sesiones import cliente_redis

app = FastAPI()


@app.exception_handler(ErrorDeDominio)
async def _err(request, exc: ErrorDeDominio):  # noqa: ANN001
    from fastapi.responses import JSONResponse

    return JSONResponse(status_code=exc.status, content={"detail": exc.detalle})


@app.get("/spike/redes")
def redes_visibles(cuenta: dict = Depends(cs.requiere_cuenta_servicio("herramientas:leer")), db=Depends(get_db)) -> Any:
    org = db.execute(text("SELECT current_setting('app.organizacion_id', true)")).scalar()
    rol = db.execute(text("SELECT current_user")).scalar()
    n = db.execute(text("SELECT count(*) FROM redes")).scalar()
    return {"cuenta": cuenta["nombre"], "org": org, "rol": rol, "redes": n}


@pytest.fixture()
def org_b():
    with sesion_de_sistema() as db:
        org = db.execute(text("INSERT INTO organizaciones (codigo, nombre) VALUES ('spike_cs_b','B') RETURNING id")).scalar()
        uid = db.execute(text("""INSERT INTO usuarios (username, email, hashed_password, nombre_completo, rol_id, activo, organizacion_id)
                                 VALUES ('spike_cs_admin_b','spike_cs_b@prueba.local','x','Admin B',1,true,:o) RETURNING id"""), {"o": org}).scalar()
        db.execute(text("INSERT INTO redes (codigo, nombre, organizacion_id) VALUES ('spike_cs_red_b','Red B',:o)"), {"o": org})
    cliente_redis().delete(cs._clave_fallos("testclient"))
    yield org, uid
    with sesion_de_sistema() as db:
        db.execute(text("ALTER TABLE cuentas_servicio DISABLE TRIGGER tr_cuentas_servicio_protegida"))
        db.execute(text("DELETE FROM cuentas_servicio WHERE organizacion_id = :o"), {"o": org})
        db.execute(text("ALTER TABLE cuentas_servicio ENABLE TRIGGER tr_cuentas_servicio_protegida"))
        db.execute(text("DELETE FROM redes WHERE organizacion_id = :o"), {"o": org})
        db.execute(text("ALTER TABLE bitacora_accesos DISABLE TRIGGER tr_bitacora_accesos_inmutable"))
        db.execute(text("DELETE FROM usuarios WHERE id = :u"), {"u": uid})
        db.execute(text("ALTER TABLE bitacora_accesos ENABLE TRIGGER tr_bitacora_accesos_inmutable"))
        db.execute(text("DELETE FROM organizaciones WHERE id = :o"), {"o": org})


def test_ciclo_completo(org_b):
    org, uid = org_b
    with rls.contexto(rls.de_organizacion(org, uid)), sesion_de_tarea() as db:
        creada = cs.crear(db, nombre="mcp-b", alcances=["herramientas:leer"], creada_por=uid)
    token = creada["token"]
    assert token.startswith("aqs_") and len(token) > 40
    with sesion_de_sistema() as db:
        guardado = db.execute(text("SELECT token_sha256 FROM cuentas_servicio WHERE id=:i"), {"i": creada["id"]}).scalar()
    assert guardado == cs.huella(token) and token not in guardado

    c = TestClient(app)
    r = c.get("/spike/redes", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    assert r.json() == {"cuenta": "mcp-b", "org": str(org), "rol": "aquality_rls", "redes": 1}
    print("respuesta con la cuenta de B:", r.json())

    assert c.get("/spike/redes", headers={"Authorization": "Bearer aqs_inventado"}).status_code == 401
    assert c.get("/spike/redes").status_code == 401

    with rls.contexto(rls.de_organizacion(org, uid)), sesion_de_tarea() as db:
        otra = cs.crear(db, nombre="ingesta-b", alcances=["telemetria:escribir"], creada_por=uid)
    r = c.get("/spike/redes", headers={"Authorization": f"Bearer {otra['token']}"})
    assert r.status_code == 403, r.text

    with rls.contexto(rls.de_organizacion(org, uid)), sesion_de_tarea() as db:
        listado = cs.listar(db)
        assert {x["nombre"] for x in listado} == {"mcp-b", "ingesta-b"}
        assert all("token_sha256" not in x and "token" not in x for x in listado)
        cs.revocar(db, creada["id"], uid, "fin del piloto")
    assert c.get("/spike/redes", headers={"Authorization": f"Bearer {token}"}).status_code == 401

    with rls.contexto(rls.de_organizacion(1, None)), sesion_de_tarea() as db:  # otra organización no las ve
        assert not {x["nombre"] for x in cs.listar(db)} & {"mcp-b", "ingesta-b"}
        with pytest.raises(ErrorDeDominio):
            cs.revocar(db, otra["id"], 1, "intento cruzado")


def test_limite_de_fallos(org_b):
    c = TestClient(app)
    codigos = [c.get("/spike/redes", headers={"Authorization": "Bearer aqs_x"}).status_code for _ in range(cs.MAX_FALLOS_IP + 1)]
    assert codigos[:-1] == [401] * cs.MAX_FALLOS_IP and codigos[-1] == 429
    cliente_redis().delete(cs._clave_fallos("testclient"))
