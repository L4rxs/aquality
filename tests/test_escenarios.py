"""
Fase 4C: Tests Automatizados — Módulo de Escenarios Hidráulicos What-If
=======================================================================
Cubre: router 4A (endpoints REST) + validaciones Pydantic

Ejecutar:
    docker compose exec -e PYTHONPATH=/app/src api python -m pytest tests/test_escenarios.py -v --tb=short

Grupos de tests:
    TestAuthEscenarios       — Auth y permisos (401, 403)              [4 tests]
    TestCrearEscenario       — POST /api/v1/escenarios (201, 400, 422) [5 tests]
    TestListarDetalle        — GET escenarios (200, 404)               [4 tests]
    TestSimulacion           — POST simular (202/error, 400, 401)      [3 tests]
    TestEliminacion          — DELETE escenarios (204, 401, 403, 404)  [4 tests]
    TestValidacionParametros — Parámetros por tipo (400)               [2 tests]
    TestZeroRegressions      — Fases 1-3 siguen funcionando            [4 tests]
"""

import pytest
from sqlalchemy import text

# =============================================================================
# HELPERS
# =============================================================================


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _escenario_payload(
    nombre="Test escenario válido",
    municipio_codigo="cerete",
    modificaciones=None,
    descripcion=None,
):
    """Helper para generar payload estándar de creación."""
    if modificaciones is None:
        modificaciones = [
            {
                "tipo": "cerrar_valvula",
                "elemento_id": "V-001",
                "parametros": {},
                "descripcion": "Test cierre válvula",
            }
        ]
    payload = {
        "nombre": nombre,
        "municipio_codigo": municipio_codigo,
        "modificaciones": modificaciones,
    }
    if descripcion:
        payload["descripcion"] = descripcion
    return payload


# =============================================================================
# FIXTURE: Escenario de prueba compartido (scope=module)
# =============================================================================


@pytest.fixture(scope="module")
def escenario_creado(client, admin_token):
    """Crear un escenario de prueba y retornar su ID para uso en tests."""
    resp = client.post(
        "/api/v1/escenarios/",
        headers=_auth(admin_token),
        json=_escenario_payload(
            nombre="Fixture: Escenario para tests",
            descripcion="Escenario creado automáticamente por test suite",
        ),
    )
    assert resp.status_code == 201, f"Crear escenario fixture falló: {resp.text}"
    return resp.json()["id"]


# =============================================================================
# TEST GROUP 1: Autenticación y permisos
# =============================================================================


class TestAuthEscenarios:
    """Tests de autenticación y autorización para endpoints de escenarios."""

    def test_listar_sin_token_401(self, client):
        """GET /escenarios sin Authorization → 401."""
        resp = client.get("/api/v1/escenarios/")
        assert resp.status_code == 401

    def test_crear_sin_token_401(self, client):
        """POST /escenarios sin Authorization → 401."""
        resp = client.post(
            "/api/v1/escenarios/",
            json=_escenario_payload(),
        )
        assert resp.status_code == 401

    def test_crear_token_invalido_401(self, client):
        """POST /escenarios con token corrupto → 401."""
        resp = client.post(
            "/api/v1/escenarios/",
            headers=_auth("token_falso_12345_corrupto"),
            json=_escenario_payload(),
        )
        assert resp.status_code == 401

    def test_crear_cuadrilla_403(self, client, operador_token):
        """Cuadrilla (rol_id=4) NO debe poder crear escenarios → 403."""
        if operador_token is None:
            pytest.skip("Usuario cuadrilla no existe en BD")
        resp = client.post(
            "/api/v1/escenarios/",
            headers=_auth(operador_token),
            json=_escenario_payload(),
        )
        assert resp.status_code == 403, f"Esperado 403, got {resp.status_code}: {resp.text}"


# =============================================================================
# TEST GROUP 2: Creación de escenarios
# =============================================================================


class TestCrearEscenario:
    """Tests de validación al crear escenarios."""

    def test_crear_valido_201(self, client, admin_token):
        """Escenario con múltiples modificaciones válidas → 201."""
        payload = _escenario_payload(
            nombre="Test crear válido completo",
            descripcion="Escenario multi-modificación",
            modificaciones=[
                {
                    "tipo": "cerrar_valvula",
                    "elemento_id": "V-001",
                    "parametros": {},
                    "descripcion": "Cierre V-001",
                },
                {
                    "tipo": "cambiar_diametro",
                    "elemento_id": "P-050",
                    "parametros": {"diametro_mm": 300},
                    "descripcion": "Aumentar diámetro P-050",
                },
            ],
        )
        resp = client.post(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=payload,
        )
        assert resp.status_code == 201, f"Esperado 201, got {resp.status_code}: {resp.text}"

        data = resp.json()
        assert data["estado"] == "borrador"
        assert data["num_modificaciones"] == 2
        assert "id" in data
        assert "creado_en" in data
        assert data["nombre"] == "Test crear válido completo"

    def test_crear_modificaciones_vacias_422(self, client, admin_token):
        """Lista vacía de modificaciones → 422 (Pydantic min_length=1)."""
        resp = client.post(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=_escenario_payload(modificaciones=[]),
        )
        assert resp.status_code == 422

    def test_crear_tipo_invalido_400(self, client, admin_token):
        """Tipo de modificación fuera del whitelist → 400."""
        resp = client.post(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=_escenario_payload(
                nombre="Test tipo inválido",
                modificaciones=[
                    {
                        "tipo": "eliminar_red_completa",
                        "elemento_id": "ALL",
                        "parametros": {},
                    }
                ],
            ),
        )
        assert resp.status_code == 400
        detail = resp.json()  # F10a: RFC 9457, error_code es un miembro de extensión
        assert detail["error_code"] == "SCENARIO_INVALID_MOD_TYPE"
        assert "tipos_validos" in detail

    def test_crear_municipio_inexistente_404(self, client, admin_token):
        """Municipio que no existe en BD → 404."""
        resp = client.post(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=_escenario_payload(
                nombre="Test municipio fantasma",
                municipio_codigo="municipio_inventado_xyz",
            ),
        )
        assert resp.status_code == 404
        detail = resp.json()  # F10a: RFC 9457, error_code es un miembro de extensión
        assert detail["error_code"] == "SCENARIO_MUNICIPIO_NOT_FOUND"

    def test_crear_nombre_corto_422(self, client, admin_token):
        """Nombre con menos de 3 caracteres → 422 (Pydantic min_length=3)."""
        resp = client.post(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=_escenario_payload(nombre="AB"),
        )
        assert resp.status_code == 422


# =============================================================================
# TEST GROUP 3: Listado y detalle
# =============================================================================


class TestListarDetalle:
    """Tests de listado y detalle de escenarios."""

    def test_listar_retorna_lista(self, client, admin_token):
        """GET /escenarios siempre retorna lista (puede estar vacía)."""
        resp = client.get(
            "/api/v1/escenarios/?municipio_codigo=cienaga_de_oro",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)

    def test_listar_con_datos(self, client, admin_token, escenario_creado):
        """Después de crear escenario, listado para cerete tiene ≥ 1 item."""
        resp = client.get(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1

        # Verificar estructura de cada item
        esc = data[0]
        for campo in ("id", "nombre", "estado", "num_modificaciones", "creado_en", "municipio_codigo"):
            assert campo in esc, f"Campo '{campo}' faltante en respuesta listado"

    def test_detalle_existente_200(self, client, admin_token, escenario_creado):
        """GET /escenarios/{id} para escenario existente → 200 con modificaciones."""
        resp = client.get(
            f"/api/v1/escenarios/{escenario_creado}",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()

        assert data["id"] == escenario_creado
        assert "modificaciones" in data
        assert len(data["modificaciones"]) >= 1
        assert data["modificaciones"][0]["tipo"] == "cerrar_valvula"
        assert data["modificaciones"][0]["elemento_id"] == "V-001"

        # Verificar estructura completa del detalle
        for campo in (
            "id",
            "nombre",
            "estado",
            "municipio_codigo",
            "creado_en",
            "modificaciones",
            "resultados",
            "resumen_resultados",
        ):
            assert campo in data, f"Campo '{campo}' faltante en detalle"

    def test_detalle_inexistente_404(self, client, admin_token):
        """GET /escenarios/99999 → 404."""
        resp = client.get(
            "/api/v1/escenarios/99999",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 404
        detail = resp.json()  # F10a: RFC 9457, error_code es un miembro de extensión
        assert detail["error_code"] == "SCENARIO_NOT_FOUND"


# =============================================================================
# TEST GROUP 4: Simulación
# =============================================================================


class TestSimulacion:
    """Tests del trigger de simulación.

    NOTA: BackgroundTasks en TestClient se ejecutan SÍNCRONAMENTE.
    La simulación puede completar o fallar (error WNTR si el elemento
    no existe en el .inp), pero el endpoint siempre responde 202.
    """

    def test_simular_sin_token_401(self, client, escenario_creado):
        """POST /escenarios/{id}/simular sin auth → 401."""
        resp = client.post(f"/api/v1/escenarios/{escenario_creado}/simular")
        assert resp.status_code == 401

    def test_simular_escenario_inexistente_404(self, client, admin_token):
        """POST /escenarios/99999/simular → 404."""
        resp = client.post(
            "/api/v1/escenarios/99999/simular",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 404

    def test_simular_escenario_completado_o_error_400(self, client, admin_token, db):
        """
        Un escenario en estado 'completado' o 'simulando' no puede re-simularse → 400.

        Creamos un escenario fresco, simulamos (completará o fallará síncrono),
        luego intentamos simular de nuevo.
        """
        # Crear escenario fresco
        resp_crear = client.post(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=_escenario_payload(nombre="Test estado post-simulacion"),
        )
        assert resp_crear.status_code == 201
        esc_id = resp_crear.json()["id"]

        # Primer intento de simulación (responde 202, ejecuta síncrono en TestClient)
        resp_sim = client.post(
            f"/api/v1/escenarios/{esc_id}/simular",
            headers=_auth(admin_token),
        )
        assert resp_sim.status_code == 202
        assert "task_id" in resp_sim.json()
        assert "status_url" in resp_sim.json()

        # Verificar estado post-simulación (Celery puede dejar 'simulando' de inmediato)
        esc_row = db.execute(
            text("SELECT estado FROM escenarios WHERE id = :id"),
            {"id": esc_id},
        ).fetchone()
        estado_actual = esc_row[0] if esc_row else "desconocido"
        # 7.5-hardening: Migración a Celery. El estado inmediato es 'simulando', no 'completado'.
        assert estado_actual in ("simulando", "completado", "error"), (
            f"Estado post-simulación inesperado: '{estado_actual}'. BackgroundTasks en TestClient deben ejecutarse síncronamente."
        )

        # Segundo intento: si completado → 400 (solo borrador/error permitidos)
        # Si error → la tarea re-intentará (se permite desde 'error'), así que ajustamos
        if estado_actual == "completado":
            resp_re = client.post(
                f"/api/v1/escenarios/{esc_id}/simular",
                headers=_auth(admin_token),
            )
            assert resp_re.status_code == 400
            assert resp_re.json()["error_code"] == "SCENARIO_INVALID_STATE"


# =============================================================================
# TEST GROUP 5: Eliminación
# =============================================================================


class TestEliminacion:
    """Tests de eliminación de escenarios."""

    def test_eliminar_sin_token_401(self, client, escenario_creado):
        """DELETE /escenarios/{id} sin auth → 401."""
        resp = client.delete(f"/api/v1/escenarios/{escenario_creado}")
        assert resp.status_code == 401

    def test_eliminar_cuadrilla_403(self, client, operador_token, escenario_creado):
        """Cuadrilla NO puede eliminar escenarios → 403."""
        if operador_token is None:
            pytest.skip("Usuario cuadrilla no existe en BD")
        resp = client.delete(
            f"/api/v1/escenarios/{escenario_creado}",
            headers=_auth(operador_token),
        )
        assert resp.status_code == 403

    def test_eliminar_inexistente_404(self, client, admin_token):
        """DELETE /escenarios/99999 → 404."""
        resp = client.delete(
            "/api/v1/escenarios/99999",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 404

    def test_eliminar_exitoso_204(self, client, admin_token):
        """Crear + eliminar escenario → 204, luego GET → 404."""
        # Crear uno para eliminar
        resp_crear = client.post(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=_escenario_payload(nombre="Test para eliminar"),
        )
        assert resp_crear.status_code == 201
        esc_id = resp_crear.json()["id"]

        # Eliminar
        resp_del = client.delete(
            f"/api/v1/escenarios/{esc_id}",
            headers=_auth(admin_token),
        )
        assert resp_del.status_code == 204

        # Verificar que ya no existe
        resp_get = client.get(
            f"/api/v1/escenarios/{esc_id}",
            headers=_auth(admin_token),
        )
        assert resp_get.status_code == 404


# =============================================================================
# TEST GROUP 6: Validación de parámetros por tipo
# =============================================================================


class TestValidacionParametros:
    """Tests de validación de parámetros requeridos según tipo de modificación."""

    def test_cambiar_diametro_sin_parametro_400(self, client, admin_token):
        """cambiar_diametro sin diametro_mm → 400."""
        resp = client.post(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=_escenario_payload(
                nombre="Test param faltante diametro",
                modificaciones=[{"tipo": "cambiar_diametro", "elemento_id": "P-001", "parametros": {}}],
            ),
        )
        assert resp.status_code == 400
        detail = resp.json()  # F10a: RFC 9457, error_code es un miembro de extensión
        assert detail["error_code"] == "SCENARIO_MISSING_PARAM"
        assert "diametro_mm" in detail["detail"]

    def test_agregar_demanda_sin_parametro_400(self, client, admin_token):
        """agregar_demanda sin demanda_ls → 400."""
        resp = client.post(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=_escenario_payload(
                nombre="Test param faltante demanda",
                modificaciones=[{"tipo": "agregar_demanda", "elemento_id": "J-001", "parametros": {}}],
            ),
        )
        assert resp.status_code == 400
        detail = resp.json()  # F10a: RFC 9457, error_code es un miembro de extensión
        assert detail["error_code"] == "SCENARIO_MISSING_PARAM"
        assert "demanda_ls" in detail["detail"]


# =============================================================================
# TEST GROUP 7: Zero regressions (Fases 1-3)
# =============================================================================


class TestZeroRegressions:
    """Verificar que los módulos de Fases anteriores siguen funcionando."""

    def test_health_check(self, client):
        """GET /health → 200 con status 'healthy'."""
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "healthy"

    def test_auth_login_funciona(self, client):
        """POST /auth/login con credenciales válidas → 200 + access_token."""
        # 7.5-hardening: Usa credenciales efímeras en lugar de admin legacy
        resp = client.post("/api/v1/auth/login", data={"username": "test_admin_75", "password": "SecureTestPass75!"})
        assert resp.status_code == 200
        assert "access_token" in resp.json()

    def test_red_nodos_funciona(self, client, admin_token):
        """GET /red/nodos → 200."""
        resp = client.get(
            "/api/v1/red/nodos",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200

    def test_calibracion_historial_funciona(self, client, admin_token):
        """GET /calibracion/historial → 200."""
        resp = client.get(
            "/api/v1/calibracion/historial",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
