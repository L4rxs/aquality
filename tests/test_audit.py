"""
Week 3 — Audit and technical supervision of new projects and extensions.

Covers: topological cleaning, CRS (EPSG:9377 → 4326 and the 3115/3116 ambiguity), vertex
preservation, regulatory scenarios with WNTR (static, peak hour, 72 h, fire, tie-in), pending vs
confirmed rules, PDF audit opinion with SHA-256 and verification, and full isolation from
red_activa.inp (besides the session guard of conftest.py).
"""

import hashlib
import json
import sys
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace

import pytest
from pyproj import Transformer
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent))
from fixtures.audit_networks import X0, Y0, network_9377  # noqa: E402

from api.services.audit import ingestion, rules_engine  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


def _models_hash():
    return {
        p.name + str(p.parent.name): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (ROOT / "epanet" / "modelos").glob("*/red_activa.inp")
    }


@pytest.fixture
def isolated_audit(tmp_path, monkeypatch, db):
    """
    AUDIT_DIR in tmp_path; the audit runs in this process (not in the worker) and at the end the
    rules are restored and the projects deleted.
    """
    from api.tasks.audit_tasks import run_audit_task
    from core.celery_app import celery_app

    monkeypatch.setenv("AUDIT_DIR", str(tmp_path / "auditoria"))
    # F11: projects and audit opinions go to the object storage (temporary, with the models)
    from tests.conftest import temporary_storage

    stack = ExitStack()
    stack.enter_context(temporary_storage(tmp_path, monkeypatch))
    rules_orig = [
        dict(r)
        for r in db.execute(
            text(
                "SELECT code AS codigo, min_value AS valor_min, max_value AS valor_max, confirmation_status AS estado_confirmacion, is_active AS activo, review_notice AS aviso_revision FROM audit_rules"
            )
        ).mappings()
    ]
    before = {r[0] for r in db.execute(text("SELECT id FROM audit_projects")).fetchall()}

    def send_task_local(name, args=None, kwargs=None, **_):
        if name == "api.tasks.audit_tasks.run_audit_task":
            run_audit_task(*(args or []), **(kwargs or {}))
        return SimpleNamespace(id="local-audit")

    monkeypatch.setattr(celery_app, "send_task", send_task_local)
    yield tmp_path / "auditoria"
    db.rollback()
    for r in rules_orig:
        db.execute(
            text("""
            UPDATE audit_rules SET min_value=:valor_min, max_value=:valor_max,
                   confirmation_status=:estado_confirmacion, is_active=:activo,
                   review_notice=:aviso_revision WHERE code=:codigo
        """),
            r,
        )
    new_items = {r[0] for r in db.execute(text("SELECT id FROM audit_projects")).fetchall()} - before
    if new_items:
        db.execute(text("DELETE FROM audit_projects WHERE id = ANY(:i)"), {"i": list(new_items)})
    db.commit()
    stack.close()


def _create(client, token, content, **form):
    data = {"nombre": "Urbanización de prueba", "tipo": "diseno_nuevo", "poblacion_diseno": "20000", **form}
    return client.post(
        "/api/v1/auditoria/proyectos",
        headers=_auth(token),
        data=data,
        files={"file": ("proyecto.inp", content, "text/plain")},
    )


def _audit(client, token, pid):
    r = client.post(f"/api/v1/auditoria/proyectos/{pid}/ejecutar", headers=_auth(token))
    assert r.status_code == 202, r.text
    run_id = r.json()["run_id"]
    res = client.get(f"/api/v1/auditoria/proyectos/{pid}/auditorias/{run_id}", headers=_auth(token))
    assert res.status_code == 200
    return res.json()


def _rule(client, token, code, **body):
    # F24c: changing a regulatory requirement needs the justification of the change (admin only)
    body.setdefault("justificacion_cambio", "Prueba automática con datos ficticios")
    r = client.put(f"/api/v1/auditoria/reglas/{code}", headers=_auth(token), json=body)
    assert r.status_code == 200, r.text


# ───────────────────────────── CRS and geometry ────────────────────────────


class TestCRSAndVertices:
    def test_detects_9377_and_reprojects_to_4326(self):
        wn = ingestion.load_model(network_9377())
        crs, detected, cands = ingestion.resolve_crs(wn, None)
        assert (crs, detected, cands) == ("EPSG:9377", True, ["EPSG:9377"])
        geo = ingestion.build_geojson(wn, crs)
        r1 = next(f for f in geo["features"] if f["properties"]["id"] == "R1")
        expected = Transformer.from_crs(9377, 4326, always_xy=True).transform(X0, Y0)
        assert r1["geometry"]["coordinates"] == pytest.approx(list(expected), abs=1e-9)
        assert r1["geometry"]["coordinates"] == pytest.approx([-75.81, 8.886], abs=1e-3)

    def test_keeps_vertices_and_actual_length(self):
        wn = ingestion.load_model(network_9377())
        geo = ingestion.build_geojson(wn, "EPSG:9377")
        t3 = next(f for f in geo["features"] if f["properties"]["id"] == "T3")
        assert len(t3["geometry"]["coordinates"]) == 4, "Inicio + 2 vértices + fin (no una recta)"
        assert t3["properties"]["n_vertices"] == 2
        # Geodesic length of the polyline ≈ declared length (curved stretch)
        assert t3["properties"]["longitud_geometrica_m"] == pytest.approx(t3["properties"]["longitud_m"], rel=0.01)

    def test_3116_is_ambiguous_and_requires_a_choice(self):
        # Same coordinates in metres but with a false easting/northing of 1,000,000 (Bogotá/West zones)
        x, y = Transformer.from_crs(4326, 3116, always_xy=True).transform(-74.08, 4.61)
        wn = ingestion.load_model(network_9377(origin=(x, y)))
        with pytest.raises(ingestion.IngestionError) as e:
            ingestion.resolve_crs(wn, None)
        assert e.value.extra["requiere_crs"] is True
        assert {"EPSG:3116", "EPSG:3115"} <= set(e.value.extra["crs_candidatos"])
        assert ingestion.resolve_crs(wn, "EPSG:3116")[0] == "EPSG:3116"

    def test_inconsistent_or_unknown_crs_422(self):
        wn = ingestion.load_model(network_9377())
        with pytest.raises(ingestion.IngestionError):
            ingestion.resolve_crs(wn, "EPSG:4326")  # metres read as degrees
        wn2 = ingestion.load_model(network_9377(origin=(10.0, 10.0)))
        with pytest.raises(ingestion.IngestionError) as e:
            ingestion.resolve_crs(wn2, None)
        assert e.value.extra["crs_candidatos"] == []


# ───────────────────────────── Topological cleaning ────────────────────────


class TestV9Topology:
    def _diag(self, content, kind="diseno_nuevo", connections=()):
        wn = ingestion.load_model(content)
        geo = ingestion.build_geojson(wn, "EPSG:9377")
        return ingestion.diagnose(wn, geo, kind, list(connections))

    def test_valid_network_without_problems(self):
        d = self._diag(network_9377())
        assert d["apto_para_auditoria"] and d["problemas"] == []
        assert d["resumen"]["tramos_con_vertices"] == 1

    def test_detects_orphan_isolated_component_and_zero_length(self):
        content = network_9377(problems=True).decode().replace(" T9 J3 J4 180 0 130 0 Open", "").encode()
        d = self._diag(content)
        codes = {(p["codigo"], p["elemento_id"]) for p in d["problemas"]}
        assert ("NODO_HUERFANO", "J9") in codes
        assert any(c == "COMPONENTE_SIN_FUENTE" and "J7" in e for c, e in codes)
        assert ("LONGITUD_NO_POSITIVA", "T8") in codes
        assert d["bloqueantes"] == 3 and not d["apto_para_auditoria"]

    def test_zero_diameter_is_reported_even_if_epanet_rejects_the_file(self):
        with pytest.raises(ingestion.IngestionError) as e:
            ingestion.load_model(network_9377(problems=True))
        probs = {(p["codigo"], p["elemento_id"]) for p in e.value.extra["diagnostico"]["problemas"]}
        assert ("DIAMETRO_NO_POSITIVO", "T9") in probs

    def test_zero_elevation_is_a_warning(self):
        content = network_9377().decode().replace(" J4 15 0.4 P1", " J4 0 0.4 P1").encode()
        d = self._diag(content)
        assert d["apto_para_auditoria"]
        assert [(p["codigo"], p["severidad"]) for p in d["problemas"]] == [("COTA_CERO", "advertencia")]

    def test_zero_elevation_in_every_junction_is_said_once_and_first(self):
        """F27b: a model without elevations is pointed out clearly, not as N loose warnings."""
        text_value = network_9377().decode()
        for j, z in (("J1", 14), ("J2", 13), ("J3", 12), ("J4", 15)):
            text_value = text_value.replace(f" {j} {z} ", f" {j} 0 ")
        d = self._diag(text_value.encode())
        assert d["apto_para_auditoria"]
        assert d["problemas"][0]["codigo"] == "COTA_CERO_EN_TODOS"
        assert "4 nudos tienen cota 0 m" in d["problemas"][0]["mensaje"]
        assert sum(p["codigo"] == "COTA_CERO_EN_TODOS" for p in d["problemas"]) == 1

    def test_extension_without_supply_is_valid_only_with_a_connection(self):
        content = network_9377(without_reservoir=True)
        without = self._diag(content, "ampliacion")
        assert {p["codigo"] for p in without["problemas"]} >= {"COMPONENTE_SIN_FUENTE", "SIN_EMPALMES"}
        conn = self._diag(
            content,
            "ampliacion",
            [{"nodo_proyecto": "J0", "nodo_existente": "X", "distancia_m": 1.0, "confirmado": False}],
        )
        assert conn["apto_para_auditoria"]


# ───────────────────────────── API e ingesta ───────────────────────────────


class TestApiIngestion:
    def test_diagnosis_persists_nothing(self, client, admin_token, db, isolated_audit):
        n = db.execute(text("SELECT COUNT(*) FROM audit_projects")).scalar()
        r = client.post(
            "/api/v1/auditoria/diagnostico",
            headers=_auth(admin_token),
            data={"tipo": "diseno_nuevo"},
            files={"file": ("p.inp", network_9377(), "text/plain")},
        )
        assert r.status_code == 200
        assert r.json()["crs"]["origen"] == "EPSG:9377"
        assert db.execute(text("SELECT COUNT(*) FROM audit_projects")).scalar() == n
        assert not isolated_audit.exists()

    def test_blocking_problems_prevent_creation_and_persist_nothing(self, client, admin_token, db, isolated_audit):
        n = db.execute(text("SELECT COUNT(*) FROM audit_projects")).scalar()
        content = network_9377(problems=True).decode().replace(" T9 J3 J4 180 0 130 0 Open", "").encode()
        r = _create(client, admin_token, content)
        assert r.status_code == 422
        assert r.json()["diagnostico"]["bloqueantes"] == 3
        assert db.execute(text("SELECT COUNT(*) FROM audit_projects")).scalar() == n

    def test_ambiguous_crs_answers_candidates(self, client, admin_token, isolated_audit):
        x, y = Transformer.from_crs(4326, 3116, always_xy=True).transform(-74.08, 4.61)
        r = _create(client, admin_token, network_9377(origin=(x, y)))
        assert r.status_code == 422 and r.json()["requiere_crs"] is True
        ok = _create(client, admin_token, network_9377(origin=(x, y)), crs="EPSG:3116")
        assert ok.status_code == 201

    def test_project_is_stored_in_isolation(self, client, admin_token, db, isolated_audit):
        before = _models_hash()
        r = _create(client, admin_token, network_9377())
        assert r.status_code == 201, r.text
        pid = r.json()["id"]
        path = db.execute(text("SELECT file_path AS archivo_ruta FROM audit_projects WHERE id=:i"), {"i": pid}).scalar()
        # F13: under the prefix of the user's organization (the initial one)
        assert path == f"obj:org/1/auditoria/{pid}/proyecto.inp"
        assert (isolated_audit.parent / "almacen" / "org" / "1" / "auditoria" / str(pid) / "proyecto.inp").is_file()
        assert _models_hash() == before
        det = client.get(f"/api/v1/auditoria/proyectos/{pid}", headers=_auth(admin_token)).json()
        assert "archivo_ruta" not in det
        assert det["crs_origen"] == "EPSG:9377" and det["crs_detectado"] is True
        lines = [f for f in det["geojson_red"]["features"] if f["geometry"]["type"] == "LineString"]
        assert max(len(f["geometry"]["coordinates"]) for f in lines) == 4

    def test_population_is_required(self, client, admin_token, isolated_audit):
        r = client.post(
            "/api/v1/auditoria/proyectos",
            headers=_auth(admin_token),
            data={"nombre": "Sin población", "tipo": "diseno_nuevo"},
            files={"file": ("p.inp", network_9377(), "text/plain")},
        )
        assert r.status_code == 422


# ───────────────────────────── Motor normativo ─────────────────────────────


class TestRegulatoryEngine:
    def test_static_overpressure_rejects(self, client, admin_token, isolated_audit):
        pid = _create(client, admin_token, network_9377(reservoir_head=80)).json()["id"]
        res = _audit(client, admin_token, pid)
        assert res["estado"] == "completado" and res["veredicto"] == "RECHAZADO"
        estimate = [h for h in res["hallazgos"] if h["regla_codigo"] == "P_MAX_EST"]
        assert {h["elemento_id"] for h in estimate} == {"J1", "J2", "J3", "J4"}
        assert all(
            h["severidad"] == "incumple" and h["articulo"].startswith("Art. 62") and h["limite"] == 50 for h in estimate
        )
        assert all(h["tipo_fuente"] == "normativa" and "fuera de la tolerancia" in h["mensaje"] for h in estimate)
        assert all(h["lon"] is not None for h in estimate), "Los hallazgos llevan coordenadas para el mapa"
        assert res["escenarios"]["estatico"]["presion_max_mca"] > 50

    def test_min_pressure_by_population(self, client, admin_token, isolated_audit):
        # High demand at J3 with a 50 mm last stretch → deficit in the peak hour
        network = network_9377(reservoir_head=40, extra_demand_lps=6.0, final_diam_mm=50)
        pid = _create(client, admin_token, network, poblacion_diseno="20000").json()["id"]
        res = _audit(client, admin_token, pid)
        p = [h for h in res["hallazgos"] if h["regla_codigo"] == "P_MIN_DIN_MAS_12500"]
        assert p and all(h["limite"] == 15 and h["valor"] < 15 and h["escenario"] == "qmh" for h in p)
        assert res["escenarios"]["qmh"]["hora_qmh"] == 6  # peak of the pattern (1.6)
        assert res["veredicto"] == "RECHAZADO"

    def test_velocity_is_a_criterion_and_never_rejects(self, client, admin_token, isolated_audit):
        """F27: the regulation sets no design velocities; not even when confirmed can the rule reject."""
        # Explicit starting state (migration 022 confirms the velocities)
        _rule(client, admin_token, "V_MIN", valor_min=None, estado_confirmacion="pendiente_revision_ingeniero")
        _rule(client, admin_token, "V_MAX", valor_max=None, estado_confirmacion="pendiente_revision_ingeniero")
        pid = _create(client, admin_token, network_9377()).json()["id"]
        res = _audit(client, admin_token, pid)
        assert "V_MAX" in res["resumen"]["reglas_no_evaluadas"]
        assert res["veredicto"] == "APROBADO_CON_OBSERVACIONES"

        _rule(client, admin_token, "V_MAX", valor_max=0.1, estado_confirmacion="pendiente_revision_ingeniero")
        res = _audit(client, admin_token, pid)
        v = [h for h in res["hallazgos"] if h["regla_codigo"] == "V_MAX"]
        assert v and all(h["severidad"] == "advertencia" for h in v)
        assert res["veredicto"] == "APROBADO_CON_OBSERVACIONES", "Un parámetro sin confirmar no rechaza"

        _rule(client, admin_token, "V_MAX", valor_max=0.1, estado_confirmacion="confirmado")
        res = _audit(client, admin_token, pid)
        v = [h for h in res["hallazgos"] if h["regla_codigo"] == "V_MAX"]
        assert v and all(h["severidad"] == "advertencia" and h["tipo_fuente"] == "criterio_tecnico" for h in v)
        assert res["veredicto"] == "APROBADO_CON_OBSERVACIONES", "Un criterio técnico no rechaza"

    def test_eps72_empties_the_tank_and_water_age(self, client, admin_token, isolated_audit):
        pid = _create(client, admin_token, network_9377(with_tank=True)).json()["id"]
        _rule(client, admin_token, "EDAD_AGUA_MAX", valor_max=0.5, estado_confirmacion="pendiente_revision_ingeniero")
        res = _audit(client, admin_token, pid)
        e = res["escenarios"]["eps72"]
        assert e["estado"] == "ejecutado" and e["horas"] == 72 and e["edad_max_h"] > 0.5
        assert any(h["regla_codigo"] == "EDAD_AGUA_MAX" and h["severidad"] == "advertencia" for h in res["hallazgos"])

    def test_fire_skipped_without_parameters_and_run_with_them(self, client, admin_token, isolated_audit):
        _rule(
            client, admin_token, "INCENDIO_CAUDAL", valor_min=None, estado_confirmacion="pendiente_revision_ingeniero"
        )
        # 5,000 inhabitants: INCENDIO_CAUDAL applies (up to 12,500 inhabitants, art. 70)
        pid = _create(client, admin_token, network_9377(), poblacion_diseno="5000").json()["id"]
        res = _audit(client, admin_token, pid)
        assert res["escenarios"]["incendio"]["estado"] == "omitido"
        _rule(client, admin_token, "INCENDIO_CAUDAL", valor_min=5, estado_confirmacion="confirmado")
        _rule(client, admin_token, "INCENDIO_P_RESIDUAL", valor_min=10, estado_confirmacion="confirmado")
        res = _audit(client, admin_token, pid)
        inc = res["escenarios"]["incendio"]
        assert inc["estado"] == "ejecutado" and inc["caudal_incendio_lps"] == 5
        assert inc["nodo_critico"] in {"J1", "J2", "J3", "J4"}
        assert inc["presion_residual_min_mca"] < res["escenarios"]["qmh"]["presion_min_mca"]

    def test_approved_verdict_only_with_everything_confirmed(self):
        rules = {"A": {"codigo": "A", "estado_confirmacion": "confirmado", "activo": True}}
        scenario = {"x": {"estado": "ejecutado"}}
        assert rules_engine.verdict([], rules, {}, scenario) == "APROBADO"
        rules["B"] = {"codigo": "B", "estado_confirmacion": "pendiente_revision_ingeniero", "activo": True}
        assert rules_engine.verdict([], rules, {}, scenario) == "APROBADO_CON_OBSERVACIONES"
        assert rules_engine.verdict([{"severidad": "incumple"}], rules, {}, scenario) == "RECHAZADO"


# ───────────────────────────── Extension and tie-in ────────────────────────


class TestExtension:
    def test_connection_with_existing_network_without_touching_the_active_model(
        self, client, admin_token, db, isolated_audit
    ):
        cer, (lon, lat) = db.execute(
            text("""
            SELECT m.id, ARRAY[ST_X(n.geom), ST_Y(n.geom)] FROM nodes n JOIN networks m ON m.id=n.network_id
            WHERE m.code='cerete' AND n.id='BQ_BELLA_VISTA'
        """)
        ).fetchone()
        x, y = Transformer.from_crs(4326, 9377, always_xy=True).transform(lon, lat)
        before = _models_hash()
        network = network_9377(without_reservoir=True, origin=(x + 1.0, y))  # J0 ~1 m away from the existing node
        r = _create(client, admin_token, network, tipo="ampliacion", red_objetivo_id=str(cer), poblacion_diseno="3000")
        assert r.status_code == 201, r.text
        pid = r.json()["id"]
        emp = r.json()["empalmes"]
        assert emp and emp[0]["nodo_proyecto"] == "J0" and emp[0]["nodo_existente"] == "BQ_BELLA_VISTA"
        assert emp[0]["distancia_m"] == pytest.approx(1.0, abs=0.2)
        # F24c (D-M2-5): without the design population of the existing system, the preliminary report asks for it.
        population = db.execute(text("SELECT population AS poblacion FROM networks WHERE id=:m"), {"m": cer}).scalar()
        codes = {p["codigo"] for p in r.json()["diagnostico"]["problemas"]}
        assert ("POBLACION_SISTEMA_POR_CONFIRMAR" in codes) == (population is None)

        without = client.post(f"/api/v1/auditoria/proyectos/{pid}/ejecutar", headers=_auth(admin_token))
        assert without.status_code == 422, "Sin empalmes confirmados no se audita una ampliación"
        ok = client.put(
            f"/api/v1/auditoria/proyectos/{pid}/empalmes", headers=_auth(admin_token), json={"confirmados": ["J0"]}
        )
        assert ok.status_code == 200

        res = _audit(client, admin_token, pid)
        assert res["estado"] == "completado", res.get("error")
        e = res["escenarios"]["empalme"]
        assert e["estado"] == "ejecutado" and e["usuarios_existentes"] > 0
        assert e["caida_max_mca"] > 0, "Conectar consumo nuevo debe bajar presión en la red existente"
        assert any("Empalme J0" in s for s in res["resumen"]["supuestos"])
        assert _models_hash() == before, "La ampliación no debe modificar red_activa.inp"

    def test_unknown_connection_422(self, client, admin_token, isolated_audit):
        pid = _create(client, admin_token, network_9377(), tipo="diseno_nuevo").json()["id"]
        r = client.put(
            f"/api/v1/auditoria/proyectos/{pid}/empalmes",
            headers=_auth(admin_token),
            json={"confirmados": ["NO_EXISTE"]},
        )
        assert r.status_code == 422


# ───────────────────────────── Audit opinion and verification ──────────────


class TestOpinion:
    def test_pdf_hash_and_public_verification(self, client, admin_token, isolated_audit):
        pid = _create(client, admin_token, network_9377(reservoir_head=80)).json()["id"]
        res = _audit(client, admin_token, pid)
        pdf = client.get(f"/api/v1/auditoria/proyectos/{pid}/dictamen.pdf", headers=_auth(admin_token))
        assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
        assert pdf.content[:5] == b"%PDF-"
        sha = hashlib.sha256(pdf.content).hexdigest()
        assert pdf.headers["x-content-sha256"] == sha == res["pdf_sha256"]
        assert pdf.headers["x-huella-sha256"] == res["huella_sha256"]

        client.cookies.clear()
        v = client.get(f"/api/v1/auditoria/verificar/{res['huella_sha256']}")  # no session
        assert v.status_code == 200
        body = v.json()
        assert body["valido"] and body["veredicto"] == "RECHAZADO" and body["pdf_sha256"] == sha
        assert client.get("/api/v1/auditoria/verificar/" + "0" * 64).status_code == 404
        assert client.get("/api/v1/auditoria/verificar/no-hex").status_code == 400

    def test_fingerprint_is_deterministic_over_the_content(self):
        a = {"b": 1, "a": [1, 2], "c": {"z": "á"}}
        b = json.loads(json.dumps(a))
        assert rules_engine.fingerprint(a) == rules_engine.fingerprint(b)
        assert rules_engine.fingerprint(a) != rules_engine.fingerprint({**a, "b": 2})

    def test_pdf_without_opinion_404(self, client, admin_token, isolated_audit):
        pid = _create(client, admin_token, network_9377()).json()["id"]
        r = client.get(f"/api/v1/auditoria/proyectos/{pid}/dictamen.pdf", headers=_auth(admin_token))
        assert r.status_code == 404


# ───────────────────────────── Reglas ──────────────────────────────────────


class TestRules:
    def test_seed_021_does_not_invent_values(self):
        # 021 leaves the unverified parameters WITHOUT A VALUE and pending; only 022 (engineering approval) gives them
        # a value.
        sql = (ROOT / "sql" / "legacy" / "021_auditoria_proyectos.sql").read_text(encoding="utf-8")
        for c in (
            "V_MIN",
            "V_MAX",
            "D_MIN",
            "INCENDIO_CAUDAL",
            "INCENDIO_P_RESIDUAL",
            "EDAD_AGUA_MAX",
            "EMPALME_DELTA_MAX",
        ):
            row = sql[sql.index(f"('{c}'") :].split("\n  (")[0]
            assert "NULL, NULL" in row and "pendiente_revision_ingeniero" in row, c

    def test_rules_confirmed_by_022(self, client, admin_token):
        rules = {
            r["codigo"]: r for r in client.get("/api/v1/auditoria/reglas", headers=_auth(admin_token)).json()["reglas"]
        }
        assert rules["P_MIN_DIN_MAS_12500"]["valor_min"] == 15 and rules["P_MIN_DIN_MAS_12500"]["articulo"] == "Art. 61"
        assert rules["P_MIN_DIN_HASTA_12500"]["valor_min"] == 10
        assert rules["P_MAX_EST"]["valor_max"] == 50 and rules["P_MAX_EST"]["articulo"].startswith("Art. 62")
        expected = {
            "V_MIN": ("valor_min", 0.5),
            "V_MAX": ("valor_max", 3.0),
            "D_MIN": ("valor_min", 75),
            "INCENDIO_CAUDAL": ("valor_min", 5),
            "INCENDIO_P_RESIDUAL": ("valor_min", 10),
            "EDAD_AGUA_MAX": ("valor_max", 72),
            "EMPALME_DELTA_MAX": ("valor_max", 2),
        }
        for c, (field, v) in expected.items():
            assert rules[c][field] == v and rules[c]["estado_confirmacion"] == "confirmado", c
            assert "022" in (rules[c]["nota"] or ""), "La procedencia del valor queda registrada"
        # The audit rules are confirmed. The operational ones of F5 (scenario 'operacion': drops of scenarios and
        # remote control) stay pending on purpose, with the value that used to be fixed in the code. F27:
        # HIDRANTE_DIST_MAX is confirmed (300 m in a residential area, art. 71); the checks of declared values (supply
        # rate, K1, K2, losses) are confirmed in revision 0008, when compared with the literal text.
        declared = {c for c, r in rules.items() if r["escenario"] == "declarado"}
        assert declared == {
            "DOTACION_MAX_BAJA",
            "DOTACION_MAX_MEDIA",
            "DOTACION_MAX_ALTA",
            "K1_MAX_HASTA_12500",
            "K1_MAX_MAS_12500",
            "K2_MAX_HASTA_12500",
            "K2_MAX_MAS_12500",
            "PERDIDAS_MAX",
        }
        assert all(
            r["estado_confirmacion"] == "confirmado"
            for r in rules.values()
            if r["activo"] and r["escenario"] != "operacion"
        )
        assert all(rules[c]["texto_literal_cotejado"] for c in declared)
        assert rules["HIDRANTE_DIST_MAX"]["estado_confirmacion"] == "confirmado"

    def test_is_not_confirmed_without_a_value_or_with_negatives(self, client, admin_token, isolated_audit):
        r = client.put(
            "/api/v1/auditoria/reglas/V_MIN", headers=_auth(admin_token), json={"estado_confirmacion": "confirmado"}
        )
        assert r.status_code == 422
        r = client.put(
            "/api/v1/auditoria/reglas/V_MIN",
            headers=_auth(admin_token),
            json={"valor_min": -1, "estado_confirmacion": "pendiente_revision_ingeniero"},
        )
        assert r.status_code == 422

    def test_version_goes_up_on_edit(self, client, admin_token, db, isolated_audit):
        v0 = db.execute(text("SELECT version FROM audit_rules WHERE code='D_MIN'")).scalar()
        _rule(client, admin_token, "D_MIN", valor_min=50, estado_confirmacion="pendiente_revision_ingeniero")
        assert db.execute(text("SELECT version FROM audit_rules WHERE code='D_MIN'")).scalar() == v0 + 1

    def test_management_does_not_edit_rules(self, client, db):
        from api.core.security import hash_password
        from tests.auth_util import token_for

        role = db.execute(text("SELECT id FROM roles WHERE name='gerencia'")).scalar()
        db.execute(
            text("""
            INSERT INTO users (role_id, username, email, hashed_password, is_active)
            VALUES (:r, 'gerente_audit', 'ga@test.local', :h, TRUE)
            ON CONFLICT (username) DO UPDATE SET role_id = EXCLUDED.role_id
        """),
            {"r": role, "h": hash_password("x-123456")},
        )
        db.commit()
        tok = token_for("gerente_audit")
        assert client.get("/api/v1/auditoria/reglas", headers=_auth(tok)).status_code == 200
        r = client.put(
            "/api/v1/auditoria/reglas/V_MIN",
            headers=_auth(tok),
            json={"valor_min": 0.3, "estado_confirmacion": "pendiente_revision_ingeniero"},
        )
        assert r.status_code == 403


# ───────────────────────────── Week 4: demo examples ───────────────────────

EXAMPLES = ROOT / "epanet" / "ejemplos"


class TestDemoExamples:
    """The .inp files of epanet/ejemplos/ give the verdict announced in the script."""

    def test_versioned_examples_match_the_generator(self):
        from fixtures.demo_examples import demo_network

        assert (EXAMPLES / "proyecto_nuevo_epsg9377.inp").read_bytes() == demo_network()
        assert (EXAMPLES / "proyecto_rechazado_epsg9377.inp").read_bytes() == demo_network(
            50, "Urbanizacion El Prado - etapa 1 (falla controlada T4 50 mm)"
        )

    def test_clean_project_approved_with_five_scenarios(self, client, admin_token, isolated_audit, db):
        from fixtures.demo_examples import DEMO_DATA, DEMO_POPULATION

        # F27: with the figures compared with the literal text (revision 0008), the clean example (with hydrants,
        # residential urban area) comes out APROBADO.
        before = _models_hash()
        r = _create(
            client,
            admin_token,
            (EXAMPLES / "proyecto_nuevo_epsg9377.inp").read_bytes(),
            poblacion_diseno=str(DEMO_POPULATION),
            **DEMO_DATA,
        )
        assert r.status_code == 201, r.text
        assert r.json()["diagnostico"]["advertencias"] == 0
        res = _audit(client, admin_token, r.json()["id"])
        assert res["veredicto"] == "APROBADO", res["hallazgos"]
        assert res["hallazgos"] == [] and res["resumen"]["reglas_no_evaluadas"] == {}
        assert res["resumen"]["reglas_pendientes"] == []
        scenario = res["escenarios"]
        assert set(scenario) == {"estatico", "qmh", "eps72", "incendio", "empalme", "diseno_declarado", "lavado"}
        assert scenario["lavado"]["estado"] == "ejecutado" and scenario["lavado"]["sin_capacidad"] == []
        assert all(scenario[k]["estado"] == "ejecutado" for k in ("estatico", "qmh", "eps72", "incendio"))
        assert scenario["empalme"]["estado"] == "no_aplica"
        assert (
            scenario["incendio"]["caudal_incendio_lps"] == 5 and scenario["incendio"]["presion_residual_min_mca"] >= 10
        )
        assert {
            "V_MIN",
            "V_MAX",
            "D_MIN",
            "INCENDIO_P_RESIDUAL",
            "EDAD_AGUA_MAX",
            "P_MAX_EST",
            "P_MIN_DIN_HASTA_12500",
            "HIDRANTE_DIST_MAX",
            "HIDRANTE_DIAMETRO",
            "DOTACION_MAX_BAJA",
            "K1_MAX_HASTA_12500",
            "K2_MAX_HASTA_12500",
            "PERDIDAS_MAX",
        } <= set(res["resumen"]["reglas_evaluadas"])
        assert _models_hash() == before

    def test_project_with_a_controlled_failure_rejected(self, client, admin_token, isolated_audit):
        from fixtures.demo_examples import DEMO_DATA, DEMO_POPULATION

        r = _create(
            client,
            admin_token,
            (EXAMPLES / "proyecto_rechazado_epsg9377.inp").read_bytes(),
            poblacion_diseno=str(DEMO_POPULATION),
            **DEMO_DATA,
        )
        res = _audit(client, admin_token, r.json()["id"])
        assert res["veredicto"] == "RECHAZADO"
        inc = {(h["regla_codigo"], h["elemento_id"]) for h in res["hallazgos"] if h["severidad"] == "incumple"}
        assert ("D_MIN", "T4") in inc
        # F27: residual fire pressure is a technical criterion (the regulation does not set it): observation
        obs = {(h["regla_codigo"], h["elemento_id"]) for h in res["hallazgos"] if h["severidad"] == "advertencia"}
        assert ("INCENDIO_P_RESIDUAL", "J4") in obs
        assert all(h["tipo_fuente"] == "normativa" for h in res["hallazgos"] if h["severidad"] == "incumple")
        pdf = client.get(f"/api/v1/auditoria/proyectos/{r.json()['id']}/dictamen.pdf", headers=_auth(admin_token))
        assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-"
