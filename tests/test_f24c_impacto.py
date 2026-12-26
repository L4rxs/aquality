"""
F24c, D-M2-5: cumplimiento normativo separado del impacto incremental sobre usuarios existentes.

Criterio técnico del ingeniero civil revisor (ADR 0017), aprobado por el usuario el 12-dic-2026:

- el art. 61 se verifica en los nudos de consumo del proyecto, en la hora de máxima demanda,
  con sus tolerancias por área;
- sobre los usuarios existentes se compara A (sin el proyecto) con B (con él): clases de caída
  (0,05 / 0,10 / 0,30 m, criterio técnico editable), cruce de límite marcado siempre, déficit
  preexistente aparte;
- rechaza llevar a un usuario existente bajo el límite absoluto con una caída >= 0,10 m, con
  excepción justificada del ingeniero firmante;
- los requisitos normativos solo los cambia el administrador.

Caso sintético de corpus: ``tests/corpus/generar_acoplados.py`` (``CASOS_IMPACTO``).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy import text

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tests" / "corpus"))

import generar_acoplados as G  # noqa: E402

from api.services import signature  # noqa: E402
from api.services.audit import rules_engine  # noqa: E402
from api.services.audit.service import current_rules  # noqa: E402
from tests.f27_firma_util import CLAVE_ING, auth, texto_pdf  # noqa: E402
from tests.test_auditoria import EJEMPLOS, _auditar, _crear, auditoria_aislada  # noqa: E402, F401
from tests.test_f27_firma import _validar, firmante  # noqa: E402, F401

ACOPLADOS = G.DESTINO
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
VARIANTES = [n for n, c in G.CASOS_IMPACTO.items() if c[1] is not None]


@pytest.fixture(scope="module")
def reglas():
    """Reglas vigentes con todo confirmado: así "APROBADO" no depende de los criterios operativos pendientes."""
    from api.core.database import SessionLocal

    s = SessionLocal()
    try:
        r = current_rules(s)
    finally:
        s.close()
    return {k: {**v, "estado_confirmacion": "confirmado"} for k, v in r.items()}


def _auditar_impacto(reglas: dict, nombre: str) -> dict:
    empalmes = [
        {"nodo_proyecto": a, "nodo_existente": b, "distancia_m": G.SEPARACION_EMPALME, "confirmado": True}
        for a, b in G.EMPALMES_IMPACTO
    ]
    return rules_engine.run_audit(
        str(ACOPLADOS / nombre),
        "ampliacion",
        G.POBLACION_PROYECTO,
        reglas,
        {},
        {"problemas": []},
        empalmes,
        existing_path=str(ACOPLADOS / "impacto_base.inp"),
        existing_population=G.POBLACION_EXISTENTE,
        data=DATOS,
    )


def _u1(res: dict) -> dict | None:
    usuarios = res["escenarios"]["empalme"]["impacto_existentes"]["usuarios"]
    return next((u for u in usuarios if u["nudo"] == "U1"), None)


# ───────────────────────────── corpus sintético ─────────────────────────────


@pytest.mark.parametrize("nombre", VARIANTES)
def test_variantes_dan_el_veredicto_del_criterio(reglas, nombre):
    _, esperado, _, caida = G.CASOS_IMPACTO[nombre]
    res = _auditar_impacto(reglas, nombre)
    errores = {k: v for k, v in res["escenarios"].items() if v.get("estado") == "error"}
    assert not errores, errores
    assert res["veredicto"] == esperado, [(h["severidad"], h["mensaje"]) for h in res["hallazgos"]]
    imp = res["escenarios"]["empalme"]["impacto_existentes"]
    assert imp["limites_mca"] == [15.0, 12.0, 10.0] and imp["limite_absoluto_mca"] == 10.0
    assert imp["umbrales_caida_m"] == {"menor": 0.05, "requiere_revision": 0.10, "significativa": 0.30}
    # U1 ya incumplía 15 mca sin el proyecto: es déficit preexistente, informado aparte
    assert "U1" in imp["deficit_preexistente"]["nudos"]
    u1 = _u1(res)
    if u1 is not None:
        assert u1["presion_a"] == pytest.approx(10.03, abs=0.005)
        assert -u1["variacion_m"] == pytest.approx(caida, abs=0.015)
        # Indicadores complementarios: promedio diario y mínimo del periodo, en A y en B
        assert {"media_a", "media_b", "minimo_a", "minimo_b"} <= set(u1)


def test_sin_relevancia_no_lista_usuarios_ni_hallazgos_de_empalme(reglas):
    res = _auditar_impacto(reglas, "impacto_sin_relevancia.inp")
    assert _u1(res) is None
    assert not [h for h in res["hallazgos"] if h["escenario"] == "empalme"]
    assert res["escenarios"]["empalme"]["impacto_existentes"]["conteo_por_clase"]["despreciable"] == 3


@pytest.mark.parametrize(
    "nombre, clase", [("impacto_despreciable_cruza.inp", "despreciable"), ("impacto_menor_cruza.inp", "menor")]
)
def test_un_umbral_nunca_oculta_un_cruce_de_limite(reglas, nombre, clase):
    res = _auditar_impacto(reglas, nombre)
    u1 = _u1(res)
    assert u1 and u1["clase"] == clase and u1["cruza"] == [10.0] and u1["resultado"] == "revision_tecnica"
    h = [h for h in res["hallazgos"] if h["elemento_id"] == "U1"]
    assert len(h) == 1 and h[0]["severidad"] == "advertencia" and "Cambio de condición normativa" in h[0]["mensaje"]
    assert not res["resumen"]["excepcion_posible"]


def test_bajo_el_absoluto_con_caida_de_revision_rechaza_y_admite_excepcion(reglas):
    res = _auditar_impacto(reglas, "impacto_bajo_absoluto.inp")
    u1 = _u1(res)
    assert u1["resultado"] == "rechaza" and u1["clase"] == "requiere_revision"
    incumple = [h for h in res["hallazgos"] if h["severidad"] == "incumple"]
    assert [h["elemento_id"] for h in incumple] == ["U1"]
    assert incumple[0]["articulo"] == "Art. 61" and incumple[0]["tipo_fuente"] == "normativa"
    assert res["resumen"]["excepcion_posible"] is True
    # Las caídas de revisión de K0 y K1, que no quedan bajo el absoluto, son revisión técnica
    assert {h["elemento_id"] for h in res["hallazgos"] if h["escenario"] == "empalme"} == {"U1", "K0", "K1"}
    # El área bajo 10 mca aumenta por el proyecto
    b10 = next(b for b in res["escenarios"]["empalme"]["impacto_existentes"]["bandas"] if b["limite"] == 10)
    assert b10["aumento_por_proyecto"] > 0 and b10["llevados_por_proyecto"] == 1


def test_proyecto_bajo_el_minimo_rechaza_sin_excepcion(reglas):
    res = _auditar_impacto(reglas, "impacto_proyecto_bajo_minimo.inp")
    incumple = [h for h in res["hallazgos"] if h["severidad"] == "incumple"]
    assert incumple and all(h["escenario"] == "qmh" for h in incumple)
    assert res["resumen"]["excepcion_posible"] is False


def test_umbrales_tecnicos_editables_cambian_la_clase(reglas):
    """Con el umbral de revisión en 0,30 m, la caída de 0,22 m ya no rechaza: queda en revisión técnica."""
    otras = {**reglas, "EMPALME_CAIDA_REVISION": {**reglas["EMPALME_CAIDA_REVISION"], "valor_max": 0.25}}
    res = _auditar_impacto(otras, "impacto_bajo_absoluto.inp")
    assert res["veredicto"] == "APROBADO_CON_OBSERVACIONES"
    assert _u1(res)["clase"] == "menor" and _u1(res)["cruza"] == [10.0]


def test_clase_de_la_caida_en_los_bordes():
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


def test_reglas_de_f24c_y_version_nueva_sin_aval(db):
    filas = {
        r.codigo: r
        for r in db.execute(
            text(
                "SELECT code AS codigo, source_type AS tipo_fuente, max_value AS valor_max, is_active AS activo, justification AS justificacion, note AS nota FROM audit_rules"
            )
        )
    }
    for cod, valor in rules_engine.DROP_THRESHOLDS.items():
        assert filas[cod].tipo_fuente == "criterio_tecnico" and float(filas[cod].valor_max) == valor
        assert "ingeniero civil revisor" in filas[cod].justificacion
    assert filas["EMPALME_DELTA_MAX"].activo is False
    assert "F24c" in filas["P_MIN_DIN_MAS_12500"].nota


# ───────────────────────────── separación de parámetros ─────────────────────


class TestSeparacionDeParametros:
    def test_el_ingeniero_no_cambia_un_requisito_normativo(self, client, firmante, db, auditoria_aislada):  # noqa: F811
        r = client.put(
            "/api/v1/auditoria/reglas/P_MIN_DIN_MAS_12500",
            headers=auth(firmante["token"]),
            json={"valor_min": 12, "estado_confirmacion": "confirmado", "justificacion_cambio": "otra norma ficticia"},
        )
        assert r.status_code == 403, r.text
        assert "requisito normativo" in r.json()["detail"]
        assert (
            db.execute(text("SELECT min_value AS valor_min FROM audit_rules WHERE code='P_MIN_DIN_MAS_12500'")).scalar()
            == 15
        )
        assert db.execute(text("SELECT count(*) FROM access_logs WHERE action = 'regla_normativa_denegada'")).scalar()

    def test_el_ingeniero_ajusta_un_umbral_tecnico_y_el_conjunto_pierde_el_aval(
        self,
        client,
        firmante,  # noqa: F811
        db,
        auditoria_aislada,  # noqa: F811
    ):
        antes = signature.rules_version(list(current_rules(db).values()))
        r = client.put(
            "/api/v1/auditoria/reglas/EMPALME_CAIDA_REVISION",
            headers=auth(firmante["token"]),
            json={"valor_max": 0.12, "estado_confirmacion": "confirmado"},
        )
        assert r.status_code == 200, r.text
        db.rollback()
        assert signature.rules_version(list(current_rules(db).values())) != antes

    def test_el_admin_cambia_un_requisito_normativo_con_fuente_y_justificacion(
        self,
        client,
        admin_token,
        auditoria_aislada,  # noqa: F811
    ):
        url = "/api/v1/auditoria/reglas/P_MIN_DIN_MAS_12500"
        sin_nota = client.put(
            url, headers=auth(admin_token), json={"valor_min": 14, "estado_confirmacion": "confirmado"}
        )
        assert sin_nota.status_code == 422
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


# ───────────────────────────── excepción justificada ────────────────────────


@pytest.fixture
def rechazado_por_existentes(client, admin_token, auditoria_aislada, monkeypatch, reglas):  # noqa: F811
    """Dictamen real RECHAZADO solo por un usuario existente (variante del corpus), pendiente de firma.

    El proyecto se crea por la API con un ejemplo cualquiera y el motor devuelve el resultado
    de la variante ``impacto_bajo_absoluto`` (o la de un proyecto bajo el mínimo).
    """
    from api.services.audit import service

    def crear(variante: str = "impacto_bajo_absoluto.inp") -> dict:
        resultado = _auditar_impacto(reglas, variante)
        monkeypatch.setattr(service.rules_engine, "run_audit", lambda *a, **k: resultado)
        r = _crear(client, admin_token, (EJEMPLOS / "proyecto_nuevo_epsg9377.inp").read_bytes(), **DATOS)
        assert r.status_code == 201, r.text
        res = _auditar(client, admin_token, r.json()["id"])
        assert res["veredicto"] == "RECHAZADO"
        return {"pid": r.json()["id"], "run": res["id"], "doc_id": res["firma"]["documento_id"]}

    return crear


def _excepcion(client, tok, caso, **cambios):
    body = {
        "justificacion": "La caída de 0,22 m en U1 se compensa con la válvula reguladora ya instalada aguas arriba.",
        "mitigacion": "Instalar una válvula reductora en K0 y medir la presión en U1 durante 30 días.",
        "password": CLAVE_ING,
        **cambios,
    }
    return client.post(
        f"/api/v1/auditoria/proyectos/{caso['pid']}/auditorias/{caso['run']}/excepcion", headers=auth(tok), json=body
    )


class TestExcepcionJustificada:
    def test_el_ingeniero_firmante_emite_la_excepcion(self, client, firmante, rechazado_por_existentes, db):  # noqa: F811
        _validar(client, firmante)
        caso = rechazado_por_existentes()
        r = _excepcion(client, firmante["token"], caso)
        assert r.status_code == 200, r.text
        assert r.json()["matricula"] == "PRUEBA-77777-FICT" and r.json()["usuarios_existentes"] == ["U1"]
        res = client.get(
            f"/api/v1/auditoria/proyectos/{caso['pid']}/auditorias/{caso['run']}", headers=auth(firmante["token"])
        ).json()
        assert res["veredicto"] == "APROBADO_CON_OBSERVACIONES"
        assert res["veredicto_automatico"] == "RECHAZADO"
        assert res["excepcion"]["nombre"]
        # El dictamen pendiente muestra el veredicto automático y la excepción
        pdf = client.get(f"/api/v1/firmas/{caso['doc_id']}/pdf", headers=auth(firmante["token"]))
        assert pdf.status_code == 200
        texto = texto_pdf(pdf.content)
        assert "Veredicto automático" in texto and "Excepción justificada" in texto and "PRUEBA-77777-FICT" in texto
        assert "válvula reductora" in texto
        # Bitácora con nombre y matrícula
        fila = db.execute(
            text("""
            SELECT detail AS detalle FROM access_logs WHERE action = 'auditoria_excepcion_justificada' AND succeeded
            ORDER BY id DESC LIMIT 1
        """)
        ).scalar()
        assert fila["matricula"] == "PRUEBA-77777-FICT" and fila["veredicto_automatico"] == "RECHAZADO"
        # La verificación pública encuentra la huella nueva; una segunda excepción no cabe
        assert client.get(f"/api/v1/auditoria/verificar/{res['huella_sha256']}").status_code == 200
        assert _excepcion(client, firmante["token"], caso).status_code == 409

    def test_campos_obligatorios_contrasena_y_perfil(self, client, firmante, rechazado_por_existentes):  # noqa: F811
        caso = rechazado_por_existentes()
        assert _excepcion(client, firmante["token"], caso, justificacion="corta").status_code == 422
        assert _excepcion(client, firmante["token"], caso, mitigacion=" " * 30).status_code == 422
        # Perfil sin validar: no puede firmar, tampoco emitir la excepción
        assert _excepcion(client, firmante["token"], caso).status_code == 403
        _validar(client, firmante)
        assert _excepcion(client, firmante["token"], caso, password="mala-clave").status_code == 403

    def test_un_incumplimiento_del_proyecto_no_admite_excepcion(self, client, firmante, rechazado_por_existentes):  # noqa: F811
        _validar(client, firmante)
        caso = rechazado_por_existentes("impacto_proyecto_bajo_minimo.inp")
        r = _excepcion(client, firmante["token"], caso)
        assert r.status_code == 409 and "propio proyecto" in r.json()["detail"]


def test_sin_poblacion_del_sistema_existente_el_informe_previo_la_pide(client, admin_token, db, auditoria_aislada):  # noqa: F811
    """Sin población de diseño de la red existente, el límite del art. 61 queda "por confirmar"."""
    from pyproj import Transformer

    from tests.test_auditoria import red_9377

    cer, pob, lon, lat = db.execute(
        text("""
        SELECT m.id, m.population AS poblacion, ST_X(n.geom), ST_Y(n.geom) FROM nodes n JOIN networks m ON m.id=n.network_id
        WHERE m.code='cerete' AND n.id='BQ_BELLA_VISTA'
    """)
    ).fetchone()
    x, y = Transformer.from_crs(4326, 9377, always_xy=True).transform(lon, lat)
    db.execute(text("UPDATE networks SET population = NULL WHERE id = :m"), {"m": cer})
    db.commit()
    try:
        r = _crear(
            client,
            admin_token,
            red_9377(sin_embalse=True, origen=(x + 1.0, y)),
            tipo="ampliacion",
            red_objetivo_id=str(cer),
        )
        assert r.status_code == 201, r.text
        prob = [p for p in r.json()["diagnostico"]["problemas"] if p["codigo"] == "POBLACION_SISTEMA_POR_CONFIRMAR"]
        assert prob and prob[0]["severidad"] == "advertencia"
        assert "Parámetro por confirmar" in prob[0]["mensaje"]
    finally:
        db.execute(text("UPDATE networks SET population = :p WHERE id = :m"), {"p": pob, "m": cer})
        db.commit()
