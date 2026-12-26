"""
F26 — paso 0: mejoras de la auditoría detectadas con la red de demostración
(proyecto "Altos de las Acacias" sobre cerete_demo_v10, en el PC del usuario).

- HIDRANTE_DIST_MAX: regla nueva del motor normativo, pendiente de confirmación
  del ingeniero, con hallazgo por hidrante faltante.
- INCENDIO_CAUDAL: la discrepancia 10 L/s (investigación) frente a 5 L/s
  (migración 022) se anota en la regla (``aviso_revision``) sin cambiar el valor,
  y el panel la muestra; guardar la regla la borra.
- Radio de empalme por defecto de 2 m, con la distancia de cada candidato.
- MALLA_DE_PASO: advertencia si el agua pública atraviesa el proyecto entre dos
  empalmes.
- ID_LARGO_EPANET: identificadores de más de 31 caracteres listados en el informe
  previo (WNTR los rechaza sin decir cuáles).
"""

import sys
from pathlib import Path

import pytest
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent))

from test_auditoria import _auditar, _auth, _crear, auditoria_aislada  # noqa: E402, F401

from api.services.audit import ingestion, rules_engine  # noqa: E402
from api.services.ingestion.reader import ReadError, read_inp  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
EJEMPLO = RAIZ / "epanet" / "ejemplos" / "proyecto_nuevo_epsg9377.inp"
REGLA_HIDRANTES = {
    "HIDRANTE_DIST_MAX": {
        "codigo": "HIDRANTE_DIST_MAX",
        "articulo": None,
        "valor_max": 300.0,
        "estado_confirmacion": "pendiente_revision_ingeniero",
        "activo": True,
    }
}


def _wn_ejemplo():
    import wntr

    return wntr.network.WaterNetworkModel(str(EJEMPLO))


# ───────────────────────────── migración 0004 ─────────────────────────────


class TestMigracion:
    def test_regla_de_hidrantes_confirmada_en_f27(self, db):
        """Entró pendiente en F26; F27 la confirma: 300 m en zona residencial (art. 71)."""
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

    def test_caudal_de_incendio_por_poblacion_en_f27(self, db):
        """F26 anotó la discrepancia 5 / 10 L/s; F27 la resuelve con una regla por población (art. 70)."""
        filas = db.execute(
            text("""
            SELECT code AS codigo, min_value AS valor_min, min_population AS poblacion_min, max_population AS poblacion_max, review_notice AS aviso_revision FROM audit_rules
             WHERE parameter = 'caudal_incendio' ORDER BY min_value
        """)
        ).fetchall()
        assert [(f[0], float(f[1]), f[2], f[3]) for f in filas] == [
            ("INCENDIO_CAUDAL", 5.0, None, 12500),
            ("INCENDIO_CAUDAL_MAS_12500", 10.0, 12501, None),
        ]
        assert all(f[4] is None for f in filas), "El aviso de F26 queda resuelto"


class TestAvisoEnElPanel:
    def test_reglas_devuelven_el_aviso_y_guardar_lo_borra(self, client, admin_token, db):
        aviso = db.execute(
            text("SELECT review_notice AS aviso_revision FROM audit_rules WHERE code='INCENDIO_CAUDAL'")
        ).scalar()
        reglas = client.get("/api/v1/auditoria/reglas", headers=_auth(admin_token)).json()["reglas"]
        incendio = next(r for r in reglas if r["codigo"] == "INCENDIO_CAUDAL")
        assert incendio["aviso_revision"] == aviso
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
                {"a": aviso},
            )
            db.commit()


# ───────────────────────────── hidrantes ──────────────────────────────────


class TestHidrantes:
    def test_ejemplo_con_hidrantes_cumple(self):
        ctx = rules_engine.Ctx(REGLA_HIDRANTES, {})
        res = rules_engine.hydrants_rule(ctx, _wn_ejemplo())
        # F27b (D-F11-7): el art. 71 mide la separación entre hidrantes consecutivos por la red
        assert res["evaluada"] and res["hidrantes"] == 5 and res["tramos_excedidos"] == 0 and res["faltantes"] == 0
        assert res["separacion_max_m"] < 300
        assert ctx.findings == [] and "HIDRANTE_DIST_MAX" in ctx.evaluated

    def test_zona_sin_cubrir_un_hallazgo_en_el_nudo_mas_lejano(self):
        wn = _wn_ejemplo()
        for j in ("J3", "J4"):
            wn.get_node(j).tag = None
        cobertura = {
            "codigo": "HIDRANTE_COBERTURA",
            "valor_max": 150.0,
            "tipo_fuente": "criterio_tecnico",
            "estado_confirmacion": "confirmado",
            "activo": True,
        }
        ctx = rules_engine.Ctx({**REGLA_HIDRANTES, "HIDRANTE_COBERTURA": cobertura}, {})
        assert rules_engine.hydrants_rule(ctx, wn)["cobertura"]["zonas_lejanas"] == 1
        (h,) = ctx.findings
        # F27b: la cobertura es un criterio técnico. J4 está a 274,5 + 202,2 m de J2 por la red:
        # el más lejano de la zona {J3, J4}
        assert h["regla_codigo"] == "HIDRANTE_COBERTURA" and h["elemento_id"] == "J4"
        assert h["severidad"] == "advertencia" and h["limite"] == 150
        assert h["valor"] == pytest.approx(476.7, abs=1) and "Cobertura de hidrantes" in h["mensaje"]

    def test_sin_hidrantes_un_solo_hallazgo_del_proyecto(self):
        wn = _wn_ejemplo()
        for j in wn.junction_name_list:
            wn.get_node(j).tag = None
        ctx = rules_engine.Ctx(REGLA_HIDRANTES, {})
        rules_engine.hydrants_rule(ctx, wn)
        (h,) = ctx.findings
        assert h["elemento_tipo"] == "proyecto" and "no declara hidrantes" in h["mensaje"]

    def test_confirmada_incumple(self):
        wn = _wn_ejemplo()
        for j in wn.junction_name_list:
            wn.get_node(j).tag = None
        reglas = {"HIDRANTE_DIST_MAX": {**REGLA_HIDRANTES["HIDRANTE_DIST_MAX"], "estado_confirmacion": "confirmado"}}
        # F27: rechaza en zona residencial declarada; sin tipo de zona es una observación
        ctx = rules_engine.Ctx(reglas, {}, {"tipo_zona": "residencial_unifamiliar"})
        rules_engine.hydrants_rule(ctx, wn)
        assert ctx.findings[0]["severidad"] == "incumple"
        ctx = rules_engine.Ctx(reglas, {})
        rules_engine.hydrants_rule(ctx, wn)
        assert (
            ctx.findings[0]["severidad"] == "advertencia" and "no declara el tipo de zona" in ctx.findings[0]["mensaje"]
        )

    def test_sin_valor_no_se_evalua(self):
        reglas = {"HIDRANTE_DIST_MAX": {**REGLA_HIDRANTES["HIDRANTE_DIST_MAX"], "valor_max": None}}
        ctx = rules_engine.Ctx(reglas, {})
        assert rules_engine.hydrants_rule(ctx, _wn_ejemplo()) == {"evaluada": False}
        assert "HIDRANTE_DIST_MAX" in ctx.not_evaluated

    def test_etiqueta_sin_distinguir_mayusculas(self):
        wn = _wn_ejemplo()
        wn.get_node("J1").tag = "Hidrante tipo poste"
        assert rules_engine.is_hydrant(wn.get_node("J1"))
        wn.get_node("J1").tag = "VALVULA"
        assert not rules_engine.is_hydrant(wn.get_node("J1"))


# ───────────────────────────── malla de paso ──────────────────────────────


def _red_con_dos_empalmes():
    """Red existente con un extremo bien abastecido (E1) y otro con mucha demanda
    lejos (E2) por un tubo estrecho; el proyecto une E1 y E2 con un tubo ancho."""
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
    empalmes = [
        {"nodo_proyecto": "A", "nodo_existente": "E1", "distancia_m": 1, "confirmado": True},
        {"nodo_proyecto": "B", "nodo_existente": "E2", "distancia_m": 1, "confirmado": True},
    ]
    return e, p, empalmes


class TestMallaDePaso:
    def test_dos_empalmes_con_paso_de_caudal_advierte(self):
        e, p, empalmes = _red_con_dos_empalmes()
        wn, _, _ = rules_engine.coupled_model(e, p, empalmes)
        ctx = rules_engine.Ctx({}, {})
        res = rules_engine.connection_scenario(ctx, e, wn, None, empalmes)
        assert res["malla_de_paso"]["detectada"] and res["malla_de_paso"]["caudal_paso_max_lps"] > 1
        (h,) = [h for h in ctx.findings if h["regla_codigo"] == rules_engine.TRANSIT_GRID]
        assert h["severidad"] == "advertencia" and h["elemento_id"] == "B"
        assert "válvulas de retención" in h["mensaje"]

    def test_un_solo_empalme_no_aplica(self):
        e, p, empalmes = _red_con_dos_empalmes()
        wn, _, _ = rules_engine.coupled_model(e, p, empalmes[:1])
        ctx = rules_engine.Ctx({}, {})
        res = rules_engine.connection_scenario(ctx, e, wn, None, empalmes[:1])
        assert "malla_de_paso" not in res
        assert not [h for h in ctx.findings if h["regla_codigo"] == rules_engine.TRANSIT_GRID]

    def test_dos_empalmes_sin_paso_no_advierte(self):
        e, p, empalmes = _red_con_dos_empalmes()
        e.get_node("E2").demand_timeseries_list[0].base_value = 0.0  # sin diferencia que empuje el paso
        p.get_link("T").initial_status = "Closed"
        wn, _, _ = rules_engine.coupled_model(e, p, empalmes)
        ctx = rules_engine.Ctx({}, {})
        res = rules_engine.connection_scenario(ctx, e, wn, None, empalmes)
        assert res["malla_de_paso"] == {"detectada": False}


# ───────────────────────────── ingesta ────────────────────────────────────


class TestIngesta:
    def test_radio_por_defecto_de_2_m(self, client, admin_token):
        assert ingestion.DEFAULT_CONNECTION_RADIUS_M == 2.0
        r = client.post(
            "/api/v1/auditoria/diagnostico",
            headers=_auth(admin_token),
            data={"tipo": "diseno_nuevo"},
            files={"file": ("p.inp", EJEMPLO.read_bytes(), "text/plain")},
        )
        assert r.status_code == 200, r.text
        assert r.json()["radio_empalme_m"] == 2.0

    def test_identificadores_de_mas_de_31_caracteres_en_el_informe_previo(self, client, admin_token):
        """WNTR los rechaza con un mensaje en inglés sin decir cuáles: ahora se listan."""
        largo = "NUDO_DE_PRUEBA_CON_NOMBRE_LARGO_X"  # 33 caracteres
        texto = EJEMPLO.read_text().replace("J5", largo)
        with pytest.raises(ReadError) as e:
            read_inp(texto.encode())
        assert "límite de EPANET" in str(e.value) and largo in str(e.value)
        (x,) = e.value.extra["identificadores_largos"]
        assert x["id"] == largo and x["caracteres"] == 33 and x["seccion"] == "[JUNCTIONS]"

        r = client.post(
            "/api/v1/auditoria/diagnostico",
            headers=_auth(admin_token),
            data={"tipo": "diseno_nuevo"},
            files={"file": ("p.inp", texto.encode(), "text/plain")},
        )
        assert r.status_code == 422, r.text
        (p,) = r.json()["diagnostico"]["problemas"]
        assert p["codigo"] == "ID_LARGO_EPANET" and p["elemento_id"] == largo and p["valor"] == 33

        r = client.post(
            "/api/v1/redes/importaciones",
            headers=_auth(admin_token),
            files={"file": ("p.inp", texto.encode(), "text/plain")},
        )
        # Paso 0A de F27: el análisis es asíncrono; el motivo queda en la importación.
        assert r.status_code == 202, r.text
        from api.tasks.redes_tasks import analizar_importacion

        imp_id = r.json()["id"]
        assert analizar_importacion.apply(kwargs={"importacion_id": imp_id}).successful()
        imp = client.get(f"/api/v1/redes/importaciones/{imp_id}", headers=_auth(admin_token)).json()
        assert imp["estado"] == "error" and imp["error_detalle"]["http_status"] == 422
        assert imp["error_detalle"]["identificadores_largos"][0]["id"] == largo

    def test_31_caracteres_se_admiten(self):
        texto = EJEMPLO.read_text().replace("J5", "N" * 31)
        assert "N" * 31 in read_inp(texto.encode()).wn.node_name_list


# ───────────────────────────── de punta a punta ───────────────────────────


class TestDictamenConReglaPendiente:  # F26; desde el cotejo de F27 (0008) no queda ninguna regla pendiente
    def test_ejemplo_limpio_aprobado_sin_reglas_pendientes(self, client, admin_token, auditoria_aislada):
        from fixtures.ejemplos_demo import DATOS_DEMO, POBLACION_DEMO

        r = _crear(client, admin_token, EJEMPLO.read_bytes(), poblacion_diseno=str(POBLACION_DEMO), **DATOS_DEMO)
        assert r.status_code == 201, r.text
        res = _auditar(client, admin_token, r.json()["id"])
        assert res["veredicto"] == "APROBADO", res
        assert res["hallazgos"] == [] and res["resumen"]["reglas_no_evaluadas"] == {}
        assert res["resumen"]["reglas_pendientes"] == []
        assert "HIDRANTE_DIST_MAX" in res["resumen"]["reglas_evaluadas"]
