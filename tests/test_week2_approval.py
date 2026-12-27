"""
Week 2 — Protection of red_activa.inp and manual approval of calibrations.

The calibration never overwrites the active model: it generates a candidate in
calibrados/{codigo}/calibrado_{id}.inp; only POST /calibrations/{id}/approve (admin/ingeniero) promotes it, after
backing up the active one.

Every test uses the fixture `isolated_calibration` (paths in tmp_path and the pipeline run in this process, never
in the Celery worker).
"""

import pytest
from sqlalchemy import text

import api.tasks.calibration as cal
from api.core import rls
from api.core.security import hash_password
from tests.auth_util import ADMIN_PASSWORD, token_for


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


CSV = (
    "conexion_id,periodo_mes,periodo_ano,consumo_m3,latitud,longitud\n"
    "S2-001,3,2026,120.0,8.886,-75.813\n"
    "S2-002,3,2026,95.5,8.889,-75.806\n"
    "S2-003,3,2026,80.2,8.887,-75.803\n"
)


@pytest.fixture
def upload_calibration(client, admin_token, isolated_calibration, db, monkeypatch):
    """
    Uploads the CSV through the API; the pipeline runs in this process. Returns the row.

    Without field/telemetry measurements (regardless of the state of the database): these tests check the flow
    candidate → approval of a 'calibrado_solo_facturacion' calibration. The validation with measurements is covered in
    test_week1_r2_calibration.py.
    """
    monkeypatch.setattr(cal, "_get_pressure_measurements", lambda db, network_id, day_count=30: {})
    created = []

    def _upload_file():
        res = client.post(
            "/api/v1/calibrations/upload?network_code=cerete",
            files={"file": ("s2.csv", CSV.encode(), "text/csv")},
            headers=_auth(admin_token),
        )
        assert res.status_code == 202, res.text
        result = isolated_calibration.runs[-1]
        created.append(result["calibracion_id"])
        return result

    yield _upload_file
    for cid in created:
        db.execute(text("DELETE FROM calibrations WHERE id = :i"), {"i": cid})
    db.commit()


def _bytes(p):
    with open(p, "rb") as f:
        return f.read()


class TestPipelineDoesNotTouchActive:
    def test_pipeline_generates_a_candidate_and_does_not_modify_the_active_model(
        self, upload_calibration, isolated_calibration, db
    ):
        is_active = isolated_calibration.active_model
        original = _bytes(is_active)

        r = upload_calibration()

        assert r["estado"] == "calibrado_solo_facturacion"  # there are no field measurements
        assert r["requiere_aprobacion"] is True
        assert _bytes(is_active) == original, "El pipeline sobrescribió red_activa.inp"
        # F11: the candidate stays in the object storage, not in a shared folder
        expected = isolated_calibration.calibrated / "cerete" / f"calibrado_{r['calibracion_id']}.inp"
        assert expected.exists()
        assert expected.read_bytes() == _bytes(r["archivo_candidato"])

        row = db.execute(
            text("""
            SELECT status, candidate_inp_file, inp_base_sha256 FROM calibrations WHERE id = :i
        """),
            {"i": r["calibracion_id"]},
        ).fetchone()
        assert row[0] == "calibrado_solo_facturacion"
        assert row[1] == f"obj:org/1/calibrados/cerete/calibrado_{r['calibracion_id']}.inp"
        assert row[2] == cal.file_sha256(str(is_active))

    def test_adjust_rejects_an_output_equal_to_the_active_model(self, isolated_calibration):
        is_active = str(isolated_calibration.active_model)
        wn, adjustments = cal._adjust_wntr_model(is_active, {}, is_active)
        assert wn is None and adjustments == []


class TestApproval:
    def test_billing_only_requires_explicit_confirmation(self, client, admin_token, upload_calibration):
        r = upload_calibration()
        res = client.post(
            f"/api/v1/calibrations/{r['calibracion_id']}/approve",
            headers=_auth(admin_token),
            json={"password": ADMIN_PASSWORD},
        )
        assert res.status_code == 422
        assert "confirm_without_validation" in res.json()["detail"]

    def test_approving_promotes_the_candidate_with_a_backup(
        self, client, admin_token, upload_calibration, isolated_calibration, db
    ):
        r = upload_calibration()
        is_active = isolated_calibration.active_model
        original = _bytes(is_active)
        candidate = _bytes(r["archivo_candidato"])

        res = client.post(
            f"/api/v1/calibrations/{r['calibracion_id']}/approve",
            headers=_auth(admin_token),
            json={"password": ADMIN_PASSWORD, "confirm_without_validation": True},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["status"] == "aprobado"
        assert body["field_validated"] is False
        assert _bytes(is_active) == candidate, "El candidato no se promovió"
        # F11: the earlier model is the parent version in the model repository
        from api.services import documents

        assert body["backup"].startswith(("obj:modelos/", f"obj:org/{rls.initial_organization()}/modelos/"))
        assert documents.read(body["backup"]) == original, "El respaldo no es el modelo anterior"
        assert body["previous_model_version_id"] != body["model_version_id"]

        row = db.execute(
            text("""
            SELECT status, approved_by, approved_at, approval_backup_inp_file
            FROM calibrations WHERE id = :i
        """),
            {"i": r["calibracion_id"]},
        ).fetchone()
        assert row[0] == "aprobado" and row[1] is not None and row[2] is not None
        assert row[3] == body["backup"]

        # Approving twice is not allowed
        other = client.post(
            f"/api/v1/calibrations/{r['calibracion_id']}/approve",
            headers=_auth(admin_token),
            json={"password": ADMIN_PASSWORD, "confirm_without_validation": True},
        )
        assert other.status_code == 409

    def test_stale_candidate_if_the_active_model_changed(
        self, client, admin_token, upload_calibration, isolated_calibration
    ):
        r1 = upload_calibration()
        r2 = upload_calibration()
        ok = client.post(
            f"/api/v1/calibrations/{r1['calibracion_id']}/approve",
            headers=_auth(admin_token),
            json={"password": ADMIN_PASSWORD, "confirm_without_validation": True},
        )
        assert ok.status_code == 200
        # r2 was built on the earlier model: it no longer applies
        res = client.post(
            f"/api/v1/calibrations/{r2['calibracion_id']}/approve",
            headers=_auth(admin_token),
            json={"password": ADMIN_PASSWORD, "confirm_without_validation": True},
        )
        assert res.status_code == 409
        assert "cambió" in res.json()["detail"]

    def test_pechoso_is_not_approvable(self, client, admin_token, upload_calibration, db, isolated_calibration):
        r = upload_calibration()
        db.execute(text("UPDATE calibrations SET status='pechoso' WHERE id=:i"), {"i": r["calibracion_id"]})
        db.commit()
        original = _bytes(isolated_calibration.active_model)
        res = client.post(
            f"/api/v1/calibrations/{r['calibracion_id']}/approve",
            headers=_auth(admin_token),
            json={"password": ADMIN_PASSWORD, "confirm_without_validation": True},
        )
        assert res.status_code == 409
        assert _bytes(isolated_calibration.active_model) == original

    def test_unknown_404(self, client, admin_token, isolated_calibration):
        res = client.post(
            "/api/v1/calibrations/99999999/approve", headers=_auth(admin_token), json={"password": ADMIN_PASSWORD}
        )
        assert res.status_code == 404

    def test_management_role_cannot_approve(self, client, upload_calibration, db):
        r = upload_calibration()
        role = db.execute(text("SELECT id FROM roles WHERE name='gerencia'")).scalar()
        db.execute(
            text("""
            INSERT INTO users (role_id, username, email, hashed_password, is_active)
            VALUES (:r, 'gerente_s2', 'gerente_s2@test.local', :h, TRUE)
            ON CONFLICT (username) DO UPDATE SET role_id = EXCLUDED.role_id
        """),
            {"r": role, "h": hash_password("x-123456")},
        )
        db.commit()
        token = token_for("gerente_s2")
        res = client.post(
            f"/api/v1/calibrations/{r['calibracion_id']}/approve",
            headers=_auth(token),
            json={"password": ADMIN_PASSWORD, "confirm_without_validation": True},
        )
        assert res.status_code == 403
