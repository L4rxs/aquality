"""
Semana 2 — Blindaje de red_activa.inp y aprobación manual de calibraciones.

La calibración nunca sobrescribe el modelo activo: genera un candidato en
calibrados/{codigo}/calibrado_{id}.inp; solo POST /calibracion/{id}/aprobar
(admin/ingeniero) lo promueve, previo respaldo del activo.

Todos los tests usan el fixture `calibracion_aislada` (rutas en tmp_path y
pipeline ejecutado en este proceso, nunca en el worker Celery).
"""

import pytest
from sqlalchemy import text

import api.tasks.calibration as cal
from api.core import rls
from api.core.security import hash_password
from tests.auth_util import token_para


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


CSV = (
    "conexion_id,periodo_mes,periodo_ano,consumo_m3,latitud,longitud\n"
    "S2-001,3,2026,120.0,8.886,-75.813\n"
    "S2-002,3,2026,95.5,8.889,-75.806\n"
    "S2-003,3,2026,80.2,8.887,-75.803\n"
)


@pytest.fixture
def subir_calibracion(client, admin_token, calibracion_aislada, db, monkeypatch):
    """
    Sube el CSV por la API; el pipeline corre en este proceso. Devuelve la fila.

    Sin mediciones de campo/telemetría (independiente del estado de la BD):
    estos tests verifican el flujo candidato → aprobación de una calibración
    'calibrado_solo_facturacion'. La validación con mediciones está cubierta
    en test_semana1_r2_calibracion.py.
    """
    monkeypatch.setattr(cal, "_obtener_mediciones_presion", lambda db, red_id, dias=30: {})
    creadas = []

    def _subir():
        res = client.post(
            "/api/v1/calibracion/upload?red_codigo=cerete",
            files={"file": ("s2.csv", CSV.encode(), "text/csv")},
            headers=_auth(admin_token),
        )
        assert res.status_code == 202, res.text
        resultado = calibracion_aislada.runs[-1]
        creadas.append(resultado["calibracion_id"])
        return resultado

    yield _subir
    for cid in creadas:
        db.execute(text("DELETE FROM calibrations WHERE id = :i"), {"i": cid})
    db.commit()


def _bytes(p):
    with open(p, "rb") as f:
        return f.read()


class TestPipelineNoTocaActivo:
    def test_pipeline_genera_candidato_y_no_modifica_activo(self, subir_calibracion, calibracion_aislada, db):
        activo = calibracion_aislada.active_model
        original = _bytes(activo)

        r = subir_calibracion()

        assert r["estado"] == "calibrado_solo_facturacion"  # no hay mediciones de campo
        assert r["requiere_aprobacion"] is True
        assert _bytes(activo) == original, "El pipeline sobrescribió red_activa.inp"
        # F11: el candidato queda en el almacén de objetos, no en una carpeta compartida
        esperado = calibracion_aislada.calibrated / "cerete" / f"calibrado_{r['calibracion_id']}.inp"
        assert esperado.exists()
        assert esperado.read_bytes() == _bytes(r["archivo_candidato"])

        fila = db.execute(
            text("""
            SELECT status AS estado, candidate_inp_file AS archivo_inp_candidato, inp_base_sha256 FROM calibrations WHERE id = :i
        """),
            {"i": r["calibracion_id"]},
        ).fetchone()
        assert fila[0] == "calibrado_solo_facturacion"
        assert fila[1] == f"obj:org/1/calibrados/cerete/calibrado_{r['calibracion_id']}.inp"
        assert fila[2] == cal.sha256_archivo(str(activo))

    def test_ajustar_rechaza_salida_igual_al_activo(self, calibracion_aislada):
        activo = str(calibracion_aislada.active_model)
        wn, ajustes = cal._ajustar_modelo_wntr(activo, {}, activo)
        assert wn is None and ajustes == []


class TestAprobacion:
    def test_solo_facturacion_exige_confirmacion_explicita(self, client, admin_token, subir_calibracion):
        r = subir_calibracion()
        res = client.post(f"/api/v1/calibracion/{r['calibracion_id']}/aprobar", headers=_auth(admin_token))
        assert res.status_code == 422
        assert "confirmar_sin_validacion" in res.json()["detail"]

    def test_aprobar_promueve_candidato_con_respaldo(
        self, client, admin_token, subir_calibracion, calibracion_aislada, db
    ):
        r = subir_calibracion()
        activo = calibracion_aislada.active_model
        original = _bytes(activo)
        candidato = _bytes(r["archivo_candidato"])

        res = client.post(
            f"/api/v1/calibracion/{r['calibracion_id']}/aprobar",
            headers=_auth(admin_token),
            json={"confirmar_sin_validacion": True},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["estado"] == "aprobado"
        assert body["validado_en_campo"] is False
        assert _bytes(activo) == candidato, "El candidato no se promovió"
        # F11: el modelo anterior es la versión padre en el repositorio de modelos
        from api.services import documents

        assert body["respaldo"].startswith(("obj:modelos/", f"obj:org/{rls.initial_organization()}/modelos/"))
        assert documents.read(body["respaldo"]) == original, "El respaldo no es el modelo anterior"
        assert body["modelo_version_anterior_id"] != body["modelo_version_id"]

        fila = db.execute(
            text("""
            SELECT status AS estado, approved_by AS aprobado_por, approved_at AS aprobado_en, approval_backup_inp_file AS archivo_inp_respaldo_aprobacion
            FROM calibrations WHERE id = :i
        """),
            {"i": r["calibracion_id"]},
        ).fetchone()
        assert fila[0] == "aprobado" and fila[1] is not None and fila[2] is not None
        assert fila[3] == body["respaldo"]

        # Aprobar dos veces no está permitido
        otra = client.post(
            f"/api/v1/calibracion/{r['calibracion_id']}/aprobar",
            headers=_auth(admin_token),
            json={"confirmar_sin_validacion": True},
        )
        assert otra.status_code == 409

    def test_candidato_obsoleto_si_el_activo_cambio(self, client, admin_token, subir_calibracion, calibracion_aislada):
        r1 = subir_calibracion()
        r2 = subir_calibracion()
        ok = client.post(
            f"/api/v1/calibracion/{r1['calibracion_id']}/aprobar",
            headers=_auth(admin_token),
            json={"confirmar_sin_validacion": True},
        )
        assert ok.status_code == 200
        # r2 se construyó sobre el modelo anterior: ya no es aplicable
        res = client.post(
            f"/api/v1/calibracion/{r2['calibracion_id']}/aprobar",
            headers=_auth(admin_token),
            json={"confirmar_sin_validacion": True},
        )
        assert res.status_code == 409
        assert "cambió" in res.json()["detail"]

    def test_pechoso_no_es_aprobable(self, client, admin_token, subir_calibracion, db, calibracion_aislada):
        r = subir_calibracion()
        db.execute(text("UPDATE calibrations SET status='pechoso' WHERE id=:i"), {"i": r["calibracion_id"]})
        db.commit()
        original = _bytes(calibracion_aislada.active_model)
        res = client.post(
            f"/api/v1/calibracion/{r['calibracion_id']}/aprobar",
            headers=_auth(admin_token),
            json={"confirmar_sin_validacion": True},
        )
        assert res.status_code == 409
        assert _bytes(calibracion_aislada.active_model) == original

    def test_inexistente_404(self, client, admin_token, calibracion_aislada):
        res = client.post("/api/v1/calibracion/99999999/aprobar", headers=_auth(admin_token))
        assert res.status_code == 404

    def test_rol_gerencia_no_puede_aprobar(self, client, subir_calibracion, db):
        r = subir_calibracion()
        rol = db.execute(text("SELECT id FROM roles WHERE name='gerencia'")).scalar()
        db.execute(
            text("""
            INSERT INTO users (role_id, username, email, hashed_password, is_active)
            VALUES (:r, 'gerente_s2', 'gerente_s2@test.local', :h, TRUE)
            ON CONFLICT (username) DO UPDATE SET role_id = EXCLUDED.role_id
        """),
            {"r": rol, "h": hash_password("x-123456")},
        )
        db.commit()
        token = token_para("gerente_s2")
        res = client.post(
            f"/api/v1/calibracion/{r['calibracion_id']}/aprobar",
            headers=_auth(token),
            json={"confirmar_sin_validacion": True},
        )
        assert res.status_code == 403
