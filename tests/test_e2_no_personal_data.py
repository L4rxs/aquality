# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E2a: three-layer anti-personal-data verification across all 12 tools (subscribers, staff, signers)."""

from __future__ import annotations

import json
import uuid
from datetime import date
from typing import Any

import pytest
from sqlalchemy import text

from api.core.database import system_session
from api.services import agent_ledger
from api.services.tools import (
    EXPECTED_TOOL_NAMES,
    ToolError,
    forbidden_fields_in_schema,
    registry,
    suspicious_values,
)
from tests.owner_db import owner_session
from tests.test_e2_tool_contracts import ALL_SCOPES, READ_ONLY_SCOPES, _cleanup_org, _seed_org_and_user

# ─── Layer 1: Schema check (Spanish and English forbidden field names) ──────


@pytest.mark.parametrize("tool_name", sorted(EXPECTED_TOOL_NAMES))
def test_layer1_no_forbidden_fields_in_any_tool_schema(tool_name: str):
    tool = registry.get(tool_name)
    hits = forbidden_fields_in_schema(tool.output_model.model_json_schema())
    assert hits == [], f"{tool_name} expone campos prohibidos: {hits}"


@pytest.mark.parametrize(
    "bad_field",
    [
        "nombre",
        "apellido",
        "cedula",
        "nit",
        "direccion",
        "telefono",
        "celular",
        "correo",
        "email",
        "conexion_id",
        "suscriptor",
        "cliente",
        "matricula",
        "lat",
        "lon",
        "latitud",
        "longitud",
        "consumo_m3",
        "file_name",
        "filename",
        "signer_name",
        "license_number",
        "subscriber_id",
        "customer_email",
        "phone_number",
        "latitude",
        "longitude",
        "consumption_m3",
        "connection_id",
    ],
)
def test_layer1_detects_forbidden_spanish_and_english_fields(bad_field: str):
    synthetic_schema = {
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            bad_field: {"type": "string"},
        },
    }
    hits = forbidden_fields_in_schema(synthetic_schema)
    assert bad_field in hits


# ─── Layer 2: Runtime value scanner ─────────────────────────────────────────


@pytest.mark.parametrize(
    "sample",
    [
        {"note": "Contacto: maria.perez@acueducto.co"},
        {"items": ["Llamar al 310 555 1234 para visita"]},
        {"items": ["Celular +57 301-444-9876"]},
        {"detail": "C.C. 1020304050 registrada"},
        {"detail": "Matrícula: COPNIA-123456"},
        {"detail": "Tarjeta 25202-123456 CND"},
        {"detail": "Suscriptor: Carlos Gómez Pérez"},
    ],
)
def test_layer2_detects_personal_data_in_free_text(sample: dict[str, Any]):
    hits = suspicious_values(sample)
    assert hits, f"No se detectó dato personal en {sample}"


# ─── Layer 3: Real DB execution of all 12 tools + seeded PII blocking ───────


def test_layer3_all_twelve_tools_clean_on_real_db_and_block_seeded_pii(admin_token):
    with system_session() as db:
        net_row = (
            db.execute(
                text("""
            SELECT n.id, n.organization_id, p.id AS pipe_id,
                   (SELECT id FROM users WHERE organization_id = n.organization_id ORDER BY id LIMIT 1) AS uid
              FROM networks n
              JOIN pipes p ON p.network_id = n.id AND p.is_active AND COALESCE(p.type, 'pipe') = 'pipe'
             WHERE n.is_active
             ORDER BY n.id, p.id
             LIMIT 1
        """)
            )
            .mappings()
            .first()
        )
    assert net_row is not None
    base_net_id = int(net_row["id"])
    base_org_id = int(net_row["organization_id"])
    base_pipe_id = str(net_row["pipe_id"])
    base_user_id = int(net_row["uid"])

    suffix = uuid.uuid4().hex[:8]
    with owner_session() as db:
        org_id, user_id = _seed_org_and_user(db, f"pii_{suffix}")
        net_id = int(
            db.execute(
                text(
                    "INSERT INTO networks (code, name, is_active, organization_id) VALUES (:c, :n, true, :o) RETURNING id"
                ),
                {"c": f"pii_{suffix}", "n": f"Red PII {suffix}", "o": org_id},
            ).scalar_one()
        )
        proj_id = int(
            db.execute(
                text(
                    "INSERT INTO audit_projects (name, type, file_name, file_sha256, file_path, source_crs, "
                    "detected_crs, diagnosis, network_geojson, organization_id, created_by, target_network_id) "
                    "VALUES ('Proyecto Limpio', 'ampliacion', 'p.inp', :sha, 'obj:p.inp', 'EPSG:4326', "
                    "false, '{}'::jsonb, '{}'::jsonb, :o, :u, :r) RETURNING id"
                ),
                {"sha": agent_ledger.sha256_text(f"pl_{suffix}"), "o": org_id, "u": user_id, "r": net_id},
            ).scalar_one()
        )
        run_id = int(
            db.execute(
                text("""
                INSERT INTO audit_runs (project_id, status, verdict, completed_at, organization_id)
                VALUES (:p, 'completado', 'APROBADO', NOW(), :o) RETURNING id
            """),
                {"p": proj_id, "o": org_id},
            ).scalar_one()
        )
        # Clean import (file_name contains PII that must NEVER be returned)
        imp_clean = str(
            db.execute(
                text("""
                INSERT INTO network_imports (user_id, file_name, sha256, content, report, status, organization_id)
                VALUES (:u, 'juan.perez@correo.co_3105551234.inp', :sha, :c,
                        '{"elementos": {"nudos": 12}, "diagnostico": {"problemas": [{"mensaje": "Presión baja en sector norte"}]}}'::jsonb,
                        'pendiente', :o) RETURNING id
            """),
                {"u": user_id, "sha": agent_ledger.sha256_text(f"clean_{suffix}"), "c": b"; ok\n", "o": org_id},
            ).scalar_one()
        )
        # Import with PII seeded in free-text warnings -> MUST be blocked at runtime
        imp_pii = str(
            db.execute(
                text("""
                INSERT INTO network_imports (user_id, file_name, sha256, content, report, status, organization_id)
                VALUES (:u, 'red.inp', :sha, :c,
                        '{"diagnostico": {"problemas": [{"mensaje": "Avisar a ana.lopez@acueducto.co"}]}}'::jsonb,
                        'pendiente', :o) RETURNING id
            """),
                {"u": user_id, "sha": agent_ledger.sha256_text(f"dirty_{suffix}"), "c": b"; pii\n", "o": org_id},
            ).scalar_one()
        )
        # Signed document: signer has name & license that must NEVER appear in verify_signature
        from tests.test_e2_tool_contracts import _seed_signed_document

        sig_clean = agent_ledger.sha256_text(f"sig_clean_{suffix}")
        _seed_signed_document(
            db,
            org_id=org_id,
            user_id=user_id,
            title="Reporte mensual limpio",
            sig_hash=sig_clean,
            signer_json='{"nombre":"Pedro Antonio Gómez","profesion":"Ingeniero Civil","matricula":"25202-987654 CND"}',
            ref_id=1,
        )
        # Signed document with PII seeded in free-text title -> MUST be blocked at runtime
        sig_pii = agent_ledger.sha256_text(f"sig_pii_{suffix}")
        _seed_signed_document(
            db,
            org_id=org_id,
            user_id=user_id,
            title="Dictamen Matrícula: COPNIA-998877 de suscriptor: Luis Ruiz",
            sig_hash=sig_pii,
            signer_json='{"nombre":"Ingeniero X","profesion":"Ingeniero Civil","matricula":"11111"}',
            ref_id=2,
        )
        db.execute(
            text("""
            INSERT INTO ipuf_balances (network_id, period_start, period_end, inflow_m3, inflow_source,
                                       billed_m3, billed_subscribers, note, created_by)
            VALUES (:r, :ps, :pe, 8000.0, 'macromedicion', 6000.0, 400, 'Nota con correo secreto@ejemplo.co', :u)
        """),
            {"r": net_id, "ps": date(2026, 2, 1), "pe": date(2026, 2, 28), "u": user_id},
        )
        db.commit()

    try:
        # Execute all 12 tools with valid real inputs and verify every output passes Layer 1 & Layer 2
        sim_out = registry.invoke(
            "simulate_network",
            {"network_id": base_net_id, "hour": 12, "duration_hours": 24},
            organization_id=base_org_id,
            granted_scopes=ALL_SCOPES,
            user_id=base_user_id,
        )
        shutdown_out = registry.invoke(
            "analyze_shutdown",
            {"network_id": base_net_id, "pipe_id": base_pipe_id},
            organization_id=base_org_id,
            granted_scopes=ALL_SCOPES,
            user_id=base_user_id,
        )
        conf_out = registry.invoke(
            "compute_confidence_band",
            {"network_id": base_net_id, "samples": 10},
            organization_id=base_org_id,
            granted_scopes=ALL_SCOPES,
            user_id=base_user_id,
        )
        calls: list[tuple[str, Any]] = [
            ("simulate_network", sim_out),
            ("analyze_shutdown", shutdown_out),
            ("compute_confidence_band", conf_out),
            (
                "task_status",
                registry.invoke(
                    "task_status",
                    {"task_id": sim_out.task_id},
                    organization_id=base_org_id,
                    granted_scopes=READ_ONLY_SCOPES,
                    user_id=base_user_id,
                ),
            ),
            (
                "audit_project",
                registry.invoke(
                    "audit_project",
                    {"project_id": proj_id, "run_id": run_id},
                    organization_id=org_id,
                    granted_scopes=READ_ONLY_SCOPES,
                    user_id=user_id,
                ),
            ),
            (
                "query_regulation",
                registry.invoke(
                    "query_regulation",
                    {
                        "query": {
                            "query_type": "parameter",
                            "parameter": "presion",
                            "population": 20000,
                            "scenario": "qmh",
                        }
                    },
                    organization_id=org_id,
                    granted_scopes=READ_ONLY_SCOPES,
                    user_id=user_id,
                ),
            ),
            (
                "import_report",
                registry.invoke(
                    "import_report",
                    {"import_id": imp_clean},
                    organization_id=org_id,
                    granted_scopes=READ_ONLY_SCOPES,
                    user_id=user_id,
                ),
            ),
            (
                "compare_field_data",
                registry.invoke(
                    "compare_field_data",
                    {"network_id": base_net_id},
                    organization_id=base_org_id,
                    granted_scopes=READ_ONLY_SCOPES,
                    user_id=base_user_id,
                ),
            ),
            (
                "telemetry_series",
                registry.invoke(
                    "telemetry_series",
                    {"network_id": base_net_id, "measurement_type": "presion", "days": 7},
                    organization_id=base_org_id,
                    granted_scopes=READ_ONLY_SCOPES,
                    user_id=base_user_id,
                ),
            ),
            (
                "suggest_field_visits",
                registry.invoke(
                    "suggest_field_visits",
                    {"network_id": base_net_id, "limit": 5},
                    organization_id=base_org_id,
                    granted_scopes=READ_ONLY_SCOPES,
                    user_id=base_user_id,
                ),
            ),
            (
                "verify_signature",
                registry.invoke(
                    "verify_signature",
                    {"fingerprint": sig_clean},
                    organization_id=org_id,
                    granted_scopes=READ_ONLY_SCOPES,
                    user_id=user_id,
                ),
            ),
            (
                "compute_ipuf_balance",
                registry.invoke(
                    "compute_ipuf_balance",
                    {"network_id": net_id},
                    organization_id=org_id,
                    granted_scopes=READ_ONLY_SCOPES,
                    user_id=user_id,
                ),
            ),
        ]

        assert {name for name, _ in calls} == EXPECTED_TOOL_NAMES
        for name, out in calls:
            dumped = out.model_dump(mode="json")
            assert suspicious_values(dumped) == [], f"{name} filtró valores sospechosos"
            serialized = json.dumps(dumped, ensure_ascii=False)
            assert "Pedro Antonio Gómez" not in serialized
            assert "25202-987654" not in serialized
            assert "juan.perez@correo.co" not in serialized
            assert "secreto@ejemplo.co" not in serialized

        # verify_signature returns profession, never name or license
        vs_clean = dict(calls)["verify_signature"]
        assert vs_clean.signer_profession == "Ingeniero Civil"
        assert vs_clean.is_valid is True

        # Seeded PII in exposed free-text fields MUST be blocked by Layer 2
        with pytest.raises(ToolError) as exc_imp:
            registry.invoke(
                "import_report",
                {"import_id": imp_pii},
                organization_id=org_id,
                granted_scopes=READ_ONLY_SCOPES,
                user_id=user_id,
            )
        assert exc_imp.value.code == "personal_data_blocked"

        with pytest.raises(ToolError) as exc_sig:
            registry.invoke(
                "verify_signature",
                {"fingerprint": sig_pii},
                organization_id=org_id,
                granted_scopes=READ_ONLY_SCOPES,
                user_id=user_id,
            )
        assert exc_sig.value.code == "personal_data_blocked"
    finally:
        with owner_session() as db:
            _cleanup_org(db, org_id)
            db.commit()
