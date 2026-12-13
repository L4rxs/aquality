# SPIKE E0.3 (opción "teselas por la API"): endpoint mínimo dentro del contexto RLS de la sesión.
# No es una prueba del repo. Usa la app real (login, sesión, RLS) y monta un router de spike.
from __future__ import annotations

import math

import pytest
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import text

from api.core.database import sesion_de_sistema
from api.core.security import get_current_user
from api.deps import get_db
from api.services.teselas import FUNCIONES
from tests.auth_util import token_para

router = APIRouter()


@router.get("/api/v1/spike-teselas/{fuente}/{z}/{x}/{y}")
def tesela(fuente: str, z: int, x: int, y: int, red: int | None = Query(None), org: int | None = Query(None),
           usuario: dict = Depends(get_current_user), db=Depends(get_db)) -> Response:
    if fuente not in FUNCIONES:
        return Response(status_code=404)
    consulta = {"red": red} if red is not None else {"org": org}
    import json
    datos = db.execute(text(f"SELECT {fuente}(:z, :x, :y, CAST(:q AS json))"),
                       {"z": z, "x": x, "y": y, "q": json.dumps(consulta)}).scalar() or b""
    return Response(content=bytes(datos), media_type="application/vnd.mapbox-vector-tile",
                    headers={"Cache-Control": "private, max-age=3600"})


def _tile(lon, lat, z):
    n = 2 ** z
    return int((lon + 180) / 360 * n), int((1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n)


@pytest.fixture()
def org_b():
    with sesion_de_sistema() as db:
        org = db.execute(text("INSERT INTO organizaciones (codigo, nombre) VALUES ('spike_tes_b','B') RETURNING id")).scalar()
        red = db.execute(text("INSERT INTO redes (codigo, nombre, organizacion_id) VALUES ('spike_tes_red_b','Red B',:o) RETURNING id"), {"o": org}).scalar()
        db.execute(text("INSERT INTO nodos (id, red_id, tipo, geom) VALUES ('B-T1', :r, 'tank', ST_SetSRID(ST_MakePoint(-75.88, 8.75), 4326))"), {"r": red})
    yield org, red
    with sesion_de_sistema() as db:
        db.execute(text("DELETE FROM nodos WHERE red_id = :r"), {"r": red})
        db.execute(text("DELETE FROM redes WHERE id = :r"), {"r": red})
        db.execute(text("DELETE FROM organizaciones WHERE id = :o"), {"o": org})


def test_tesela_forjada_de_otra_organizacion_sale_vacia(client, admin_token, org_b):
    from api.main import app

    if not any(getattr(r, "path", "").startswith("/api/v1/spike-teselas") for r in app.routes):
        app.include_router(router)
    org, red = org_b
    x, y = _tile(-75.88, 8.75, 14)
    h = {"Authorization": f"Bearer {admin_token}"}  # test_admin_75, organización inicial
    for q in (f"red={red}", f"org={org}"):
        r = client.get(f"/api/v1/spike-teselas/mvt_red_nodos/14/{x}/{y}?{q}", headers=h)
        print(f"admin de la org inicial pide ?{q}: HTTP {r.status_code}, {len(r.content)} bytes")
        assert r.status_code == 200 and r.content == b""
    # control: un usuario de B ve su tesela
    with sesion_de_sistema() as db:
        db.execute(text("""INSERT INTO usuarios (username, email, hashed_password, rol_id, activo, organizacion_id)
                           VALUES ('spike_tes_user_b','spike_tes_b@prueba.local','x',4,true,:o)"""), {"o": org})
    try:
        r = client.get(f"/api/v1/spike-teselas/mvt_red_nodos/14/{x}/{y}?red={red}", headers={"Authorization": f"Bearer {token_para('spike_tes_user_b')}"})
        print(f"usuario de B pide ?red={red}: HTTP {r.status_code}, {len(r.content)} bytes, {r.headers.get('content-type')}")
        assert r.status_code == 200 and len(r.content) > 0
        assert client.get(f"/api/v1/spike-teselas/mvt_red_nodos/14/{x}/{y}?red={red}").status_code == 401
    finally:
        with sesion_de_sistema() as db:
            db.execute(text("ALTER TABLE bitacora_accesos DISABLE TRIGGER tr_bitacora_accesos_inmutable"))
            db.execute(text("DELETE FROM usuarios WHERE username = 'spike_tes_user_b'"))
            db.execute(text("ALTER TABLE bitacora_accesos ENABLE TRIGGER tr_bitacora_accesos_inmutable"))
