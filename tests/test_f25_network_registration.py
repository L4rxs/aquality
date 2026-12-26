# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F25 · "Añadir red" in two steps: upload → preliminary report → confirm.

It replaces ``test_redes_upload_inp.py`` (the endpoint ``/redes/upload-inp`` was removed). The load (import +
simulation) runs in this process with the model folders in ``tmp_path``: no real ``red_activa.inp`` changes.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.security import hash_password
from api.services import network_registration
from tests.auth_util import token_for

SYNTHETICS = Path(__file__).resolve().parent / "corpus" / "sinteticos"
URL = "/api/v1/redes"


def _h(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _file(name: str) -> tuple[str, bytes, str]:
    return (name, (SYNTHETICS / name).read_bytes(), "application/octet-stream")


@pytest.fixture(scope="module")
def engineer_token(client):
    with SessionLocal() as s:
        role = s.execute(text("SELECT id FROM roles WHERE name = 'ingeniero'")).scalar()
        s.execute(
            text("""
            INSERT INTO users (username, email, hashed_password, role_id, is_active)
            VALUES ('test_ingeniero_f25', 'ingeniero_f25@test.local', :h, :r, TRUE)
            ON CONFLICT (username) DO UPDATE SET role_id = EXCLUDED.role_id, is_active = TRUE
        """),
            {"h": hash_password("ClaveIngenieroF25!"), "r": role},
        )
        s.commit()
    return token_for("test_ingeniero_f25")


@pytest.fixture
def environment(tmp_path, monkeypatch):
    """Object storage in tmp_path (F11), captured Celery and cleanup of the created networks."""
    from core.celery_app import celery_app
    from tests.conftest import temporary_storage

    sent_items: list[dict[str, Any]] = []

    def send_task(name, args=None, kwargs=None, task_id=None, **_opts):
        sent_items.append({"nombre": name, "kwargs": kwargs or {}, "task_id": task_id})
        return SimpleNamespace(id=task_id or uuid.uuid4().hex)

    monkeypatch.setattr(celery_app, "send_task", send_task)
    with SessionLocal() as s:
        before = {r[0] for r in s.execute(text("SELECT id FROM networks"))}
    with temporary_storage(tmp_path, monkeypatch) as root:
        yield SimpleNamespace(storage=root, sent=sent_items)
    with SessionLocal() as s:
        new_items = [r[0] for r in s.execute(text("SELECT id FROM networks")) if r[0] not in before]
        for network_id in new_items:
            for table in (
                "simulation_results",
                "node_confidence",
                "simulations",
                "nodes",
                "pipes",
                "demand_patterns",
            ):
                s.execute(text(f"DELETE FROM {table} WHERE network_id = :m"), {"m": network_id})
            s.execute(text("DELETE FROM async_tasks WHERE network_id = :m"), {"m": network_id})
            s.execute(text("UPDATE network_imports SET network_id = NULL WHERE network_id = :m"), {"m": network_id})
            s.execute(text("DELETE FROM networks WHERE id = :m"), {"m": network_id})
        s.commit()


def _load(sent: dict[str, Any]) -> dict[str, Any]:
    """Runs in this process the load task that the registration enqueued."""
    from api.tasks.network_tasks import run_network_upload_pipeline

    result = run_network_upload_pipeline.apply(kwargs=sent["kwargs"], task_id=sent["task_id"])
    assert result.successful(), result.traceback
    return result.result


def _analyze(client, token, response: dict[str, Any], sent_items: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Runs in this process the preliminary analysis that the upload enqueued, and returns the import.

    Step 0A of F27: the preliminary report is asynchronous. The analysis task is taken out of the captured ones so
    the tests still see only the load one.
    """
    from api.tasks.network_tasks import analyze_import

    if sent_items is not None:
        for i, e in enumerate(list(sent_items)):
            if e["nombre"] == network_registration.ANALYSIS_TASK and e["kwargs"]["import_id"] == response["id"]:
                sent_items.pop(i)
                break
    result = analyze_import.apply(kwargs={"import_id": response["id"]}, task_id=response["task_id"])
    assert result.successful(), result.traceback
    r = client.get(f"{URL}/importaciones/{response['id']}", headers=_h(token))
    assert r.status_code == 200, r.text
    return r.json()


def _upload_file(client, name, token, sent_items: list[dict[str, Any]] | None = None, content: bytes | None = None):
    file = _file(name) if content is None else (name, content, "application/octet-stream")
    r = client.post(f"{URL}/importaciones", files={"file": file}, headers=_h(token))
    assert r.status_code == 202, r.text
    assert r.json()["estado"] == "analizando" and r.json()["informe"] is None
    return _analyze(client, token, r.json(), sent_items)


def _confirm(client, token, imp_id, **body):
    data = {"nombre": "Red F25 de prueba", "poblacion": 30000, **body}
    return client.post(f"{URL}/importaciones/{imp_id}/confirmar", json=data, headers=_h(token))


class TestCodes:
    @pytest.mark.parametrize(
        ("name", "code"),
        [
            ("Ciénaga de Oro", "cienaga_de_oro"),
            ("Peñol – Acueducto", "penol_acueducto"),
            ("  Bogotá D.C. (Usaquén) ", "bogota_d_c_usaquen"),
            ("2025 Sahagún", "red_2025_sahagun"),
            ("Straße", "strasse"),
            ("¿?", "red"),
        ],
    )
    def test_transliteration(self, name, code):
        assert network_registration.code_from_name(name) == code

    def test_max_length(self):
        assert len(network_registration.code_from_name("x" * 300)) == 50

    def test_suffix_on_clash(self, db):
        db.execute(text("INSERT INTO networks (code, name, is_active) VALUES ('red_f25_choque', 'Choque', FALSE)"))
        try:
            assert network_registration.unique_code(db, "red_f25_choque") == "red_f25_choque_2"
            assert network_registration.unique_code(db, "red_f25_libre") == "red_f25_libre"
        finally:
            db.rollback()


class TestImportReport:
    def test_rejects_extension(self, client, engineer_token):
        r = client.post(
            f"{URL}/importaciones", files={"file": ("a.txt", b"x", "text/plain")}, headers=_h(engineer_token)
        )
        assert r.status_code == 400
        assert "inp" in r.json()["detail"]

    def test_rejects_an_empty_file_on_upload(self, client, engineer_token):
        r = client.post(
            f"{URL}/importaciones",
            files={"file": ("x.inp", b"  \n", "application/octet-stream")},
            headers=_h(engineer_token),
        )
        assert r.status_code == 400
        assert r.headers["content-type"].startswith("application/problem+json")

    def test_file_without_a_network_ends_in_error_with_a_reason(self, client, engineer_token, environment):
        """Step 0A of F27: what cannot be read is reported in the asynchronous analysis, not as a 500."""
        imp = _upload_file(client, "x.inp", engineer_token, environment.sent, content=b"[TITLE]\nRed sin tuberias\n")
        assert imp["estado"] == "error"
        assert imp["informe"] is None and imp["error"]
        assert imp["error_detalle"]["http_status"] in (400, 422)
        assert _confirm(client, engineer_token, imp["id"]).status_code == 409
        r = client.post(f"{URL}/importaciones/{imp['id']}/descartar", headers=_h(engineer_token))
        assert r.status_code == 200

    def test_asynchronous_analysis_with_progress(self, client, engineer_token, environment, db):
        """The upload answers 202 without a report; the task leaves the progress per stage and then the report."""
        r = client.post(
            f"{URL}/importaciones", files={"file": _file("magna_9377_cerete.inp")}, headers=_h(engineer_token)
        )
        assert r.status_code == 202
        body = r.json()
        assert body["task_id"] and body["status_url"].endswith(body["id"])
        sent = [e for e in environment.sent if e["nombre"] == network_registration.ANALYSIS_TASK]
        assert len(sent) == 1 and sent[0]["task_id"] == body["task_id"]
        in_progress = client.get(f"{URL}/importaciones/{body['id']}", headers=_h(engineer_token)).json()
        assert in_progress["estado"] == "analizando" and in_progress["informe"] is None
        assert in_progress["progreso"]["etapa"] == "en_cola"
        assert _confirm(client, engineer_token, body["id"]).status_code == 409
        stages: list[str] = []
        original = network_registration.save_progress

        def spy(db_, import_id, stage, percentage, message):
            stages.append(stage)
            original(db_, import_id, stage, percentage, message)

        import pytest as _pt

        with _pt.MonkeyPatch.context() as mp:
            mp.setattr(network_registration, "save_progress", spy)
            imp = _analyze(client, engineer_token, body, environment.sent)
        assert stages[:2] == ["lectura", "coordenadas"] and "simulacion" in stages and stages[-1] == "listo"
        assert imp["estado"] == "pendiente" and imp["progreso"]["porcentaje"] == 100
        assert imp["informe"]["segundos_analisis"] >= 0
        assert imp["analizado_en"]

    def test_only_admin_and_engineer(self, client, operator_token):
        r = client.post(
            f"{URL}/importaciones", files={"file": _file("magna_9377_cerete.inp")}, headers=_h(operator_token)
        )
        assert r.status_code == 403

    def test_uploading_does_not_create_the_network(self, client, engineer_token, environment, db):
        before = db.execute(text("SELECT count(*) FROM networks")).scalar()
        versions_before = db.execute(text("SELECT count(*) FROM model_versions")).scalar()
        imp = _upload_file(client, "magna_9377_cerete.inp", engineer_token, environment.sent)
        assert imp["estado"] == "pendiente"
        inf = imp["informe"]
        assert inf["coordenadas"]["estado"] == "detectado"
        assert inf["coordenadas"]["crs_detectado"] == "EPSG:9377"
        assert inf["apto"] is True
        assert inf["elementos"]["nudos"] == 12
        assert db.execute(text("SELECT count(*) FROM networks")).scalar() == before
        assert environment.sent == []
        assert db.execute(text("SELECT count(*) FROM model_versions")).scalar() == versions_before
        r = client.get(f"{URL}/importaciones/{imp['id']}", headers=_h(engineer_token))
        assert r.status_code == 200 and r.json()["informe"]["archivo"]["sha256"] == inf["archivo"]["sha256"]

    def test_discard(self, client, engineer_token, environment, db):
        imp = _upload_file(client, "sin_coordenadas.inp", engineer_token, environment.sent)
        r = client.post(f"{URL}/importaciones/{imp['id']}/descartar", headers=_h(engineer_token))
        assert r.status_code == 200 and r.json()["estado"] == "descartada"
        assert _confirm(client, engineer_token, imp["id"]).status_code == 409
        size = db.execute(
            text("SELECT octet_length(content) FROM network_imports WHERE id = :i"), {"i": imp["id"]}
        ).scalar()
        assert size == 0

    def test_unknown_import(self, client, engineer_token):
        assert client.get(f"{URL}/importaciones/no-es-uuid", headers=_h(engineer_token)).status_code == 404
        assert client.get(f"{URL}/importaciones/{uuid.uuid4()}", headers=_h(engineer_token)).status_code == 404


class TestConfirm:
    def test_requires_population_or_confirming_it_is_unknown(self, client, engineer_token, environment):
        imp = _upload_file(client, "magna_9377_cerete.inp", engineer_token, environment.sent)
        r = _confirm(client, engineer_token, imp["id"], poblacion=None)
        assert r.status_code == 422
        assert "población" in r.json()["detail"].lower()

    def test_ambiguous_crs_requires_a_choice(self, client, engineer_token, environment):
        imp = _upload_file(client, "magna_3116_bogota_latin1.inp", engineer_token, environment.sent)
        inf = imp["informe"]
        assert inf["archivo"]["codificacion"].startswith("ISO-8859-1")
        assert inf["coordenadas"]["estado"] == "ambiguo"
        assert "EPSG:3116" in [c["codigo"] for c in inf["coordenadas"]["candidatos"]]
        assert _confirm(client, engineer_token, imp["id"]).status_code == 422
        r = _confirm(client, engineer_token, imp["id"], crs="EPSG:3116")
        assert r.status_code == 202, r.text

    def test_blocking_model_is_not_confirmed(self, client, engineer_token, environment):
        imp = _upload_file(client, "bloqueante_sin_fuente.inp", engineer_token, environment.sent)
        assert imp["informe"]["apto"] is False
        assert _confirm(client, engineer_token, imp["id"]).status_code == 422
        assert environment.sent == []

    def test_full_registration_magna_sirgas_in_the_right_place(self, client, engineer_token, environment, db):
        imp = _upload_file(client, "magna_9377_cerete.inp", engineer_token, environment.sent)
        r = _confirm(client, engineer_token, imp["id"], nombre="Cereté F25 prueba", es_demostracion=True)
        assert r.status_code == 202, r.text
        res = r.json()
        assert res["reemplazo"] is False and res["codigo_red"] == "cerete_f25_prueba"
        network = db.execute(
            text(
                "SELECT is_active AS activo, is_demo AS es_demostracion, source_crs AS crs_origen, population AS poblacion FROM networks WHERE id = :i"
            ),
            {"i": res["red_id"]},
        ).one()
        # Before loading, the network is NOT active
        assert network == (False, True, "EPSG:9377", 30000)
        # F11: the model stays as the active version in the model repository
        from api.services.model_versions import ModelStore

        version = ModelStore(db).active_version(res["red_id"])
        assert version is not None and version.source == "importacion"
        assert (environment.storage / version.object_key).is_file()
        [sent] = environment.sent
        assert sent["nombre"] == network_registration.UPLOAD_TASK

        payload_text = _load(sent)
        assert payload_text["import_stats"]["nodos"] == 14
        db.expire_all()
        assert db.execute(text("SELECT is_active AS activo FROM networks WHERE id = :i"), {"i": res["red_id"]}).scalar()
        # Node N1 in Cereté (lon -75.79, lat 8.88), reprojected to WGS84
        lon, lat = db.execute(
            text("SELECT ST_X(geom), ST_Y(geom) FROM nodes WHERE network_id = :m AND id = 'N1'"),
            {"m": res["red_id"]},
        ).one()
        assert lon == pytest.approx(-75.7924, abs=1e-4) and lat == pytest.approx(8.8842, abs=1e-4)
        # Log of the registration
        assert db.execute(
            text("SELECT count(*) FROM access_logs WHERE action = 'red_importada' AND detail->>'red_id' = :r"),
            {"r": str(res["red_id"])},
        ).scalar()
        # It shows in /redes with the demo mark
        listing = client.get("/api/v1/redes/", headers=_h(engineer_token)).json()
        [my_row] = [m for m in listing if m["id"] == res["red_id"]]
        assert my_row["es_demostracion"] is True

    def test_repeated_name_is_rejected_and_repeated_code_gets_a_suffix(self, client, engineer_token, environment):
        # F13 (D-F11-4): the visible name is unique in the organization
        imp = _upload_file(client, "sin_coordenadas.inp", engineer_token, environment.sent)
        r = _confirm(client, engineer_token, imp["id"], nombre="Red F25 Duplicada", sin_mapa=True)
        assert r.status_code == 202, r.text
        first = r.json()
        imp = _upload_file(client, "sin_coordenadas.inp", engineer_token, environment.sent)
        r = _confirm(client, engineer_token, imp["id"], nombre="  red f25 DUPLICADA ", sin_mapa=True)
        assert r.status_code == 409, r.text
        assert r.json()["red_id"] == first["red_id"]
        # Another name that gives the same internal code: the code carries a suffix
        r = _confirm(client, engineer_token, imp["id"], nombre="Red F25 Duplicada!", sin_mapa=True)
        assert r.status_code == 202, r.text
        second = r.json()
        assert first["codigo_red"] == "red_f25_duplicada"
        assert second["codigo_red"] == "red_f25_duplicada_2"
        assert first["red_id"] != second["red_id"] and not second["reemplazo"]

    def test_replacement_only_with_a_chosen_network_and_the_typed_name(self, client, engineer_token, environment, db):
        imp = _upload_file(client, "sin_coordenadas.inp", engineer_token, environment.sent)
        first = _confirm(client, engineer_token, imp["id"], nombre="Red F25 Reemplazo", sin_mapa=True).json()
        imp2 = _upload_file(client, "magna_9377_cerete.inp", engineer_token, environment.sent)
        wrong = _confirm(
            client,
            engineer_token,
            imp2["id"],
            nombre="Red F25 Reemplazo",
            red_existente_id=first["red_id"],
            confirmacion_texto="red f25 reemplazo",
        )
        assert wrong.status_code == 422
        good = _confirm(
            client,
            engineer_token,
            imp2["id"],
            nombre="Red F25 Reemplazo",
            red_existente_id=first["red_id"],
            confirmacion_texto="Red F25 Reemplazo",
        )
        assert good.status_code == 202, good.text
        r = good.json()
        assert r["reemplazo"] is True and r["red_id"] == first["red_id"]
        # F11: the earlier model stays in the version history of the network
        from api.services.model_versions import ModelStore

        versions = ModelStore(db).versions(first["red_id"])
        assert [v.source for v in versions] == ["reemplazo", "importacion"]
        assert versions[0].parent_id == versions[1].id

    def test_local_coordinates_with_control_points(self, client, engineer_token, environment, db):
        imp = _upload_file(client, "coordenadas_locales.inp", engineer_token, environment.sent)
        assert imp["informe"]["coordenadas"]["estado"] == "locales"
        assert _confirm(client, engineer_token, imp["id"]).status_code == 422
        # N1 (100, 50) and N4 (250, 50) at a real 450 m: scale 3
        points = [
            {"nodo": "N1", "lon": -75.7924, "lat": 8.8842},
            {"nodo": "N4", "lon": -75.788288, "lat": 8.8842},
            {"nodo": "N9", "lon": -75.7924, "lat": 8.886913},
        ]
        r = _confirm(client, engineer_token, imp["id"], puntos_control=points)
        assert r.status_code == 202, r.text
        geo = r.json()["georreferencia"]
        assert geo["metodo"] == "puntos_control"
        assert geo["escala"] == pytest.approx(3, rel=0.01)
        assert geo["rms_m"] < 5
        _load(environment.sent[-1])
        lon, lat = db.execute(
            text("SELECT ST_X(geom), ST_Y(geom) FROM nodes WHERE network_id = :m AND id = 'N1'"),
            {"m": r.json()["red_id"]},
        ).one()
        assert lon == pytest.approx(-75.7924, abs=5e-5) and lat == pytest.approx(8.8842, abs=5e-5)

    def test_without_coordinates_it_is_imported_without_a_map(self, client, engineer_token, environment, db):
        imp = _upload_file(client, "sin_coordenadas.inp", engineer_token, environment.sent)
        assert imp["informe"]["coordenadas"]["estado"] == "sin_coordenadas"
        r = _confirm(client, engineer_token, imp["id"], poblacion=None, poblacion_desconocida=True, sin_mapa=True)
        assert r.status_code == 202, r.text
        payload_text = _load(environment.sent[-1])
        assert payload_text["import_stats"]["nodos_sin_coordenadas"] == 14
        network_id = r.json()["red_id"]
        assert (
            db.execute(text("SELECT source_crs AS crs_origen FROM networks WHERE id = :i"), {"i": network_id}).scalar()
            == "SIN_COORDENADAS"
        )
        assert (
            db.execute(
                text("SELECT count(*) FROM nodes WHERE network_id = :m AND geom IS NULL"), {"m": network_id}
            ).scalar()
            == 14
        )
        # It was simulated: there are hourly results
        assert db.execute(
            text("SELECT count(*) FROM simulation_results WHERE network_id = :m"), {"m": network_id}
        ).scalar()


class TestOtherEndpoints:
    def test_coordinate_systems(self, client, engineer_token):
        r = client.get(f"{URL}/sistemas-coordenadas", headers=_h(engineer_token))
        codes = [s["codigo"] for s in r.json()]
        assert codes[:2] == ["EPSG:4326", "EPSG:9377"]
        for c in ("EPSG:3114", "EPSG:3115", "EPSG:3116", "EPSG:3117", "EPSG:3118", "EPSG:6247", "EPSG:4686"):
            assert c in codes

    def test_existing_networks(self, client, engineer_token):
        r = client.get(f"{URL}/existentes", headers=_h(engineer_token))
        assert r.status_code == 200
        assert {"id", "codigo", "nombre", "nodos", "es_demostracion"} <= set(r.json()[0])

    def test_edit_network(self, client, engineer_token, environment):
        imp = _upload_file(client, "sin_coordenadas.inp", engineer_token, environment.sent)
        network = _confirm(client, engineer_token, imp["id"], nombre="Red F25 Editar", sin_mapa=True).json()
        r = client.patch(
            f"{URL}/{network['red_id']}", json={"poblacion": 12345, "es_demostracion": True}, headers=_h(engineer_token)
        )
        assert r.status_code == 200, r.text
        assert r.json()["poblacion"] == 12345 and r.json()["es_demostracion"] is True
