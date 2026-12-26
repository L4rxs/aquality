"""
F5 — Honest AI and single thresholds.

Done when:
- there is no fixed pressure threshold outside `audit_rules`;
- a network without telemetry produces no AI alerts.

The synthetic telemetry of these tests lives ONLY in the test database and is deleted at the
end (sensor `SENSOR_PRUEBA_F5`).
"""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import text

from api.core.database import SessionLocal
from api.services.regulatory import RegulatoryService, choose_min_pressure

ROOT = Path(__file__).resolve().parents[1]
SENSOR = None  # junction of san_carlos chosen by the fixture synthetic_sensor


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.rollback()
    s.close()


def _network(db, code):
    return (
        db.execute(text("SELECT id, population AS poblacion FROM networks WHERE code = :c"), {"c": code})
        .mappings()
        .first()
    )


# ── 1. Single thresholds ────────────────────────────────────────────────────

# Comparisons of pressure against a literal number, named thresholds and the text "N mca" in messages.
_PATTERNS = [
    # (comparing with 0 is the sign, not a threshold; *_pct is relative)
    re.compile(r"(presion|pressure|delta)(?!\w*pct)\w*\s*(<|>|<=|>=)\s*-?(?!0\b)\d+(\.\d+)?\b", re.I),
    re.compile(r"\b(UMBRAL\w*|THRESHOLD\w*|\w*PRESSURE_THRESHOLD\w*)\s*=\s*-?\d", re.I),
    re.compile(r"\b(umbral|threshold)(_alta|_high)?\s*=\s*\d", re.I),
    re.compile(r"\(\d+ mca\)"),
]


class TestNoFixedThresholds:
    def test_no_fixed_pressure_threshold_in_the_backend(self):
        findings = []
        for py in (ROOT / "src").rglob("*.py"):
            for n, line in enumerate(py.read_text(encoding="utf-8").splitlines(), 1):
                code = line.split("#", 1)[0]
                if any(p.search(code) for p in _PATTERNS):
                    findings.append(f"{py.relative_to(ROOT)}:{n}: {line.strip()}")
        assert not findings, "Umbral de presión fijo fuera de audit_rules:\n" + "\n".join(findings)

    def test_current_sql_views_read_audit_rules(self, db):
        for view_name in ("critical_nodes_view", "network_summary_view"):
            d = db.execute(text("SELECT pg_get_viewdef(CAST(:v AS regclass), true)"), {"v": view_name}).scalar()
            assert "network_min_pressure" in d, view_name
            assert not re.search(r"pressure\s*[<>]\s*\(?\d", d), f"{view_name} tiene un umbral fijo"

    def test_readers_use_the_regulatory_service(self):
        for path in (
            "src/epanet/simulator.py",
            "src/api/tasks/scenarios.py",
            "src/api/tasks/scada_tasks.py",
            "src/api/tasks/ai_tasks.py",
            "src/api/services/audit/service.py",
            "src/api/services/audit/rules_engine.py",
        ):
            source = (ROOT / path).read_text(encoding="utf-8")
            assert "regulatory" in source, path
        # A single reader: only the service (and the rule editing) read the table
        readers = [
            p for p in (ROOT / "src").rglob("*.py") if re.search(r"FROM\s+audit_rules", p.read_text(encoding="utf-8"))
        ]
        assert [p.name for p in readers] == ["regulatory.py"]

    @pytest.mark.parametrize("population", [None, 1000, 12500, 12501, 85000])
    def test_sql_and_python_choose_the_same_min_pressure(self, db, population):
        rid = db.execute(
            text("""
            INSERT INTO networks (code, name, department, population)
            VALUES ('prueba_f5_pob', 'Prueba F5', 'Prueba', :p) RETURNING id"""),
            {"p": population},
        ).scalar()
        sql = db.execute(text("SELECT network_min_pressure(:r)"), {"r": rid}).scalar()
        py = RegulatoryService(db).network_pressure_thresholds(rid)["minima"]["valor"]
        assert (float(sql) if sql is not None else None) == py
        # rollback in the fixture: the network does not stay

    def test_operational_rules_and_audit_are_separate(self, db):
        n = RegulatoryService(db)
        assert n.critical_drop()["valor"] == 5 and n.critical_drop()["estado"] == "pendiente_revision_ingeniero"
        assert n.remote_control_risk_drop()["valor"] == 10
        assert not any(r["escenario"] == "operacion" for r in n.audit_rules().values())
        assert {"CAIDA_CRITICA_OPERACION", "CAIDA_RIESGO_TELECONTROL"} <= set(n.rules())

    def test_rules_panel_lists_the_operational_ones(self, client, admin_token):
        r = client.get("/api/v1/auditoria/reglas", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 200
        assert "CAIDA_RIESGO_TELECONTROL" in {x["codigo"] for x in r.json()["reglas"]}

    def test_pure_min_pressure_matches_the_service(self, db):
        rules = RegulatoryService(db).rules()
        for population in (5000, 50000):
            assert (
                choose_min_pressure(rules, population)["valor_min"]
                == RegulatoryService(db).min_pressure(population)["valor"]
            )


# ── 2. Simulation alerts: grouped and with the current rule ─────────────────


def _simulation_alerts(db, network_id):
    return (
        db.execute(
            text("""
        SELECT type AS tipo, node_id AS nodo_id, threshold_used AS umbral_utilizado, description AS descripcion, detail AS detalle
          FROM alerts WHERE network_id = :r AND origin = 'simulacion' AND is_active
         ORDER BY type"""),
            {"r": network_id},
        )
        .mappings()
        .all()
    )


class TestSimulationAlerts:
    def test_one_alert_per_network_and_type(self, db):
        from epanet.simulator import simulate_network

        network = _network(db, "cerete")
        simulate_network("cerete")
        db.commit()
        rows = _simulation_alerts(db, network["id"])
        types = [f["tipo"] for f in rows]
        assert len(types) == len(set(types)), "una sola alerta vigente por tipo"
        minimum = RegulatoryService(db).network_pressure_thresholds(network["id"])["minima"]
        for f in rows:
            assert f["nodo_id"] is None
            d = f["detalle"]
            assert d["evidencia"] == "simulacion" and d["nodos_evaluados"] > 0
            assert 1 <= len(d["peores"]) <= 5 and d["nodos_afectados"] >= len(d["peores"])
            if f["tipo"] == "presion_baja":
                assert float(f["umbral_utilizado"]) == minimum["valor"] and d["regla"] == minimum["regla"]
                assert f"{d['nodos_afectados']} de {d['nodos_evaluados']} nodos" in f["descripcion"]
        # Junctions only: reservoirs and tanks do not count
        nodes = {p["nodo_id"] for f in rows for p in f["detalle"]["peores"]}
        node_types = {
            r[0]
            for r in db.execute(
                text("SELECT DISTINCT type AS tipo FROM nodes WHERE network_id = :r AND id = ANY(:ids)"),
                {"r": network["id"], "ids": list(nodes)},
            )
        }
        assert node_types <= {"junction"}

    def test_changing_a_confirmed_rule_changes_the_alerts(self, db):
        """Fact of F5: the next simulation uses the new value of audit_rules."""
        from epanet.simulator import simulate_network

        network = _network(db, "cerete")
        code = RegulatoryService(db).min_pressure(network["poblacion"])["regla"]
        original = (
            db.execute(text("SELECT min_value AS valor_min, version FROM audit_rules WHERE code = :c"), {"c": code})
            .mappings()
            .first()
        )
        try:
            simulate_network("cerete")
            before = {f["tipo"]: f for f in _simulation_alerts(db, network["id"])}
            db.commit()
            db.execute(text("UPDATE audit_rules SET min_value = 1.0 WHERE code = :c"), {"c": code})
            db.commit()
            simulate_network("cerete")
            after = {f["tipo"]: f for f in _simulation_alerts(db, network["id"])}
            db.commit()
            assert "presion_baja" in before
            new_item = after.get("presion_baja")
            assert new_item is None or float(new_item["umbral_utilizado"]) == 1.0
            assert (
                new_item is None
                or new_item["detalle"]["nodos_afectados"] < before["presion_baja"]["detalle"]["nodos_afectados"]
            )
        finally:
            db.execute(
                text("UPDATE audit_rules SET min_value = :v, version = :ver WHERE code = :c"),
                {"v": original["valor_min"], "ver": original["version"], "c": code},
            )
            db.commit()
            simulate_network("cerete")

    def test_network_without_population_does_not_evaluate_min_pressure(self, db):
        from epanet.simulator import check_alerts

        # F10b: check_alerts writes in the received session and does not commit
        before = db.execute(text("SELECT COUNT(*) FROM alerts WHERE network_id = 1")).scalar()
        without = {"valor": None, "regla": None, "nota": "sin población", "estado": None}
        try:
            n = check_alerts(db, 1, datetime.now(UTC), thresholds={"minima": without, "maxima": without})
            after = db.execute(text("SELECT COUNT(*) FROM alerts WHERE network_id = 1")).scalar()
            assert n == 0 and after == before
        finally:
            db.rollback()


# ── 3. AI only on real telemetry ────────────────────────────────────────────


@pytest.fixture
def synthetic_sensor():
    """
    Hourly telemetry of 7 days at a junction of san_carlos (only in the test database; deleted at
    the end). Returns (network_id, node).
    """
    global SENSOR
    with SessionLocal() as s:
        network_id = _network(s, "san_carlos")["id"]
        SENSOR = s.execute(
            text("SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' ORDER BY id LIMIT 1"),
            {"r": network_id},
        ).scalar()
        assert not s.execute(
            text("SELECT 1 FROM telemetry_averages WHERE network_id = :r AND node_id = :n"),
            {"r": network_id, "n": SENSOR},
        ).first(), "el nodo de prueba ya tiene telemetría"

    def load(values):
        now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        n = len(values)
        with SessionLocal() as s:
            s.execute(
                text("DELETE FROM telemetry_averages WHERE network_id = :r AND node_id = :n"),
                {"r": network_id, "n": SENSOR},
            )
            s.execute(
                text("""
                INSERT INTO telemetry_averages (network_id, node_id, window_start, window_end, sensor_type,
                                                  mean_value, min_value, max_value, samples)
                VALUES (:r, :n, :ini, :fin, 'presion', :v, :v, :v, 12)"""),
                [
                    {
                        "r": network_id,
                        "n": SENSOR,
                        "ini": now - timedelta(hours=n - 1 - i),
                        "fin": now - timedelta(hours=n - 2 - i),
                        "v": float(v),
                    }
                    for i, v in enumerate(values)
                ],
            )
            s.commit()
        return network_id

    yield load
    with SessionLocal() as s:
        s.execute(
            text("DELETE FROM telemetry_averages WHERE network_id = :r AND node_id = :n"),
            {"r": network_id, "n": SENSOR},
        )
        s.execute(
            text("DELETE FROM alerts WHERE network_id = :r AND node_id = :n AND origin = 'ia_telemetria'"),
            {"r": network_id, "n": SENSOR},
        )
        s.commit()


def _series_of(seed=0, drop=0.0):
    h = np.arange(24 * 7)
    x = 30 + 8 * np.sin(2 * np.pi * h / 24) + np.random.default_rng(seed).normal(0, 0.5, len(h))
    if drop:
        x[-10:] -= drop
    return x


class TestAITelemetryOnly:
    def test_network_without_telemetry_produces_no_ai_alerts(self, db, client, admin_token):
        from api.tasks.ai_tasks import detect_stumpy_anomalies

        with_data = {
            r[0]
            for r in db.execute(
                text("SELECT DISTINCT network_id AS red_id FROM telemetry_averages WHERE sensor_type = 'presion'")
            )
        }
        before = db.execute(text("SELECT COUNT(*) FROM alerts WHERE origin = 'ia_telemetria'")).scalar()
        res = detect_stumpy_anomalies()
        assert res["estado"] == "completado"
        for r in res["redes"]:
            if r["red_id"] not in with_data:
                assert r["estado"] == "sin_datos" and r["alertas"] == 0
                assert r["mensaje"] == "Sin datos de sensores: la detección requiere telemetría real"
        assert db.execute(text("SELECT COUNT(*) FROM alerts WHERE origin = 'ia_telemetria'")).scalar() == before

        network = _network(db, "cerete")["id"]
        e = client.get(f"/api/v1/ia/estado?red_id={network}", headers={"Authorization": f"Bearer {admin_token}"})
        assert e.status_code == 200
        if network not in with_data:
            assert e.json()["deteccion"] == {
                **e.json()["deteccion"],
                "disponible": False,
                "mensaje": "Sin datos de sensores: la detección requiere telemetría real",
            }

    def test_ai_status_requires_a_session_and_an_existing_network(self, client, admin_token):
        assert client.get("/api/v1/ia/estado?red_id=1").status_code == 401
        r = client.get("/api/v1/ia/estado?red_id=999999", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 404

    def test_without_telemetry_there_is_no_forecast(self, db, client, admin_token):
        from api.tasks.ai_tasks import train_nhits

        network = _network(db, "cerete")["id"]
        r = client.get(
            f"/api/v1/kpis/prediccion_demanda?nodos=J-1&red_id={network}",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r.status_code == 200 and r.json()["sin_telemetria"] is True
        assert r.json()["predicciones"] == [] and "telemetría real" in r.json()["mensaje"]
        if not db.execute(text("SELECT 1 FROM telemetry_averages WHERE sensor_type = 'caudal' LIMIT 1")).first():
            assert "sin entrenar" in train_nhits()

    def test_the_ai_does_not_read_simulation_results(self):
        for path in ("src/api/tasks/ai_tasks.py", "src/api/routers/kpis.py"):
            assert not re.search(r"FROM\s+simulation_results", (ROOT / path).read_text(encoding="utf-8")), path

    def test_repeated_pattern_is_not_an_anomaly(self, synthetic_sensor):
        """With the earlier 95th percentile, any series had 'anomalies'."""
        from api.tasks.ai_tasks import detect_stumpy_anomalies

        network = synthetic_sensor(_series_of(seed=1))
        res = next(r for r in detect_stumpy_anomalies()["redes"] if r["red_id"] == network)
        assert res["estado"] == "evaluada" and res["sensores"] >= 1
        with SessionLocal() as s:
            assert (
                s.execute(
                    text("SELECT COUNT(*) FROM alerts WHERE node_id = :n AND origin = 'ia_telemetria'"), {"n": SENSOR}
                ).scalar()
                == 0
            )

    def test_telemetry_drop_raises_an_alert_with_evidence(self, synthetic_sensor):
        from api.tasks.ai_tasks import detect_stumpy_anomalies

        network = synthetic_sensor(_series_of(seed=2, drop=12))
        detect_stumpy_anomalies()
        with SessionLocal() as s:
            rows = (
                s.execute(
                    text(
                        "SELECT type AS tipo, origin AS origen, detail AS detalle FROM alerts WHERE node_id = :n AND origin = 'ia_telemetria'"
                    ),
                    {"n": SENSOR},
                )
                .mappings()
                .all()
            )
            minimum = RegulatoryService(s).network_pressure_thresholds(network)["minima"]
        assert len(rows) == 1 and rows[0]["origen"] == "ia_telemetria"
        d = rows[0]["detalle"]
        assert d["evidencia"] == "telemetria" and d["puntaje"] > d["factor"] * d["referencia"]
        assert d["regla_presion_minima"]["valor"] == minimum["valor"]
        # The second pass does not duplicate
        detect_stumpy_anomalies()
        with SessionLocal() as s:
            assert (
                s.execute(
                    text("SELECT COUNT(*) FROM alerts WHERE node_id = :n AND origin = 'ia_telemetria'"), {"n": SENSOR}
                ).scalar()
                == 1
            )

    @pytest.mark.parametrize("seed", range(10))
    def test_synthetic_discordance(self, seed):
        from api.tasks.ai_tasks import evaluate_discordance

        assert evaluate_discordance(_series_of(seed)) is None
        assert evaluate_discordance(_series_of(seed, drop=12)) is not None

    def test_short_series_is_not_evaluated(self):
        from api.tasks.ai_tasks import evaluate_discordance

        assert evaluate_discordance(_series_of()[:48]) is None


# ── 4. Labelled history and honest data ─────────────────────────────────────


class TestHistoryAndSummary:
    def test_ai_alerts_on_simulation_are_inactive(self, db):
        assert (
            db.execute(text("SELECT COUNT(*) FROM alerts WHERE origin = 'ia_sobre_simulacion' AND is_active")).scalar()
            == 0
        )
        assert db.execute(text("SELECT COUNT(*) FROM alerts WHERE origin IS NULL")).scalar() == 0

    def test_list_filters_by_origin(self, client, admin_token):
        r = client.get(
            "/api/v1/alertas/?origen=simulacion&limit=200", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert r.status_code == 200
        assert all(a["origen"] == "simulacion" for a in r.json()["alertas"])

    def test_summary_without_an_invented_breakdown(self, client, admin_token, db):
        network = _network(db, "cerete")["id"]
        r = client.get(
            f"/api/v1/overview/dashboard?red_id={network}", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert r.status_code == 200
        ai = r.json()["ia"]
        if not ai["deteccion_disponible"]:
            assert ai["stumpy_anomalias_7d"] is None and ai["stumpy_breakdown"] is None
            assert ai["mensaje_sin_sensores"].startswith("Sin datos de sensores")
        assert r.json()["ia_precision_mape"] is None or isinstance(r.json()["ia_precision_mape"], float)

    def test_sample_kpis_summary_removed(self, client, admin_token):
        assert client.get("/api/v1/kpis/resumen", headers={"Authorization": f"Bearer {admin_token}"}).status_code == 404


class TestMapThresholds:
    def test_network_pressure_thresholds_come_from_audit_rules(self, client, admin_token, db):
        network = _network(db, "cerete")
        r = client.get(
            f"/api/v1/red/umbrales-presion?red_id={network['id']}", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert r.status_code == 200
        expected = RegulatoryService(db).network_pressure_thresholds(network["id"])
        assert r.json()["minima"]["valor"] == expected["minima"]["valor"]
        assert r.json()["maxima"]["regla"] == "P_MAX_EST"
        assert client.get(f"/api/v1/red/umbrales-presion?red_id={network['id']}").status_code == 401

    def test_frontend_without_fixed_pressure_thresholds(self):
        src = ROOT / "frontend" / "aquality-web" / "src"
        findings = []
        pattern = re.compile(r"PRESION_(ALARMA|ADVERTENCIA)_MCA|\"presion_actual\"\]\s*,\s*\d")
        for f in list(src.rglob("*.ts")) + list(src.rglob("*.tsx")):
            if "lib/demo" in f.as_posix():
                continue  # data of the labelled demo
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if pattern.search(line):
                    findings.append(f"{f.relative_to(ROOT)}:{n}")
        assert not findings, findings


class TestOverviewWithoutContradictions:
    """F27b: "Modelo calibrado" only with an approved calibration; the last load is the model's."""

    def test_calibrated_comes_from_an_approved_calibration(self, client, admin_token, db):
        network = _network(db, "cerete")["id"]
        approved = (
            db.execute(
                text("SELECT 1 FROM calibrations WHERE network_id = :m AND approved_at IS NOT NULL"), {"m": network}
            ).first()
            is not None
        )
        r = client.get(
            f"/api/v1/overview/dashboard?red_id={network}", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert r.status_code == 200
        m = r.json()["modelo_epanet"]
        assert m["calibrado"] is approved
        latest = db.execute(
            text("SELECT max(created_at) FROM model_versions WHERE network_id = :m"), {"m": network}
        ).scalar()
        assert m["ultima_carga_inp"] == (latest.isoformat() if latest else None)
