"""
Tests automatizados — Fase 7: Telemetría IoT/SCADA
Autor: BlueMetrics Agent [Fase 7C - Tests y Zero Regressions]
Fecha: 2026-05-14

Cobertura:
  - POST /api/v1/telemetria/ingesta (auth, batch, fuera_rango, array vacío)
  - GET /api/v1/telemetria/fusion/{nodo_id} (auth, estructura respuesta)
  - LecturaSchema (validador rangos físicos, tipo_sensor inválido)
  - Tareas Celery (import y estructura)
  - Zero Regressions Fases 1-6 (health, auth, red, calibración, balance, calidad, KPIs)

Ejecutar:
  docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/test_fase7.py -v --tb=short
"""
import pytest
from datetime import datetime, timezone


# =============================================================================
# FIXTURES (reutilizables, compatibles con conftest.py)
# =============================================================================

@pytest.fixture(scope="module")
def test_client():
    """TestClient del módulo (compatible ejecución local y Docker)."""
    from fastapi.testclient import TestClient
    from api.main import app
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture(scope="session")
def token_admin(client):
    """Fixture local actualizado a credenciales efímeras 7.5"""
    from api.core.database import SessionLocal
    from api.core.security import hash_password
    from sqlalchemy import text

    test_user = "test_admin_75"
    test_pass = "SecureTestPass75!"

    with SessionLocal() as db:
        rol_row = db.execute(text("SELECT id FROM roles WHERE nombre='admin' LIMIT 1")).fetchone()
        rol_id = rol_row[0] if rol_row else 1
        db.execute(text("""
            INSERT INTO usuarios (rol_id, username, email, nombre_completo, hashed_password, activo)
            VALUES (:rol_id, :user, :email, :nombre, :pwd, TRUE)
            ON CONFLICT (username) DO UPDATE SET hashed_password = EXCLUDED.hashed_password, activo = TRUE
        """), {"rol_id": rol_id, "user": test_user, "email": "test@admin.local", "nombre": "Test Admin 7.5", "pwd": hash_password(test_pass)})
        db.commit()

    resp = client.post("/api/v1/auth/login", data={"username": test_user, "password": test_pass})
    assert resp.status_code == 200, f"Login admin falló: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture(scope="module")
def auth(token_admin):
    """Headers de autorización para admin."""
    return {"Authorization": f"Bearer {token_admin}"}


# =============================================================================
# TESTS FASE 7A: INGESTA
# =============================================================================

class TestIngestaTelemetria:
    """Tests del endpoint POST /api/v1/telemetria/ingesta."""

    def test_ingesta_401_sin_token(self, test_client):
        """Sin token → 401 Unauthorized."""
        res = test_client.post("/api/v1/telemetria/ingesta", json=[])
        assert res.status_code == 401

    def test_ingesta_400_array_vacio(self, test_client, auth):
        """Array vacío → 400 Bad Request."""
        res = test_client.post(
            "/api/v1/telemetria/ingesta", json=[], headers=auth
        )
        assert res.status_code == 400

    def test_ingesta_200_lectura_valida(self, test_client, auth):
        """Lectura normal dentro de rango → 200, recibidos=1.

        Semana 1 (R3): los nodos deben existir en el gemelo; se usan nodos
        reales de Cereté (municipio_id=1) en vez de IDs ficticios.
        """
        body = [
            {
                "municipio_id": 1,
                "nodo_id": "BQ_20_DE_JULIO",
                "timestamp": "2026-01-01T00:00:00Z",
                "tipo_sensor": "presion",
                "valor": 25.5,
            }
        ]
        res = test_client.post(
            "/api/v1/telemetria/ingesta", json=body, headers=auth
        )
        assert res.status_code == 200
        data = res.json()
        assert data["recibidos"] == 1
        assert "errores" in data
        assert "timestamp" in data

    def test_ingesta_200_batch_multiple(self, test_client, auth):
        """Batch de 3 lecturas → recibidos=3."""
        body = [
            {
                "municipio_id": 1,
                "nodo_id": "BQ_20_DE_JULIO",
                "timestamp": "2026-01-01T01:00:00Z",
                "tipo_sensor": "presion",
                "valor": 30.0,
            },
            {
                "municipio_id": 1,
                "nodo_id": "BQ_BELLA_VISTA",
                "timestamp": "2026-01-01T01:00:00Z",
                "tipo_sensor": "caudal",
                "valor": 10.5,
            },
            {
                "municipio_id": 1,
                "nodo_id": "BQ_EL_PROGRESO_1",
                "timestamp": "2026-01-01T01:00:00Z",
                "tipo_sensor": "cloro",
                "valor": 1.2,
            },
        ]
        res = test_client.post(
            "/api/v1/telemetria/ingesta", json=body, headers=auth
        )
        assert res.status_code == 200
        assert res.json()["recibidos"] == 3

    def test_ingesta_200_fuera_rango_no_rechaza(self, test_client, auth):
        """
        Valor fuera de rango (presión 999 mca) → 200.
        NUNCA rechaza el batch; marca calidad_dato='fuera_rango' y persiste.
        """
        body = [
            {
                "municipio_id": 1,
                "nodo_id": "BQ_20_DE_JULIO",
                "timestamp": "2026-01-01T02:00:00Z",
                "tipo_sensor": "presion",
                "valor": 999.0,
            }
        ]
        res = test_client.post(
            "/api/v1/telemetria/ingesta", json=body, headers=auth
        )
        assert res.status_code == 200
        assert res.json()["recibidos"] == 1

    def test_ingesta_422_tipo_sensor_invalido(self, test_client, auth):
        """tipo_sensor no válido → 422 Validation Error."""
        body = [
            {
                "municipio_id": 1,
                "nodo_id": "BQ_20_DE_JULIO",
                "timestamp": "2026-01-01T03:00:00Z",
                "tipo_sensor": "temperatura",
                "valor": 20.0,
            }
        ]
        res = test_client.post(
            "/api/v1/telemetria/ingesta", json=body, headers=auth
        )
        assert res.status_code == 422


# =============================================================================
# TESTS FASE 7A: SCHEMA VALIDATION (Unit tests sin BD)
# =============================================================================

class TestLecturaSchema:
    """Tests unitarios del schema Pydantic LecturaSchema."""

    def test_lectura_valida(self):
        """Lectura con todos los campos correctos."""
        from api.routers.telemetria import LecturaSchema
        lectura = LecturaSchema(
            municipio_id=1,
            nodo_id="J-1",
            timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
            tipo_sensor="presion",
            valor=25.0,
        )
        assert lectura.calidad_dato == "valido"
        assert lectura.valor == 25.0

    def test_lectura_fuera_rango_marca_calidad(self):
        """Presión > 120 → calidad_dato cambia a 'fuera_rango'."""
        from api.routers.telemetria import LecturaSchema
        lectura = LecturaSchema(
            municipio_id=1,
            nodo_id="J-1",
            timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
            tipo_sensor="presion",
            valor=150.0,
        )
        assert lectura.calidad_dato == "fuera_rango"

    def test_lectura_cloro_valido(self):
        """Cloro 2.5 mg/L (dentro de 0-5) → calidad 'valido'."""
        from api.routers.telemetria import LecturaSchema
        lectura = LecturaSchema(
            municipio_id=1,
            nodo_id="J-1",
            timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
            tipo_sensor="cloro",
            valor=2.5,
        )
        assert lectura.calidad_dato == "valido"

    def test_lectura_cloro_fuera_rango(self):
        """Cloro 7.0 mg/L (fuera de 0-5) → 'fuera_rango'."""
        from api.routers.telemetria import LecturaSchema
        lectura = LecturaSchema(
            municipio_id=1,
            nodo_id="J-1",
            timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
            tipo_sensor="cloro",
            valor=7.0,
        )
        assert lectura.calidad_dato == "fuera_rango"

    def test_lectura_caudal_negativo_fuera_rango(self):
        """Caudal negativo → 'fuera_rango'."""
        from api.routers.telemetria import LecturaSchema
        lectura = LecturaSchema(
            municipio_id=1,
            nodo_id="J-1",
            timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
            tipo_sensor="caudal",
            valor=-5.0,
        )
        assert lectura.calidad_dato == "fuera_rango"

    def test_tipo_sensor_invalido_raises(self):
        """tipo_sensor no reconocido → ValidationError."""
        from api.routers.telemetria import LecturaSchema
        with pytest.raises(Exception):
            LecturaSchema(
                municipio_id=1,
                nodo_id="J-1",
                timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
                tipo_sensor="ph",
                valor=7.0,
            )


# =============================================================================
# TESTS FASE 7B: FUSION ENDPOINT
# =============================================================================

class TestFusionEndpoint:
    """Tests del endpoint GET /api/v1/telemetria/fusion/{nodo_id}."""

    def test_fusion_401_sin_token(self, test_client):
        """Sin token → 401."""
        res = test_client.get("/api/v1/telemetria/fusion/J-1?municipio_id=1")
        assert res.status_code == 401

    def test_fusion_200_estructura(self, test_client, auth):
        """Con token válido → 200 con campo 'datos'."""
        res = test_client.get(
            "/api/v1/telemetria/fusion/J-1?municipio_id=1", headers=auth
        )
        assert res.status_code == 200
        data = res.json()
        assert "datos" in data
        assert isinstance(data["datos"], list)

    def test_fusion_422_sin_municipio_id(self, test_client, auth):
        """Sin query param municipio_id → 422."""
        res = test_client.get(
            "/api/v1/telemetria/fusion/J-1", headers=auth
        )
        assert res.status_code == 422


# =============================================================================
# TESTS FASE 7B: TAREAS CELERY (import y estructura)
# =============================================================================

class TestTareasCelery:
    """Verifica que las tareas Celery se importan correctamente."""

    def test_import_agregar_fusionar(self):
        """La tarea de agregación/fusión es importable."""
        from api.tasks.telemetry_tasks import agregar_fusionar_telemetria
        assert callable(agregar_fusionar_telemetria)

    def test_import_limpiar_raw(self):
        """La tarea de limpieza es importable."""
        from api.tasks.telemetry_tasks import limpiar_telemetria_raw
        assert callable(limpiar_telemetria_raw)

    def test_tarea_tiene_queue_general(self):
        """Las tareas van a la cola 'general', no 'simulacion' (F3: según task_routes)."""
        from core.celery_app import celery_app
        for nombre in ("api.tasks.telemetry_tasks.agregar_fusionar_telemetria",
                       "api.tasks.telemetry_tasks.limpiar_telemetria_raw"):
            assert celery_app.amqp.router.route({}, nombre)["queue"].name == "general", nombre


# =============================================================================
# ZERO REGRESSIONS: FASES 1-6
# =============================================================================

class TestZeroRegressions:
    """
    Verificar que Fase 7 NO rompe ninguna funcionalidad existente.
    Cada test valida un endpoint clave de fases anteriores.
    """

    def test_zr_health(self, test_client):
        """[F0] /health sigue respondiendo."""
        res = test_client.get("/health")
        assert res.status_code == 200
        assert res.json()["status"] == "healthy"

    def test_zr_auth_login(self, test_client):
        """[F2] Login sigue funcionando."""
        login_data = {"username": "test_admin_75", "password": "SecureTestPass75!"}
        res = test_client.post("/api/v1/auth/login", data=login_data)
        assert res.status_code == 200, f"Login falló: {res.text}"
        assert "access_token" in res.json()

    def test_zr_red_nodos(self, test_client, auth):
        """[F2] Endpoint de red GeoJSON sigue respondiendo."""
        res = test_client.get("/api/v1/red/nodos", headers=auth)
        assert res.status_code == 200

    def test_zr_calibracion_historial(self, test_client, auth):
        """[F3] Historial de calibración sigue respondiendo."""
        res = test_client.get("/api/v1/calibracion/historial", headers=auth)
        assert res.status_code == 200

    def test_zr_kpis_prediccion(self, test_client, auth):
        """[F5] Endpoint de predicción IA sigue respondiendo."""
        res = test_client.get(
            "/api/v1/kpis/prediccion_demanda?nodos=J-1", headers=auth
        )
        # 200 si hay modelo, 404 si no existe modelo/nodo
        assert res.status_code in (200, 404)

    def test_zr_balance_ianc(self, test_client, auth):
        """[F6A] Balance hídrico sigue respondiendo."""
        res = test_client.get("/api/v1/balance/ianc", headers=auth)
        assert res.status_code == 200

    def test_zr_calidad_cloro(self, test_client, auth):
        """[F6B] Calidad de agua sigue respondiendo."""
        res = test_client.get(
            "/api/v1/calidad/cloro?municipio=cerete", headers=auth
        )
        assert res.status_code == 200

    def test_zr_reportes_historial(self, test_client, auth):
        """[F6C] Reportes sigue respondiendo."""
        res = test_client.get("/api/v1/reportes/historial", headers=auth)
        assert res.status_code == 200
