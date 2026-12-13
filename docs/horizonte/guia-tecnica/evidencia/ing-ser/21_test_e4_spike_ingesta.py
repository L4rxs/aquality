# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-13
# Comando: python -m pytest tests/test_e4_spike_ingesta.py -q -s
# Versiones: Python 3.14.6; fastapi 0.165.1, starlette 1.10.0, pydantic 2.14.4, sqlalchemy 2.1.9, alembic 1.20.1, psycopg 3.3.9, pytest 9.2.0, httpx 0.29.0, uvicorn 0.55.0
# Origen en el spike: repo_e4/tests/test_e4_spike_ingesta.py
# SPIKE E4 (ING): POST /api/v1/telemetria/ingesta con cuenta de servicio, sin romper el camino de usuario.
# No es una prueba del repo; corre sobre la copia con E0 (0021-0025) + {{MIG:E4:1}} + {{MIG:E4:2}} (pg_partman).
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from api.core import cuentas_servicio as cs
from api.core import rls
from api.core.database import sesion_de_sistema, sesion_de_tarea
from api.core.sesiones import cliente_redis

NODO = "BQ_BELLA_VISTA"
URL = "/api/v1/telemetria/ingesta"


def _b(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def entorno(client):
    """Org inicial (dueña de 'cerete') con dos cuentas; una org B con su red y su cuenta."""
    with sesion_de_sistema() as db:
        org_a, red_a = db.execute(text("SELECT organizacion_id, id FROM redes WHERE codigo='cerete'")).one()
        uid_a = db.execute(text("SELECT id FROM usuarios WHERE organizacion_id=:o ORDER BY id LIMIT 1"), {"o": org_a}).scalar()
        if uid_a is None:
            uid_a = db.execute(text("""INSERT INTO usuarios (username,email,hashed_password,nombre_completo,rol_id,activo,organizacion_id)
                VALUES ('spk_e4_admin_a','spk_e4_a@prueba.local','x','A',1,true,:o) RETURNING id"""), {"o": org_a}).scalar()
        org_b = db.execute(text("INSERT INTO organizaciones (codigo, nombre) VALUES ('spk_e4_b','B') RETURNING id")).scalar()
        uid_b = db.execute(text("""INSERT INTO usuarios (username,email,hashed_password,nombre_completo,rol_id,activo,organizacion_id)
            VALUES ('spk_e4_admin_b','spk_e4_b@prueba.local','x','Admin B',1,true,:o) RETURNING id"""), {"o": org_b}).scalar()
        db.execute(text("INSERT INTO redes (codigo, nombre, organizacion_id) VALUES ('spk_e4_red_b','Red B',:o)"), {"o": org_b})
    cliente_redis().delete(cs._clave_fallos("testclient"))
    with rls.contexto(rls.de_organizacion(org_a, uid_a)), sesion_de_tarea() as db:
        ing = cs.crear(db, nombre="spk-e4-dmz", alcances=["telemetria:escribir"], creada_por=uid_a)
        mcp = cs.crear(db, nombre="spk-e4-mcp", alcances=["herramientas:leer"], creada_por=uid_a)
    with rls.contexto(rls.de_organizacion(org_b, uid_b)), sesion_de_tarea() as db:
        ing_b = cs.crear(db, nombre="spk-e4-dmz-b", alcances=["telemetria:escribir"], creada_por=uid_b)
    yield {"org_a": org_a, "red_a": red_a, "uid_a": uid_a, "org_b": org_b, "ing": ing, "mcp": mcp, "ing_b": ing_b}
    with sesion_de_sistema() as db:
        db.execute(text("DELETE FROM telemetria_raw WHERE red_id=:r AND nodo_id=:n"), {"r": red_a, "n": NODO})
        db.execute(text("DELETE FROM telemetria_lotes WHERE conector LIKE 'spk-%'"))
        db.execute(text("ALTER TABLE cuentas_servicio DISABLE TRIGGER tr_cuentas_servicio_protegida"))
        db.execute(text("DELETE FROM cuentas_servicio WHERE nombre LIKE 'spk-e4-%'"))
        db.execute(text("ALTER TABLE cuentas_servicio ENABLE TRIGGER tr_cuentas_servicio_protegida"))
        db.execute(text("DELETE FROM redes WHERE organizacion_id=:o"), {"o": org_b})
        db.execute(text("ALTER TABLE bitacora_accesos DISABLE TRIGGER tr_bitacora_accesos_inmutable"))
        db.execute(text("DELETE FROM usuarios WHERE username LIKE 'spk_e4_%'"))
        db.execute(text("ALTER TABLE bitacora_accesos ENABLE TRIGGER tr_bitacora_accesos_inmutable"))
        db.execute(text("DELETE FROM organizaciones WHERE id=:o"), {"o": org_b})


def _lecturas(red, n=3, base=None, **extra):
    base = base or datetime.now(UTC).replace(microsecond=0)
    return [
        {"red_id": red, "nodo_id": NODO, "timestamp": (base - timedelta(minutes=i)).isoformat(),
         "tipo_sensor": "presion", "valor": 30.0 + i, **extra}
        for i in range(n)
    ]


def _filas(red):
    with sesion_de_sistema() as db:
        return db.execute(text("SELECT count(*) FROM telemetria_raw WHERE red_id=:r AND nodo_id=:n"), {"r": red, "n": NODO}).scalar()


def test_cuenta_de_servicio_lista_heredada_idempotente(client, entorno):
    red, tok = entorno["red_a"], entorno["ing"]["token"]
    cuerpo = _lecturas(red, 3, calidad_origen=0)
    r = client.post(URL, json=cuerpo, headers=_b(tok))
    print("1. lista heredada con cuenta:", r.status_code, {k: v for k, v in r.json().items() if k != "timestamp"})
    assert r.status_code == 200 and r.json()["aceptadas"] == 3
    r = client.post(URL, json=cuerpo, headers=_b(tok))
    print("2. reenvío idéntico:", r.status_code, {k: v for k, v in r.json().items() if k != "timestamp"})
    assert r.json()["aceptadas"] == 0 and r.json()["duplicadas"] == 3 and _filas(red) == 3
    mezcla = cuerpo + [dict(cuerpo[0], timestamp=(datetime.fromisoformat(cuerpo[-1]["timestamp"]) - timedelta(minutes=1)).isoformat())]
    r = client.post(URL, json=mezcla, headers=_b(tok))
    print("2b. 3 repetidas + 1 nueva (rowcount con executemany):", r.status_code, {k: v for k, v in r.json().items() if k != "timestamp"})
    assert r.json()["aceptadas"] == 1 and r.json()["duplicadas"] == 3 and _filas(red) == 4
    with sesion_de_sistema() as db:
        org = db.execute(text("""SELECT current_setting('app.organizacion_id', true)""")).scalar()
    assert org in (None, "")  # la petición no deja contexto pegado en otra conexión


def test_lote_con_id_y_registro(client, entorno):
    red, tok = entorno["red_a"], entorno["ing"]["token"]
    lote = {"id_lote": str(uuid.uuid4()), "conector": "spk-opcua/asyncua-2.2.0",
            "lecturas": _lecturas(red, 4, base=datetime.now(UTC).replace(microsecond=0) - timedelta(days=2))}
    r = client.post(URL, json=lote, headers=_b(tok))
    print("3. lote nuevo (lecturas de hace 2 días):", r.status_code, {k: v for k, v in r.json().items() if k != "timestamp"})
    assert r.status_code == 200 and r.json()["lote_repetido"] is False and r.json()["aceptadas"] == 4
    r = client.post(URL, json=lote, headers=_b(tok))
    print("4. mismo id_lote:", r.status_code, {k: v for k, v in r.json().items() if k != "timestamp"})
    assert r.json()["lote_repetido"] is True and r.json()["duplicadas"] == 4
    with sesion_de_sistema() as db:
        fila = db.execute(text("""SELECT organizacion_id, red_id, cuenta_servicio_id, lecturas, aceptadas, duplicadas,
                                         rechazadas, retraso_max_s >= 172700 FROM telemetria_lotes WHERE id_lote=:i"""),
                          {"i": lote["id_lote"]}).one()
    print("5. telemetria_lotes:", tuple(fila))
    assert fila[0] == entorno["org_a"] and fila[2] == entorno["ing"]["id"] and fila[4] == 4
    sin_zona = dict(lote, id_lote=str(uuid.uuid4()), lecturas=[dict(lote["lecturas"][0], timestamp="2026-12-12T10:00:00")])
    r = client.post(URL, json=sin_zona, headers=_b(tok))
    print("6. lote con hora sin zona:", r.status_code)
    assert r.status_code == 422
    dos_redes = dict(lote, id_lote=str(uuid.uuid4()), lecturas=lote["lecturas"][:1] + [dict(lote["lecturas"][1], red_id=red + 999)])
    r = client.post(URL, json=dos_redes, headers=_b(tok))
    print("7. lote con dos redes:", r.status_code)
    assert r.status_code == 422


def test_aislamiento_y_errores(client, entorno, admin_token, operador_token):
    red = entorno["red_a"]
    r = client.post(URL, json=_lecturas(red, 2), headers=_b(entorno["ing_b"]["token"]))
    print("8. cuenta de la org B escribe en la red de A:", r.status_code, r.json()["rechazados"], r.json()["errores"][0]["error"])
    assert r.status_code == 200 and r.json()["rechazados"] == 2 and _filas(red) == 0
    r = client.post(URL, json=_lecturas(red, 1), headers=_b(entorno["mcp"]["token"]))
    print("9. cuenta sin el alcance telemetria:escribir:", r.status_code)
    assert r.status_code == 403
    r = client.post(URL, json=_lecturas(red, 1), headers=_b("aqs_inventado"))
    print("10. token aqs_ inventado:", r.status_code)
    assert r.status_code == 401
    r = client.post(URL, json=_lecturas(red, 1, calidad_dato="raro"), headers=_b(entorno["ing"]["token"]))
    print("11. calidad_dato fuera de la lista:", r.status_code)
    assert r.status_code == 422
    r = client.post(URL, json=_lecturas(red, 1), headers=_b(admin_token))
    print("12. usuario admin con JWT (camino de siempre):", r.status_code, r.json()["aceptadas"])
    assert r.status_code == 200
    r = client.post(URL, json=_lecturas(red, 1), headers=_b(operador_token))
    print("13. usuario operador con JWT:", r.status_code)
    assert r.status_code == 403
    r = client.get(f"/api/v1/telemetria/fusion/{NODO}", params={"red_id": red}, headers=_b(entorno["ing"]["token"]))
    print("14. la cuenta en un endpoint solo de personas (require_role):", r.status_code)
    assert r.status_code == 401
    with rls.contexto(rls.de_organizacion(entorno["org_a"], entorno["uid_a"])), sesion_de_tarea() as db:
        cs.revocar(db, entorno["ing"]["id"], entorno["uid_a"], "fin del spike")
    r = client.post(URL, json=_lecturas(red, 1), headers=_b(entorno["ing"]["token"]))
    print("15. cuenta revocada:", r.status_code)
    assert r.status_code == 401


def test_agregacion_de_dato_tardio(client, entorno, db):
    """La tarea de 5 min agrega las ventanas tocadas por lo recibido, aunque la lectura sea de hace días."""
    from api.tasks.telemetry_tasks import agregar_fusionar_telemetria

    red = entorno["red_a"]
    vieja = (datetime.now(UTC) - timedelta(days=3)).replace(second=0, microsecond=0)
    r = client.post(URL, json=_lecturas(red, 2, base=vieja), headers=_b(entorno["ing"]["token"]))
    assert r.status_code == 200
    agregar_fusionar_telemetria()
    n = db.execute(text("""SELECT count(*) FROM telemetria_promedios WHERE red_id=:r AND nodo_id=:n
                           AND ventana_inicio < now() - interval '2 days'"""), {"r": red, "n": NODO}).scalar()
    print("16. ventanas de hace 3 días agregadas por la tarea:", n)
    db.execute(text("DELETE FROM telemetria_promedios WHERE red_id=:r AND nodo_id=:n"), {"r": red, "n": NODO})
    db.commit()
    assert n >= 1
