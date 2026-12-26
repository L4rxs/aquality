# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F27 · professional profile of the engineer (COPNIA licence, certificate of validity, scanned signature,
validation by an admin and expiry warning).

Clearly fictitious data. Law 1581: nothing is stored without consent; only the owner and an admin see the
certificate and the signature; nothing personal in the log.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import text

from api.services import professional_profile as service
from tests.f27_signature_util import (
    ADMIN_PASSWORD,
    ENG_PASSWORD,
    auth,
    create_user,
    delete_profile,
    profile_data,
    profile_files,
    token,
)

URL = "/api/v1/perfil-profesional"


@pytest.fixture
def engineer():
    uid = create_user("ing_ficticio_f27", "ingeniero", ENG_PASSWORD)
    delete_profile(uid)
    yield {"id": uid, "token": token("ing_ficticio_f27")}
    delete_profile(uid)


@pytest.fixture
def validator_admin():
    uid = create_user("admin_ficticio_f27", "admin", ADMIN_PASSWORD)
    return {"id": uid, "token": token("admin_ficticio_f27")}


def _create(client, engineer, **extra):
    return client.put(URL, headers=auth(engineer["token"]), data={**profile_data(), **extra}, files=profile_files())


class TestProfile:
    def test_without_consent_it_is_not_saved(self, client, engineer):
        r = _create(client, engineer, acepto_tratamiento="false")
        assert r.status_code == 422 and "1581" in r.json()["detail"]

    def test_new_profile_stays_pending_and_does_not_sign(self, client, engineer):
        r = _create(client, engineer)
        assert r.status_code == 200, r.text
        p = r.json()
        assert p["estado"] == "pendiente_validacion" and not p["puede_firmar"]
        assert "certificado_ruta" not in p and p["tiene_certificado"] and p["tiene_firma"]
        assert p["finalidad_version"] == service.PURPOSE_VERSION
        assert client.get(URL, headers=auth(engineer["token"])).json()["finalidad"] == service.PURPOSE

    def test_invalid_files(self, client, engineer):
        wrong = {**profile_files(), "firma": ("f.png", b"no es una imagen", "image/png")}
        r = client.put(URL, headers=auth(engineer["token"]), data=profile_data(), files=wrong)
        assert r.status_code == 422
        wrong = {**profile_files(), "certificado": ("c.pdf", b"texto", "application/pdf")}
        assert client.put(URL, headers=auth(engineer["token"]), data=profile_data(), files=wrong).status_code == 422

    def test_validation_by_admin_and_a_change_goes_back_to_pending(self, client, engineer, validator_admin):
        pid = _create(client, engineer).json()["id"]
        # Nobody validates themselves, and an ingeniero does not validate
        r = client.post(f"{URL}/{pid}/validacion", headers=auth(engineer["token"]), json={"aprobar": True})
        assert r.status_code == 403
        r = client.post(f"{URL}/{pid}/validacion", headers=auth(validator_admin["token"]), json={"aprobar": True})
        assert r.status_code == 200 and r.json()["estado"] == "validado" and r.json()["puede_firmar"]
        # Any change by the owner requires validating again
        r = client.put(URL, headers=auth(engineer["token"]), data={**profile_data(), "profesion": "Ingeniero civil"})
        assert r.status_code == 200 and r.json()["estado"] == "pendiente_validacion"

    def test_rejection_requires_a_reason(self, client, engineer, validator_admin):
        pid = _create(client, engineer).json()["id"]
        url = f"{URL}/{pid}/validacion"
        assert client.post(url, headers=auth(validator_admin["token"]), json={"aprobar": False}).status_code == 422
        r = client.post(url, headers=auth(validator_admin["token"]), json={"aprobar": False, "motivo": "Ilegible"})
        assert r.json()["estado"] == "rechazado" and r.json()["motivo_rechazo"] == "Ilegible"

    def test_files_only_for_the_holder_or_admin(self, client, engineer, validator_admin, operator_token):
        pid = _create(client, engineer).json()["id"]
        assert client.get(f"{URL}/{pid}/firma", headers=auth(engineer["token"])).status_code == 200
        assert client.get(f"{URL}/{pid}/certificado", headers=auth(validator_admin["token"])).status_code == 200
        assert client.get(f"{URL}/{pid}/firma", headers=auth(operator_token)).status_code == 403
        other = create_user("ing_ficticio_f27_b", "ingeniero", ENG_PASSWORD)
        assert client.get(f"{URL}/{pid}/firma", headers=auth(token("ing_ficticio_f27_b"))).status_code == 403
        assert other

    def test_unique_license_number(self, client, engineer):
        _create(client, engineer)
        other = create_user("ing_ficticio_f27_b", "ingeniero", ENG_PASSWORD)
        delete_profile(other)
        r = client.put(URL, headers=auth(token("ing_ficticio_f27_b")), data=profile_data(), files=profile_files())
        assert r.status_code == 409

    def test_access_log_without_personal_data(self, client, engineer, db):
        _create(client, engineer)
        detail = db.execute(
            text(
                "SELECT detail::text AS detalle FROM access_logs WHERE action = 'perfil_profesional_guardado' "
                "ORDER BY id DESC LIMIT 1"
            )
        ).scalar_one()
        assert "PRUEBA-00001" not in detail and "Ficticia" not in detail


class TestValidity:
    def test_statuses(self):
        today = date(2026, 12, 5)
        assert (
            service.validity_status({"certificado_vence": today + timedelta(days=90)}, today)["vigencia"] == "vigente"
        )
        by = service.validity_status({"certificado_vence": today + timedelta(days=10)}, today)
        assert by["vigencia"] == "por_vencer" and "10 días" in by["aviso"]
        assert service.validity_status({"certificado_vence": today - timedelta(days=1)}, today)["vigencia"] == "vencido"

    def test_expired_does_not_sign(self):
        p = {"estado": "validado", "certificado_vence": date(2020, 1, 1)}
        ok, reason = service.can_sign(p)
        assert not ok and "vencido" in reason
        assert service.can_sign({"estado": "pendiente_validacion", "certificado_vence": date(2999, 1, 1)})[0] is False

    def test_admin_sees_the_expiring_ones(self, client, engineer, validator_admin, db):
        pid = _create(client, engineer, **{"certificado_vence": (date.today() + timedelta(days=5)).isoformat()}).json()[
            "id"
        ]
        client.post(f"{URL}/{pid}/validacion", headers=auth(validator_admin["token"]), json={"aprobar": True})
        r = client.get(f"{URL}/todos", headers=auth(validator_admin["token"]))
        assert r.status_code == 200
        assert any(v["perfil_id"] == pid and v["vigencia"] == "por_vencer" for v in r.json()["por_vencer"])
        assert client.get(f"{URL}/todos", headers=auth(engineer["token"])).status_code == 403
