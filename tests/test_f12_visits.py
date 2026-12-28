"""
F12 — Preparing field visits from the office.

- Suggestions with their reasons (confidence and Monte Carlo band, audit, grouped F5 alerts and
  recent shutdowns); removing and adding points by hand.
- Expected pressure: simulation of the active model at the planned time with its band; without it,
  "Sin simulación para esa hora".
- Printable PDF with table, coordinates, pressure and band, instrument, space for reading and time,
  sketch and QR to the online link.
- Read-only link: token limited to the plan, with an expiry, revocable, in access_logs and with
  access to nothing else (see also the cross-cutting F2 test).
- Readings in /field against the plan, and closing with what was covered, what is pending and the
  change in confidence. Roles: ingeniero/admin edit, operador reads.
- "Hecho cuando": a 15-point plan is created, printed and closed with its readings, and the
  confidence summary reflects the nodes in N3.

The data created (plans, readings, findings, alerts and test tasks) are deleted at the end and the
confidence of the network is recomputed.
"""

import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from api.core import rls
from api.core.database import SessionLocal
from api.services import visits as svc
from api.services.confidence import recompute_levels
from tests.auth_util import token_for
from tests.f27_signature_util import pdf_text
from tests.test_f02_access_security import _create_user

ROOT = Path(__file__).resolve().parent.parent
NETWORK_CODE = "cienaga_de_oro"  # 21 nodes: a 15-point plan fits


def _h(tok):
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture(scope="module")
def network_id():
    with SessionLocal() as db:
        rid = db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": NETWORK_CODE}).scalar()
        if rid is None:
            pytest.skip(f"La red {NETWORK_CODE} no está importada en la base de pruebas")
        n = db.execute(
            text("SELECT COUNT(*) FROM nodes WHERE network_id = :r AND type = 'junction'"), {"r": rid}
        ).scalar()
        assert n >= 15
    return rid


@pytest.fixture(scope="module")
def tokens():
    out = {}
    for role in ("ingeniero", "operador", "gerencia", "admin"):
        u = f"f12_{role}"
        _create_user(u, f"ClaveF12{role.title()}!2026", role)
        out[role] = token_for(u)
    return out


@pytest.fixture
def clean(network_id):
    """Deletes what the test creates in the network and recomputes its confidence."""
    created_items = {"plans": [], "alerts": [], "projects": [], "tasks": []}
    yield created_items
    with SessionLocal() as db:
        db.execute(text("DELETE FROM field_measurements WHERE visit_plan_id = ANY(:p)"), {"p": created_items["plans"]})
        db.execute(text("DELETE FROM visit_plans WHERE id = ANY(:p)"), {"p": created_items["plans"]})
        db.execute(text("DELETE FROM alerts WHERE id = ANY(:a)"), {"a": created_items["alerts"]})
        db.execute(text("DELETE FROM audit_projects WHERE id = ANY(:a)"), {"a": created_items["projects"]})
        db.execute(text("DELETE FROM async_tasks WHERE id = ANY(:t)"), {"t": created_items["tasks"]})
        db.commit()
        recompute_levels(db, network_id)


def _create(client, tok, network_id, clean, **extra):
    body = {"network_id": network_id, "name": "Plan de prueba F12", "visit_date": "2026-11-25T09:00:00-05:00"}
    body.update(extra)
    r = client.post("/api/v1/visits/plans", headers=_h(tok), json=body)
    assert r.status_code == 201, r.text
    clean["plans"].append(r.json()["id"])
    return r.json()


def _junctions(network_id, count):
    with SessionLocal() as db:
        return [
            r[0]
            for r in db.execute(
                text(
                    "SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' AND is_active ORDER BY id LIMIT :n"
                ),
                {"r": network_id, "n": count},
            )
        ]


def _wait_for_plan_task(plan_id, limit_s=120.0):
    """
    Waits for the end of the simulation that creating the plan enqueued in the worker.

    Without this, a real worker that finishes after the in-process simulation rewrites the status of the
    plan (e.g. the model hash the test altered on purpose) and the result depends on who arrives last.
    Without a worker the task stays PENDIENTE: it stops waiting at the limit.
    """
    import time

    end = time.monotonic() + limit_s
    while time.monotonic() < end:
        with SessionLocal() as db:
            status = db.execute(
                text("""
                SELECT t.status FROM visit_plans p JOIN async_tasks t ON t.id = p.simulation_task_id
                 WHERE p.id = :p
            """),
                {"p": plan_id},
            ).scalar()
        if status is None or status in ("COMPLETED", "FAILED"):
            return
        time.sleep(0.5)


def _simulate(plan_id):
    """Runs the simulation of the plan in the process, after the worker's one if there is any."""
    from api.services.audit.opinion import file_sha256
    from api.tasks.scenarios import _get_base_inp_path

    _wait_for_plan_task(plan_id)
    path = _get_base_inp_path(NETWORK_CODE)
    with SessionLocal() as db:
        return svc.simulate(db, plan_id, path, file_sha256(path))


# =============================================================================
# Schema and deployment
# =============================================================================


class TestSchema:
    def test_migration_at_the_base_revision(self):
        # F9: 027 stayed as the last one of the legacy chain and inside the Alembic base revision
        assert (ROOT / "sql" / "legacy" / "027_planes_visita.sql").exists()
        from scripts.legacy_schema import SQL_ORDER

        assert SQL_ORDER[-1] == "027_planes_visita.sql"
        base = (ROOT / "alembic" / "sql" / "0001_esquema_base.sql").read_text(encoding="utf-8")
        assert "CREATE TABLE public.planes_visita_enlaces" in base

    def test_new_names_without_municipio(self):
        sql = (ROOT / "sql" / "legacy" / "027_planes_visita.sql").read_text().lower()
        # The existing table and column are only REFERENCED until F13
        leftovers = sql.replace("municipios(id)", "").replace("nodos(municipio_id, id)", "")
        lines = [ln for ln in leftovers.splitlines() if "municipio" in ln and not ln.strip().startswith("--")]
        assert not lines, lines
        for f in ("src/api/services/visits.py", "src/api/routers/visits.py", "src/api/services/visit_pdf.py"):
            code = (ROOT / f).read_text()
            assert "municipio_id:" not in code and "def municipio" not in code, f

    def test_task_in_the_interactive_queue_with_a_limit(self):
        from core.celery_app import LIMITS, celery_app

        name = "api.tasks.visit_tasks.simulate_visit_plan"
        assert name in LIMITS
        path = celery_app.amqp.router.route({}, name)
        assert path["queue"].name == "simulation_interactive"


# =============================================================================
# Sugerencias
# =============================================================================


class TestSuggestions:
    def test_reasons_from_each_source(self, client, tokens, network_id, clean):
        with SessionLocal() as db:
            nodes = [
                r[0]
                for r in db.execute(
                    text("SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' AND is_active ORDER BY id"),
                    {"r": network_id},
                )
            ]
            wide_band, narrow_band, n_aud, n_alert, n_shutdown = nodes[:5]
            db.execute(
                text("""
                UPDATE node_confidence SET estimated_min_pressure = :a, estimated_max_pressure = :b, reference_hour = 7
                 WHERE network_id = :r AND node_id = :n
            """),
                [
                    {"a": 10, "b": 19, "r": network_id, "n": wide_band},
                    {"a": 10, "b": 11, "r": network_id, "n": narrow_band},
                ],
            )
            pid = db.execute(
                text("""
                INSERT INTO audit_projects (name, type, target_network_id, file_name, file_sha256,
                                            file_path, source_crs, detected_crs, diagnosis, network_geojson)
                VALUES ('Ampliación F12', 'ampliacion', :r, 'x.inp', :h, '/tmp/x.inp', 'EPSG:4326', TRUE, '{}', '{}')
                RETURNING id
            """),
                {"r": network_id, "h": "0" * 64},
            ).scalar()
            clean["projects"].append(pid)
            run = db.execute(
                text("""
                INSERT INTO audit_runs (project_id, status, completed_at) VALUES (:p, 'completado', NOW()) RETURNING id
            """),
                {"p": pid},
            ).scalar()
            db.execute(
                text("""
                INSERT INTO audit_findings (run_id, project_id, scenario, severity, element_type, element_id, message)
                VALUES (:run, :p, 'empalme', 'incumple', 'red_existente', :n, 'Queda bajo la presión mínima con el empalme')
            """),
                {"run": run, "p": pid, "n": n_aud},
            )
            aid = db.execute(
                text("""
                INSERT INTO alerts (network_id, type, severity, description, origin, detail)
                VALUES (:r, 'presion_baja', 'warning', 'prueba F12', 'simulacion', CAST(:d AS JSONB)) RETURNING id
            """),
                {"r": network_id, "d": json.dumps({"peores": [{"nodo_id": n_alert, "presion_mca": 9.1}]})},
            ).scalar()
            clean["alerts"].append(aid)
            tid = f"f12-cierre-{uuid.uuid4()}"
            db.execute(
                text("""
                INSERT INTO async_tasks (id, task_type, reference_id, network_id, status, result)
                VALUES (:t, 'cierre', :r, :r, 'COMPLETED', CAST(:res AS JSONB))
            """),
                {
                    "t": tid,
                    "r": network_id,
                    "res": json.dumps(
                        {
                            "estado": "completado",
                            "tuberia_id": "P_F12",
                            "nodos": [
                                {"id": n_shutdown, "estado": "sin_servicio"},
                                {"id": nodes[6], "estado": "sin_cambio"},
                            ],
                        }
                    ),
                },
            )
            clean["tasks"].append(tid)
            # The same stretch analysed again (older) does not duplicate the reason
            tid2 = f"f12-cierre-{uuid.uuid4()}"
            db.execute(
                text("""
                INSERT INTO async_tasks (id, task_type, reference_id, network_id, status, result, created_at)
                VALUES (:t, 'cierre', :r, :r, 'COMPLETED', CAST(:res AS JSONB), NOW() - INTERVAL '1 day')
            """),
                {
                    "t": tid2,
                    "r": network_id,
                    "res": json.dumps(
                        {
                            "estado": "completado",
                            "tuberia_id": "P_F12",
                            "nodos": [{"id": n_shutdown, "estado": "sin_servicio"}],
                        }
                    ),
                },
            )
            clean["tasks"].append(tid2)
            db.commit()
        try:
            r = client.get(
                f"/api/v1/visits/suggestions?network_id={network_id}&limit=60", headers=_h(tokens["ingeniero"])
            )
            assert r.status_code == 200, r.text
            by = {s["node_id"]: s for s in r.json()["suggestions"]}
            types = lambda n: {m["type"] for m in by[n]["reasons"]}  # noqa: E731
            text_value = lambda n: " ".join(m["text"] for m in by[n]["reasons"])  # noqa: E731
            assert "puesto 1 de" in text_value(wide_band) and "9,0 mca" in text_value(wide_band)
            assert by[wide_band]["score"] > by[narrow_band]["score"]
            assert "auditoria" in types(n_aud) and "■ Incumple" in text_value(n_aud)
            assert "alerta" in types(n_alert) and f"#{aid}" in text_value(n_alert)
            assert (
                "cierre" in types(n_shutdown)
                and "P_F12" in text_value(n_shutdown)
                and "sin servicio" in text_value(n_shutdown)
            )
            assert sum(1 for m in by[n_shutdown]["reasons"] if m["type"] == "cierre") == 1
            assert "cierre" not in types(nodes[6]) if nodes[6] in by else True
            # No invented evidence: each suggestion has at least one reason
            assert all(s["reasons"] for s in r.json()["suggestions"])
        finally:
            with SessionLocal() as db:
                db.execute(
                    text("""
                    UPDATE node_confidence SET estimated_min_pressure = NULL, estimated_max_pressure = NULL,
                           reference_hour = NULL WHERE network_id = :r AND node_id = ANY(:n)
                """),
                    {"r": network_id, "n": [wide_band, narrow_band]},
                )
                db.commit()

    def test_n3_is_not_suggested_by_confidence(self, network_id):
        with SessionLocal() as db:
            cand = {}
            svc._confidence_reasons(db, network_id, cand)
            n3 = {
                r[0]
                for r in db.execute(
                    text("SELECT node_id FROM node_confidence WHERE network_id = :r AND level >= 2"),
                    {"r": network_id},
                )
            }
            assert not (n3 & set(cand))

    def test_roles(self, client, tokens, network_id):
        assert (
            client.get(
                f"/api/v1/visits/suggestions?network_id={network_id}", headers=_h(tokens["operador"])
            ).status_code
            == 403
        )
        assert (
            client.get(f"/api/v1/visits/suggestions?network_id={network_id}", headers=_h(tokens["admin"])).status_code
            == 200
        )
        assert (
            client.get("/api/v1/visits/suggestions?network_id=999999", headers=_h(tokens["admin"])).status_code == 404
        )


# =============================================================================
# Plan: creation, editing and roles
# =============================================================================


class TestPlan:
    def test_create_with_suggestions_and_edit_points_by_hand(self, client, tokens, network_id, clean):
        d = _create(client, tokens["ingeniero"], network_id, clean, limit=5)
        assert len(d["points"]) == 5 and all(p["origin"] == "sugerido" for p in d["points"])
        assert d["local_hour"] == 9 and d["status"] == "abierto"
        assert d["initial_confidence"]["count"]
        # quitar uno
        removed = d["points"][0]
        r = client.delete(f"/api/v1/visits/plans/{d['id']}/points/{removed['id']}", headers=_h(tokens["ingeniero"]))
        assert r.status_code == 200 and removed["node_id"] not in [p["node_id"] for p in r.json()["points"]]
        # add by hand one that was not there
        with SessionLocal() as db:
            free = db.execute(
                text("""
                SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' AND is_active
                   AND id <> ALL(:ya) ORDER BY id DESC LIMIT 1
            """),
                {"r": network_id, "ya": [p["node_id"] for p in r.json()["points"]]},
            ).scalar()
        r = client.post(
            f"/api/v1/visits/plans/{d['id']}/points",
            headers=_h(tokens["ingeniero"]),
            json={"node_id": free, "access": "Hidrante frente a la iglesia", "instrument": "Manómetro 0-60 mca"},
        )
        assert r.status_code == 201, r.text
        new_item = next(p for p in r.json()["points"] if p["node_id"] == free)
        assert new_item["origin"] == "manual" and new_item["access"] == "Hidrante frente a la iglesia"
        assert r.json()["simulation"]["is_current"] is False  # adding a point forces a new simulation
        # repetido → 409; tanque → 422; inexistente → 404
        assert (
            client.post(
                f"/api/v1/visits/plans/{d['id']}/points", headers=_h(tokens["ingeniero"]), json={"node_id": free}
            ).status_code
            == 409
        )
        with SessionLocal() as db:
            tank = db.execute(
                text("SELECT id FROM nodes WHERE network_id = :r AND type <> 'junction' LIMIT 1"), {"r": network_id}
            ).scalar()
        assert (
            client.post(
                f"/api/v1/visits/plans/{d['id']}/points", headers=_h(tokens["ingeniero"]), json={"node_id": tank}
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/api/v1/visits/plans/{d['id']}/points",
                headers=_h(tokens["ingeniero"]),
                json={"node_id": "NO_EXISTE_F12"},
            ).status_code
            == 404
        )
        # editar acceso e instrumento
        r = client.patch(
            f"/api/v1/visits/plans/{d['id']}/points/{new_item['id']}",
            headers=_h(tokens["ingeniero"]),
            json={"access": "", "instrument": "Data-logger"},
        )
        p = next(x for x in r.json()["points"] if x["id"] == new_item["id"])
        assert p["access"] is None and p["instrument"] == "Data-logger"

    def test_create_with_chosen_nodes(self, client, tokens, network_id, clean):
        with SessionLocal() as db:
            nodes = [
                r[0]
                for r in db.execute(
                    text("SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' ORDER BY id LIMIT 3"),
                    {"r": network_id},
                )
            ]
        d = _create(client, tokens["admin"], network_id, clean, nodes=nodes)
        assert [p["node_id"] for p in d["points"]] == nodes
        assert (
            client.post(
                "/api/v1/visits/plans",
                headers=_h(tokens["admin"]),
                json={
                    "network_id": network_id,
                    "name": "Sin zona",
                    "visit_date": "2026-11-25T09:00:00",
                    "nodes": nodes,
                },
            ).status_code
            == 422
        )

    @pytest.mark.parametrize("edit", ["add", "update", "remove"])
    def test_editing_a_point_does_not_deadlock_with_the_simulation(self, client, tokens, network_id, clean, edit):
        """The simulation locks the plan and then its points; an edit takes them in the same order and waits."""
        plan = _create(client, tokens["ingeniero"], network_id, clean, nodes=_junctions(network_id, 2))
        plan_id, point_id = plan["id"], plan["points"][0]["id"]
        other_node = _junctions(network_id, 3)[2]
        errors: list[Exception] = []
        pids: list[int] = []

        def run_edit():
            with rls.context(rls.SYSTEM), SessionLocal() as s:
                pids.append(s.execute(text("SELECT pg_backend_pid()")).scalar_one())
                try:
                    if edit == "add":
                        svc.add_point(s, plan_id, other_node, None, None)
                    elif edit == "update":
                        svc.update_point(s, plan_id, point_id, "Acceso ficticio", True, None)
                    else:
                        svc.remove_point(s, plan_id, point_id)
                    s.commit()
                except (SQLAlchemyError, svc.PlanError) as exc:
                    errors.append(exc)

        thread = threading.Thread(target=run_edit)
        with SessionLocal() as sim, SessionLocal() as watch:
            # What `simulate` does when it stores its result
            sim.execute(text("SELECT 1 FROM visit_plans WHERE id = :p FOR UPDATE"), {"p": plan_id})
            thread.start()
            deadline = time.monotonic() + 20
            waiting = False
            while not waiting and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.05)
                if pids:
                    waiting = watch.execute(
                        text("SELECT cardinality(pg_blocking_pids(:x)) > 0"), {"x": pids[0]}
                    ).scalar_one()
            assert waiting, "la edición debe esperar a que la simulación suelte el plan"
            sim.execute(
                text("UPDATE visit_plan_points SET expected_pressure_mwc = 1 WHERE plan_id = :p"), {"p": plan_id}
            )
            sim.commit()
        thread.join(20)
        assert not thread.is_alive() and errors == []

    def test_roles(self, client, tokens, network_id, clean):
        body = {"network_id": network_id, "name": "Plan operador", "visit_date": "2026-11-25T09:00:00-05:00"}
        assert client.post("/api/v1/visits/plans", headers=_h(tokens["operador"]), json=body).status_code == 403
        assert client.post("/api/v1/visits/plans", headers=_h(tokens["gerencia"]), json=body).status_code == 403
        d = _create(client, tokens["ingeniero"], network_id, clean, limit=2)
        pid = d["id"]
        op = _h(tokens["operador"])
        assert client.get(f"/api/v1/visits/plans/{pid}", headers=op).status_code == 200
        assert client.get(f"/api/v1/visits/plans?network_id={network_id}", headers=op).status_code == 200
        assert client.get(f"/api/v1/visits/plans/{pid}", headers=_h(tokens["gerencia"])).status_code == 403
        for method, url, body in [
            ("PATCH", f"/api/v1/visits/plans/{pid}", {"name": "otro"}),
            ("POST", f"/api/v1/visits/plans/{pid}/points", {"node_id": "x"}),
            ("POST", f"/api/v1/visits/plans/{pid}/links", {"days": 1}),
            ("POST", f"/api/v1/visits/plans/{pid}/pdf", {}),
            ("POST", f"/api/v1/visits/plans/{pid}/simulate", None),
            ("POST", f"/api/v1/visits/plans/{pid}/close", {"confirm_pending": True}),
            ("DELETE", f"/api/v1/visits/plans/{pid}/points/{d['points'][0]['id']}", None),
        ]:
            assert client.request(method, url, headers=op, json=body).status_code == 403, url
        listing = client.get(f"/api/v1/visits/plans?network_id={network_id}", headers=op).json()["plans"]
        assert any(p["id"] == pid and p["points"] == 2 for p in listing)


# =============================================================================
# Expected pressure at the time of the visit
# =============================================================================


class TestExpectedPressure:
    def test_simulation_at_the_visit_hour_with_band(self, client, tokens, network_id, clean):
        import wntr

        from api.tasks.scenarios import _get_base_inp_path

        d = _create(client, tokens["ingeniero"], network_id, clean, limit=4, visit_date="2026-11-25T14:30:00-05:00")
        res = _simulate(d["id"])
        assert res["hora"] == 14 and not res["sin_resultado"]
        d = client.get(f"/api/v1/visits/plans/{d['id']}", headers=_h(tokens["operador"])).json()
        assert d["simulation"]["is_current"] and d["simulation"]["hour"] == 14
        assert d["simulation"]["assumptions"]["hour_criterion"] == "hora_objetivo"
        # Same value as an independent run of the model at 14:00
        wn = wntr.network.WaterNetworkModel(_get_base_inp_path(NETWORK_CODE))
        wn.options.time.duration = 24 * 3600
        wn.options.time.hydraulic_timestep = wn.options.time.report_timestep = 3600
        tmp = Path(os.environ.get("TMPDIR", "/tmp")) / f"f12_{uuid.uuid4().hex}"
        tmp.mkdir()
        try:
            pres = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=str(tmp / "x")).node["pressure"].loc[14 * 3600]
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        for p in d["points"]:
            assert p["expected_pressure_mwc"] == pytest.approx(float(pres[p["node_id"]]), abs=1e-3)
            assert p["band_min_mwc"] <= p["band_max_mwc"]
            assert p["without_simulation"] is None

    def test_without_simulation_it_says_so_and_does_not_estimate(self, client, tokens, network_id, clean):
        d = _create(client, tokens["ingeniero"], network_id, clean, limit=2)
        _wait_for_plan_task(d["id"])
        with SessionLocal() as db:
            db.execute(
                text("UPDATE visit_plans SET simulation_status = 'error', simulation_error = 'prueba' WHERE id = :p"),
                {"p": d["id"]},
            )
            db.commit()
        d2 = client.get(f"/api/v1/visits/plans/{d['id']}", headers=_h(tokens["ingeniero"])).json()
        for p in d2["points"]:
            assert p["expected_pressure_mwc"] is None and p["band_min_mwc"] is None
            assert p["without_simulation"].startswith("Sin simulación para esa hora")

    def test_changed_model_invalidates_the_simulation(self, client, tokens, network_id, clean):
        d = _create(client, tokens["ingeniero"], network_id, clean, limit=2)
        _simulate(d["id"])
        with SessionLocal() as db:
            db.execute(
                text("UPDATE visit_plans SET simulation_model_sha256 = :s WHERE id = :p"),
                {"s": "f" * 64, "p": d["id"]},
            )
            db.commit()
        d2 = client.get(f"/api/v1/visits/plans/{d['id']}", headers=_h(tokens["ingeniero"])).json()
        assert not d2["simulation"]["is_current"] and "modelo activo cambió" in d2["simulation"]["reason"]
        assert all(p["expected_pressure_mwc"] is None for p in d2["points"])

    def test_changing_the_hour_asks_to_simulate_again(self, client, tokens, network_id, clean):
        d = _create(client, tokens["ingeniero"], network_id, clean, limit=2)
        _simulate(d["id"])
        r = client.patch(
            f"/api/v1/visits/plans/{d['id']}",
            headers=_h(tokens["ingeniero"]),
            json={"visit_date": "2026-11-25T16:00:00-05:00"},
        )
        assert r.status_code == 200 and r.json()["local_hour"] == 16
        assert r.json()["simulation"]["is_current"] is False

    def test_task_fails_without_a_model_and_leaves_the_reason(self, network_id, clean):
        from api.tasks import visit_tasks

        with SessionLocal() as db:
            plan = svc.create_plan(
                db,
                network_id=network_id,
                name="Sin modelo",
                visit_date=datetime.now(UTC),
                notes=None,
                nodes=None,
                limit=1,
                user_id=None,
            )
            db.commit()
        clean["plans"].append(plan["id"])
        import api.tasks.scenarios as scenario

        real = scenario._get_base_inp_path
        scenario._get_base_inp_path = lambda code: None
        try:
            r = visit_tasks.simulate_visit_plan.run(plan["id"])
        finally:
            scenario._get_base_inp_path = real
        assert r["estado"] == "error"
        with SessionLocal() as db:
            d = svc.plan_detail(db, plan["id"])
        assert d["simulation"]["status"] == "error"
        assert d["simulation"]["reason"].startswith("Sin simulación para esa hora")


# =============================================================================
# Read-only link
# =============================================================================


def _actions(plan_id):
    with SessionLocal() as db:
        return [
            r[0]
            for r in db.execute(
                text("SELECT action FROM access_logs WHERE detail->>'plan_id' = :p ORDER BY id"),
                {"p": str(plan_id)},
            )
        ]


class TestLink:
    def test_current_link_only_shows_its_plan(self, client, tokens, network_id, clean):
        a = _create(client, tokens["ingeniero"], network_id, clean, limit=2, name="Plan A")
        b = _create(client, tokens["ingeniero"], network_id, clean, limit=3, name="Plan B")
        r = client.post(f"/api/v1/visits/plans/{a['id']}/links", headers=_h(tokens["ingeniero"]), json={"days": 2})
        assert r.status_code == 201
        e = r.json()
        assert e["url"].endswith(f"/visit#t={e['token']}") and len(e["token"]) >= 40
        # Only the hash is stored
        with SessionLocal() as db:
            row = db.execute(text("SELECT token_sha256 FROM visit_plan_links WHERE id = :i"), {"i": e["id"]}).scalar()
        assert row == svc.hash_token(e["token"]) and e["token"] not in row
        client.cookies.clear()
        v = client.post("/api/v1/visits/link", json={"token": e["token"]})
        assert v.status_code == 200
        data = v.json()
        assert data["name"] == "Plan A" and len(data["points"]) == 2
        # E0i4: the crew reads the same reasons as the panel, as text (a renamed key would leave them empty)
        panel = client.get(f"/api/v1/visits/plans/{a['id']}", headers=_h(tokens["ingeniero"])).json()
        client.cookies.clear()
        assert [p["reasons"] for p in data["points"]] == [[m["text"] for m in p["reasons"]] for p in panel["points"]]
        assert all(isinstance(m, str) and m for p in data["points"] for m in p["reasons"])
        assert any(p["reasons"] for p in data["points"])
        assert set(data) == {
            "name",
            "network",
            "is_demo",
            "visit_date",
            "local_hour",
            "notes",
            "status",
            "simulation",
            "link_expires_at",
            "points",
        }
        assert set(data["points"][0]) == {
            "number",
            "node_id",
            "lat",
            "lon",
            "access",
            "instrument",
            "expected_pressure_mwc",
            "band_min_mwc",
            "band_max_mwc",
            "without_simulation",
            "reasons",
        }
        assert "Plan B" not in v.text and b["points"][-1]["node_id"] not in [p["node_id"] for p in data["points"]]
        # The token is not a session
        assert client.get(f"/api/v1/visits/plans/{a['id']}", headers=_h(e["token"])).status_code == 401
        assert {"enlace_visita_creado", "enlace_visita_usado"} <= set(_actions(a["id"]))
        detail = client.get(f"/api/v1/visits/plans/{a['id']}", headers=_h(tokens["operador"])).json()
        assert detail["links"][0]["use_count"] == 1 and detail["links"][0]["is_current"]
        assert "token" not in detail["links"][0]

    def test_expired_and_revoked_do_not_open(self, client, tokens, network_id, clean):
        d = _create(client, tokens["ingeniero"], network_id, clean, limit=1)
        engineer = _h(tokens["ingeniero"])
        e1 = client.post(f"/api/v1/visits/plans/{d['id']}/links", headers=engineer, json={"days": 1}).json()
        e2 = client.post(f"/api/v1/visits/plans/{d['id']}/links", headers=engineer, json={"days": 1}).json()
        with SessionLocal() as db:
            db.execute(
                text("UPDATE visit_plan_links SET expires_at = NOW() - INTERVAL '1 minute' WHERE id = :i"),
                {"i": e1["id"]},
            )
            db.commit()
        assert client.post("/api/v1/visits/link", json={"token": e1["token"]}).status_code == 404
        assert client.post("/api/v1/visits/link", json={"token": e2["token"]}).status_code == 200
        r = client.post(f"/api/v1/visits/plans/{d['id']}/links/{e2['id']}/revoke", headers=engineer)
        assert r.status_code == 200
        assert client.post("/api/v1/visits/link", json={"token": e2["token"]}).status_code == 404
        assert (
            client.post(f"/api/v1/visits/plans/{d['id']}/links/{e2['id']}/revoke", headers=engineer).status_code == 404
        )
        assert "enlace_visita_revocado" in _actions(d["id"])
        with SessionLocal() as db:
            rejected = db.execute(
                text("""
                SELECT COUNT(*) FROM access_logs WHERE action = 'enlace_visita_rechazado'
                   AND detail->>'token_sha256_prefijo' = :h
            """),
                {"h": svc.hash_token(e2["token"])[:12]},
            ).scalar()
            # The token is never written in the log
            raw = db.execute(
                text("SELECT COUNT(*) FROM access_logs WHERE detail::text LIKE :t"), {"t": f"%{e2['token']}%"}
            ).scalar()
        assert rejected >= 1 and raw == 0

    def test_validity_is_configurable_and_bounded(self, client, tokens, network_id, clean):
        d = _create(client, tokens["ingeniero"], network_id, clean, limit=1)
        engineer = _h(tokens["ingeniero"])
        e = client.post(f"/api/v1/visits/plans/{d['id']}/links", headers=engineer, json={"days": 3}).json()
        expires_at = datetime.fromisoformat(e["expires_at"])
        assert timedelta(days=2, hours=23) < expires_at - datetime.now(UTC) <= timedelta(days=3)
        assert (
            client.post(
                f"/api/v1/visits/plans/{d['id']}/links", headers=engineer, json={"days": svc.LINK_MAX_DAYS + 1}
            ).status_code
            == 422
        )


# =============================================================================
# PDF
# =============================================================================


def _is_printed_whole(node_id: str, content: bytes) -> bool:
    """The whole id is in its cell of the PDF, in one line or split after a separator (visit_pdf.split_identifier).

    ``-raw`` gives the text cell by cell; ``-layout`` mixes the second line of a cell with the columns beside it.
    """
    txt = subprocess.run(["pdftotext", "-raw", "-", "-"], input=content, capture_output=True, check=True).stdout
    pattern = re.sub(r"([_.]|\\-)", r"\1\\n?", re.escape(node_id))
    return re.search(rf"(?<![\w.-]){pattern}(?![\w.-])", txt.decode()) is not None


class TestPdf:
    def test_pdf_with_table_sketch_and_qr(self, client, tokens, network_id, clean):
        d = _create(client, tokens["ingeniero"], network_id, clean, limit=4)
        _simulate(d["id"])
        r = client.post(f"/api/v1/visits/plans/{d['id']}/pdf", headers=_h(tokens["ingeniero"]), json={"days": 2})
        assert r.status_code == 200 and r.content[:5] == b"%PDF-"
        # E0i4: the suggested points print their stored reasons, never "added by hand"
        assert any(p["reasons"] for p in d["points"])
        assert ("Agregado a mano" in pdf_text(r.content)) == any(not p["reasons"] for p in d["points"])
        url = r.headers["x-visit-link"]
        token = url.split("#t=")[1]
        assert client.post("/api/v1/visits/link", json={"token": token}).status_code == 200
        # Reusing a current link: it creates no other (step 0 of F10a: it returns the same link, which the server can
        # write again)
        r2 = client.post(f"/api/v1/visits/plans/{d['id']}/pdf", headers=_h(tokens["ingeniero"]), json={"token": token})
        assert r2.status_code == 200 and r2.headers["x-visit-link"] == url
        assert r2.headers["x-visit-link-new"] == "0"
        assert (
            client.post(
                f"/api/v1/visits/plans/{d['id']}/pdf", headers=_h(tokens["ingeniero"]), json={"token": "y" * 43}
            ).status_code
            == 422
        )
        if shutil.which("pdftotext"):
            txt = subprocess.run(
                ["pdftotext", "-layout", "-", "-"], input=r.content, capture_output=True
            ).stdout.decode()
            # The table headers wrap into several lines: their words are searched
            for expected in (
                "Plan de visita de campo",
                "Lectura",
                "Hora",
                "Banda",
                "p05-p95",
                "Coordenadas",
                "Instrumento",
                "Presión",
                "esperada",
                "Manómetro",
                "Croquis esquemático",
                "sin mapa de fondo",
                "solo lectura",
            ):
                assert expected in txt, expected
            assert "mca" in txt
            for p in d["points"]:
                assert _is_printed_whole(p["node_id"], r.content), p["node_id"]

    @pytest.mark.skipif(shutil.which("pdftotext") is None, reason="sin pdftotext")
    @pytest.mark.parametrize("node_id", ["N_NUEVO_HORIZONTE", "BQ_URBANIZACION_NUEVO_HORIZONTE", "PTAP"])
    def test_a_long_node_name_is_never_cut_in_the_middle(self, node_id):
        """The suggested points change with the data: here the long names are always there (E0e)."""
        from api.services.visit_pdf import generate_plan_pdf

        point = {"number": 1, "node_id": node_id, "lat": 8.8, "lon": -75.7, "access": None, "instrument": "Manómetro",
                 "expected_pressure_mwc": 9.9, "band_min_mwc": 7.3, "band_max_mwc": 11.4, "reasons": []}  # fmt: skip
        plan = {"id": 1, "name": "Prueba", "notes": None, "visit_date": "2026-11-25T14:00:00+00:00",
                "network": {"id": 1, "name": "Red de prueba"}, "points": [point],
                "simulation": {"is_current": True, "hour": 9, "reason": None}}  # fmt: skip
        link = {"url": "https://ejemplo/visit#t=x", "expires_at": "2026-12-01T00:00:00+00:00"}
        content = generate_plan_pdf(plan, [], link, "prueba")
        assert _is_printed_whole(node_id, content)
        assert not _is_printed_whole(node_id + "X", content) and not _is_printed_whole(node_id[:-1], content)

    def test_pdf_without_simulation_says_so(self, client, tokens, network_id, clean):
        d = _create(client, tokens["ingeniero"], network_id, clean, limit=2)
        _wait_for_plan_task(d["id"])
        with SessionLocal() as db:
            db.execute(
                text("UPDATE visit_plans SET simulation_status = 'error', simulation_error = 'prueba' WHERE id = :p"),
                {"p": d["id"]},
            )
            db.commit()
        r = client.post(f"/api/v1/visits/plans/{d['id']}/pdf", headers=_h(tokens["ingeniero"]), json={})
        assert r.status_code == 200
        if shutil.which("pdftotext"):
            txt = subprocess.run(["pdftotext", "-", "-"], input=r.content, capture_output=True).stdout.decode()
            assert "Sin simulación para esa hora" in txt

    def test_sketch_without_geometry_does_not_invent_a_background(self):
        from api.services.visit_pdf import sketch

        d = sketch([], [], 300, 120)
        texts = [getattr(x, "text", "") for x in d.contents]
        assert any("Sin geometría" in t for t in texts)


# =============================================================================
# Readings against the plan and closing ("Hecho cuando")
# =============================================================================


def _simulated_hour(network_id, node):
    with SessionLocal() as db:
        return db.execute(
            text("""
            SELECT MAX(timestamp) FROM simulation_results WHERE network_id = :r AND node_id = :n
        """),
            {"r": network_id, "n": node},
        ).scalar()


class TestReadingsAndClosing:
    def test_reading_validations(self, client, tokens, network_id, clean):
        d = _create(client, tokens["ingeniero"], network_id, clean, limit=2)
        op = _h(tokens["operador"])
        in_plan = d["points"][0]["node_id"]
        with SessionLocal() as db:
            outside = db.execute(
                text("""
                SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' AND id <> ALL(:ya) LIMIT 1
            """),
                {"r": network_id, "ya": [p["node_id"] for p in d["points"]]},
            ).scalar()
            other = db.execute(
                text("SELECT id FROM networks WHERE id <> :r ORDER BY id LIMIT 1"), {"r": network_id}
            ).scalar()
            other_node = db.execute(
                text("SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' LIMIT 1"), {"r": other}
            ).scalar()
        base = {
            "pressure": 20,
            "unit": "mca",
            "measured_at": datetime.now(UTC).isoformat(),
            "instrument_code": "MAN-F12",
            "visit_plan_id": d["id"],
        }
        r = client.post(
            "/api/v1/field-measurements/spot", headers=op, json={**base, "network_id": network_id, "node_id": outside}
        )
        assert r.status_code == 422 and "no es un punto del plan" in r.json()["detail"]
        r = client.post(
            "/api/v1/field-measurements/spot", headers=op, json={**base, "network_id": other, "node_id": other_node}
        )
        assert r.status_code == 422 and "otra red" in r.json()["detail"]
        r = client.post(
            "/api/v1/field-measurements/spot",
            headers=op,
            json={**base, "network_id": network_id, "node_id": in_plan, "visit_plan_id": 999999},
        )
        assert r.status_code == 404
        r = client.post(
            "/api/v1/field-measurements/spot", headers=op, json={**base, "network_id": network_id, "node_id": in_plan}
        )
        assert r.status_code == 201 and r.json()["visit_plan_id"] == d["id"]
        hist = client.get(f"/api/v1/field-measurements?network_id={network_id}&node_id={in_plan}", headers=op).json()
        assert hist["measurements"][0]["visit_plan_id"] == d["id"]
        # With a reading, the point cannot be removed
        r = client.delete(
            f"/api/v1/visits/plans/{d['id']}/points/{d['points'][0]['id']}", headers=_h(tokens["ingeniero"])
        )
        assert r.status_code == 409

    def test_datalogger_against_the_plan(self, client, tokens, network_id, clean):
        d = _create(client, tokens["ingeniero"], network_id, clean, limit=1)
        node = d["points"][0]["node_id"]
        t = _simulated_hour(network_id, node)
        csv = f"fecha_hora,presion_mca\n{t.isoformat()},18.2\n".encode()
        r = client.post(
            "/api/v1/field-measurements/datalogger",
            headers=_h(tokens["operador"]),
            data={"network_id": network_id, "instrument_code": "LOG-F12", "node_id": node, "visit_plan_id": d["id"]},
            files={"file": ("l.csv", csv, "text/csv")},
        )
        assert r.status_code == 201, r.text
        d2 = client.get(f"/api/v1/visits/plans/{d['id']}", headers=_h(tokens["operador"])).json()
        assert d2["coverage"] == {"total": 1, "covered": 1, "pending": 0}

    def test_done_when_plan_of_15_points(self, client, tokens, network_id, clean):
        """It is created, printed and closed with its readings; the summary reflects the nodes in N3."""
        engineer = _h(tokens["ingeniero"])
        d = _create(client, tokens["ingeniero"], network_id, clean, limit=15, name="Campaña F12 15 puntos")
        assert len(d["points"]) == 15
        _simulate(d["id"])
        r = client.post(f"/api/v1/visits/plans/{d['id']}/pdf", headers=engineer, json={})
        assert r.status_code == 200 and r.content[:5] == b"%PDF-"
        token = r.headers["x-visit-link"].split("#t=")[1]
        assert len(client.post("/api/v1/visits/link", json={"token": token}).json()["points"]) == 15

        # Readings: 14 by the operador in /field, transcribed at the simulated time
        op = _h(tokens["operador"])
        for p in d["points"][:14]:
            t = _simulated_hour(network_id, p["node_id"]) + timedelta(minutes=10)
            r = client.post(
                "/api/v1/field-measurements/spot",
                headers=op,
                json={
                    "network_id": network_id,
                    "node_id": p["node_id"],
                    "pressure": 17.5,
                    "unit": "mca",
                    "measured_at": t.isoformat(),
                    "instrument_code": "MAN-F12",
                    "visit_plan_id": d["id"],
                },
            )
            assert r.status_code == 201, r.text
            assert r.json()["compared"] and r.json()["confidence_after"]["level"] == 3
        partial = client.get(f"/api/v1/visits/plans/{d['id']}", headers=op).json()
        assert partial["coverage"] == {"total": 15, "covered": 14, "pending": 1}

        # Closing with a pending one requires confirmation
        r = client.post(f"/api/v1/visits/plans/{d['id']}/close", headers=engineer, json={})
        assert r.status_code == 409 and d["points"][14]["node_id"] in r.json()["detail"]
        # The office transcribes the last one and closes
        p = d["points"][14]
        t = _simulated_hour(network_id, p["node_id"]) + timedelta(minutes=5)
        assert (
            client.post(
                "/api/v1/field-measurements/spot",
                headers=engineer,
                json={
                    "network_id": network_id,
                    "node_id": p["node_id"],
                    "pressure": 16.0,
                    "unit": "mca",
                    "measured_at": t.isoformat(),
                    "instrument_code": "MAN-F12",
                    "visit_plan_id": d["id"],
                },
            ).status_code
            == 201
        )
        r = client.post(f"/api/v1/visits/plans/{d['id']}/close", headers=engineer, json={})
        assert r.status_code == 200, r.text
        closed = r.json()
        assert closed["status"] == "cerrado" and closed["closed_by"] == "f12_ingeniero"
        res = closed["closing_summary"]
        assert res["points"] == 15 and res["covered"] == 15 and res["pending"] == []
        assert res["at_n3"] == 15 and res["compared"] == 15
        before_n3 = {x["node_id"] for x in res["by_point"] if x["initial_level"] == 3}
        assert set(res["new_n3"]) == {x["node_id"] for x in res["by_point"]} - before_n3
        assert res["network_after"]["validado_campo"] >= 15
        assert res["n3_percentage_after"] > res["n3_percentage_before"] or before_n3
        assert res["mae_mwc"] is not None
        assert all(x["final_level"] == 3 for x in res["by_point"])
        # Closing revokes the link, and the plan no longer accepts changes or readings
        assert client.post("/api/v1/visits/link", json={"token": token}).status_code == 404
        assert (
            client.post(f"/api/v1/visits/plans/{d['id']}/points", headers=engineer, json={"node_id": "x"}).status_code
            == 409
        )
        assert client.post(f"/api/v1/visits/plans/{d['id']}/close", headers=engineer, json={}).status_code == 409
        r = client.post(
            "/api/v1/field-measurements/spot",
            headers=op,
            json={
                "network_id": network_id,
                "node_id": p["node_id"],
                "pressure": 16.0,
                "unit": "mca",
                "measured_at": datetime.now(UTC).isoformat(),
                "instrument_code": "MAN-F12",
                "visit_plan_id": d["id"],
            },
        )
        assert r.status_code == 409
        assert {"plan_visita_creado", "plan_visita_cerrado"} <= set(_actions(d["id"]))


# =============================================================================
# Demo script and frontend
# =============================================================================


class TestScriptAndFrontend:
    def test_script_has_the_step_before_the_field_reading(self):
        script = (ROOT / "docs" / "piloto" / "GUION_DEMO_MINVIVIENDA.md").read_text(encoding="utf-8")
        step3 = script[script.index("## Paso 3") : script.index("## Paso 4")]
        i_plan = step3.find("Preparar la visita en `/visits`")
        i_reading = step3.find("Registrar la lectura en `/field`")
        assert -1 < i_plan < i_reading
        assert "Sin simulación para esa hora" in step3 and "Imprimir hoja (PDF)" in step3
        assert "Cerrar plan" in step3
        # The numbering other phases cite does not change: step 4 is still the calibration
        assert "/calibrations" in script[script.index("## Paso 4") : script.index("## Paso 5")]

    def test_screens_and_link(self):
        fe = ROOT / "frontend" / "aquality-web" / "src"
        assert (fe / "app" / "(platform)" / "visits" / "page.tsx").exists()
        public = fe / "app" / "(public)" / "visit" / "page.tsx"
        assert public.exists()
        # The public page uses neither the session nor the API client
        code = "".join(p.read_text(encoding="utf-8") for p in (fe / "features" / "visits").glob("PublicVisit*.tsx"))
        assert code and "apiClient" not in code and "AuthGuard" not in code
        assert 'credentials: "omit"' in code
        # F24b: the link is in the catalogue of the module launcher, used by the top bar
        layer = fe / "components" / "layout"
        tb = (layer / "TopBar.tsx").read_text(encoding="utf-8")
        assert "groupsForRole" in tb and "<ModuleLauncher" in tb
        assert '{ path: "/visits", name: "Visitas",' in (layer / "modules.ts").read_text(encoding="utf-8")


# =============================================================================
# F27b: overlapping points and "Por qué se mide" without voided evidence
# =============================================================================


class TestSuggestionsF27b:
    def test_nearby_ones_are_grouped_into_the_one_with_most_evidence(self):
        items = [
            {"node_id": "A", "score": 5.0, "lat": 8.88, "lon": -75.79},
            {"node_id": "B", "score": 4.0, "lat": 8.88 + 9e-5, "lon": -75.79},  # ≈ 10 m to the north
            {"node_id": "C", "score": 3.0, "lat": 8.881, "lon": -75.79},  # ≈ 111 m
            {"node_id": "D", "score": 2.0, "lat": None, "lon": None},  # no coordinates: it is not grouped
        ]
        chosen_items, grouped_items = svc.group_nearby(items)
        assert [e["node_id"] for e in chosen_items] == ["A", "C", "D"]
        assert grouped_items == 1
        assert chosen_items[0]["nearby"][0]["node_id"] == "B"
        assert 9.0 < chosen_items[0]["nearby"][0]["distance_m"] < 11.0
        assert svc.distance_m(8.88, -75.79, 8.88, -75.79) == 0.0

    def _project_with_finding(self, db, network_id, node, version=None):
        pid = db.execute(
            text("""
            INSERT INTO audit_projects (name, type, target_network_id, file_name, file_sha256,
                                        file_path, source_crs, detected_crs, diagnosis, network_geojson)
            VALUES ('Ampliación F27b', 'ampliacion', :r, 'x.inp', :h, '/tmp/x.inp', 'EPSG:4326', TRUE, '{}', '{}')
            RETURNING id
        """),
            {"r": network_id, "h": "0" * 64},
        ).scalar()
        run = db.execute(
            text("""
            INSERT INTO audit_runs (project_id, status, completed_at, model_version_id)
            VALUES (:p, 'completado', NOW(), :v) RETURNING id
        """),
            {"p": pid, "v": version},
        ).scalar()
        db.execute(
            text("""
            INSERT INTO audit_findings (run_id, project_id, scenario, severity, element_type, element_id, message)
            VALUES (:run, :p, 'empalme', 'incumple', 'red_existente', :n, 'Queda bajo la presión mínima')
        """),
            {"run": run, "p": pid, "n": node},
        )
        return run

    def _node(self, db, network_id):
        return db.execute(
            text("SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' AND is_active ORDER BY id LIMIT 1"),
            {"r": network_id},
        ).scalar()

    def test_current_run_is_cited_by_its_visible_id(self, network_id):
        with SessionLocal() as db:
            try:
                node = self._node(db, network_id)
                run = self._project_with_finding(db, network_id, node)
                visible = db.execute(text("SELECT public_id FROM audit_runs WHERE id = :i"), {"i": run}).scalar()
                cand: dict = {}
                svc._audit_reasons(db, network_id, cand)
                assert any(visible in m["texto"] for m in cand[node]["reasons"])
            finally:
                db.rollback()

    def test_voided_opinion_is_not_a_reason(self, network_id):
        with SessionLocal() as db:
            try:
                node = self._node(db, network_id)
                run = self._project_with_finding(db, network_id, node)
                user = db.execute(text("SELECT id FROM users ORDER BY id LIMIT 1")).scalar()
                profile = db.execute(text("SELECT id FROM professional_profiles ORDER BY id LIMIT 1")).scalar()
                if profile is None:
                    pytest.skip("Se necesita un perfil profesional en la base de prueba")
                db.execute(
                    text("""
                    INSERT INTO signed_documents (type, reference_id, title, status, content_hash, render_data,
                        base_pdf_path, base_pdf_sha256, signer_id, profile_id, signer, statement, signature_type,
                        signature_hash, signed_pdf_path, signed_pdf_sha256, signed_at, voided_by, voided_at,
                        void_reason)
                    VALUES ('dictamen_auditoria', :run, 'Dictamen F27b', 'anulado', :h, '{}', 'x', :h, :u, :p, '{}',
                        'd', 'electronica', :hf, 'y', :h, NOW(), :u, NOW(), 'Prueba: dictamen anulado')
                """),
                    {"run": run, "h": "a" * 64, "hf": uuid.uuid4().hex * 2, "u": user, "p": profile},
                )
                cand: dict = {}
                svc._audit_reasons(db, network_id, cand)
                assert node not in cand or all(m["tipo"] != "auditoria" for m in cand[node]["reasons"])
            finally:
                db.rollback()

    def test_run_on_another_model_version_is_not_a_reason(self, network_id):
        with SessionLocal() as db:
            try:
                active = db.execute(
                    text("SELECT model_version_id FROM networks WHERE id = :r"), {"r": network_id}
                ).scalar()
                other = db.execute(
                    text("SELECT id FROM model_versions WHERE id IS DISTINCT FROM :a ORDER BY id LIMIT 1"),
                    {"a": active},
                ).scalar()
                if active is None or other is None:
                    pytest.skip("Se necesitan dos versiones de modelo en la base de prueba")
                node = self._node(db, network_id)
                self._project_with_finding(db, network_id, node, version=other)
                cand: dict = {}
                svc._audit_reasons(db, network_id, cand)
                assert node not in cand or all(m["tipo"] != "auditoria" for m in cand[node]["reasons"])
            finally:
                db.rollback()
