# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E2b: OpenAPI and runtime response contract tests for the 15 tool-linked endpoints (G-E2-06)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from api.core import sessions
from api.core.security import create_access_token, hash_password
from api.core.tool_session import organization_session
from api.main import app
from api.services import network_registration
from api.services.model_versions import ModelStore
from core.celery_app import celery_app
from tests.access_log_util import delete_organization_logs
from tests.owner_db import owner_session
from tests.test_e2_tool_contracts import _cleanup_org, _seed_org_and_user, _seed_signed_document

ROOT = Path(__file__).resolve().parent.parent
MODEL_BYTES = (ROOT / "epanet/modelos/cerete/red_activa.inp").read_bytes()

# The 15 endpoints required by E2b / G-E2-06: (method, openapi_path, expected_success_status)
TARGET_ENDPOINTS: list[tuple[str, str, str]] = [
    ("post", "/api/v1/scenarios/shutdown", "202"),
    ("get", "/api/v1/network-elements/confidence/summary", "200"),
    ("post", "/api/v1/network-elements/confidence/recompute", "202"),
    ("post", "/api/v1/networks/{network_id}/simulate", "200"),
    ("get", "/api/v1/simulations/{sim_id}/results", "200"),
    ("get", "/api/v1/audits/projects/{pid}/runs/{run_id}", "200"),
    ("get", "/api/v1/audits/rules", "200"),
    ("get", "/api/v1/audits/verify/{fingerprint}", "200"),
    ("get", "/api/v1/networks/imports/{import_id}", "200"),
    ("get", "/api/v1/field-measurements/metrics", "200"),
    ("get", "/api/v1/telemetry/fusion/{node_id}", "200"),
    ("get", "/api/v1/telemetry/sensors", "200"),
    ("get", "/api/v1/visits/suggestions", "200"),
    ("get", "/api/v1/water-balance/nrw", "200"),
    ("get", "/api/v1/tasks/{task_id}", "200"),
]


def _resolve_schema(spec: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    if "$ref" in schema:
        ref_name = schema["$ref"].split("/")[-1]
        return spec["components"]["schemas"][ref_name]
    return schema


def test_all_15_endpoints_declare_typed_response_model_in_openapi() -> None:
    spec = app.openapi()
    paths = spec["paths"]

    for method, path, status_code in TARGET_ENDPOINTS:
        assert path in paths, f"Falta ruta en OpenAPI: {path}"
        op = paths[path].get(method)
        assert op is not None, f"Falta método {method.upper()} en {path}"
        resp = op["responses"].get(status_code)
        assert resp is not None, f"Falta respuesta {status_code} en {method.upper()} {path}"
        content = resp.get("content", {}).get("application/json", {})
        schema = content.get("schema")
        assert isinstance(schema, dict) and schema, f"Sin esquema de respuesta en {method.upper()} {path}"

        # Reject untyped `dict` or empty `{}` schemas
        resolved = _resolve_schema(spec, schema)
        if resolved.get("type") == "array":
            item_schema = _resolve_schema(spec, resolved["items"])
            assert item_schema.get("properties"), f"Lista sin propiedades tipadas en {method.upper()} {path}"
        elif "anyOf" in resolved:
            branches = [_resolve_schema(spec, b) for b in resolved["anyOf"]]
            assert all(b.get("properties") for b in branches), f"Unión sin propiedades en {method.upper()} {path}"
        else:
            assert resolved.get("properties"), f"Respuesta sin propiedades tipadas en {method.upper()} {path}"


@pytest.fixture
def contract_env() -> Iterator[dict[str, Any]]:
    suffix = uuid.uuid4().hex[:8]
    with owner_session() as db:
        org_id, _ = _seed_org_and_user(db, f"oas_{suffix}")
        role_id = int(db.execute(text("SELECT id FROM roles WHERE name = 'admin'")).scalar_one())
        admin_id = int(
            db.execute(
                text(
                    "INSERT INTO users (username, email, hashed_password, full_name, role_id, is_active, organization_id) "
                    "VALUES (:u, :e, :h, 'Admin Contrato', :r, true, :o) RETURNING id"
                ),
                {
                    "u": f"oas_admin_{suffix}",
                    "e": f"oas_{suffix}@ejemplo.invalid",
                    "h": hash_password("TestPass123!"),
                    "r": role_id,
                    "o": org_id,
                },
            ).scalar_one()
        )
        net_code = f"oas_net_{suffix}"
        net_id = int(
            db.execute(
                text(
                    "INSERT INTO networks (code, name, is_active, is_demo, organization_id) "
                    "VALUES (:c, :c, true, false, :o) RETURNING id"
                ),
                {"c": net_code, "o": org_id},
            ).scalar_one()
        )
        db.execute(
            text(
                "INSERT INTO nodes (network_id, id, type, elevation, is_active) "
                "VALUES (:r, 'N1', 'junction', 10, true), (:r, 'N2', 'junction', 10, true)"
            ),
            {"r": net_id},
        )
        db.execute(
            text(
                "INSERT INTO pipes (network_id, id, start_node, end_node, length_m, diameter_mm, roughness, type, is_active) "
                "VALUES (:r, 'P1', 'N1', 'N2', 100, 150, 130, 'pipe', true)"
            ),
            {"r": net_id},
        )
        sim_id = int(
            db.execute(
                text(
                    "INSERT INTO simulations (network_id, status, type, duration_hours, simulated_nodes) "
                    "VALUES (:r, 'completada', 'extended', 24, 2) RETURNING id"
                ),
                {"r": net_id},
            ).scalar_one()
        )
        now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        db.execute(
            text(
                "INSERT INTO simulation_results (network_id, node_id, simulation_id, timestamp, pressure, demand) "
                "VALUES (:r, 'N1', :s, :ts, 22.5, 1.2)"
            ),
            {"r": net_id, "s": sim_id, "ts": now},
        )
        proj_id = int(
            db.execute(
                text(
                    "INSERT INTO audit_projects "
                    "(name, type, status, target_network_id, file_name, file_path, file_sha256, "
                    "source_crs, detected_crs, diagnosis, network_geojson, organization_id, created_by) "
                    "VALUES ('Proyecto Contrato', 'ampliacion', 'auditado', :r, 'p.inp', '/tmp/p.inp', :sha, "
                    "'EPSG:4326', true, '{}'::jsonb, '{}'::jsonb, :o, :u) RETURNING id"
                ),
                {"r": net_id, "sha": "a" * 64, "o": org_id, "u": admin_id},
            ).scalar_one()
        )
        run_fp = uuid.uuid4().hex + uuid.uuid4().hex
        run_id = int(
            db.execute(
                text(
                    "INSERT INTO audit_runs (project_id, status, verdict, fingerprint_sha256, pdf_sha256, organization_id, started_at, completed_at) "
                    "VALUES (:p, 'completado', 'APROBADO', :fp, :pdf, :o, NOW(), NOW()) RETURNING id"
                ),
                {"p": proj_id, "fp": run_fp, "pdf": "b" * 64, "o": org_id},
            ).scalar_one()
        )
        signed_fp = uuid.uuid4().hex + uuid.uuid4().hex
        _seed_signed_document(
            db,
            org_id=org_id,
            user_id=admin_id,
            title="Dictamen firmado contrato",
            sig_hash=signed_fp,
            signer_json='{"nombre": "Ing. Prueba", "profesion": "Ingeniero Civil", "matricula": "12345-CND"}',
            ref_id=run_id,
        )
        db.commit()

    with organization_session(org_id, user_id=admin_id) as db:
        ModelStore(db).promote(net_id, MODEL_BYTES, source="importacion", approved_by=admin_id)
        imp = network_registration.create_import(db, MODEL_BYTES, "contrato.inp", admin_id)
        import_id = imp["id"]
        db.commit()

    sid, _ = sessions.create_session(admin_id)
    token = create_access_token({"sub": f"oas_admin_{suffix}", "rol": "admin", "org": org_id, "sid": sid})
    headers = {"Authorization": f"Bearer {token}"}

    try:
        yield {
            "org_id": org_id,
            "net_id": net_id,
            "net_code": net_code,
            "sim_id": sim_id,
            "proj_id": proj_id,
            "run_id": run_id,
            "run_fp": run_fp,
            "signed_fp": signed_fp,
            "import_id": import_id,
            "headers": headers,
        }
    finally:
        delete_organization_logs(org_id)
        with owner_session() as db:
            _cleanup_org(db, org_id)


def test_15_endpoints_runtime_responses_preserve_exact_fields(contract_env: dict[str, Any]) -> None:
    h = contract_env["headers"]
    net_id = contract_env["net_id"]
    net_code = contract_env["net_code"]

    with TestClient(app) as client:
        # 1. POST /scenarios/shutdown (data + error 404)
        r1 = client.post("/api/v1/scenarios/shutdown", json={"network_id": net_id, "pipe_id": "P1"}, headers=h)
        assert r1.status_code == 202
        b1 = r1.json()
        assert set(b1.keys()) == {"task_id", "status", "network_id", "pipe_id"}
        assert (
            client.post(
                "/api/v1/scenarios/shutdown", json={"network_id": net_id, "pipe_id": "NOPE"}, headers=h
            ).status_code
            == 404
        )

        # 2. GET /network-elements/confidence/summary
        r2 = client.get(f"/api/v1/network-elements/confidence/summary?network_id={net_id}", headers=h)
        assert r2.status_code == 200
        assert set(r2.json().keys()) == {
            "network_id",
            "total_nodes",
            "count",
            "percentage",
            "field_validated_percentage",
            "computed_at",
            "band_assumptions",
        }

        # 3. POST /network-elements/confidence/recompute
        r3 = client.post(f"/api/v1/network-elements/confidence/recompute?network_id={net_id}", headers=h)
        assert r3.status_code == 202
        assert set(r3.json().keys()) == {"network_id", "count", "band_task_id"}

        # 4. POST /networks/{network_id}/simulate
        r4 = client.post(f"/api/v1/networks/{net_id}/simulate", headers=h)
        assert r4.status_code == 200
        assert set(r4.json().keys()) == {"message", "task_id"}

        # 5. GET /simulations/{sim_id}/results (data + empty)
        r5 = client.get(f"/api/v1/simulations/{contract_env['sim_id']}/results", headers=h)
        assert r5.status_code == 200
        rows5 = r5.json()
        assert len(rows5) == 1
        assert set(rows5[0].keys()) == {
            "id",
            "network_id",
            "node_id",
            "simulation_id",
            "timestamp",
            "pressure",
            "demand",
            "quality",
            "water_age",
            "inflow",
            "level",
            "node_description",
        }
        assert rows5[0]["timestamp"].endswith("+00:00")
        assert client.get("/api/v1/simulations/999999999/results", headers=h).json() == []

        # 6. GET /audits/projects/{pid}/runs/{run_id}
        r6 = client.get(f"/api/v1/audits/projects/{contract_env['proj_id']}/runs/{contract_env['run_id']}", headers=h)
        assert r6.status_code == 200
        assert {
            "id",
            "status",
            "verdict",
            "fingerprint_sha256",
            "started_at",
            "completed_at",
            "signature",
            "findings",
        }.issubset(r6.json().keys())
        assert (
            client.get(f"/api/v1/audits/projects/{contract_env['proj_id']}/runs/999999999", headers=h).status_code
            == 404
        )

        # 7. GET /audits/rules
        r7 = client.get("/api/v1/audits/rules", headers=h)
        assert r7.status_code == 200
        assert "rules" in r7.json() and len(r7.json()["rules"]) > 0

        # 8. GET /audits/verify/{fingerprint} (public: signed + unsigned + invalid 400 + missing 404)
        r8_signed = client.get(f"/api/v1/audits/verify/{contract_env['signed_fp']}")
        assert r8_signed.status_code == 200
        assert {"is_valid", "document", "title", "status", "signed_at", "signer", "signature_hash"}.issubset(
            r8_signed.json().keys()
        )
        r8_unsigned = client.get(f"/api/v1/audits/verify/{contract_env['run_fp']}")
        assert r8_unsigned.status_code == 200
        assert {"signature_status", "is_valid", "audit_id", "project", "verdict", "fingerprint_sha256"}.issubset(
            r8_unsigned.json().keys()
        )
        assert client.get("/api/v1/audits/verify/invalid").status_code == 400
        assert client.get(f"/api/v1/audits/verify/{'f' * 64}").status_code == 404

        # 9. GET /networks/imports/{import_id}
        r9 = client.get(f"/api/v1/networks/imports/{contract_env['import_id']}", headers=h)
        assert r9.status_code == 200
        assert set(r9.json().keys()) == {
            "id",
            "status",
            "file_name",
            "created_at",
            "network_id",
            "decision",
            "report",
            "task_id",
            "progress",
            "error",
            "error_detail",
            "analyzed_at",
        }

        # 10. GET /field-measurements/metrics
        r10 = client.get(f"/api/v1/field-measurements/metrics?network_id={net_id}", headers=h)
        assert r10.status_code == 200
        assert {
            "network_id",
            "measurements",
            "compared",
            "mae_mwc",
            "by_type",
            "validation_thresholds",
            "note",
        }.issubset(r10.json().keys())

        # 11. GET /telemetry/fusion/{node_id}
        r11 = client.get(f"/api/v1/telemetry/fusion/N1?network_id={net_id}", headers=h)
        assert r11.status_code == 200
        assert r11.json() == {"data": []}

        # 12. GET /telemetry/sensors
        r12 = client.get(f"/api/v1/telemetry/sensors?network_id={net_id}", headers=h)
        assert r12.status_code == 200
        assert set(r12.json().keys()) == {"no_data", "message", "hours", "sensors"}

        # 13. GET /visits/suggestions
        r13 = client.get(f"/api/v1/visits/suggestions?network_id={net_id}", headers=h)
        assert r13.status_code == 200
        assert set(r13.json().keys()) == {
            "network_id",
            "candidates",
            "suggestions",
            "nodes_with_band",
            "grouped",
            "criterion",
        }

        # 14. GET /water-balance/nrw (empty shape preserves 'message' and omits 'total')
        r14 = client.get(f"/api/v1/water-balance/nrw?network_code={net_code}", headers=h)
        assert r14.status_code == 200
        b14 = r14.json()
        assert set(b14.keys()) == {"message", "nrw_limit_pct", "data"}
        assert "total" not in b14

        # 15. GET /tasks/{task_id} (recorded + missing)
        r15 = client.get(f"/api/v1/tasks/{b1['task_id']}", headers=h)
        assert r15.status_code == 200
        assert set(r15.json().keys()) == {
            "task_id",
            "state",
            "result",
            "error",
            "progress",
            "stage",
            "message",
            "started_at",
            "db_status",
            "attempts",
        }
        r15_missing = client.get("/api/v1/tasks/00000000-0000-0000-0000-000000000000", headers=h)
        assert r15_missing.status_code == 200
        assert r15_missing.json()["state"] == "PENDING"


def test_task_that_ended_in_an_exception_answers_its_reason(contract_env: dict[str, Any]) -> None:
    """Celery keeps the exception itself as the result: the typed answer must not turn into a 500."""
    task_id = str(uuid.uuid4())
    reason = "Escenario ficticio sin modificaciones"
    with owner_session() as db:
        db.execute(
            text(
                "INSERT INTO async_tasks (id, task_type, reference_id, network_id, status, error, task_name, time_limit_s) "
                "VALUES (:t, 'simulacion', 1, :n, 'FAILED', :e, 'prueba', 60)"
            ),
            {"t": task_id, "n": contract_env["net_id"], "e": reason},
        )
        db.commit()
    celery_app.backend.store_result(task_id, ValueError(reason), "FAILURE")
    try:
        with TestClient(app) as client:
            r = client.get(f"/api/v1/tasks/{task_id}", headers=contract_env["headers"])
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["state"] == "FAILURE"
        assert body["error"] == reason
        assert body["result"] == {}
    finally:
        celery_app.backend.forget(task_id)
        with owner_session() as db:
            db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": task_id})
            db.commit()
