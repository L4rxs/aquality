"""
F27b, bloque 1: auditoría de proyectos acoplados a una red existente.

Cubre D-F11-6 (válvulas y bombas en el acople, con lo no acoplable en el
informe previo), D-F11-7 (art. 71 como separación entre hidrantes; cobertura
como criterio técnico), D-F11-8 (demanda existente que reemplaza el proyecto),
D-F11-9 (tolerancias del art. 61 sobre los usuarios existentes) y D-F11-10
(nudos detrás de un elemento cerrado por diseño), y la prueba de aceptación:
el caso sintético de corpus con las cinco variantes de Altos de las Acacias
(``tests/corpus/generar_acoplados.py``; los archivos del usuario derivan de OSM
y no van al repositorio).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from pyproj import Transformer
from sqlalchemy import text

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tests" / "corpus"))
sys.path.insert(0, str(RAIZ / "tests"))

import generar_acoplados as G  # noqa: E402
from fixtures.auditoria_redes import red_9377  # noqa: E402

from api.services.audit import ingestion, rules_engine  # noqa: E402
from api.services.audit.service import current_rules  # noqa: E402
from tests.test_auditoria import _auth, _crear, auditoria_aislada  # noqa: E402, F401

ACOPLADOS = RAIZ / "tests" / "corpus" / "sinteticos" / "acoplados"
DATOS = {
    "zona": "urbana",
    "tipo_zona": "residencial_unifamiliar",
    "diametro_hidrante_mm": 75,
    "dotacion_neta": 120,
    "k1": 1.3,
    "k2": 1.6,
    "perdidas_pct": 20,
    "altitud_msnm": 15,
}


def _auditar_caso(reglas: dict, nombre: str, reemplazo: bool = True) -> dict:
    _, pares, _, _ = G.CASOS[nombre]
    empalmes = [
        {"nodo_proyecto": a, "nodo_existente": b, "distancia_m": G.SEPARACION_EMPALME, "confirmado": True}
        for a, b in pares
    ]
    return rules_engine.run_audit(
        str(ACOPLADOS / nombre),
        "ampliacion",
        G.POBLACION_PROYECTO,
        reglas,
        {},
        {"problemas": []},
        empalmes,
        existing_path=str(ACOPLADOS / "base.inp"),
        existing_population=G.POBLACION_EXISTENTE,
        data=DATOS,
        replaced_demand=G.DEMANDA_REEMPLAZADA[nombre[:2]] if reemplazo else None,
    )


def _articulos_que_rechazan(res: dict) -> set[str]:
    # "Art. 63 (mod. Res. 0799/2021)" → "Art. 63"
    return {" ".join(h["articulo"].split()[:2]) for h in res["hallazgos"] if h["severidad"] == "incumple"}


@pytest.fixture(scope="module")
def reglas():
    """Reglas vigentes de la base de pruebas (con la revisión 0013 de F27b)."""
    from api.core.database import SessionLocal

    s = SessionLocal()
    try:
        yield current_rules(s)
    finally:
        s.close()


# ───────────────────────────── corpus sintético ─────────────────────────────


def test_el_caso_versionado_es_el_que_genera_el_script():
    r = subprocess.run(
        [sys.executable, str(RAIZ / "tests" / "corpus" / "generar_acoplados.py"), "--revisar"],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr


@pytest.mark.parametrize("nombre", [n for n in G.CASOS if n != "base.inp"])
def test_cinco_variantes_dan_el_veredicto_esperado(reglas, nombre):
    """Prueba de aceptación de F27b: los veredictos esperados de las cinco variantes."""
    _, _, esperado, articulos = G.CASOS[nombre]
    res = _auditar_caso(reglas, nombre)
    errores = {k: v for k, v in res["escenarios"].items() if v.get("estado") == "error"}
    assert not errores, errores
    if esperado == "viable":
        assert res["veredicto"] in ("APROBADO", "APROBADO_CON_OBSERVACIONES"), [
            h["mensaje"] for h in res["hallazgos"] if h["severidad"] == "incumple"
        ]
        assert res["resumen"]["incumplimientos"] == 0
    else:
        assert res["veredicto"] == esperado
        assert _articulos_que_rechazan(res) == articulos


def test_sin_descontar_la_demanda_existente_z1_se_rechaza_por_doble_conteo(reglas):
    """D-F11-8: sin confirmar la demanda que reemplaza, los usuarios existentes caen por doble conteo."""
    res = _auditar_caso(reglas, "z1_diseno.inp", reemplazo=False)
    assert res["veredicto"] == "RECHAZADO"
    assert _articulos_que_rechazan(res) == {"Art. 61"}
    assert all(h["elemento_tipo"] == "red_existente" for h in res["hallazgos"] if h["severidad"] == "incumple")
    con = _auditar_caso(reglas, "z1_diseno.inp")
    assert any("Demanda existente reemplazada" in s and "S1" in s for s in con["resumen"]["supuestos"])


def test_z1_acopla_valvulas_abiertas_y_cerradas_y_excluye_el_ramal_cerrado(reglas):
    """D-F11-6 y D-F11-10 sobre el caso Z1: válvulas en los empalmes y un ramal futuro cerrado."""
    res = _auditar_caso(reglas, "z1_diseno.inp")
    assert any(
        "VE1 (TCV, activa con su consigna)" in s and "VE2 (TCV, cerrada)" in s for s in res["resumen"]["supuestos"]
    )
    sin = res["escenarios"]["sin_servicio_por_diseno"]
    assert sin["nudos"] == ["ZF1"] and sin["con_demanda"] == []
    assert not any(h["elemento_id"] == "ZF1" for h in res["hallazgos"])


def test_z4_con_refuerzo_marca_los_cruces_de_15_mca_como_revision_tecnica(reglas):
    """D-F11-9, reemplazado en F24c por D-M2-5: los usuarios existentes que bajan de 15 mca sin quedar
    bajo el límite absoluto son un cambio de condición normativa (revisión técnica), no un rechazo."""
    res = _auditar_caso(reglas, "z4_refuerzo.inp")
    e = res["escenarios"]["empalme"]
    assert e["usuarios_bajo_minimo_por_proyecto"] >= 1
    banda = e["impacto_existentes"]["bandas"][0]
    assert banda["limite"] == 15 and banda["aumento_por_proyecto"] > 0 and banda["llevados_por_proyecto"] >= 1
    existentes = [h for h in res["hallazgos"] if h["elemento_tipo"] == "red_existente"]
    assert existentes and all(h["severidad"] == "advertencia" for h in existentes)
    assert any("Cambio de condición normativa" in h["mensaje"] for h in existentes)
    assert rules_engine.ART61_CONNECTION_INTERPRETATION in res["resumen"]["interpretaciones"]


# ───────────────────────────── D-F11-6: válvulas y bombas ───────────────────


def test_acople_conserva_tipo_estado_y_consigna_de_todas_las_valvulas():
    import wntr

    existente = wntr.network.WaterNetworkModel(str(ACOPLADOS / "base.inp"))
    candidatos = [
        p
        for p in (RAIZ / "tests" / "corpus" / "sinteticos").glob("*.inp")
        if "V_GPV" in p.read_text(encoding="latin-1")
    ]
    assert candidatos, "El corpus sintético de F25 trae un caso con todos los tipos de válvula"
    proyecto = wntr.network.WaterNetworkModel(str(candidatos[0]))
    assert rules_engine.uncoupleable_elements(proyecto) == []
    wn, mapa, _ = rules_engine.coupled_model(existente, proyecto, [])
    for v in proyecto.valve_name_list:
        orig, copia = proyecto.get_link(v), wn.get_link(mapa[v])
        assert copia.valve_type == orig.valve_type
        assert str(copia.initial_status) == str(orig.initial_status)
        assert copia.diameter == pytest.approx(orig.diameter)
        if orig.valve_type != "GPV":
            assert copia.initial_setting == pytest.approx(orig.initial_setting)
        else:
            assert copia.headloss_curve_name == mapa[f"curve:{orig.headloss_curve_name}"]
    for b in proyecto.pump_name_list:
        assert wn.get_link(mapa[b]).link_type == "Pump"


def test_un_enlace_no_acoplable_se_informa_y_bloquea_en_el_informe_previo(monkeypatch):
    raro = SimpleNamespace(link_type="Exotica", name="X1", start_node_name="A", end_node_name="B")
    with pytest.raises(ValueError, match="no admite Exotica"):
        rules_engine._add_link(None, None, raro, "L", {"A": "A", "B": "B"})

    monkeypatch.setattr(
        rules_engine, "uncoupleable_elements", lambda wn: [{"elemento_id": "V9", "tipo": "Valve", "motivo": "prueba"}]
    )
    contenido = red_9377(sin_embalse=True)
    wn = ingestion.load_model(contenido)
    geo = ingestion.build_geojson(wn, "EPSG:9377")
    empalmes = [{"nodo_proyecto": "J0", "nodo_existente": "X", "distancia_m": 1.0}]
    diag = ingestion.diagnose(wn, geo, "ampliacion", empalmes)
    assert not diag["apto_para_auditoria"]
    assert any(p["codigo"] == "ELEMENTO_NO_ACOPLABLE" and p["elemento_id"] == "V9" for p in diag["problemas"])
    # En un diseño nuevo no hay acople: no se revisa
    assert all(
        p["codigo"] != "ELEMENTO_NO_ACOPLABLE" for p in ingestion.diagnose(wn, geo, "diseno_nuevo", [])["problemas"]
    )


# ───────────────────────────── D-F11-7: separación entre hidrantes ──────────


def _red_lineal(tramos: list[float], hidrantes: list[int]):
    import wntr

    wn = wntr.network.WaterNetworkModel()
    wn.add_reservoir("R", base_head=40)
    wn.add_junction("N0", elevation=10)
    wn.add_pipe("P0", "R", "N0", length=10, diameter=0.1, roughness=130)
    for i, largo in enumerate(tramos, start=1):
        wn.add_junction(f"N{i}", elevation=10)
        wn.add_pipe(f"P{i}", f"N{i - 1}", f"N{i}", length=largo, diameter=0.1, roughness=130)
    for i in hidrantes:
        wn.get_node(f"N{i}").tag = "HIDRANTE"
    return wn


def test_separacion_por_arbol_de_expansion_minima_detecta_parejas_lejanas():
    # Dos parejas de hidrantes a 100 m, separadas 900 m: el vecino más cercano no lo vería
    wn = _red_lineal([100, 900, 100], [0, 1, 2, 3])
    tramos = rules_engine.hydrant_spacing(wn, ["N0", "N1", "N2", "N3"])
    assert tramos[0][2] == pytest.approx(900) and {tramos[0][0], tramos[0][1]} == {"N1", "N2"}
    assert len(tramos) == 3


def test_art_71_rechaza_la_separacion_y_la_cobertura_solo_advierte(reglas):
    ctx = rules_engine.Ctx(reglas, {}, {"tipo_zona": "residencial_unifamiliar"})
    # Hidrantes a 250 m (cumplen el art. 71) y un ramal de 400 m sin hidrante (solo cobertura)
    wn = _red_lineal([250, 250, 400], [0, 1, 2])
    res = rules_engine.hydrants_rule(ctx, wn)
    assert res["tramos_excedidos"] == 0 and res["separacion_max_m"] == pytest.approx(250)
    assert not [h for h in ctx.findings if h["severidad"] == "incumple"]
    cobertura = [h for h in ctx.findings if h["regla_codigo"] == "HIDRANTE_COBERTURA"]
    assert len(cobertura) == 1 and cobertura[0]["severidad"] == "advertencia" and cobertura[0]["elemento_id"] == "N3"
    assert cobertura[0]["tipo_fuente"] == "criterio_tecnico"

    ctx = rules_engine.Ctx(reglas, {}, {"tipo_zona": "residencial_unifamiliar"})
    rules_engine.hydrants_rule(ctx, _red_lineal([336], [0, 1]))
    inc = [h for h in ctx.findings if h["severidad"] == "incumple"]
    assert len(inc) == 1 and inc[0]["regla_codigo"] == "HIDRANTE_DIST_MAX" and inc[0]["valor"] == pytest.approx(336)


def test_sin_hidrantes_en_mas_de_300_m_incumple_y_con_uno_no_hay_separacion(reglas):
    ctx = rules_engine.Ctx(reglas, {}, {"tipo_zona": "residencial_unifamiliar"})
    rules_engine.hydrants_rule(ctx, _red_lineal([200, 200], []))
    assert [h["severidad"] for h in ctx.findings if h["regla_codigo"] == "HIDRANTE_DIST_MAX"] == ["incumple"]
    ctx = rules_engine.Ctx(reglas, {}, {"tipo_zona": "residencial_unifamiliar"})
    rules_engine.hydrants_rule(ctx, _red_lineal([200, 200], [0]))
    assert not [h for h in ctx.findings if h["regla_codigo"] == "HIDRANTE_DIST_MAX"]


def test_reglas_de_f27b_y_version_nueva_sin_aval(db):
    filas = {
        r[0]: r[1:]
        for r in db.execute(
            text(
                "SELECT code AS codigo, source_type AS tipo_fuente, max_value AS valor_max, confirmation_status AS estado_confirmacion, justification AS justificacion FROM audit_rules "
                "WHERE code IN ('HIDRANTE_DIST_MAX', 'HIDRANTE_COBERTURA')"
            )
        )
    }
    assert filas["HIDRANTE_DIST_MAX"][0] == "normativa" and float(filas["HIDRANTE_DIST_MAX"][1]) == 300
    assert filas["HIDRANTE_COBERTURA"][0] == "criterio_tecnico" and float(filas["HIDRANTE_COBERTURA"][1]) == 150
    assert filas["HIDRANTE_COBERTURA"][3], "Un criterio técnico lleva su justificación"
    assert not rules_engine.can_reject({"tipo_fuente": "criterio_tecnico", "estado_confirmacion": "confirmado"})


# ───────────────────────────── D-F11-9: tolerancias en existentes ───────────


def _pmin(reglas: dict) -> dict:
    return rules_engine.min_pressure_rule(reglas, 20000)


def test_impacto_separa_el_deficit_preexistente_de_lo_que_empuja_el_proyecto(reglas):
    """F24c (D-M2-5): el déficit previo se informa aparte; la variación es del proyecto."""
    ctx = rules_engine.Ctx(reglas, {}, {})
    areas = {f"E{i}": 100.0 for i in range(20)}
    p_solo = {n: 16.0 for n in areas} | {"E0": 11.0}  # E0 ya estaba bajo el mínimo
    p_acop = dict(p_solo) | {"E1": 14.5, "E0": 10.5}  # el proyecto lleva E1 bajo 15
    res = rules_engine.incremental_impact(ctx, _pmin(reglas), p_solo, p_acop, areas, 6)
    assert res["usuarios_bajo_minimo_por_proyecto"] == 1 and res["usuarios_bajo_minimo_antes_del_proyecto"] == 1
    assert res["impacto_existentes"]["deficit_preexistente"]["nudos"] == ["E0"]
    assert sorted(h["elemento_id"] for h in ctx.findings) == ["E0", "E1"]
    assert {h["severidad"] for h in ctx.findings} == {"advertencia"}  # nadie queda bajo 10 mca


def test_impacto_rechaza_solo_bajo_el_limite_absoluto_con_caida_de_revision(reglas):
    """Sin tolerancia por área sobre los existentes: el 20 % del área bajo 15 mca es revisión técnica."""
    ctx = rules_engine.Ctx(reglas, {}, {})
    areas = {f"E{i}": 100.0 for i in range(10)}
    p_solo = {n: 16.0 for n in areas}
    rules_engine.incremental_impact(ctx, _pmin(reglas), p_solo, dict(p_solo) | {"E1": 14.0, "E2": 14.0}, areas, 6)
    assert {h["severidad"] for h in ctx.findings} == {"advertencia"}

    ctx = rules_engine.Ctx(reglas, {}, {})
    areas = {f"E{i}": 100.0 for i in range(100)}
    p_solo = {n: 16.0 for n in areas}
    rules_engine.incremental_impact(ctx, _pmin(reglas), p_solo, dict(p_solo) | {"E3": 9.0}, areas, 6)
    assert [h["severidad"] for h in ctx.findings] == ["incumple"], "Bajo 10 mca con caída >= 0,10 m rechaza"


# ───────────────────────────── D-F11-10: elementos cerrados ─────────────────


def test_sin_servicio_por_diseno_detras_de_un_elemento_cerrado():
    wn = _red_lineal([100, 100], [])
    wn.get_link("P2").initial_status = "Closed"
    assert rules_engine.unserved_by_design(wn) == {"N2"}
    wn.get_link("P2").initial_status = "Open"
    assert rules_engine.unserved_by_design(wn) == set()


# ───────────────────────────── D-F11-8: informe previo y API ────────────────


def test_informe_previo_propone_la_demanda_existente(db):
    cer, (lon, lat) = db.execute(
        text("""
        SELECT m.id, ARRAY[ST_X(n.geom), ST_Y(n.geom)] FROM nodes n JOIN networks m ON m.id = n.network_id
        WHERE m.code = 'cerete' AND n.id = 'BQ_BELLA_VISTA'
    """)
    ).fetchone()
    x, y = Transformer.from_crs(4326, 9377, always_xy=True).transform(lon, lat)
    contenido = red_9377(sin_embalse=True, origen=(x + 1.0, y))
    analisis = ingestion.analyze(db, contenido, "ampliacion", None, cer, 50.0)
    propuesta = analisis["demanda_existente"]
    assert propuesta and all(not d["confirmado"] and d["demanda_lps"] > 0 for d in propuesta)
    resumen = analisis["diagnostico"]["resumen"]
    assert resumen["demanda_existente_en_area_lps"] == pytest.approx(sum(d["demanda_lps"] for d in propuesta), abs=1e-3)
    assert resumen["demanda_proyecto_lps"] == pytest.approx(2.3, abs=1e-3)
    assert ingestion.analyze(db, contenido, "diseno_nuevo", None, cer, 50.0)["demanda_existente"] == []


def test_api_confirma_la_demanda_reemplazada_junto_con_los_empalmes(client, admin_token, db, auditoria_aislada):
    cer, (lon, lat) = db.execute(
        text("""
        SELECT m.id, ARRAY[ST_X(n.geom), ST_Y(n.geom)] FROM nodes n JOIN networks m ON m.id = n.network_id
        WHERE m.code = 'cerete' AND n.id = 'BQ_BELLA_VISTA'
    """)
    ).fetchone()
    x, y = Transformer.from_crs(4326, 9377, always_xy=True).transform(lon, lat)
    r = _crear(
        client,
        admin_token,
        red_9377(sin_embalse=True, origen=(x + 1.0, y)),
        tipo="ampliacion",
        red_objetivo_id=str(cer),
        poblacion_diseno="3000",
        radio_empalme_m="50",
    )
    assert r.status_code == 201, r.text
    pid, propuesta = r.json()["id"], r.json()["demanda_existente"]
    assert propuesta
    url = f"/api/v1/auditoria/proyectos/{pid}/empalmes"
    malo = client.put(url, headers=_auth(admin_token), json={"confirmados": ["J0"], "demanda_reemplazada": ["NO"]})
    assert malo.status_code == 422
    elegido = propuesta[0]["nodo"]
    ok = client.put(url, headers=_auth(admin_token), json={"confirmados": ["J0"], "demanda_reemplazada": [elegido]})
    assert ok.status_code == 200
    assert [d["nodo"] for d in ok.json()["demanda_existente"] if d["confirmado"]] == [elegido]
    # Omitir la lista conserva la selección
    otra = client.put(url, headers=_auth(admin_token), json={"confirmados": ["J0"]})
    assert [d["nodo"] for d in otra.json()["demanda_existente"] if d["confirmado"]] == [elegido]
    run = client.post(f"/api/v1/auditoria/proyectos/{pid}/ejecutar", headers=_auth(admin_token)).json()["run_id"]
    res = client.get(f"/api/v1/auditoria/proyectos/{pid}/auditorias/{run}", headers=_auth(admin_token)).json()
    assert res["estado"] == "completado", res.get("error")
    assert any("Demanda existente reemplazada" in s and elegido in s for s in res["resumen"]["supuestos"])
