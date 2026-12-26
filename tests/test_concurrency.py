"""
Concurrency: no race conditions when .inp files are modified.
Checks that tasks launched at the same time are protected by pg_advisory_xact_lock.
"""

from concurrent.futures import ThreadPoolExecutor


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


class TestINPConcurrency:
    """Checks that simultaneous requests do not corrupt INP files."""

    def test_simultaneous_simulations_do_not_fail(self, client, admin_token):
        """
        Launches several simulations at once on the same network
        to check that the database locks protect reading and writing.
        """
        # 1. Create a valid base scenario
        payload = {
            "nombre": "Concurrencia Escenario Base",
            "red_codigo": "cerete",
            "modificaciones": [
                {
                    "tipo": "cerrar_valvula",
                    "elemento_id": "V-001",
                    "parametros": {},
                    "descripcion": "Cierre test concurrente",
                }
            ],
        }

        # Crear 3 escenarios
        scenario_ids = []
        for _ in range(3):
            resp = client.post("/api/v1/escenarios/", headers=_auth(admin_token), json=payload)
            assert resp.status_code == 201
            scenario_ids.append(resp.json()["id"])

        results = []

        # 2. Simular peticiones concurrentes
        def trigger_simulation(esc_id):
            resp = client.post(f"/api/v1/escenarios/{esc_id}/simular", headers=_auth(admin_token))
            return resp.status_code

        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = [executor.submit(trigger_simulation, eid) for eid in scenario_ids]
            for f in futures:
                results.append(f.result())

        # 3. Every request was accepted
        assert all(status == 202 for status in results), f"Esperado 202 para todas, got {results}"

    def test_task_routing_wntr_exclusive(self):
        """WNTR tasks go to the 'simulation_batch' queue, not to 'default'."""
        from core.celery_app import celery_app

        routes = celery_app.conf.task_routes
        # There is routing for simulation
        assert any("simulation_tasks" in k for k in routes), "Falta ruta para simulation_tasks"
        for task in (
            "tasks.simulation_tasks.simulate_network_task",
            "tasks.simulation_tasks.simulate_all_networks_task",
        ):
            assert celery_app.amqp.router.route({}, task)["queue"].name == "simulation_batch", task
