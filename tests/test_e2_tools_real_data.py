# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E2a: the tools against data produced by the product itself (never a hand-written shape).

Each test reproduces a defect found when reviewing the catalogue: a tool that ignored the networks of a
limited user, summaries that read keys nobody stores, results of an earlier model and texts that leaked.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text

from api.core import rls
from api.core.database import system_session, task_session
from api.services import agent_ledger, field_measurements, network_registration
from api.services.model_versions import ModelStore
from api.services.tools import compare_field_data, registry, suspicious_values
from api.services.tools.base import ToolError
from core import tracked_task
from tests.owner_db import owner_session
from tests.test_e2_tool_contracts import ALL_SCOPES, _cleanup_org, _poll_until_done, _seed_org_and_user

ROOT = Path(__file__).resolve().parent.parent
MODEL = (ROOT / "epanet/modelos/cerete/red_activa.inp").read_bytes()
PIPE = "P_MATRIZ_01"


class Org:
    """Organization with one user and helpers to call the tools as that user."""

    def __init__(self, organization_id: int, user_id: int) -> None:
        self.id, self.user_id = organization_id, user_id

    def call(self, tool: str, **args: Any) -> Any:
        return registry.invoke(tool, args, organization_id=self.id, granted_scopes=ALL_SCOPES, user_id=self.user_id)

    def network(self, *, demo: bool = False) -> int:
        code = f"e2r_{uuid.uuid4().hex[:10]}"
        with owner_session() as db:
            found = db.execute(
                text(
                    "INSERT INTO networks (code, name, is_active, is_demo, organization_id) "
                    "VALUES (:c, :c, true, :d, :o) RETURNING id"
                ),
                {"c": code, "d": demo, "o": self.id},
            ).scalar_one()
            db.execute(
                text(
                    "INSERT INTO nodes (network_id, id, type, elevation, is_active) "
                    "VALUES (:r, 'N1', 'junction', 10, true), (:r, 'N2', 'junction', 10, true)"
                ),
                {"r": found},
            )
            db.execute(
                text(
                    "INSERT INTO pipes (network_id, id, start_node, end_node, length_m, diameter_mm, roughness, type, "
                    "is_active) VALUES (:r, :p, 'N1', 'N2', 100, 100, 130, 'pipe', true)"
                ),
                {"r": found, "p": PIPE},
            )
            db.commit()
        return int(found)

    def promote(self, network_id: int, content: bytes = MODEL) -> int:
        with rls.context(rls.for_organization(self.id)), owner_session() as db:
            version = ModelStore(db).promote(network_id, content, source="importacion", approved_by=self.user_id)
            db.commit()
        return version.id

    def done(self, launched: Any) -> Any:
        return _poll_until_done(launched.task_id, self.id, self.user_id)


@pytest.fixture
def org() -> Iterator[Org]:
    with owner_session() as db:
        ids = _seed_org_and_user(db, f"real_{uuid.uuid4().hex[:8]}")
        db.commit()
    try:
        yield Org(*ids)
    finally:
        with owner_session() as db:
            db.execute(text("DELETE FROM user_networks WHERE user_id = :u"), {"u": ids[1]})
            _cleanup_org(db, ids[0])
            db.commit()


def _stored(task_id: str) -> dict[str, Any]:
    with system_session() as db:
        return db.execute(text("SELECT result FROM async_tasks WHERE id = :i"), {"i": task_id}).scalar_one()


# ─── Networks of the user ───────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("tool", "extra"),
    [
        ("compare_field_data", {}),
        ("telemetry_series", {}),
        ("compute_ipuf_balance", {}),
        ("suggest_field_visits", {}),
        ("simulate_network", {}),
        ("compute_confidence_band", {}),
        ("analyze_shutdown", {"pipe_id": PIPE}),
    ],
)
def test_a_user_limited_to_a_network_does_not_reach_another_one(org: Org, tool: str, extra: dict[str, Any]):
    own, other = org.network(), org.network()
    org.promote(other)
    with owner_session() as db:
        db.execute(
            text("INSERT INTO user_networks (user_id, network_id) VALUES (:u, :n)"), {"u": org.user_id, "n": own}
        )
        db.commit()
    with pytest.raises(ToolError) as exc:
        org.call(tool, network_id=other, **extra)
    assert exc.value.code == "not_found"
    assert org.call("compare_field_data", network_id=own).network_id == own


def test_a_limited_user_does_not_read_the_tasks_of_another_network(org: Org):
    own, other = org.network(), org.network()
    task_id = str(uuid.uuid4())
    with owner_session() as db:
        db.execute(
            text("INSERT INTO user_networks (user_id, network_id) VALUES (:u, :n)"), {"u": org.user_id, "n": own}
        )
        db.execute(
            text(
                "INSERT INTO async_tasks (id, task_type, reference_id, network_id, status) "
                "VALUES (:t, 'cierre', :n, :n, 'FAILED')"
            ),
            {"t": task_id, "n": other},
        )
        db.commit()
    assert org.call("task_status", task_id=task_id).status == "PENDING"


# ─── Shutdown ───────────────────────────────────────────────────────────────


def test_the_shutdown_summary_has_the_figures_of_the_task(org: Org):
    network_id = org.network()
    version = org.promote(network_id)
    launched = org.call("analyze_shutdown", network_id=network_id, pipe_id=PIPE)
    out = org.done(launched)
    assert out.status == "COMPLETED", out.error
    raw = _stored(launched.task_id)
    nodes = {n["id"]: n for n in raw["nodos"]}

    assert out.summary.worst_change_mwc == raw["resumen"]["caida_maxima_mca"] < 0
    assert out.summary.nodes_by_status == raw["resumen"]["por_estado"]
    assert out.summary.affected_nodes == raw["resumen"]["afectados"]
    assert out.summary.min_pressure_threshold_mwc is None  # network without population
    assert out.summary.worst_nodes
    for item in out.summary.worst_nodes:
        assert item.base_min_pressure_mwc == nodes[item.node_id]["presion_base_min_mca"]
        assert item.shutdown_min_pressure_mwc == nodes[item.node_id]["presion_cierre_min_mca"]
        assert item.worst_change_mwc == nodes[item.node_id]["delta_peor_mca"]
    changes = [i.worst_change_mwc for i in out.summary.worst_nodes if i.status != "sin_servicio"]
    assert changes == sorted(changes)  # the largest drop first
    assert out.provenance.model_version_id == version

    # The model used does not change when the network's current one does
    org.promote(network_id, MODEL + b"\n; otra version\n")
    assert org.call("task_status", task_id=launched.task_id).provenance.model_version_id == version


def test_a_failed_shutdown_is_failed_and_can_be_retried(org: Org):
    network_id = org.network()
    # The pipe is in the database but not in the model: the task catches it and returns an error
    org.promote(network_id, MODEL.replace(PIPE.encode(), b"P_OTRA_0001"))
    first = org.call("analyze_shutdown", network_id=network_id, pipe_id=PIPE)
    out = org.done(first)
    assert out.status == "FAILED"
    assert out.error and out.summary is None
    assert out.provenance.classification == "sin_datos"

    again = org.call("analyze_shutdown", network_id=network_id, pipe_id=PIPE)
    assert (again.task_id, again.status, again.reused) == (first.task_id, "FAILED", True)
    retried = org.call("analyze_shutdown", network_id=network_id, pipe_id=PIPE, retry=True)
    assert retried.task_id != first.task_id and retried.reused is False
    org.done(retried)


# ─── Results of the current model ───────────────────────────────────────────


@pytest.mark.parametrize(
    ("tool", "extra"),
    [("simulate_network", {}), ("compute_confidence_band", {"samples": 10}), ("analyze_shutdown", {"pipe_id": PIPE})],
)
def test_a_new_model_launches_a_new_calculation(org: Org, tool: str, extra: dict[str, Any]):
    network_id = org.network()
    first_version = org.promote(network_id)
    first = org.call(tool, network_id=network_id, **extra)
    assert org.done(first).provenance.model_version_id == first_version
    assert org.call(tool, network_id=network_id, **extra).task_id == first.task_id  # nothing changed

    second_version = org.promote(network_id, MODEL + b"\n; cambio de modelo\n")
    second = org.call(tool, network_id=network_id, **extra)
    assert second.task_id != first.task_id and second.reused is False
    assert second.provenance.model_version_id == second_version
    assert org.done(second).provenance.model_version_id == second_version


def test_new_confidence_levels_launch_a_new_band(org: Org):
    network_id = org.network()
    org.promote(network_id)
    first = org.call("compute_confidence_band", network_id=network_id, samples=10)
    with owner_session() as db:
        db.execute(
            text(
                "INSERT INTO node_confidence (network_id, node_id, level, confidence_level) VALUES (:r, 'N1', 3, 'validado_campo')"
            ),
            {"r": network_id},
        )
        db.commit()
    second = org.call("compute_confidence_band", network_id=network_id, samples=10)
    assert second.task_id != first.task_id
    org.done(first), org.done(second)


# ─── Import report ──────────────────────────────────────────────────────────


def test_the_import_report_is_the_one_the_analysis_stores(org: Org):
    # A pipe of zero length and an isolated node: notices that the real diagnosis writes
    content = MODEL.replace(b"[JUNCTIONS]", b"[JUNCTIONS]\n NUDO_SUELTO 10 0", 1)
    with rls.context(rls.for_organization(org.id, user_id=org.user_id)), owner_session() as db:
        import_id = str(
            db.execute(
                text(
                    "INSERT INTO network_imports (user_id, file_name, sha256, content, status, organization_id) "
                    "VALUES (:u, 'juan.perez@correo.co.inp', :s, :c, 'analizando', :o) RETURNING id"
                ),
                {"u": org.user_id, "s": "a" * 64, "c": content, "o": org.id},
            ).scalar_one()
        )
        db.commit()
    with rls.context(rls.for_organization(org.id, user_id=org.user_id)):
        with task_session() as db:
            network_registration.analyze_import(db, import_id)
        with task_session() as db:
            report = network_registration.get_import(db, import_id)["report"]
    out = org.call("import_report", import_id=import_id)
    problems = report["diagnosis"]["problems"]
    assert problems
    assert out.warning_count == len(problems) + len(report["unsupported"])
    assert out.warnings[0] == problems[0]["message"][:240]
    assert out.detected_crs == report["coordinates"]["detected_crs"] == "EPSG:4326"
    assert out.crs_candidates == ["EPSG:4326"] and out.crs_status == "detectado"
    assert out.is_suitable is report["is_suitable"]
    assert out.element_counts["junctions"] == report["elements"]["junctions"] > 0
    assert "juan.perez" not in json.dumps(out.model_dump(mode="json"))


# ─── Personal data and error texts ──────────────────────────────────────────


def test_a_hash_or_a_task_id_is_not_a_phone_number():
    sha = "ab3104567890cd" + "e" * 50
    task_id = "31045678-9012-5abc-8def-aaaaaaaaaaaa"
    assert suspicious_values({"model": sha, "task": task_id, "text": f"Huella {sha}."}) == []
    assert suspicious_values({"text": f"Huella {sha}, llamar al 310 456 7890"})


@pytest.mark.parametrize(
    "value",
    [
        "CC 1.020.304.050",
        "C.C. No. 1020304050",
        "cédula de ciudadanía 52.123.456",
        "NIT 900.123.456-7",
        "nit: 900123456",
    ],
)
def test_identity_documents_with_separators_are_blocked(value: str):
    assert suspicious_values({"note": value})


@pytest.mark.parametrize("value", ["Art. 61", "caudal de 1.200 L/s", "DN 100", "Unit 12", "Res. 0330 de 2017"])
def test_ordinary_technical_texts_are_not_blocked(value: str):
    assert suspicious_values({"note": value}) == []


@pytest.mark.parametrize("bug", ["sql", "attribute"])
def test_an_unexpected_error_is_recorded_without_leaking_its_text(org: Org, monkeypatch, caplog, bug: str):
    network_id = org.network()

    def broken(db: Any, _network_id: int) -> Any:
        if bug == "attribute":
            raise AttributeError("ana.lopez@acueducto.co")
        return db.execute(text("SELECT CAST(:v AS integer)"), {"v": "ana.lopez@acueducto.co"})

    monkeypatch.setattr(compare_field_data.field_measurements, "metrics", broken)
    with pytest.raises(ToolError) as exc:
        org.call("compare_field_data", network_id=network_id)
    assert exc.value.code == "execution_error"
    for leaked in ("SELECT", "psycopg", "ana.lopez"):
        assert leaked not in exc.value.message
        assert leaked not in caplog.text
    with system_session() as db:
        row = db.execute(
            text("SELECT is_error, detail->>'error_code' FROM agent_ledger WHERE organization_id = :o"), {"o": org.id}
        ).one()
    assert tuple(row) == (True, "execution_error")


def test_the_error_of_a_task_does_not_show_the_database(org: Org):
    network_id = org.network()
    task_id = str(uuid.uuid4())
    with owner_session() as db:
        tracked_task.register(db, task_id, "api.tasks.tool_tasks.simulate_network", "x", network_id, network_id)
        db.execute(
            text("UPDATE async_tasks SET status = 'FAILED', error = :e WHERE id = :i"),
            {"i": task_id, "e": "(psycopg.errors.X) fallo [SQL: SELECT secreto]"},
        )
        db.commit()
    assert org.call("task_status", task_id=task_id).error == "Error interno de base de datos"


def test_a_ledger_failure_does_not_show_its_parameters(org: Org, caplog):
    with pytest.raises(agent_ledger.AgentLedgerWriteError) as exc:
        agent_ledger.record_event(
            organization_id=org.id,
            execution_id=uuid.uuid4(),
            event_type="error",
            user_id=2_000_000_000,  # does not exist
            detail={"note": "310 555 1234"},
        )
    assert "310 555" not in str(exc.value) and "INSERT" not in str(exc.value)
    assert "310 555" not in caplog.text


# ─── Sin datos ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize("tool", ["telemetry_series", "compare_field_data", "compute_ipuf_balance"])
def test_a_network_without_records_is_never_labelled_as_measured(org: Org, tool: str):
    out = org.call(tool, network_id=org.network())
    assert out.provenance.classification == "sin_datos"
    assert out.provenance.note


# ─── Fingerprints ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("number", [1e-7, 1.5e-5, 0.1, 1.0, 1e20, 1e16, 123456789.12, 0, -0.0])
def test_the_verifier_agrees_with_the_database_on_any_number(org: Org, number: float):
    agent_ledger.record_event(
        organization_id=org.id,
        execution_id=uuid.uuid4(),
        event_type="error",
        user_id=org.user_id,
        detail={"value": number, "text": "ñ\t\u2028\x7f"},
    )
    with system_session() as db:
        assert agent_ledger.verify(db, organization_id=org.id).issues == []


def test_field_metrics_keep_the_keys_the_tool_reads(org: Org):
    with system_session() as db:
        found = field_measurements.metrics(db, org.network())
    assert {"measurements", "compared", "mae_mwc", "measured_nodes_percentage", "by_type", "since"} <= set(found)
