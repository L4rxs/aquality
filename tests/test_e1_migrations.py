# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E1a, E1b and E1c: ``0026_forecast_runs``, ``0027_leak_detection`` and ``0028_roughness_calibration`` over data (fictitious rows, temporary database)."""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from alembic import command
from api.core.connection import build_engine
from api.core.errors import is_network_with_history
from scripts import migrations as mig
from tests.test_e0c2_app_role import _bad_policies, _changes, _photo
from tests.test_f09_alembic import temporary_database  # noqa: F401  (fixture)

BEFORE, AFTER = "0025a_app_role", "0026_forecast_runs"
NEW = ("forecast_runs", "demand_forecasts")

DATA = """
    INSERT INTO networks (code, name, is_active) VALUES ('sintetico_e1a', 'SINTETICO E1A', TRUE);
    INSERT INTO nodes (id, network_id, type, elevation, geom, is_active)
        SELECT 'SYN-N', id, 'junction', 10, ST_SetSRID(ST_MakePoint(-75.8, 8.9), 4326), TRUE FROM networks
         WHERE code = 'sintetico_e1a';
    INSERT INTO telemetry_averages (network_id, node_id, window_start, window_end, sensor_type, mean_value, samples)
        SELECT network_id, id, h, h + interval '5 minutes', 'caudal', 10, 1
          FROM nodes, generate_series(now() - interval '2 days', now(), interval '1 hour') h WHERE id = 'SYN-N';
    INSERT INTO demand_forecasts (network_id, node_id, "timestamp", forecast_demand)
        SELECT network_id, id, now(), 7.5 FROM nodes WHERE id = 'SYN-N';
    INSERT INTO access_logs (action) VALUES ('login'), ('logout');
"""

RUN = """
    WITH run AS (
        INSERT INTO forecast_runs (network_id, node_id, model, baseline_model, horizon_hours, validation_windows, mae,
               baseline_mae, beats_baseline, metrics, observation_count, observed_min, observed_max, data_from,
               data_until, random_seed, versions, task_id)
        SELECT id, 'SYN-N', 'mstl', 'seasonal_naive_168', 24, 7, 1, 2, TRUE, '{}', 672, 5, 15,
               now() - interval '28 days', now(), 1, '{}', 'sintetico-e1a' FROM networks WHERE code = 'sintetico_e1a'
        RETURNING id, network_id, node_id
    )
    INSERT INTO demand_forecasts (network_id, node_id, "timestamp", forecast_demand, run_id)
    SELECT network_id, node_id, now() + interval '1 hour', 8, id FROM run
"""


def _rows(conn, skip: tuple[str, ...] = ()) -> dict[str, tuple]:
    """Fingerprint of the content of every table."""
    tables = conn.execute(
        text("""
        SELECT c.relname FROM pg_class c WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p')
           AND NOT c.relispartition AND c.relname <> 'alembic_version' ORDER BY 1
    """)
    ).scalars()
    return {
        t: tuple(
            conn.execute(text(f"SELECT count(*), md5(string_agg(x::text, '|' ORDER BY x::text)) FROM {t} x")).one()
        )
        for t in list(tables)
        if t not in skip
    }


def _about_new_tables(line: str) -> bool:
    return any(name in line for name in (*NEW, "aq_rls_permissions"))


def test_up_down_and_up_again_over_data(temporary_database):  # noqa: F811
    url = temporary_database()
    config = mig.configuration(url)
    command.upgrade(config, BEFORE)
    mig.prepare_rls(url)
    mig.prepare_bi(url)
    bare = build_engine(url)
    try:
        with bare.begin() as conn:
            conn.execute(text(DATA))
            data_before = _rows(conn)
        photo_before = _photo(url)

        command.upgrade(config, AFTER)
        photo_after = _photo(url)
        for part, lines in _changes(photo_before, photo_after).items():
            assert all(_about_new_tables(line) for line in lines), (part, lines)
        with bare.begin() as conn:
            assert _bad_policies(conn) == {}
            untouched = {t: v for t, v in data_before.items() if t not in (*NEW, "aq_rls_permissions")}
            assert _rows(conn, (*NEW, "aq_rls_permissions")) == untouched
            assert conn.execute(text("SELECT run_id, forecast_demand FROM demand_forecasts")).all() == [(None, 7.5)]
            conn.execute(text(RUN))

        # Going back takes away the runs and what came from them, and nothing else
        command.downgrade(config, BEFORE)
        changes = _changes(photo_before, _photo(url))
        # A sequence does not give its numbers back: the only trace is the next id of the forecasts
        assert set(changes) == {"secuencias"} and all("demand_forecasts_id_seq" in x for x in changes["secuencias"])
        with bare.connect() as conn:
            assert _rows(conn) == data_before

        command.upgrade(config, AFTER)
        # The same schema: PostgreSQL only counts the column that was dropped in the position of the new one
        for part, lines in _changes(photo_after, _photo(url)).items():
            assert part in ("secuencias", "columnas", "comentarios"), (part, lines)
            assert all("demand_forecasts" in line for line in lines), (part, lines)
        with bare.begin() as conn:
            conn.execute(text(RUN))
            assert conn.execute(text("SELECT count(*) FROM forecast_runs")).scalar() == 1
    finally:
        bare.dispose()


def test_the_permissions_are_the_same_after_every_start(temporary_database):  # noqa: F811
    """``init`` calls ``aq_grant_rls()`` each time: the migration must have left the same."""
    url = temporary_database()
    command.upgrade(mig.configuration(url), BEFORE)
    mig.prepare_rls(url)
    mig.prepare_bi(url)
    command.upgrade(mig.configuration(url), AFTER)
    first = _photo(url)["permisos"]
    for _ in range(2):
        mig.prepare_rls(url)
        mig.prepare_bi(url)
        assert _photo(url)["permisos"] == first
    held = {(who, what) for kind, name, who, what in first if name == "forecast_runs" and kind == "table"}
    assert {x for x in held if x[0] in ("aquality_rls", "aquality_system")} == {
        (role, what) for role in ("aquality_rls", "aquality_system") for what in ("SELECT", "INSERT")
    }


# ─── E1b ────────────────────────────────────────────────────────────────────

LEAKS = "0027_leak_detection"
CODES = ("CUSUM_H", "CUSUM_H_RESIDUO", "CUSUM_K", "DESVIACION_TELEMETRIA_PCT", "MNF_HORAS_MIN", "MNF_VENTANA")
LEAK_TABLES = ("night_flows", "anomaly_detections", "alerts", "audit_rules")

OLD_ROWS = """
    INSERT INTO alerts (network_id, node_id, type, severity, description, origin)
        SELECT network_id, id, 'desviacion_telemetria', 'alta', 'SINTETICO', 'telemetria' FROM nodes WHERE id = 'SYN-N';
    INSERT INTO anomaly_detections (network_id, node_id, anomaly_score, is_anomaly)
        SELECT network_id, id, 4.25, TRUE FROM nodes WHERE id = 'SYN-N';
"""

LEAK_ROWS = """
    INSERT INTO night_flows (network_id, node_id, night, min_flow, min_flow_at, measured_hours, required_hours,
                             window_start_hour, window_end_hour, reason)
        SELECT network_id, id, '2026-01-01'::date, 20, now(), 3, 2, 2, 5, NULL FROM nodes WHERE id = 'SYN-N'
        UNION ALL
        SELECT network_id, id, '2026-01-02'::date, NULL, NULL, 1, 2, 2, 5, 'Sin datos' FROM nodes WHERE id = 'SYN-N';
    INSERT INTO anomaly_detections (network_id, node_id, anomaly_score, is_anomaly, threshold, method, parameters, evidence)
        SELECT network_id, id, 123456789, TRUE, 5, 'cusum_mnf', '{}', '{}' FROM nodes WHERE id = 'SYN-N';
    INSERT INTO alerts (network_id, node_id, type, severity, origin, detail, acknowledged_at, is_active)
        SELECT network_id, id, t, 'warning', 'analitica', '{"tipo_sensor": "caudal", "metodo": "cusum_mnf"}', a, a IS NULL
          FROM nodes, (VALUES ('caudal_nocturno_alto', NULL), ('residuo_persistente', NULL),
                              ('caudal_nocturno_alto', now())) v (t, a) WHERE id = 'SYN-N';
    INSERT INTO field_orders (network_id, alert_id, title, description)
        SELECT network_id, max(id), 'SINTETICO', 'SINTETICO' FROM alerts WHERE origin = 'analitica' GROUP BY 1
"""


def test_the_leak_detection_goes_up_down_and_up_with_its_alerts(temporary_database):  # noqa: F811
    url = temporary_database()
    config = mig.configuration(url)
    command.upgrade(config, AFTER)
    mig.prepare_rls(url)
    mig.prepare_bi(url)
    bare = build_engine(url)
    rules = text(
        "SELECT code, max_value, min_value, is_active, confirmation_status FROM audit_rules WHERE code = ANY(:c)"
    )
    try:
        with bare.begin() as conn:
            conn.execute(text(DATA))
            conn.execute(text(OLD_ROWS))
            data_before = _rows(conn)
        photo_before = _photo(url)

        command.upgrade(config, LEAKS)
        photo_after = _photo(url)
        about = (*LEAK_TABLES, "aq_rls_permissions")
        for part, lines in _changes(photo_before, photo_after).items():
            assert all(any(name in line for name in about) for line in lines), (part, lines)
        with bare.begin() as conn:
            assert _bad_policies(conn) == {}
            untouched = {t: v for t, v in data_before.items() if t not in about}
            assert _rows(conn, about) == untouched
            seeded = {r.code: r for r in conn.execute(rules, {"c": list(CODES)})}
            assert sorted(seeded) == sorted(CODES)
            assert all(r.is_active and r.confirmation_status == "pendiente_revision_ingeniero" for r in seeded.values())
            assert seeded["DESVIACION_TELEMETRIA_PCT"].max_value == 15
            assert (seeded["CUSUM_H"].max_value, seeded["CUSUM_H_RESIDUO"].max_value) == (5, 10)
            # E1b: a network with nights is not deleted, and the person reads why
            with pytest.raises(DBAPIError) as refused, conn.begin_nested():
                night = LEAK_ROWS.split(";")[0]
                conn.execute(text(night))
                conn.execute(text("DELETE FROM networks WHERE code = 'sintetico_e1a'"))
            assert is_network_with_history(refused.value)
            assert conn.execute(text("SELECT anomaly_score, method FROM anomaly_detections")).all() == [(4.25, None)]
            conn.execute(text(LEAK_ROWS))
            conn.execute(text("UPDATE audit_rules SET max_value = 8 WHERE code = 'CUSUM_H'"))

        # Going back takes away what the docstring says, and nothing else: the field order stays without its alert
        command.downgrade(config, AFTER)
        with bare.begin() as conn:
            assert conn.execute(text("SELECT alert_id, description FROM field_orders")).all() == [(None, "SINTETICO")]
            conn.execute(text("DELETE FROM field_orders"))
            assert _rows(conn) == data_before
        changes = _changes(photo_before, _photo(url))
        assert set(changes) <= {"secuencias"}, changes
        assert all(
            any(t in line for t in ("alerts", "anomaly_detections", "field_orders")) for line in changes["secuencias"]
        )

        command.upgrade(config, LEAKS)
        for part, lines in _changes(photo_after, _photo(url)).items():
            assert part in ("secuencias", "columnas", "comentarios"), (part, lines)
        with bare.begin() as conn:
            conn.execute(text(LEAK_ROWS))
            assert conn.execute(text("SELECT count(*) FROM alerts WHERE origin = 'analitica'")).scalar() == 3
    finally:
        bare.dispose()


def test_a_rule_that_already_exists_is_not_touched(temporary_database):  # noqa: F811
    url = temporary_database()
    config = mig.configuration(url)
    command.upgrade(config, AFTER)
    bare = build_engine(url)
    try:
        with bare.begin() as conn:
            conn.execute(
                text("""
                INSERT INTO audit_rules (code, name, regulation_reference, parameter, scenario, max_value, unit,
                                         confirmation_status, justification)
                VALUES ('DESVIACION_TELEMETRIA_PCT', 'SINTETICO', 'SINTETICO', 'x', 'operacion', 22, '%', 'confirmado', 'x')
            """)
            )
        command.upgrade(config, LEAKS)
        with bare.connect() as conn:
            row = text("SELECT max_value, name FROM audit_rules WHERE code = 'DESVIACION_TELEMETRIA_PCT'")
            assert conn.execute(row).one() == (22, "SINTETICO")
    finally:
        bare.dispose()


def test_the_permissions_of_the_nights_are_the_same_after_every_start(temporary_database):  # noqa: F811
    url = temporary_database()
    command.upgrade(mig.configuration(url), AFTER)
    mig.prepare_rls(url)
    mig.prepare_bi(url)
    command.upgrade(mig.configuration(url), LEAKS)
    first = _photo(url)["permisos"]
    for _ in range(2):
        mig.prepare_rls(url)
        mig.prepare_bi(url)
        assert _photo(url)["permisos"] == first
    held = {(who, what) for kind, name, who, what in first if name == "night_flows" and kind == "table"}
    assert {x for x in held if x[0] in ("aquality_rls", "aquality_system")} == {
        (role, what) for role in ("aquality_rls", "aquality_system") for what in ("SELECT", "INSERT", "UPDATE")
    }


# ─── E1c ────────────────────────────────────────────────────────────────────

ROUGHNESS = "0028_roughness_calibration"
ROUGHNESS_CODES = ("RUGOSIDAD_C_HW", "RUGOSIDAD_FACTOR", "RUIDO_MANOMETRO")
ROUGHNESS_ABOUT = ("calibrations", "calibration_roughness_groups", "audit_rules", "aq_rls_permissions")

DEMAND_ROWS = """
    INSERT INTO calibrations (network_id, period_month, period_year, status, mae_before, mae_after, inp_base_sha256)
        SELECT id, m, 2026, s, 4.5, 2.5, repeat('a', 64) FROM networks,
               (VALUES (1, 'pendiente_aprobacion'), (2, 'calibrado_solo_facturacion'), (3, 'aprobado'), (4, 'error'))
               v (m, s) WHERE code = 'sintetico_e1a'
"""

ROUGHNESS_ROWS = """
    INSERT INTO calibrations (network_id, period_month, period_year, status, type, base_calibration_id, holdout_mae,
                              holdout_pairs, evaluation)
        SELECT network_id, 1, 2026, s, 'rugosidad', id, 0.8, 12, '{}'
          FROM calibrations, (VALUES ('aprobado'), ('pechoso')) v (s) WHERE period_month = 1 AND type = 'demanda';
    INSERT INTO calibration_roughness_groups (calibration_id, network_id, name, min_diameter_mm, max_diameter_mm,
           pipe_count, length_m, min_factor, max_factor, factor, sensitivity_mwc, is_identifiable, is_at_limit, note)
        SELECT id, network_id, g, 100, 150, 3, 900, 0.5, 1.3, f, 0.9, i, FALSE, 'SINTETICO'
          FROM calibrations, (VALUES ('uno', 0.8, TRUE), ('dos', 1.0, FALSE)) v (g, f, i) WHERE type = 'rugosidad';
    INSERT INTO model_versions (network_id, number, sha256, origin, object_key, size_bytes, calibration_id)
        SELECT network_id, 1, repeat('b', 64), 'calibracion', 'modelos/sintetico.inp', 1, id
          FROM calibrations WHERE type = 'rugosidad' AND status = 'aprobado';
    UPDATE networks SET model_version_id = (SELECT max(id) FROM model_versions) WHERE code = 'sintetico_e1a'
"""


def test_the_roughness_goes_up_down_and_up_with_calibrations_stored(temporary_database):  # noqa: F811
    url = temporary_database()
    config = mig.configuration(url)
    command.upgrade(config, LEAKS)
    mig.prepare_rls(url)
    mig.prepare_bi(url)
    bare = build_engine(url)
    try:
        with bare.begin() as conn:
            conn.execute(text(DATA))
            conn.execute(text(DEMAND_ROWS))
            data_before = _rows(conn, ("networks",))
            # `ROUGHNESS_ROWS` changes the active version of the network, and that leaves its date
            networks = text("SELECT to_jsonb(n) - 'updated_at' FROM networks n ORDER BY id")
            networks_before = conn.execute(networks).all()
        photo_before = _photo(url)

        command.upgrade(config, ROUGHNESS)
        photo_after = _photo(url)
        for part, lines in _changes(photo_before, photo_after).items():
            assert all(any(name in line for name in ROUGHNESS_ABOUT) for line in lines), (part, lines)
        with bare.begin() as conn:
            assert _bad_policies(conn) == {}
            untouched = {t: v for t, v in data_before.items() if t not in ROUGHNESS_ABOUT}
            assert _rows(conn, ("networks", *ROUGHNESS_ABOUT)) == untouched
            assert conn.execute(networks).all() == networks_before
            assert conn.execute(
                text("SELECT DISTINCT type, base_calibration_id, holdout_mae FROM calibrations")
            ).all() == [("demanda", None, None)]
            seeded = {
                r.code: (r.min_value, r.max_value, r.confirmation_status, r.is_active)
                for r in conn.execute(
                    text(
                        "SELECT code, min_value::float8, max_value::float8, confirmation_status, is_active "
                        "FROM audit_rules WHERE code = ANY(:c)"
                    ),
                    {"c": list(ROUGHNESS_CODES)},
                )
            }
            pending = ("pendiente_revision_ingeniero", True)
            assert seeded == {
                "RUGOSIDAD_FACTOR": (0.5, 1.3, *pending),
                "RUGOSIDAD_C_HW": (40, 150, *pending),
                "RUIDO_MANOMETRO": (None, 0.5, *pending),
            }
            conn.execute(text(ROUGHNESS_ROWS))
            conn.execute(text("UPDATE audit_rules SET max_value = 1.2 WHERE code = 'RUGOSIDAD_FACTOR'"))

        # What is lost is what the docstring says: the version that came from it is still the active model
        command.downgrade(config, LEAKS)
        with bare.begin() as conn:
            active = (
                "SELECT v.sha256, v.calibration_id FROM networks n JOIN model_versions v ON v.id = n.model_version_id"
            )
            (row,) = conn.execute(text(f"{active} WHERE n.code = 'sintetico_e1a'")).all()
            assert (row.sha256.strip(), row.calibration_id) == ("b" * 64, None)
            conn.execute(text("UPDATE networks SET model_version_id = NULL WHERE code = 'sintetico_e1a'"))
            conn.execute(text("DELETE FROM model_versions WHERE sha256 = repeat('b', 64)"))
            assert _rows(conn, ("networks",)) == data_before
            assert conn.execute(networks).all() == networks_before
        changes = _changes(photo_before, _photo(url))
        assert set(changes) <= {"secuencias"}, changes
        assert all(any(t in x for t in ("calibrations", "model_versions")) for x in changes.get("secuencias", ()))

        command.upgrade(config, ROUGHNESS)
        for part, lines in _changes(photo_after, _photo(url)).items():
            assert part in ("secuencias", "columnas", "comentarios"), (part, lines)
        with bare.begin() as conn:
            conn.execute(text(ROUGHNESS_ROWS))
            assert conn.execute(text("SELECT count(*) FROM calibration_roughness_groups")).scalar() == 4
    finally:
        bare.dispose()


WRONG_ROWS = {
    "ck_calibrations_type": "UPDATE calibrations SET type = 'otra' WHERE type = 'demanda'",
    "ck_calibrations_base": "UPDATE calibrations SET holdout_mae = 1, holdout_pairs = 1 WHERE type = 'demanda'",
    "ck_calibrations_holdout": "UPDATE calibrations SET holdout_mae = 'NaN' WHERE status = 'pechoso'",
    "ck_calibrations_roughness_status": (
        "UPDATE calibrations SET holdout_mae = NULL, holdout_pairs = NULL WHERE type = 'rugosidad' AND status = 'aprobado'"
    ),
    "ck_roughness_groups_identifiable": "UPDATE calibration_roughness_groups SET factor = 0.9 WHERE NOT is_identifiable",
    "ck_roughness_groups_factor": "UPDATE calibration_roughness_groups SET factor = 1.31 WHERE is_identifiable",
}


def test_the_database_refuses_what_would_not_be_true(temporary_database):  # noqa: F811
    url = temporary_database()
    command.upgrade(mig.configuration(url), ROUGHNESS)
    bare = build_engine(url)
    try:
        with bare.begin() as conn:
            for rows in (DATA, DEMAND_ROWS, ROUGHNESS_ROWS):
                conn.execute(text(rows))
            for constraint, change in WRONG_ROWS.items():
                with pytest.raises(DBAPIError, match=constraint), conn.begin_nested():
                    conn.execute(text(change))
    finally:
        bare.dispose()


def test_the_permissions_of_the_groups_are_the_same_after_every_start(temporary_database):  # noqa: F811
    url = temporary_database()
    command.upgrade(mig.configuration(url), LEAKS)
    mig.prepare_rls(url)
    mig.prepare_bi(url)
    command.upgrade(mig.configuration(url), ROUGHNESS)
    first = _photo(url)["permisos"]
    for _ in range(2):
        mig.prepare_rls(url)
        mig.prepare_bi(url)
        assert _photo(url)["permisos"] == first
    held = {
        (who, what) for kind, name, who, what in first if name == "calibration_roughness_groups" and kind == "table"
    }
    assert {x for x in held if x[0] in ("aquality_rls", "aquality_system")} == {
        (role, what) for role in ("aquality_rls", "aquality_system") for what in ("SELECT", "INSERT")
    }


# ─── E1c2: IPUF balance and Grafana demo flag ──────────────────────────────

IPUF = "0029_ipuf_balance"
IPUF_CODES = ("IANC_TECNICO_CRITICO", "IANC_TECNICO_ELEVADO", "PERDIDAS_REALES_TECNICO")
IPUF_ABOUT = (
    "ipuf_balances",
    "audit_rules",
    "aq_rls_permissions",
    "aq_grant_bi",
    "networks",
    "water_balance",
    "mv_network_nrw_daily",
)

IPUF_ROWS = """
    INSERT INTO ipuf_balances (network_id, period_start, period_end, inflow_m3, inflow_source,
                               billed_m3, billed_subscribers, created_by)
        SELECT id, '2026-01-01'::date, '2026-01-31'::date, 10000, 'macromedicion', 7500, 300,
               (SELECT MIN(id) FROM users)
          FROM networks WHERE code = 'sintetico_e1a'
"""


def test_the_ipuf_balance_goes_up_down_and_up_with_data(temporary_database):  # noqa: F811
    url = temporary_database()
    config = mig.configuration(url)
    command.upgrade(config, ROUGHNESS)
    mig.prepare_rls(url)
    mig.prepare_bi(url)
    bare = build_engine(url)
    try:
        with bare.begin() as conn:
            conn.execute(text(DATA))
            conn.execute(text(DEMAND_ROWS))
            conn.execute(text(ROUGHNESS_ROWS))
            conn.execute(
                text("""
                INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active, organization_id)
                SELECT id, 'sintetico_e1c2', 'sintetico_e1c2@prueba.invalid', 'SINTETICO', 'x', TRUE, 1
                  FROM roles WHERE name = 'admin'
            """)
            )
            data_before = _rows(conn)
            bi_before = conn.execute(
                text("SELECT has_column_privilege('grafana_bi', 'networks', 'is_demo', 'SELECT')")
            ).scalar()
            assert bi_before is False
        photo_before = _photo(url)

        command.upgrade(config, IPUF)
        photo_after = _photo(url)
        for part, lines in _changes(photo_before, photo_after).items():
            assert all(any(name in line for name in IPUF_ABOUT) for line in lines), (part, lines)
        with bare.begin() as conn:
            assert _bad_policies(conn) == {}
            untouched = {
                t: v for t, v in data_before.items() if t not in ("ipuf_balances", "audit_rules", "aq_rls_permissions")
            }
            assert _rows(conn, ("ipuf_balances", "audit_rules", "aq_rls_permissions")) == untouched
            seeded = {
                r.code: (r.max_value, r.confirmation_status, r.is_active)
                for r in conn.execute(
                    text(
                        "SELECT code, max_value::float8, confirmation_status, is_active "
                        "FROM audit_rules WHERE code = ANY(:c)"
                    ),
                    {"c": list(IPUF_CODES)},
                )
            }
            assert seeded == {
                "IANC_TECNICO_CRITICO": (30.0, "pendiente_revision_ingeniero", True),
                "IANC_TECNICO_ELEVADO": (20.0, "pendiente_revision_ingeniero", True),
                "PERDIDAS_REALES_TECNICO": (15.0, "pendiente_revision_ingeniero", True),
            }
            assert (
                conn.execute(
                    text("SELECT has_column_privilege('grafana_bi', 'networks', 'is_demo', 'SELECT')")
                ).scalar()
                is True
            )
            assert conn.execute(text("SELECT count(*) FROM water_balance WHERE nrw_source IS NOT NULL")).scalar() == 0
            with pytest.raises(DBAPIError), conn.begin_nested():
                conn.execute(
                    text(
                        "INSERT INTO water_balance (network_id, timestamp, nrw_source) "
                        "SELECT id, now(), 'modelo' FROM networks WHERE code = 'sintetico_e1a'"
                    )
                )
            conn.execute(text(IPUF_ROWS))
            with pytest.raises(DBAPIError) as refused, conn.begin_nested():
                conn.execute(text("DELETE FROM networks WHERE code = 'sintetico_e1a'"))
            assert is_network_with_history(refused.value)

        command.downgrade(config, ROUGHNESS)
        with bare.begin() as conn:
            assert _rows(conn) == data_before
            assert (
                conn.execute(
                    text("SELECT has_column_privilege('grafana_bi', 'networks', 'is_demo', 'SELECT')")
                ).scalar()
                is False
            )
        changes = _changes(photo_before, _photo(url))
        assert set(changes) <= {"secuencias"}, changes

        command.upgrade(config, IPUF)
        for part, lines in _changes(photo_after, _photo(url)).items():
            assert part in ("secuencias", "columnas", "comentarios"), (part, lines)
        with bare.begin() as conn:
            conn.execute(text(IPUF_ROWS))
            assert conn.execute(text("SELECT count(*) FROM ipuf_balances")).scalar() == 1
    finally:
        bare.dispose()


def test_the_permissions_of_ipuf_balances_are_the_same_after_every_start(temporary_database):  # noqa: F811
    url = temporary_database()
    command.upgrade(mig.configuration(url), ROUGHNESS)
    mig.prepare_rls(url)
    mig.prepare_bi(url)
    command.upgrade(mig.configuration(url), IPUF)
    first = _photo(url)["permisos"]
    for _ in range(2):
        mig.prepare_rls(url)
        mig.prepare_bi(url)
        assert _photo(url)["permisos"] == first
    held = {(who, what) for kind, name, who, what in first if name == "ipuf_balances" and kind == "table"}
    assert {x for x in held if x[0] in ("aquality_rls", "aquality_system")} == {
        (role, what) for role in ("aquality_rls", "aquality_system") for what in ("SELECT", "INSERT")
    }
