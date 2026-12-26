# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F27 · perfil profesional del ingeniero (matrícula COPNIA, certificado de vigencia,
firma escaneada, validación por un admin y aviso de vencimiento).

Datos claramente ficticios. Ley 1581: sin consentimiento no se guarda; el
certificado y la firma solo los ven el titular y un admin; nada personal en la
bitácora.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import text

from api.services import perfil_profesional as servicio
from tests.f27_firma_util import (
    CLAVE_ADMIN,
    CLAVE_ING,
    archivos_perfil,
    auth,
    borrar_perfil,
    crear_usuario,
    datos_perfil,
    token,
)

URL = "/api/v1/perfil-profesional"


@pytest.fixture
def ingeniero():
    uid = crear_usuario("ing_ficticio_f27", "ingeniero", CLAVE_ING)
    borrar_perfil(uid)
    yield {"id": uid, "token": token("ing_ficticio_f27")}
    borrar_perfil(uid)


@pytest.fixture
def admin_validador():
    uid = crear_usuario("admin_ficticio_f27", "admin", CLAVE_ADMIN)
    return {"id": uid, "token": token("admin_ficticio_f27")}


def _crear(client, ing, **extra):
    return client.put(URL, headers=auth(ing["token"]), data={**datos_perfil(), **extra}, files=archivos_perfil())


class TestPerfil:
    def test_sin_consentimiento_no_se_guarda(self, client, ingeniero):
        r = _crear(client, ingeniero, acepto_tratamiento="false")
        assert r.status_code == 422 and "1581" in r.json()["detail"]

    def test_perfil_nuevo_queda_pendiente_y_no_firma(self, client, ingeniero):
        r = _crear(client, ingeniero)
        assert r.status_code == 200, r.text
        p = r.json()
        assert p["estado"] == "pendiente_validacion" and not p["puede_firmar"]
        assert "certificado_ruta" not in p and p["tiene_certificado"] and p["tiene_firma"]
        assert p["finalidad_version"] == servicio.FINALIDAD_VERSION
        assert client.get(URL, headers=auth(ingeniero["token"])).json()["finalidad"] == servicio.FINALIDAD

    def test_archivos_invalidos(self, client, ingeniero):
        mal = {**archivos_perfil(), "firma": ("f.png", b"no es una imagen", "image/png")}
        r = client.put(URL, headers=auth(ingeniero["token"]), data=datos_perfil(), files=mal)
        assert r.status_code == 422
        mal = {**archivos_perfil(), "certificado": ("c.pdf", b"texto", "application/pdf")}
        assert client.put(URL, headers=auth(ingeniero["token"]), data=datos_perfil(), files=mal).status_code == 422

    def test_validacion_por_admin_y_cambio_vuelve_a_pendiente(self, client, ingeniero, admin_validador):
        pid = _crear(client, ingeniero).json()["id"]
        # Nadie se valida a sí mismo, y un ingeniero no valida
        r = client.post(f"{URL}/{pid}/validacion", headers=auth(ingeniero["token"]), json={"aprobar": True})
        assert r.status_code == 403
        r = client.post(f"{URL}/{pid}/validacion", headers=auth(admin_validador["token"]), json={"aprobar": True})
        assert r.status_code == 200 and r.json()["estado"] == "validado" and r.json()["puede_firmar"]
        # Cualquier cambio del titular exige validar de nuevo
        r = client.put(URL, headers=auth(ingeniero["token"]), data={**datos_perfil(), "profesion": "Ingeniero civil"})
        assert r.status_code == 200 and r.json()["estado"] == "pendiente_validacion"

    def test_rechazo_exige_motivo(self, client, ingeniero, admin_validador):
        pid = _crear(client, ingeniero).json()["id"]
        url = f"{URL}/{pid}/validacion"
        assert client.post(url, headers=auth(admin_validador["token"]), json={"aprobar": False}).status_code == 422
        r = client.post(url, headers=auth(admin_validador["token"]), json={"aprobar": False, "motivo": "Ilegible"})
        assert r.json()["estado"] == "rechazado" and r.json()["motivo_rechazo"] == "Ilegible"

    def test_archivos_solo_titular_o_admin(self, client, ingeniero, admin_validador, operador_token):
        pid = _crear(client, ingeniero).json()["id"]
        assert client.get(f"{URL}/{pid}/firma", headers=auth(ingeniero["token"])).status_code == 200
        assert client.get(f"{URL}/{pid}/certificado", headers=auth(admin_validador["token"])).status_code == 200
        assert client.get(f"{URL}/{pid}/firma", headers=auth(operador_token)).status_code == 403
        otro = crear_usuario("ing_ficticio_f27_b", "ingeniero", CLAVE_ING)
        assert client.get(f"{URL}/{pid}/firma", headers=auth(token("ing_ficticio_f27_b"))).status_code == 403
        assert otro

    def test_matricula_unica(self, client, ingeniero):
        _crear(client, ingeniero)
        otro = crear_usuario("ing_ficticio_f27_b", "ingeniero", CLAVE_ING)
        borrar_perfil(otro)
        r = client.put(URL, headers=auth(token("ing_ficticio_f27_b")), data=datos_perfil(), files=archivos_perfil())
        assert r.status_code == 409

    def test_bitacora_sin_datos_personales(self, client, ingeniero, db):
        _crear(client, ingeniero)
        detalle = db.execute(
            text(
                "SELECT detail::text AS detalle FROM access_logs WHERE action = 'perfil_profesional_guardado' "
                "ORDER BY id DESC LIMIT 1"
            )
        ).scalar_one()
        assert "PRUEBA-00001" not in detalle and "Ficticia" not in detalle


class TestVigencia:
    def test_estados(self):
        hoy = date(2026, 12, 5)
        assert servicio.estado_vigencia({"certificado_vence": hoy + timedelta(days=90)}, hoy)["vigencia"] == "vigente"
        por = servicio.estado_vigencia({"certificado_vence": hoy + timedelta(days=10)}, hoy)
        assert por["vigencia"] == "por_vencer" and "10 días" in por["aviso"]
        assert servicio.estado_vigencia({"certificado_vence": hoy - timedelta(days=1)}, hoy)["vigencia"] == "vencido"

    def test_vencido_no_firma(self):
        p = {"estado": "validado", "certificado_vence": date(2020, 1, 1)}
        ok, motivo = servicio.puede_firmar(p)
        assert not ok and "vencido" in motivo
        assert (
            servicio.puede_firmar({"estado": "pendiente_validacion", "certificado_vence": date(2999, 1, 1)})[0] is False
        )

    def test_admin_ve_los_que_vencen(self, client, ingeniero, admin_validador, db):
        pid = _crear(client, ingeniero, **{"certificado_vence": (date.today() + timedelta(days=5)).isoformat()}).json()[
            "id"
        ]
        client.post(f"{URL}/{pid}/validacion", headers=auth(admin_validador["token"]), json={"aprobar": True})
        r = client.get(f"{URL}/todos", headers=auth(admin_validador["token"]))
        assert r.status_code == 200
        assert any(v["perfil_id"] == pid and v["vigencia"] == "por_vencer" for v in r.json()["por_vencer"])
        assert client.get(f"{URL}/todos", headers=auth(ingeniero["token"])).status_code == 403
