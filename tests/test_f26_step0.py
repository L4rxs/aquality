"""
F26 — step 0: improvements of the audit found with the demo network ("Altos de las Acacias" project on
cerete_demo_v10, on the user's PC).

- HIDRANTE_DIST_MAX: new rule of the regulatory engine, pending the engineer's confirmation, with a finding per
  missing hydrant.
- INCENDIO_CAUDAL: the discrepancy 10 L/s (research) against 5 L/s (migration 022) is noted in the rule
  (``review_notice``) without changing the value, and the panel shows it; saving the rule deletes it.
- Default tie-in radius of 2 m, with the distance of each candidate.
- TRANSIT_GRID: warning if public water goes through the project between two tie-ins.
- ID_LARGO_EPANET: identifiers of more than 31 characters listed in the preliminary report (WNTR rejects them
  without saying which ones).
"""

import sys
from pathlib import Path

import pytest
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent))

from api.services.audit import ingestion, rules_engine  # noqa: E402
from api.services.ingestion.reader import ReadError, read_inp  # noqa: E402
from tests.test_audit import _audit, _auth, _create, isolated_audit  # noqa: E402, F401

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "epanet" / "ejemplos" / "proyecto_nuevo_epsg9377.inp"
HYDRANTS_RULE = {
    "HIDRANTE_DIST_MAX": {
        "codigo": "HIDRANTE_DIST_MAX",
        "articulo": None,
        "valor_max": 300.0,
        "estado_confirmacion": "pendiente_revision_ingeniero",
        "activo": True,
    }
}


def _example_wn():
    import wntr

    return wntr.network.WaterNetworkModel(str(EXAMPLE))


# ───────────────────────────── migration 0004 ─────────────────────────────


class TestMigration:
    def test_hydrants_rule_confirmed_in_f27(self, db):
        """It came in pending in F26; F27 confirms it: 300 m in a residential area (art. 71)."""
        r = (
            db.execute(
                text(
                    "SELECT min_value AS valor_min, max_value AS valor_max, unit AS unidad, scenario AS escenario, confirmation_status AS estado_confirmacion, is_active AS activo, zone AS zona, article AS articulo "
                    "FROM audit_rules WHERE code = 'HIDRANTE_DIST_MAX'"
                )
            )
            .mappings()
            .one()
        )
        assert r["valor_min"] is None and float(r["valor_max"]) == 300
        assert r["unidad"] == "m" and r["escenario"] == "diseno" and r["activo"]
        assert r["estado_confirmacion"] == "confirmado" and r["zona"] == "residencial" and r["articulo"] == "Art. 71"

    def test_fire_flow_by_population_in_f27(self, db):
        """F26 noted the 5 / 10 L/s discrepancy; F27 solves it with a rule per population (art. 70)."""
        rows = db.execute(
            text("""
            SELECT code AS codigo, min_value AS valor_min, min_population AS poblacion_min, max_population AS poblacion_max, review_notice AS aviso_revision FROM audit_rules
             WHERE parameter = 'caudal_incendio' ORDER BY min_value
        """)
        ).fetchall()
        assert [(f[0], float(f[1]), f[2], f[3]) for f in rows] == [
            ("INCENDIO_CAUDAL", 5.0, None, 12500),
            ("INCENDIO_CAUDAL_MAS_12500", 10.0, 12501, None),
        ]
        assert all(f[4] is None for f in rows), "El aviso de F26 queda resuelto"


class TestNoticeInThePanel:
    def test_rules_return_the_notice_and_saving_clears_it(self, client, admin_token, db):
        notice = db.execute(
            text("SELECT review_notice AS aviso_revision FROM audit_rules WHERE code='INCENDIO_CAUDAL'")
        ).scalar()
        rules = client.get("/api/v1/auditoria/reglas", headers=_auth(admin_token)).json()["reglas"]
        fire = next(r for r in rules if r["codigo"] == "INCENDIO_CAUDAL")
        assert fire["aviso_revision"] == notice
        try:
            r = client.put(
                "/api/v1/auditoria/reglas/INCENDIO_CAUDAL",
                headers=_auth(admin_token),
                json={"valor_min": 5.0, "valor_max": None, "estado_confirmacion": "confirmado"},
            )
            assert r.status_code == 200, r.text
            assert r.json()["aviso_revision"] is None
            assert r.json()["valor_min"] == 5.0
        finally:
            db.rollback()
            db.execute(
                text("UPDATE audit_rules SET review_notice = :a, updated_by = NULL WHERE code='INCENDIO_CAUDAL'"),
                {"a": notice},
            )
            db.commit()


# ───────────────────────────── hidrantes ──────────────────────────────────


class TestHydrants:
    def test_example_with_hydrants_complies(self):
        ctx = rules_engine.Ctx(HYDRANTS_RULE, {})
        res = rules_engine.hydrants_rule(ctx, _example_wn())
        # F27b (D-F11-7): art. 71 measures the spacing between consecutive hydrants along the network
        assert res["evaluada"] and res["hidrantes"] == 5 and res["tramos_excedidos"] == 0 and res["faltantes"] == 0
        assert res["separacion_max_m"] < 300
        assert ctx.findings == [] and "HIDRANTE_DIST_MAX" in ctx.evaluated

    def test_uncovered_zone_one_finding_at_the_farthest_junction(self):
        wn = _example_wn()
        for j in ("J3", "J4"):
            wn.get_node(j).tag = None
        coverage = {
            "codigo": "HIDRANTE_COBERTURA",
            "valor_max": 150.0,
            "tipo_fuente": "criterio_tecnico",
            "estado_confirmacion": "confirmado",
            "activo": True,
        }
        ctx = rules_engine.Ctx({**HYDRANTS_RULE, "HIDRANTE_COBERTURA": coverage}, {})
        assert rules_engine.hydrants_rule(ctx, wn)["cobertura"]["zonas_lejanas"] == 1
        (h,) = ctx.findings
        # F27b: coverage is a technical criterion. J4 is 274.5 + 202.2 m away from J2 along the network: the farthest
        # one of the area {J3, J4}
        assert h["regla_codigo"] == "HIDRANTE_COBERTURA" and h["elemento_id"] == "J4"
        assert h["severidad"] == "advertencia" and h["limite"] == 150
        assert h["valor"] == pytest.approx(476.7, abs=1) and "Cobertura de hidrantes" in h["mensaje"]

    def test_without_hydrants_a_single_project_finding(self):
        wn = _example_wn()
        for j in wn.junction_name_list:
            wn.get_node(j).tag = None
        ctx = rules_engine.Ctx(HYDRANTS_RULE, {})
        rules_engine.hydrants_rule(ctx, wn)
        (h,) = ctx.findings
        assert h["elemento_tipo"] == "proyecto" and "no declara hidrantes" in h["mensaje"]

    def test_confirmed_is_non_compliant(self):
        wn = _example_wn()
        for j in wn.junction_name_list:
            wn.get_node(j).tag = None
        rules = {"HIDRANTE_DIST_MAX": {**HYDRANTS_RULE["HIDRANTE_DIST_MAX"], "estado_confirmacion": "confirmado"}}
        # F27: it rejects in a declared residential area; without an area type it is an observation
        ctx = rules_engine.Ctx(rules, {}, {"tipo_zona": "residencial_unifamiliar"})
        rules_engine.hydrants_rule(ctx, wn)
        assert ctx.findings[0]["severidad"] == "incumple"
        ctx = rules_engine.Ctx(rules, {})
        rules_engine.hydrants_rule(ctx, wn)
        assert (
            ctx.findings[0]["severidad"] == "advertencia" and "no declara el tipo de zona" in ctx.findings[0]["mensaje"]
        )

    def test_without_a_value_it_is_not_evaluated(self):
        rules = {"HIDRANTE_DIST_MAX": {**HYDRANTS_RULE["HIDRANTE_DIST_MAX"], "valor_max": None}}
        ctx = rules_engine.Ctx(rules, {})
        assert rules_engine.hydrants_rule(ctx, _example_wn()) == {"evaluada": False}
        assert "HIDRANTE_DIST_MAX" in ctx.not_evaluated

    def test_tag_is_case_insensitive(self):
        wn = _example_wn()
        wn.get_node("J1").tag = "Hidrante tipo poste"
        assert rules_engine.is_hydrant(wn.get_node("J1"))
        wn.get_node("J1").tag = "VALVULA"
        assert not rules_engine.is_hydrant(wn.get_node("J1"))


# ───────────────────────────── transit grid ───────────────────────────────


def _network_with_two_connections():
    """Existing network with a well-supplied end (E1) and another with high demand far away (E2) through a narrow pipe;
    the project joins E1 and E2 with a wide pipe.
    """
    import wntr

    e = wntr.network.WaterNetworkModel()
    e.add_reservoir("R1", base_head=60, coordinates=(0, 0))
    e.add_junction("E1", base_demand=0.0, elevation=10, coordinates=(10, 0))
    e.add_junction("E2", base_demand=0.010, elevation=10, coordinates=(1000, 0))
    e.add_pipe("X1", "R1", "E1", length=10, diameter=0.3, roughness=130)
    e.add_pipe("X2", "E1", "E2", length=3000, diameter=0.075, roughness=130)
    p = wntr.network.WaterNetworkModel()
    p.add_junction("A", base_demand=0.0005, elevation=10, coordinates=(10, 1))
    p.add_junction("B", base_demand=0.0005, elevation=10, coordinates=(1000, 1))
    p.add_pipe("T", "A", "B", length=1000, diameter=0.2, roughness=130)
    connections = [
        {"nodo_proyecto": "A", "nodo_existente": "E1", "distancia_m": 1, "confirmado": True},
        {"nodo_proyecto": "B", "nodo_existente": "E2", "distancia_m": 1, "confirmado": True},
    ]
    return e, p, connections


class TestTransitGrid:
    def test_two_connections_with_through_flow_warn(self):
        e, p, connections = _network_with_two_connections()
        wn, _, _ = rules_engine.coupled_model(e, p, connections)
        ctx = rules_engine.Ctx({}, {})
        res = rules_engine.connection_scenario(ctx, e, wn, None, connections)
        assert res["malla_de_paso"]["detectada"] and res["malla_de_paso"]["caudal_paso_max_lps"] > 1
        (h,) = [h for h in ctx.findings if h["regla_codigo"] == rules_engine.TRANSIT_GRID]
        assert h["severidad"] == "advertencia" and h["elemento_id"] == "B"
        assert "válvulas de retención" in h["mensaje"]

    def test_a_single_connection_does_not_apply(self):
        e, p, connections = _network_with_two_connections()
        wn, _, _ = rules_engine.coupled_model(e, p, connections[:1])
        ctx = rules_engine.Ctx({}, {})
        res = rules_engine.connection_scenario(ctx, e, wn, None, connections[:1])
        assert "malla_de_paso" not in res
        assert not [h for h in ctx.findings if h["regla_codigo"] == rules_engine.TRANSIT_GRID]

    def test_two_connections_without_through_flow_do_not_warn(self):
        e, p, connections = _network_with_two_connections()
        e.get_node("E2").demand_timeseries_list[0].base_value = 0.0  # no difference to push the transit
        p.get_link("T").initial_status = "Closed"
        wn, _, _ = rules_engine.coupled_model(e, p, connections)
        ctx = rules_engine.Ctx({}, {})
        res = rules_engine.connection_scenario(ctx, e, wn, None, connections)
        assert res["malla_de_paso"] == {"detectada": False}


# ───────────────────────────── ingesta ────────────────────────────────────


class TestIngestion:
    def test_default_radius_of_2_m(self, client, admin_token):
        assert ingestion.DEFAULT_CONNECTION_RADIUS_M == 2.0
        r = client.post(
            "/api/v1/auditoria/diagnostico",
            headers=_auth(admin_token),
            data={"tipo": "diseno_nuevo"},
            files={"file": ("p.inp", EXAMPLE.read_bytes(), "text/plain")},
        )
        assert r.status_code == 200, r.text
        assert r.json()["radio_empalme_m"] == 2.0

    def test_identifiers_over_31_characters_in_the_import_report(self, client, admin_token):
        """WNTR rejects them with a message in English without saying which ones: now they are listed."""
        length = "NUDO_DE_PRUEBA_CON_NOMBRE_LARGO_X"  # 33 caracteres
        text_value = EXAMPLE.read_text().replace("J5", length)
        with pytest.raises(ReadError) as e:
            read_inp(text_value.encode())
        assert "límite de EPANET" in str(e.value) and length in str(e.value)
        (x,) = e.value.extra["identificadores_largos"]
        assert x["id"] == length and x["caracteres"] == 33 and x["seccion"] == "[JUNCTIONS]"

        r = client.post(
            "/api/v1/auditoria/diagnostico",
            headers=_auth(admin_token),
            data={"tipo": "diseno_nuevo"},
            files={"file": ("p.inp", text_value.encode(), "text/plain")},
        )
        assert r.status_code == 422, r.text
        (p,) = r.json()["diagnostico"]["problemas"]
        assert p["codigo"] == "ID_LARGO_EPANET" and p["elemento_id"] == length and p["valor"] == 33

        r = client.post(
            "/api/v1/redes/importaciones",
            headers=_auth(admin_token),
            files={"file": ("p.inp", text_value.encode(), "text/plain")},
        )
        # Step 0A of F27: the analysis is asynchronous; the reason stays in the import.
        assert r.status_code == 202, r.text
        from api.tasks.network_tasks import analyze_import

        imp_id = r.json()["id"]
        assert analyze_import.apply(kwargs={"import_id": imp_id}).successful()
        imp = client.get(f"/api/v1/redes/importaciones/{imp_id}", headers=_auth(admin_token)).json()
        assert imp["estado"] == "error" and imp["error_detalle"]["http_status"] == 422
        assert imp["error_detalle"]["identificadores_largos"][0]["id"] == length

    def test_31_characters_are_accepted(self):
        text_value = EXAMPLE.read_text().replace("J5", "N" * 31)
        assert "N" * 31 in read_inp(text_value.encode()).wn.node_name_list


# ───────────────────────────── end to end ─────────────────────────────────


class TestOpinionWithPendingRule:  # F26; since the F27 comparison (0008) no rule is left pending
    def test_clean_example_approved_without_pending_rules(self, client, admin_token, isolated_audit):
        from fixtures.demo_examples import DEMO_DATA, DEMO_POPULATION

        r = _create(client, admin_token, EXAMPLE.read_bytes(), poblacion_diseno=str(DEMO_POPULATION), **DEMO_DATA)
        assert r.status_code == 201, r.text
        res = _audit(client, admin_token, r.json()["id"])
        assert res["veredicto"] == "APROBADO", res
        assert res["hallazgos"] == [] and res["resumen"]["reglas_no_evaluadas"] == {}
        assert res["resumen"]["reglas_pendientes"] == []
        assert "HIDRANTE_DIST_MAX" in res["resumen"]["reglas_evaluadas"]
