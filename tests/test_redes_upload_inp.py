import os
import shutil
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from src.core.config import ROOT_DIR

def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}

@pytest.fixture
def inp_valido():
    return ("generico.inp", b"[TITLE]\nRed de prueba\n[JUNCTIONS]\n1 100 0\n[PIPES]\n1 1 2 100 100\n", "application/octet-stream")

@pytest.fixture
def inp_vacio():
    return ("vacio.inp", b"", "application/octet-stream")

@pytest.fixture
def inp_sin_secciones():
    return ("invalido.inp", b"[TITLE]\nRed sin tuberias", "application/octet-stream")

@pytest.fixture
def clean_test_network(db):
    # Setup / Teardown
    codigo_red = "red_de_lorica"
    target_dir = ROOT_DIR / 'epanet' / 'modelos' / codigo_red
    
    yield codigo_red
    
    # Teardown
    db.execute(text("DELETE FROM tareas_async WHERE tipo_tarea = 'upload_red'"))
    db.execute(text("DELETE FROM municipios WHERE codigo = :codigo"), {"codigo": codigo_red})
    db.commit()
    
    if target_dir.exists():
        shutil.rmtree(target_dir)

class TestRedesUploadInp:
    
    def test_upload_inp_rechaza_extension_no_inp(self, client, admin_token):
        resp = client.post(
            "/api/v1/redes/upload-inp",
            data={"nombre_red": "Red Invalida"},
            files={"file": ("archivo.txt", b"texto", "text/plain")},
            headers=_auth_header(admin_token)
        )
        assert resp.status_code == 400
        assert "extensión" in resp.json()["detail"]

    def test_upload_inp_rechaza_inp_vacio(self, client, admin_token, inp_vacio):
        resp = client.post(
            "/api/v1/redes/upload-inp",
            data={"nombre_red": "Red Vacia"},
            files={"file": inp_vacio},
            headers=_auth_header(admin_token)
        )
        assert resp.status_code == 400
        assert "vacío" in resp.json()["detail"]

    def test_upload_inp_rechaza_inp_sin_secciones_minimas(self, client, admin_token, inp_sin_secciones):
        resp = client.post(
            "/api/v1/redes/upload-inp",
            data={"nombre_red": "Red Sin Secciones"},
            files={"file": inp_sin_secciones},
            headers=_auth_header(admin_token)
        )
        assert resp.status_code == 400
        assert "mínimas" in resp.json()["detail"]

    def test_upload_inp_rechaza_codigo_con_path_traversal(self, client, admin_token, inp_valido):
        resp = client.post(
            "/api/v1/redes/upload-inp",
            data={"nombre_red": "Red Hack", "codigo_red": "../cerete"},
            files={"file": inp_valido},
            headers=_auth_header(admin_token)
        )
        assert resp.status_code == 400
        assert "inválidos para rutas" in resp.json()["detail"]

    def test_upload_inp_crea_carpeta_y_municipio_compatible(self, client, admin_token, inp_valido, clean_test_network, db, monkeypatch):
        # Mock celery send_task so it doesn't actually run in test
        import uuid
        class MockTask:
            def __init__(self):
                self.id = uuid.uuid4().hex
        monkeypatch.setattr("core.celery_app.celery_app.send_task", lambda *args, **kwargs: MockTask())
        
        codigo_red = clean_test_network
        resp = client.post(
            "/api/v1/redes/upload-inp",
            data={"nombre_red": "Red de Lorica"},
            files={"file": inp_valido},
            headers=_auth_header(admin_token)
        )
        
        assert resp.status_code == 202
        
        # Verificar que se creó la carpeta y el archivo
        target_dir = ROOT_DIR / 'epanet' / 'modelos' / codigo_red
        assert target_dir.exists()
        assert (target_dir / 'red_activa.inp').exists()
        
        # Verificar DB
        mun_row = db.execute(text("SELECT id, codigo, nombre FROM municipios WHERE codigo = :codigo"), {"codigo": codigo_red}).fetchone()
        assert mun_row is not None
        assert mun_row[1] == codigo_red
        assert mun_row[2] == "Red de Lorica"
        
        # Verify task async was inserted
        task_row = db.execute(text("SELECT id, estado FROM tareas_async WHERE referencia_id = :id"), {"id": mun_row[0]}).fetchone()
        assert task_row is not None

    def test_upload_inp_no_sobrescribe_red_existente_sin_confirmacion(self, client, admin_token, inp_valido, clean_test_network, db, monkeypatch):
        import uuid
        class MockTask:
            def __init__(self):
                self.id = uuid.uuid4().hex
        monkeypatch.setattr("core.celery_app.celery_app.send_task", lambda *args, **kwargs: MockTask())
        
        # Primera subida
        client.post(
            "/api/v1/redes/upload-inp",
            data={"nombre_red": "Red de Lorica"},
            files={"file": inp_valido},
            headers=_auth_header(admin_token)
        )
        
        # Segunda subida sin reemplazar=true
        resp = client.post(
            "/api/v1/redes/upload-inp",
            data={"nombre_red": "Red de Lorica"},
            files={"file": inp_valido},
            headers=_auth_header(admin_token)
        )
        assert resp.status_code == 409
        assert "Ya existe una red" in resp.json()["detail"]

    def test_upload_inp_reemplazar_crea_backup(self, client, admin_token, inp_valido, clean_test_network, db, monkeypatch):
        import uuid
        class MockTask:
            def __init__(self):
                self.id = uuid.uuid4().hex
        monkeypatch.setattr("core.celery_app.celery_app.send_task", lambda *args, **kwargs: MockTask())
        
        codigo_red = clean_test_network
        
        # Primera subida
        client.post(
            "/api/v1/redes/upload-inp",
            data={"nombre_red": "Red de Lorica"},
            files={"file": inp_valido},
            headers=_auth_header(admin_token)
        )
        
        # Segunda subida con reemplazar=true
        resp = client.post(
            "/api/v1/redes/upload-inp",
            data={"nombre_red": "Red de Lorica", "reemplazar": True},
            files={"file": inp_valido},
            headers=_auth_header(admin_token)
        )
        assert resp.status_code == 202
        
        target_dir = ROOT_DIR / 'epanet' / 'modelos' / codigo_red
        backup_dir = target_dir / 'backups'
        assert backup_dir.exists()
        backups = list(backup_dir.glob("red_activa_*.inp"))
        assert len(backups) == 1

    def test_upload_inp_lanza_importacion_y_simulacion(self, client, admin_token, inp_valido, clean_test_network, db, monkeypatch):
        import uuid
        # We test that Celery task parameters are correctly passed
        captured_kwargs = {}
        
        class MockTask:
            def __init__(self):
                self.id = uuid.uuid4().hex
            
        def mock_send_task(name, args=None, kwargs=None, **_opts):
            captured_kwargs.update(kwargs)
            captured_kwargs["task_name"] = name
            return MockTask()
            
        monkeypatch.setattr("core.celery_app.celery_app.send_task", mock_send_task)
        
        resp = client.post(
            "/api/v1/redes/upload-inp",
            data={"nombre_red": "Red de Lorica", "activar_ia": True},
            files={"file": inp_valido},
            headers=_auth_header(admin_token)
        )
        
        assert resp.status_code == 202
        assert captured_kwargs["task_name"] == "api.tasks.redes_tasks.run_red_upload_pipeline"
        assert captured_kwargs["municipio_codigo"] == clean_test_network
        assert captured_kwargs["activar_ia"] is True
