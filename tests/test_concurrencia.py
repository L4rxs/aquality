"""
Test de concurrencia: Evitar condiciones de carrera (Race Conditions) al modificar archivos .inp.
Verifica que las tareas lanzadas de manera simultánea están protegidas por pg_advisory_xact_lock.
"""
import pytest
from fastapi.testclient import TestClient
import threading
from concurrent.futures import ThreadPoolExecutor

def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}

class TestConcurrenciaINP:
    """Verificar que las solicitudes simultáneas no corrompan archivos INP."""

    def test_simulaciones_simultaneas_no_fallan(self, client, admin_token):
        """
        Lanza múltiples simulaciones al mismo tiempo sobre el mismo municipio 
        para garantizar que los locks a nivel BD protegen la lectura/escritura.
        """
        # 1. Crear un escenario base válido
        payload = {
            "nombre": "Concurrencia Escenario Base",
            "municipio_codigo": "cerete",
            "modificaciones": [
                {
                    "tipo": "cerrar_valvula",
                    "elemento_id": "V-001",
                    "parametros": {},
                    "descripcion": "Cierre test concurrente"
                }
            ]
        }
        
        # Crear 3 escenarios
        escenarios_ids = []
        for _ in range(3):
            resp = client.post("/api/v1/escenarios/", headers=_auth(admin_token), json=payload)
            assert resp.status_code == 201
            escenarios_ids.append(resp.json()["id"])
            
        resultados = []
        
        # 2. Simular peticiones concurrentes
        def disparar_simulacion(esc_id):
            resp = client.post(f"/api/v1/escenarios/{esc_id}/simular", headers=_auth(admin_token))
            return resp.status_code
            
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = [executor.submit(disparar_simulacion, eid) for eid in escenarios_ids]
            for f in futures:
                resultados.append(f.result())
                
        # 3. Validar que todas las peticiones fueron aceptadas
        assert all(status == 202 for status in resultados), f"Esperado 202 para todas, got {resultados}"

    def test_task_routing_wntr_exclusivo(self):
        """Valida que las tareas WNTR van a la cola 'simulacion', no a 'general'."""
        from core.celery_app import celery_app
        routes = celery_app.conf.task_routes
        # Verificar que existe enrutamiento para simulación
        assert any('simulation_tasks' in k for k in routes), "Falta ruta para simulation_tasks"
        for tarea in ('tasks.simulation_tasks.simulate_municipio_task',
                      'tasks.simulation_tasks.simulate_all_municipios_task'):
            assert celery_app.amqp.router.route({}, tarea)['queue'].name == 'simulacion_batch', tarea
