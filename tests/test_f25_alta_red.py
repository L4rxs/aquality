# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F25 · "Añadir red" en dos pasos: subir → informe previo → confirmar.

Reemplaza a ``test_redes_upload_inp.py`` (el endpoint ``/redes/upload-inp`` se
retiró). La carga (importación + simulación) se ejecuta en este proceso con
las carpetas de modelos en ``tmp_path``: ningún ``red_activa.inp`` real cambia.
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
from tests.auth_util import token_para

SINTETICOS = Path(__file__).resolve().parent / "corpus" / "sinteticos"
URL = "/api/v1/redes"


def _h(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _archivo(nombre: str) -> tuple[str, bytes, str]:
    return (nombre, (SINTETICOS / nombre).read_bytes(), "application/octet-stream")


@pytest.fixture(scope="module")
def ingeniero_token(client):
    with SessionLocal() as s:
        rol = s.execute(text("SELECT id FROM roles WHERE name = 'ingeniero'")).scalar()
        s.execute(
            text("""
            INSERT INTO users (username, email, hashed_password, role_id, is_active)
            VALUES ('test_ingeniero_f25', 'ingeniero_f25@test.local', :h, :r, TRUE)
            ON CONFLICT (username) DO UPDATE SET role_id = EXCLUDED.role_id, is_active = TRUE
        """),
            {"h": hash_password("ClaveIngenieroF25!"), "r": rol},
        )
        s.commit()
    return token_para("test_ingeniero_f25")


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    """Almacén de objetos en tmp_path (F11), Celery capturado y limpieza de las redes creadas."""
    from core.celery_app import celery_app
    from tests.conftest import almacen_temporal

    enviadas: list[dict[str, Any]] = []

    def send_task(name, args=None, kwargs=None, task_id=None, **_opts):
        enviadas.append({"nombre": name, "kwargs": kwargs or {}, "task_id": task_id})
        return SimpleNamespace(id=task_id or uuid.uuid4().hex)

    monkeypatch.setattr(celery_app, "send_task", send_task)
    with SessionLocal() as s:
        antes = {r[0] for r in s.execute(text("SELECT id FROM networks"))}
    with almacen_temporal(tmp_path, monkeypatch) as raiz:
        yield SimpleNamespace(storage=raiz, sent=enviadas)
    with SessionLocal() as s:
        nuevas = [r[0] for r in s.execute(text("SELECT id FROM networks")) if r[0] not in antes]
        for red_id in nuevas:
            for tabla in (
                "simulation_results",
                "node_confidence",
                "simulations",
                "nodes",
                "pipes",
                "demand_patterns",
            ):
                s.execute(text(f"DELETE FROM {tabla} WHERE network_id = :m"), {"m": red_id})
            s.execute(text("DELETE FROM async_tasks WHERE network_id = :m"), {"m": red_id})
            s.execute(text("UPDATE network_imports SET network_id = NULL WHERE network_id = :m"), {"m": red_id})
            s.execute(text("DELETE FROM networks WHERE id = :m"), {"m": red_id})
        s.commit()


def _cargar(enviada: dict[str, Any]) -> dict[str, Any]:
    """Ejecuta en este proceso la tarea de carga que el alta encoló."""
    from api.tasks.redes_tasks import run_red_upload_pipeline

    resultado = run_red_upload_pipeline.apply(kwargs=enviada["kwargs"], task_id=enviada["task_id"])
    assert resultado.successful(), resultado.traceback
    return resultado.result


def _analizar(client, token, respuesta: dict[str, Any], enviadas: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Ejecuta en este proceso el análisis previo que encoló la subida y devuelve la importación.

    Paso 0A de F27: el informe previo es asíncrono. La tarea de análisis se saca
    de las capturadas para que las pruebas sigan viendo solo la de carga.
    """
    from api.tasks.redes_tasks import analizar_importacion

    if enviadas is not None:
        for i, e in enumerate(list(enviadas)):
            if e["nombre"] == network_registration.ANALYSIS_TASK and e["kwargs"]["importacion_id"] == respuesta["id"]:
                enviadas.pop(i)
                break
    resultado = analizar_importacion.apply(kwargs={"importacion_id": respuesta["id"]}, task_id=respuesta["task_id"])
    assert resultado.successful(), resultado.traceback
    r = client.get(f"{URL}/importaciones/{respuesta['id']}", headers=_h(token))
    assert r.status_code == 200, r.text
    return r.json()


def _subir(client, nombre, token, enviadas: list[dict[str, Any]] | None = None, contenido: bytes | None = None):
    archivo = _archivo(nombre) if contenido is None else (nombre, contenido, "application/octet-stream")
    r = client.post(f"{URL}/importaciones", files={"file": archivo}, headers=_h(token))
    assert r.status_code == 202, r.text
    assert r.json()["estado"] == "analizando" and r.json()["informe"] is None
    return _analizar(client, token, r.json(), enviadas)


def _confirmar(client, token, imp_id, **cuerpo):
    datos = {"nombre": "Red F25 de prueba", "poblacion": 30000, **cuerpo}
    return client.post(f"{URL}/importaciones/{imp_id}/confirmar", json=datos, headers=_h(token))


class TestCodigos:
    @pytest.mark.parametrize(
        ("nombre", "codigo"),
        [
            ("Ciénaga de Oro", "cienaga_de_oro"),
            ("Peñol – Acueducto", "penol_acueducto"),
            ("  Bogotá D.C. (Usaquén) ", "bogota_d_c_usaquen"),
            ("2025 Sahagún", "red_2025_sahagun"),
            ("Straße", "strasse"),
            ("¿?", "red"),
        ],
    )
    def test_transliteracion(self, nombre, codigo):
        assert network_registration.code_from_name(nombre) == codigo

    def test_largo_maximo(self):
        assert len(network_registration.code_from_name("x" * 300)) == 50

    def test_sufijo_si_choca(self, db):
        db.execute(text("INSERT INTO networks (code, name, is_active) VALUES ('red_f25_choque', 'Choque', FALSE)"))
        try:
            assert network_registration.unique_code(db, "red_f25_choque") == "red_f25_choque_2"
            assert network_registration.unique_code(db, "red_f25_libre") == "red_f25_libre"
        finally:
            db.rollback()


class TestInformePrevio:
    def test_rechaza_extension(self, client, ingeniero_token):
        r = client.post(
            f"{URL}/importaciones", files={"file": ("a.txt", b"x", "text/plain")}, headers=_h(ingeniero_token)
        )
        assert r.status_code == 400
        assert "inp" in r.json()["detail"]

    def test_rechaza_archivo_vacio_al_subir(self, client, ingeniero_token):
        r = client.post(
            f"{URL}/importaciones",
            files={"file": ("x.inp", b"  \n", "application/octet-stream")},
            headers=_h(ingeniero_token),
        )
        assert r.status_code == 400
        assert r.headers["content-type"].startswith("application/problem+json")

    def test_archivo_sin_red_termina_en_error_con_motivo(self, client, ingeniero_token, entorno):
        """Paso 0A de F27: lo que no se puede leer se informa en el análisis asíncrono, no como 500."""
        imp = _subir(client, "x.inp", ingeniero_token, entorno.sent, contenido=b"[TITLE]\nRed sin tuberias\n")
        assert imp["estado"] == "error"
        assert imp["informe"] is None and imp["error"]
        assert imp["error_detalle"]["http_status"] in (400, 422)
        assert _confirmar(client, ingeniero_token, imp["id"]).status_code == 409
        r = client.post(f"{URL}/importaciones/{imp['id']}/descartar", headers=_h(ingeniero_token))
        assert r.status_code == 200

    def test_analisis_asincrono_con_progreso(self, client, ingeniero_token, entorno, db):
        """La subida responde 202 sin informe; la tarea deja el progreso por etapa y luego el informe."""
        r = client.post(
            f"{URL}/importaciones", files={"file": _archivo("magna_9377_cerete.inp")}, headers=_h(ingeniero_token)
        )
        assert r.status_code == 202
        cuerpo = r.json()
        assert cuerpo["task_id"] and cuerpo["status_url"].endswith(cuerpo["id"])
        enviada = [e for e in entorno.sent if e["nombre"] == network_registration.ANALYSIS_TASK]
        assert len(enviada) == 1 and enviada[0]["task_id"] == cuerpo["task_id"]
        en_curso = client.get(f"{URL}/importaciones/{cuerpo['id']}", headers=_h(ingeniero_token)).json()
        assert en_curso["estado"] == "analizando" and en_curso["informe"] is None
        assert en_curso["progreso"]["etapa"] == "en_cola"
        assert _confirmar(client, ingeniero_token, cuerpo["id"]).status_code == 409
        etapas: list[str] = []
        original = network_registration.save_progress

        def espiar(db_, importacion_id, etapa, porcentaje, mensaje):
            etapas.append(etapa)
            original(db_, importacion_id, etapa, porcentaje, mensaje)

        import pytest as _pt

        with _pt.MonkeyPatch.context() as mp:
            mp.setattr(network_registration, "save_progress", espiar)
            imp = _analizar(client, ingeniero_token, cuerpo, entorno.sent)
        assert etapas[:2] == ["lectura", "coordenadas"] and "simulacion" in etapas and etapas[-1] == "listo"
        assert imp["estado"] == "pendiente" and imp["progreso"]["porcentaje"] == 100
        assert imp["informe"]["segundos_analisis"] >= 0
        assert imp["analizado_en"]

    def test_solo_admin_e_ingeniero(self, client, operador_token):
        r = client.post(
            f"{URL}/importaciones", files={"file": _archivo("magna_9377_cerete.inp")}, headers=_h(operador_token)
        )
        assert r.status_code == 403

    def test_subir_no_crea_la_red(self, client, ingeniero_token, entorno, db):
        antes = db.execute(text("SELECT count(*) FROM networks")).scalar()
        versiones_antes = db.execute(text("SELECT count(*) FROM model_versions")).scalar()
        imp = _subir(client, "magna_9377_cerete.inp", ingeniero_token, entorno.sent)
        assert imp["estado"] == "pendiente"
        inf = imp["informe"]
        assert inf["coordenadas"]["estado"] == "detectado"
        assert inf["coordenadas"]["crs_detectado"] == "EPSG:9377"
        assert inf["apto"] is True
        assert inf["elementos"]["nudos"] == 12
        assert db.execute(text("SELECT count(*) FROM networks")).scalar() == antes
        assert entorno.sent == []
        assert db.execute(text("SELECT count(*) FROM model_versions")).scalar() == versiones_antes
        r = client.get(f"{URL}/importaciones/{imp['id']}", headers=_h(ingeniero_token))
        assert r.status_code == 200 and r.json()["informe"]["archivo"]["sha256"] == inf["archivo"]["sha256"]

    def test_descartar(self, client, ingeniero_token, entorno, db):
        imp = _subir(client, "sin_coordenadas.inp", ingeniero_token, entorno.sent)
        r = client.post(f"{URL}/importaciones/{imp['id']}/descartar", headers=_h(ingeniero_token))
        assert r.status_code == 200 and r.json()["estado"] == "descartada"
        assert _confirmar(client, ingeniero_token, imp["id"]).status_code == 409
        tam = db.execute(
            text("SELECT octet_length(content) FROM network_imports WHERE id = :i"), {"i": imp["id"]}
        ).scalar()
        assert tam == 0

    def test_importacion_inexistente(self, client, ingeniero_token):
        assert client.get(f"{URL}/importaciones/no-es-uuid", headers=_h(ingeniero_token)).status_code == 404
        assert client.get(f"{URL}/importaciones/{uuid.uuid4()}", headers=_h(ingeniero_token)).status_code == 404


class TestConfirmar:
    def test_exige_poblacion_o_confirmar_que_no_se_conoce(self, client, ingeniero_token, entorno):
        imp = _subir(client, "magna_9377_cerete.inp", ingeniero_token, entorno.sent)
        r = _confirmar(client, ingeniero_token, imp["id"], poblacion=None)
        assert r.status_code == 422
        assert "población" in r.json()["detail"].lower()

    def test_crs_ambiguo_exige_elegir(self, client, ingeniero_token, entorno):
        imp = _subir(client, "magna_3116_bogota_latin1.inp", ingeniero_token, entorno.sent)
        inf = imp["informe"]
        assert inf["archivo"]["codificacion"].startswith("ISO-8859-1")
        assert inf["coordenadas"]["estado"] == "ambiguo"
        assert "EPSG:3116" in [c["codigo"] for c in inf["coordenadas"]["candidatos"]]
        assert _confirmar(client, ingeniero_token, imp["id"]).status_code == 422
        r = _confirmar(client, ingeniero_token, imp["id"], crs="EPSG:3116")
        assert r.status_code == 202, r.text

    def test_modelo_bloqueante_no_se_confirma(self, client, ingeniero_token, entorno):
        imp = _subir(client, "bloqueante_sin_fuente.inp", ingeniero_token, entorno.sent)
        assert imp["informe"]["apto"] is False
        assert _confirmar(client, ingeniero_token, imp["id"]).status_code == 422
        assert entorno.sent == []

    def test_alta_completa_magna_sirgas_en_su_lugar(self, client, ingeniero_token, entorno, db):
        imp = _subir(client, "magna_9377_cerete.inp", ingeniero_token, entorno.sent)
        r = _confirmar(client, ingeniero_token, imp["id"], nombre="Cereté F25 prueba", es_demostracion=True)
        assert r.status_code == 202, r.text
        res = r.json()
        assert res["reemplazo"] is False and res["codigo_red"] == "cerete_f25_prueba"
        red = db.execute(
            text(
                "SELECT is_active AS activo, is_demo AS es_demostracion, source_crs AS crs_origen, population AS poblacion FROM networks WHERE id = :i"
            ),
            {"i": res["red_id"]},
        ).one()
        # Antes de cargar, la red NO está activa
        assert red == (False, True, "EPSG:9377", 30000)
        # F11: el modelo queda como versión activa en el repositorio de modelos
        from api.services.model_versions import ModelStore

        version = ModelStore(db).active_version(res["red_id"])
        assert version is not None and version.source == "importacion"
        assert (entorno.storage / version.object_key).is_file()
        [enviada] = entorno.sent
        assert enviada["nombre"] == network_registration.UPLOAD_TASK

        carga = _cargar(enviada)
        assert carga["import_stats"]["nodos"] == 14
        db.expire_all()
        assert db.execute(text("SELECT is_active AS activo FROM networks WHERE id = :i"), {"i": res["red_id"]}).scalar()
        # Nodo N1 en Cereté (lon -75.79, lat 8.88), reproyectado a WGS84
        lon, lat = db.execute(
            text("SELECT ST_X(geom), ST_Y(geom) FROM nodes WHERE network_id = :m AND id = 'N1'"),
            {"m": res["red_id"]},
        ).one()
        assert lon == pytest.approx(-75.7924, abs=1e-4) and lat == pytest.approx(8.8842, abs=1e-4)
        # Bitácora del alta
        assert db.execute(
            text("SELECT count(*) FROM access_logs WHERE action = 'red_importada' AND detail->>'red_id' = :r"),
            {"r": str(res["red_id"])},
        ).scalar()
        # Aparece en /redes con la marca de demostración
        listado = client.get("/api/v1/redes/", headers=_h(ingeniero_token)).json()
        [mia] = [m for m in listado if m["id"] == res["red_id"]]
        assert mia["es_demostracion"] is True

    def test_nombre_repetido_se_rechaza_y_codigo_repetido_lleva_sufijo(self, client, ingeniero_token, entorno):
        # F13 (D-F11-4): el nombre visible es único en la organización
        imp = _subir(client, "sin_coordenadas.inp", ingeniero_token, entorno.sent)
        r = _confirmar(client, ingeniero_token, imp["id"], nombre="Red F25 Duplicada", sin_mapa=True)
        assert r.status_code == 202, r.text
        primera = r.json()
        imp = _subir(client, "sin_coordenadas.inp", ingeniero_token, entorno.sent)
        r = _confirmar(client, ingeniero_token, imp["id"], nombre="  red f25 DUPLICADA ", sin_mapa=True)
        assert r.status_code == 409, r.text
        assert r.json()["red_id"] == primera["red_id"]
        # Otro nombre que da el mismo código interno: el código lleva sufijo
        r = _confirmar(client, ingeniero_token, imp["id"], nombre="Red F25 Duplicada!", sin_mapa=True)
        assert r.status_code == 202, r.text
        segunda = r.json()
        assert primera["codigo_red"] == "red_f25_duplicada"
        assert segunda["codigo_red"] == "red_f25_duplicada_2"
        assert primera["red_id"] != segunda["red_id"] and not segunda["reemplazo"]

    def test_reemplazo_solo_con_red_elegida_y_nombre_escrito(self, client, ingeniero_token, entorno, db):
        imp = _subir(client, "sin_coordenadas.inp", ingeniero_token, entorno.sent)
        primera = _confirmar(client, ingeniero_token, imp["id"], nombre="Red F25 Reemplazo", sin_mapa=True).json()
        imp2 = _subir(client, "magna_9377_cerete.inp", ingeniero_token, entorno.sent)
        mal = _confirmar(
            client,
            ingeniero_token,
            imp2["id"],
            nombre="Red F25 Reemplazo",
            red_existente_id=primera["red_id"],
            confirmacion_texto="red f25 reemplazo",
        )
        assert mal.status_code == 422
        bien = _confirmar(
            client,
            ingeniero_token,
            imp2["id"],
            nombre="Red F25 Reemplazo",
            red_existente_id=primera["red_id"],
            confirmacion_texto="Red F25 Reemplazo",
        )
        assert bien.status_code == 202, bien.text
        r = bien.json()
        assert r["reemplazo"] is True and r["red_id"] == primera["red_id"]
        # F11: el modelo anterior queda en el historial de versiones de la red
        from api.services.model_versions import ModelStore

        versiones = ModelStore(db).versions(primera["red_id"])
        assert [v.source for v in versiones] == ["reemplazo", "importacion"]
        assert versiones[0].parent_id == versiones[1].id

    def test_coordenadas_locales_con_puntos_de_control(self, client, ingeniero_token, entorno, db):
        imp = _subir(client, "coordenadas_locales.inp", ingeniero_token, entorno.sent)
        assert imp["informe"]["coordenadas"]["estado"] == "locales"
        assert _confirmar(client, ingeniero_token, imp["id"]).status_code == 422
        # N1 (100, 50) y N4 (250, 50) a 450 m reales: escala 3
        puntos = [
            {"nodo": "N1", "lon": -75.7924, "lat": 8.8842},
            {"nodo": "N4", "lon": -75.788288, "lat": 8.8842},
            {"nodo": "N9", "lon": -75.7924, "lat": 8.886913},
        ]
        r = _confirmar(client, ingeniero_token, imp["id"], puntos_control=puntos)
        assert r.status_code == 202, r.text
        geo = r.json()["georreferencia"]
        assert geo["metodo"] == "puntos_control"
        assert geo["escala"] == pytest.approx(3, rel=0.01)
        assert geo["rms_m"] < 5
        _cargar(entorno.sent[-1])
        lon, lat = db.execute(
            text("SELECT ST_X(geom), ST_Y(geom) FROM nodes WHERE network_id = :m AND id = 'N1'"),
            {"m": r.json()["red_id"]},
        ).one()
        assert lon == pytest.approx(-75.7924, abs=5e-5) and lat == pytest.approx(8.8842, abs=5e-5)

    def test_sin_coordenadas_se_importa_sin_mapa(self, client, ingeniero_token, entorno, db):
        imp = _subir(client, "sin_coordenadas.inp", ingeniero_token, entorno.sent)
        assert imp["informe"]["coordenadas"]["estado"] == "sin_coordenadas"
        r = _confirmar(client, ingeniero_token, imp["id"], poblacion=None, poblacion_desconocida=True, sin_mapa=True)
        assert r.status_code == 202, r.text
        carga = _cargar(entorno.sent[-1])
        assert carga["import_stats"]["nodos_sin_coordenadas"] == 14
        red_id = r.json()["red_id"]
        assert (
            db.execute(text("SELECT source_crs AS crs_origen FROM networks WHERE id = :i"), {"i": red_id}).scalar()
            == "SIN_COORDENADAS"
        )
        assert (
            db.execute(
                text("SELECT count(*) FROM nodes WHERE network_id = :m AND geom IS NULL"), {"m": red_id}
            ).scalar()
            == 14
        )
        # Se simuló: hay resultados horarios
        assert db.execute(text("SELECT count(*) FROM simulation_results WHERE network_id = :m"), {"m": red_id}).scalar()


class TestOtrosEndpoints:
    def test_sistemas_de_coordenadas(self, client, ingeniero_token):
        r = client.get(f"{URL}/sistemas-coordenadas", headers=_h(ingeniero_token))
        codigos = [s["codigo"] for s in r.json()]
        assert codigos[:2] == ["EPSG:4326", "EPSG:9377"]
        for c in ("EPSG:3114", "EPSG:3115", "EPSG:3116", "EPSG:3117", "EPSG:3118", "EPSG:6247", "EPSG:4686"):
            assert c in codigos

    def test_redes_existentes(self, client, ingeniero_token):
        r = client.get(f"{URL}/existentes", headers=_h(ingeniero_token))
        assert r.status_code == 200
        assert {"id", "codigo", "nombre", "nodos", "es_demostracion"} <= set(r.json()[0])

    def test_editar_red(self, client, ingeniero_token, entorno):
        imp = _subir(client, "sin_coordenadas.inp", ingeniero_token, entorno.sent)
        red = _confirmar(client, ingeniero_token, imp["id"], nombre="Red F25 Editar", sin_mapa=True).json()
        r = client.patch(
            f"{URL}/{red['red_id']}", json={"poblacion": 12345, "es_demostracion": True}, headers=_h(ingeniero_token)
        )
        assert r.status_code == 200, r.text
        assert r.json()["poblacion"] == 12345 and r.json()["es_demostracion"] is True
