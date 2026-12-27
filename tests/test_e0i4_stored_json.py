# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0i4: stored JSON keeps its Spanish keys and the API answers in English, translated in one place."""

import json

import pytest
from sqlalchemy import text

from api.core import stored_json
from api.core.database import SessionLocal
from api.core.stored_json import DATA_KEYED, to_api, to_stored
from api.services import simulations


class TestToApi:
    def test_old_row_is_translated_at_any_depth(self) -> None:
        old = {"resumen": {"nodos": 3, "peores": [{"nodo_id": "N1", "presion_mca": 4.2}]}, "estado": "completado"}
        assert to_api(old) == {
            "summary": {"nodes": 3, "worst": [{"node_id": "N1", "pressure_mwc": 4.2}]},
            "status": "completado",
        }

    def test_new_row_with_english_keys_does_not_change(self) -> None:
        new = {"summary": {"nodes": 3, "worst": [{"node_id": "N1"}]}, "status": "completado"}
        assert to_api(new) == new

    def test_every_key_is_idempotent(self) -> None:
        every = dict.fromkeys(stored_json._API_KEYS, 1)
        once = to_api(every)
        assert to_api(once) == once

    @pytest.mark.parametrize("key", sorted(DATA_KEYED))
    def test_values_used_as_keys_are_kept(self, key: str) -> None:
        """A status, a rule code or a sector that is the key of a count is data, not a name."""
        answer = to_api({key: {"advertencia": 2, "nodos": 1}})
        assert next(iter(answer.values())) == {"advertencia": 2, "nodos": 1}

    def test_the_stored_document_is_not_modified(self) -> None:
        stored = {"nodos": [{"tipo": "tanque"}], "huella": "ab"}
        before = json.dumps(stored)
        to_api(stored)
        assert json.dumps(stored) == before

    def test_empty_values_and_lists_pass_as_they_are(self) -> None:
        assert to_api(None) is None
        assert to_api([]) == []
        assert to_api([None, 0, "nodos"]) == [None, 0, "nodos"]


class TestToStored:
    def test_scenario_parameters_go_back_to_the_stored_keys(self) -> None:
        body = {"factor": 1.2, "population": 900}
        assert to_stored(body) == {"factor": 1.2, "poblacion": 900}

    def test_old_keys_are_kept(self) -> None:
        assert to_stored({"poblacion": 900}) == {"poblacion": 900}


def test_simulation_history_translates_its_stored_parameters() -> None:
    """The parameters of a simulation stored before E0i4 (Spanish keys) go out in English; the row does not change."""
    with SessionLocal() as db:
        network_id = db.execute(text("SELECT id FROM networks ORDER BY id LIMIT 1")).scalar()
        stored = {"engine": "WNTR", "escritura": "ventana_completa", "horas_escritas": 24, "modelo_sha256": "ab"}
        sim_id = db.execute(
            text("""
                INSERT INTO simulations (network_id, timestamp, parameters)
                VALUES (:r, NOW() + INTERVAL '1 day', CAST(:p AS JSONB)) RETURNING id
            """),
            {"r": network_id, "p": json.dumps(stored)},
        ).scalar()
        latest = simulations.list_latest(db, network_id, 1)[0]
        assert latest["id"] == sim_id
        assert latest["parameters"] == {
            "engine": "WNTR",
            "write_mode": "ventana_completa",
            "hours_written": 24,
            "model_sha256": "ab",
        }
        row = db.execute(text("SELECT parameters FROM simulations WHERE id = :i"), {"i": sim_id}).scalar()
        assert row == stored
        db.rollback()


def test_the_detail_of_a_restore_goes_out_in_english() -> None:
    """E0a: the rows of a restore stay in the access log, and /auth/access-logs shows them."""
    counts = {"tareas_async": 2, "auditoria_corridas": 1, "calibraciones": 0, "escenarios": 0}
    assert to_api({"respaldo": "aquality_x", "cerradas": counts}) == {
        "backup": "aquality_x",
        "closed": {"async_tasks": 2, "audit_runs": 1, "calibrations": 0, "scenarios": 0},
    }
    detail = {
        "respaldo": "aquality_x",
        "fecha_respaldo": None,
        "ultimo_id_antes": {"auditoria_corridas": 7, "reportes_generados": 3},
        "secuencias_avanzadas": {"public.audit_runs_id_seq": 7},
    }
    assert to_api(detail) == {
        "backup": "aquality_x",
        "backup_date": None,
        "last_id_before": {"audit_runs": 7, "generated_reports": 3},
        "advanced_sequences": {"public.audit_runs_id_seq": 7},
    }
