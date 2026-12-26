"""
F24c, D-M2-5: regulatory compliance separated from the incremental impact on existing users.

Technical criterion of the reviewing civil engineer (ADR 0017), approved by the user on 12 Dec 2026:

- art. 61 is checked at the project's demand nodes, in the peak hour, with its tolerances per area;
- on existing users, A (without the project) is compared with B (with it): drop classes (0.05 / 0.10 /
  0.30 m, editable technical criterion), limit crossing always marked, pre-existing deficit apart;
- it rejects taking an existing user below the absolute limit with a drop >= 0.10 m, with a justified
  exception of the signing engineer;
- only the administrator changes the regulatory requirements.

Synthetic corpus case: ``tests/corpus/generate_coupled.py`` (``IMPACT_CASES``).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy import text

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests" / "corpus"))

import generate_coupled as G  # noqa: E402

from api.services import signature  # noqa: E402
from api.services.audit import rules_engine  # noqa: E402
from api.services.audit.service import current_rules  # noqa: E402
from tests.f27_signature_util import ENG_PASSWORD, auth, pdf_text  # noqa: E402
from tests.test_audit import EXAMPLES, _audit, _create, isolated_audit  # noqa: E402, F401
from tests.test_f27_signature import _validate, signer  # noqa: E402, F401

COUPLED = G.DESTINATION
DATA = {
    "zona": "urbana",
    "tipo_zona": "residencial_unifamiliar",
    "diametro_hidrante_mm": 75,
    "dotacion_neta": 120,
    "k1": 1.3,
    "k2": 1.6,
    "perdidas_pct": 20,
    "altitud_msnm": 15,
}
VARIANTS = [n for n, c in G.IMPACT_CASES.items() if c[1] is not None]


@pytest.fixture(scope="module")
def rules():
    """Current rules with everything confirmed: that way "APROBADO" does not depend on the pending operational criteria."""
    from api.core.database import SessionLocal

    s = SessionLocal()
    try:
        r = current_rules(s)
    finally:
        s.close()
    return {k: {**v, "estado_confirmacion": "confirmado"} for k, v in r.items()}


def _audit_impact(rules: dict, name: str) -> dict:
    connections = [
        {"nodo_proyecto": a, "nodo_existente": b, "distancia_m": G.CONNECTION_SPACING, "confirmado": True}
        for a, b in G.IMPACT_CONNECTIONS
    ]
    return rules_engine.run_audit(
        str(COUPLED / name),
        "ampliacion",
        G.PROJECT_POPULATION,
        rules,
        {},
        {"problemas": []},
        connections,
        existing_path=str(COUPLED / "impacto_base.inp"),
        existing_population=G.EXISTING_POPULATION,
        data=DATA,
    )


def _u1(res: dict) -> dict | None:
    users = res["escenarios"]["empalme"]["impacto_existentes"]["usuarios"]
    return next((u for u in users if u["nudo"] == "U1"), None)


# ───────────────────────────── synthetic corpus ─────────────────────────────


@pytest.mark.parametrize("name", VARIANTS)
def test_variants_give_the_verdict_of_the_criterion(rules, name):
    _, expected, _, drop = G.IMPACT_CASES[name]
    res = _audit_impact(rules, name)
    errors = {k: v for k, v in res["escenarios"].items() if v.get("estado") == "error"}
    assert not errors, errors
    assert res["veredicto"] == expected, [(h["severidad"], h["mensaje"]) for h in res["hallazgos"]]
    imp = res["escenarios"]["empalme"]["impacto_existentes"]
    assert imp["limites_mca"] == [15.0, 12.0, 10.0] and imp["limite_absoluto_mca"] == 10.0
    assert imp["umbrales_caida_m"] == {"menor": 0.05, "requiere_revision": 0.10, "significativa": 0.30}
    # U1 already missed 15 mwc without the project: it is a pre-existing deficit, reported apart
    assert "U1" in imp["deficit_preexistente"]["nudos"]
    u1 = _u1(res)
    if u1 is not None:
        assert u1["presion_a"] == pytest.approx(10.03, abs=0.005)
        assert -u1["variacion_m"] == pytest.approx(drop, abs=0.015)
        # Complementary indicators: daily average and minimum of the period, in A and in B
        assert {"media_a", "media_b", "minimo_a", "minimo_b"} <= set(u1)


def test_without_relevance_it_lists_no_users_or_connection_findings(rules):
    res = _audit_impact(rules, "impacto_sin_relevancia.inp")
    assert _u1(res) is None
    assert not [h for h in res["hallazgos"] if h["escenario"] == "empalme"]
    assert res["escenarios"]["empalme"]["impacto_existentes"]["conteo_por_clase"]["despreciable"] == 3


@pytest.mark.parametrize(
    "name, category", [("impacto_despreciable_cruza.inp", "despreciable"), ("impacto_menor_cruza.inp", "menor")]
)
def test_a_threshold_never_hides_a_boundary_crossing(rules, name, category):
    res = _audit_impact(rules, name)
    u1 = _u1(res)
    assert u1 and u1["clase"] == category and u1["cruza"] == [10.0] and u1["resultado"] == "revision_tecnica"
    h = [h for h in res["hallazgos"] if h["elemento_id"] == "U1"]
    assert len(h) == 1 and h[0]["severidad"] == "advertencia" and "Cambio de condición normativa" in h[0]["mensaje"]
    assert not res["resumen"]["excepcion_posible"]


def test_below_the_absolute_with_a_review_drop_rejects_and_allows_an_exception(rules):
    res = _audit_impact(rules, "impacto_bajo_absoluto.inp")
    u1 = _u1(res)
    assert u1["resultado"] == "rechaza" and u1["clase"] == "requiere_revision"
    non_compliant = [h for h in res["hallazgos"] if h["severidad"] == "incumple"]
    assert [h["elemento_id"] for h in non_compliant] == ["U1"]
    assert non_compliant[0]["articulo"] == "Art. 61" and non_compliant[0]["tipo_fuente"] == "normativa"
    assert res["resumen"]["excepcion_posible"] is True
    # The review drops of K0 and K1, which do not end below the absolute limit, are a technical review
    assert {h["elemento_id"] for h in res["hallazgos"] if h["escenario"] == "empalme"} == {"U1", "K0", "K1"}
    # The area below 10 mwc grows because of the project
    b10 = next(b for b in res["escenarios"]["empalme"]["impacto_existentes"]["bandas"] if b["limite"] == 10)
    assert b10["aumento_por_proyecto"] > 0 and b10["llevados_por_proyecto"] == 1


def test_project_below_the_minimum_rejects_without_exception(rules):
    res = _audit_impact(rules, "impacto_proyecto_bajo_minimo.inp")
    non_compliant = [h for h in res["hallazgos"] if h["severidad"] == "incumple"]
    assert non_compliant and all(h["escenario"] == "qmh" for h in non_compliant)
    assert res["resumen"]["excepcion_posible"] is False


def test_editable_technical_thresholds_change_the_category(rules):
    """With the review threshold at 0.30 m, the 0.22 m drop no longer rejects: it stays as a technical review."""
    others = {**rules, "EMPALME_CAIDA_REVISION": {**rules["EMPALME_CAIDA_REVISION"], "valor_max": 0.25}}
    res = _audit_impact(others, "impacto_bajo_absoluto.inp")
    assert res["veredicto"] == "APROBADO_CON_OBSERVACIONES"
    assert _u1(res)["clase"] == "menor" and _u1(res)["cruza"] == [10.0]


def test_drop_category_at_the_edges():
    u = dict(rules_engine.DROP_THRESHOLDS)
    assert [rules_engine.drop_category(c, u) for c in (0.0, 0.049, 0.05, 0.099, 0.10, 0.30, 0.301)] == [
        "despreciable",
        "despreciable",
        "menor",
        "menor",
        "requiere_revision",
        "requiere_revision",
        "significativa",
    ]


def test_f24c_rules_and_new_version_without_endorsement(db):
    rows = {
        r.codigo: r
        for r in db.execute(
            text(
                "SELECT code AS codigo, source_type AS tipo_fuente, max_value AS valor_max, is_active AS activo, justification AS justificacion, note AS nota FROM audit_rules"
            )
        )
    }
    for code, value in rules_engine.DROP_THRESHOLDS.items():
        assert rows[code].tipo_fuente == "criterio_tecnico" and float(rows[code].valor_max) == value
        assert "ingeniero civil revisor" in rows[code].justificacion
    assert rows["EMPALME_DELTA_MAX"].activo is False
    assert "F24c" in rows["P_MIN_DIN_MAS_12500"].nota


# ───────────────────────────── separation of parameters ─────────────────────


class TestParameterSeparation:
    def test_the_engineer_does_not_change_a_regulatory_requirement(self, client, signer, db, isolated_audit):  # noqa: F811
        r = client.put(
            "/api/v1/auditoria/reglas/P_MIN_DIN_MAS_12500",
            headers=auth(signer["token"]),
            json={"valor_min": 12, "estado_confirmacion": "confirmado", "justificacion_cambio": "otra norma ficticia"},
        )
        assert r.status_code == 403, r.text
        assert "requisito normativo" in r.json()["detail"]
        assert (
            db.execute(text("SELECT min_value AS valor_min FROM audit_rules WHERE code='P_MIN_DIN_MAS_12500'")).scalar()
            == 15
        )
        assert db.execute(text("SELECT count(*) FROM access_logs WHERE action = 'regla_normativa_denegada'")).scalar()

    def test_the_engineer_adjusts_a_technical_threshold_and_the_set_loses_the_endorsement(
        self,
        client,
        signer,  # noqa: F811
        db,
        isolated_audit,  # noqa: F811
    ):
        before = signature.rules_version(list(current_rules(db).values()))
        r = client.put(
            "/api/v1/auditoria/reglas/EMPALME_CAIDA_REVISION",
            headers=auth(signer["token"]),
            json={"valor_max": 0.12, "estado_confirmacion": "confirmado"},
        )
        assert r.status_code == 200, r.text
        db.rollback()
        assert signature.rules_version(list(current_rules(db).values())) != before

    def test_the_admin_changes_a_regulatory_requirement_with_source_and_justification(
        self,
        client,
        admin_token,
        isolated_audit,  # noqa: F811
    ):
        url = "/api/v1/auditoria/reglas/P_MIN_DIN_MAS_12500"
        without_note = client.put(
            url, headers=auth(admin_token), json={"valor_min": 14, "estado_confirmacion": "confirmado"}
        )
        assert without_note.status_code == 422
        ok = client.put(
            url,
            headers=auth(admin_token),
            json={
                "valor_min": 14,
                "estado_confirmacion": "confirmado",
                "justificacion_cambio": "Prueba: norma ficticia de otro país",
            },
        )
        assert ok.status_code == 200, ok.text


# ───────────────────────────── justified exception ──────────────────────────


@pytest.fixture
def rejected_by_existing(client, admin_token, isolated_audit, monkeypatch, rules):  # noqa: F811
    """Real audit opinion RECHAZADO only because of an existing user (corpus variant), pending signature.

    The project is created through the API with any example and the engine returns the result of the variant
    ``impacto_bajo_absoluto`` (or that of a project below the minimum).
    """
    from api.services.audit import service

    def create(variant: str = "impacto_bajo_absoluto.inp") -> dict:
        result = _audit_impact(rules, variant)
        monkeypatch.setattr(service.rules_engine, "run_audit", lambda *a, **k: result)
        r = _create(client, admin_token, (EXAMPLES / "proyecto_nuevo_epsg9377.inp").read_bytes(), **DATA)
        assert r.status_code == 201, r.text
        res = _audit(client, admin_token, r.json()["id"])
        assert res["veredicto"] == "RECHAZADO"
        return {"pid": r.json()["id"], "run": res["id"], "doc_id": res["firma"]["documento_id"]}

    return create


def _exception(client, tok, case, **changes):
    body = {
        "justificacion": "La caída de 0,22 m en U1 se compensa con la válvula reguladora ya instalada aguas arriba.",
        "mitigacion": "Instalar una válvula reductora en K0 y medir la presión en U1 durante 30 días.",
        "password": ENG_PASSWORD,
        **changes,
    }
    return client.post(
        f"/api/v1/auditoria/proyectos/{case['pid']}/auditorias/{case['run']}/excepcion", headers=auth(tok), json=body
    )


class TestJustifiedException:
    def test_the_signing_engineer_issues_the_exception(self, client, signer, rejected_by_existing, db):  # noqa: F811
        _validate(client, signer)
        case = rejected_by_existing()
        r = _exception(client, signer["token"], case)
        assert r.status_code == 200, r.text
        assert r.json()["matricula"] == "PRUEBA-77777-FICT" and r.json()["usuarios_existentes"] == ["U1"]
        res = client.get(
            f"/api/v1/auditoria/proyectos/{case['pid']}/auditorias/{case['run']}", headers=auth(signer["token"])
        ).json()
        assert res["veredicto"] == "APROBADO_CON_OBSERVACIONES"
        assert res["veredicto_automatico"] == "RECHAZADO"
        assert res["excepcion"]["nombre"]
        # The pending audit opinion shows the automatic verdict and the exception
        pdf = client.get(f"/api/v1/firmas/{case['doc_id']}/pdf", headers=auth(signer["token"]))
        assert pdf.status_code == 200
        text_value = pdf_text(pdf.content)
        assert (
            "Veredicto automático" in text_value
            and "Excepción justificada" in text_value
            and "PRUEBA-77777-FICT" in text_value
        )
        assert "válvula reductora" in text_value
        # Log with name and licence number
        row = db.execute(
            text("""
            SELECT detail AS detalle FROM access_logs WHERE action = 'auditoria_excepcion_justificada' AND succeeded
            ORDER BY id DESC LIMIT 1
        """)
        ).scalar()
        assert row["matricula"] == "PRUEBA-77777-FICT" and row["veredicto_automatico"] == "RECHAZADO"
        # The public verification finds the new hash; a second exception does not fit
        assert client.get(f"/api/v1/auditoria/verificar/{res['huella_sha256']}").status_code == 200
        assert _exception(client, signer["token"], case).status_code == 409

    def test_required_fields_password_and_profile(self, client, signer, rejected_by_existing):  # noqa: F811
        case = rejected_by_existing()
        assert _exception(client, signer["token"], case, justificacion="corta").status_code == 422
        assert _exception(client, signer["token"], case, mitigacion=" " * 30).status_code == 422
        # Profile not validated: it cannot sign, nor issue the exception
        assert _exception(client, signer["token"], case).status_code == 403
        _validate(client, signer)
        assert _exception(client, signer["token"], case, password="mala-clave").status_code == 403

    def test_a_project_breach_does_not_allow_an_exception(self, client, signer, rejected_by_existing):  # noqa: F811
        _validate(client, signer)
        case = rejected_by_existing("impacto_proyecto_bajo_minimo.inp")
        r = _exception(client, signer["token"], case)
        assert r.status_code == 409 and "propio proyecto" in r.json()["detail"]


def test_without_the_existing_system_population_the_import_report_asks_for_it(client, admin_token, db, isolated_audit):  # noqa: F811
    """Without the design population of the existing network, the limit of art. 61 stays "por confirmar"."""
    from pyproj import Transformer

    from tests.test_audit import network_9377

    cer, population, lon, lat = db.execute(
        text("""
        SELECT m.id, m.population AS poblacion, ST_X(n.geom), ST_Y(n.geom) FROM nodes n JOIN networks m ON m.id=n.network_id
        WHERE m.code='cerete' AND n.id='BQ_BELLA_VISTA'
    """)
    ).fetchone()
    x, y = Transformer.from_crs(4326, 9377, always_xy=True).transform(lon, lat)
    db.execute(text("UPDATE networks SET population = NULL WHERE id = :m"), {"m": cer})
    db.commit()
    try:
        r = _create(
            client,
            admin_token,
            network_9377(without_reservoir=True, origin=(x + 1.0, y)),
            tipo="ampliacion",
            red_objetivo_id=str(cer),
        )
        assert r.status_code == 201, r.text
        prob = [p for p in r.json()["diagnostico"]["problemas"] if p["codigo"] == "POBLACION_SISTEMA_POR_CONFIRMAR"]
        assert prob and prob[0]["severidad"] == "advertencia"
        assert "Parámetro por confirmar" in prob[0]["mensaje"]
    finally:
        db.execute(text("UPDATE networks SET population = :p WHERE id = :m"), {"p": population, "m": cer})
        db.commit()
