# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F27 · tipo de fuente por regla y reglas por población y por zona.

- solo una regla normativa de diseño confirmada puede producir RECHAZADO;
- tolerancias por área de los arts. 61 y 62 (área = Σ L/2 de cada nudo);
- diámetro mínimo según zona urbana o rural (art. 63 mod. 0799);
- distancia entre hidrantes según el tipo de zona (art. 71);
- caudal de incendio por población y N hidrantes simultáneos (art. 70).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text

from api.services.auditoria import motor
from api.services.normativo import ServicioNormativo, elegir_regla

RAIZ = Path(__file__).resolve().parent.parent
EJEMPLO = RAIZ / "epanet" / "ejemplos" / "proyecto_nuevo_epsg9377.inp"


@pytest.fixture
def reglas(db):
    return ServicioNormativo(db).reglas_auditoria()


def _wn():
    import wntr

    return wntr.network.WaterNetworkModel(str(EJEMPLO))


class TestTipoDeFuente:
    def test_toda_regla_tiene_tipo_y_cita_o_justificacion(self, db):
        filas = db.execute(text("SELECT codigo, tipo_fuente, articulo, justificacion FROM audit_rules")).fetchall()
        assert filas
        for codigo, tipo, articulo, justificacion in filas:
            assert tipo in ("normativa", "criterio_tecnico", "criterio_operativo"), codigo
            assert articulo if tipo == "normativa" else justificacion, codigo

    def test_lo_que_la_norma_no_fija_es_criterio(self, reglas):
        for codigo in ("V_MIN", "V_MAX", "INCENDIO_P_RESIDUAL", "EDAD_AGUA_MAX", "EMPALME_DELTA_MAX"):
            assert reglas[codigo]["tipo_fuente"] == "criterio_tecnico", codigo

    def test_ningun_criterio_puede_rechazar(self, reglas):
        """Hecho cuando de F27: ninguna regla de criterio puede producir RECHAZADO."""
        ctx = motor.Ctx(reglas, {})
        for codigo, regla in reglas.items():
            confirmada = {**regla, "estado_confirmacion": "confirmado"}
            ctx.hallazgo("qmh", confirmada, "incumple", "nodo", "J1", 1, 2, "x", 0, "prueba")
            esperado = (
                "incumple" if regla["tipo_fuente"] == "normativa" and regla["escenario"] != "lavado" else "advertencia"
            )
            assert ctx.hallazgos[-1]["severidad"] == esperado, codigo
            assert ctx.hallazgos[-1]["tipo_fuente"] == regla["tipo_fuente"]
        criterios = [h for h in ctx.hallazgos if h["tipo_fuente"] != "normativa"]
        assert criterios and motor.veredicto(criterios, {}, {}, {}) != "RECHAZADO"

    def test_el_lavado_es_de_operacion_y_no_rechaza(self, reglas):
        lavado = reglas["LAVADO_V_MIN"]
        assert lavado["tipo_fuente"] == "normativa" and lavado["articulo"].startswith("Art. 92A")
        assert not motor.puede_rechazar(lavado)

    def test_ninguna_cifra_se_da_por_cotejada_sin_texto_literal(self, db):
        """El texto literal no llegó (paso 0B): ninguna regla se marca cotejada."""
        assert db.execute(text("SELECT count(*) FROM audit_rules WHERE texto_literal_cotejado")).scalar_one() == 0

    def test_diametro_de_hidrante_sin_valor_queda_inactivo(self, db):
        r = db.execute(
            text("SELECT valor_min, valor_max, activo FROM audit_rules WHERE codigo='HIDRANTE_DIAMETRO'")
        ).one()
        assert r == (None, None, False)


class TestTolerancias:
    BANDAS_10 = {
        "direccion": "min",
        "bandas": [
            {"limite": 10, "fraccion_max": 0.10},
            {"limite": 8, "fraccion_max": 0.05},
            {"limite": 5, "fraccion_max": 0.0},
        ],
    }

    def test_area_es_la_mitad_de_las_tuberias(self):
        wn = _wn()
        areas = motor.areas_nudos(wn)
        total = sum(float(wn.get_link(p).length) for p in wn.pipe_name_list)
        # Cada tubería reparte su longitud entre sus dos extremos; la que llega a un embalse pierde esa mitad
        assert 0 < sum(areas.values()) <= total

    def test_dentro_de_la_tolerancia_es_observacion(self):
        valores = {"A": 9.0, "B": 12, "C": 12, "D": 12}
        areas = {"A": 5, "B": 40, "C": 30, "D": 25}  # A = 5 % del área bajo 10 mca
        clasif, resumen = motor.evaluar_tolerancias(valores, areas, self.BANDAS_10)
        assert clasif == {"A": ("advertencia", 0)}
        assert resumen[0]["fraccion"] == 0.05 and resumen[0]["cumple"]

    def test_fuera_de_la_tolerancia_incumple(self):
        valores = {"A": 9.0, "B": 9.5, "C": 12}
        areas = {"A": 10, "B": 10, "C": 80}  # 20 % del área bajo 10 mca > 10 %
        clasif, _ = motor.evaluar_tolerancias(valores, areas, self.BANDAS_10)
        assert clasif == {"A": ("incumple", 0), "B": ("incumple", 0)}

    def test_banda_intermedia_y_ultima_banda(self):
        valores = {"A": 7.0, "B": 4.0, "C": 12}
        areas = {"A": 3, "B": 1, "C": 96}
        clasif, resumen = motor.evaluar_tolerancias(valores, areas, self.BANDAS_10)
        # 4 % bajo 10 y bajo 8 (cumple), pero bajo 5 no se admite ningún nudo
        assert clasif["A"] == ("advertencia", 1)
        assert clasif["B"] == ("incumple", 2)
        assert [b["cumple"] for b in resumen] == [True, True, False]

    def test_presion_maxima(self):
        tol = {
            "direccion": "max",
            "bandas": [
                {"limite": 50, "fraccion_max": 0.10},
                {"limite": 55, "fraccion_max": 0.05},
                {"limite": 60, "fraccion_max": 0.0},
            ],
        }
        clasif, _ = motor.evaluar_tolerancias({"A": 53, "B": 40}, {"A": 8, "B": 92}, tol)
        assert clasif == {"A": ("advertencia", 0)}
        clasif, _ = motor.evaluar_tolerancias({"A": 61, "B": 40}, {"A": 1, "B": 99}, tol)
        assert clasif == {"A": ("incumple", 2)}


class TestReglasPorPoblacionYZona:
    def test_diametro_por_zona(self, reglas):
        assert elegir_regla(reglas, "diametro", "diseno", zona="urbana")["valor_min"] == 75
        assert elegir_regla(reglas, "diametro", "diseno", zona="rural")["valor_min"] == 50

    def test_caudal_de_incendio_por_poblacion(self, reglas):
        assert elegir_regla(reglas, "caudal_incendio", "incendio", poblacion=5000)["valor_min"] == 5
        assert elegir_regla(reglas, "caudal_incendio", "incendio", poblacion=20000)["valor_min"] == 10
        assert elegir_regla(reglas, "caudal_incendio", "incendio", poblacion=None) is None

    @pytest.mark.parametrize(
        ("poblacion", "zona", "esperado"),
        [
            (5000, None, 1),
            (5000, "densa", 1),
            (30000, "densa", 3),
            (30000, "unifamiliar", 1),
            (100000, "densa", 3),
            (100000, "unifamiliar", 2),
        ],
    )
    def test_hidrantes_simultaneos_art_70(self, reglas, poblacion, zona, esperado):
        r = elegir_regla(reglas, "hidrantes_simultaneos", "incendio", poblacion=poblacion, zona=zona)
        assert r["valor_min"] == esperado and r["articulo"] == "Art. 70"

    def test_dotacion_por_altitud(self, reglas):
        assert elegir_regla(reglas, "dotacion_neta", "declarado", altitud=20)["valor_max"] == 140
        assert elegir_regla(reglas, "dotacion_neta", "declarado", altitud=1500)["valor_max"] == 130
        assert elegir_regla(reglas, "dotacion_neta", "declarado", altitud=2600)["valor_max"] == 120
        assert elegir_regla(reglas, "dotacion_neta", "declarado", altitud=None) is None

    def test_diametro_minimo_segun_zona_del_proyecto(self, reglas):
        diam = {"T1": 60.0}
        rural = motor.Ctx(reglas, {}, {"zona": "rural"})
        motor.diametro_minimo(rural, diam)
        assert rural.hallazgos == [] and "D_MIN_RURAL" in rural.evaluadas
        urbana = motor.Ctx(reglas, {}, {"zona": "urbana"})
        motor.diametro_minimo(urbana, diam)
        assert urbana.hallazgos[0]["severidad"] == "incumple" and urbana.hallazgos[0]["limite"] == 75
        sin_zona = motor.Ctx(reglas, {}, {})
        motor.diametro_minimo(sin_zona, diam)
        assert sin_zona.hallazgos[0]["severidad"] == "advertencia"
        assert "no declara si es zona urbana o rural" in sin_zona.hallazgos[0]["mensaje"]

    def test_hidrantes_en_zona_comercial_usan_el_valor_del_proyecto(self, reglas):
        wn = _wn()
        sin_valor = motor.Ctx(reglas, {}, {"tipo_zona": "comercial"})
        assert motor.regla_hidrantes(sin_valor, wn) == {"evaluada": False}
        assert "cuerpo de bomberos" in sin_valor.no_evaluadas["HIDRANTE_DIST_MAX"]
        for j in ("J3", "J4"):  # todos los nudos del ejemplo son hidrantes: se quitan dos
            wn.get_node(j).tag = None
        estricto = motor.Ctx(reglas, {}, {"tipo_zona": "comercial", "distancia_hidrantes_m": 100})
        res = motor.regla_hidrantes(estricto, wn)
        assert res["faltantes"] >= 1 and estricto.hallazgos[0]["limite"] == 50
        assert estricto.hallazgos[0]["severidad"] == "incumple"


class TestIncendioConVariosHidrantes:
    def test_n_hidrantes_en_la_zona_mas_desfavorable(self):
        wn = _wn()
        presiones = {j: 20.0 + i for i, j in enumerate(wn.junction_name_list)}
        puntos, criterio = motor.hidrantes_de_incendio(wn, presiones, 3)
        assert len(puntos) == 3 and "hidrantes declarados" in criterio
        hidrantes = [j for j in wn.junction_name_list if motor.es_hidrante(wn.get_node(j))]
        assert set(puntos) <= set(hidrantes)
        assert puntos[0] == min(hidrantes, key=lambda h: presiones[h])

    def test_escenario_aplica_el_numero_del_art_70(self, reglas):
        wn = _wn()
        nodos = {j: j for j in wn.junction_name_list}
        presiones = {j: 30.0 for j in nodos}
        ctx = motor.Ctx(reglas, {}, {"poblacion": 30000, "tipo_zona": "comercial"})
        res = motor.esc_incendio(ctx, wn, wn, nodos, 6 * 3600, presiones)
        assert res["estado"] == "ejecutado"
        assert res["hidrantes_simultaneos"] == 3 and len(res["hidrantes"]) == 3
        assert res["caudal_incendio_lps"] == 10 and res["caudal_total_lps"] == 30
        assert res["regla_hidrantes"] == "HIDR_SIMUL_12500_60000_DENSA"
        assert "no es adicional" in res["interpretacion"]
        assert all(h["severidad"] == "advertencia" for h in ctx.hallazgos), "La presión residual es criterio"

    def test_sin_poblacion_no_se_inventa_el_caudal(self, reglas):
        wn = _wn()
        nodos = {j: j for j in wn.junction_name_list}
        ctx = motor.Ctx(reglas, {}, {"poblacion": None})
        res = motor.esc_incendio(ctx, wn, wn, nodos, 6 * 3600, {j: 30.0 for j in nodos})
        assert res["estado"] == "omitido" and "población" in res["motivo"]


class TestComprobaciones:
    def test_valores_declarados(self, reglas):
        datos = {"poblacion": 2900, "dotacion_neta": 150, "altitud_msnm": 15, "k1": 1.2, "k2": 1.6, "perdidas_pct": 30}
        ctx = motor.Ctx(reglas, {}, datos)
        res = motor.comprobaciones_declaradas(ctx)
        assert res["dotacion_neta"]["limite"] == 140 and res["k2"]["limite"] == 1.6
        excedidos = {h["regla_codigo"] for h in ctx.hallazgos}
        assert excedidos == {"DOTACION_MAX_BAJA", "PERDIDAS_MAX"}
        # Cifras sin cotejar (pendientes): observan, no rechazan
        assert all(h["severidad"] == "advertencia" for h in ctx.hallazgos)

    def test_sin_declarar_queda_sin_evaluar(self, reglas):
        ctx = motor.Ctx(reglas, {}, {"poblacion": 2900, "dotacion_neta": 120})
        motor.comprobaciones_declaradas(ctx)
        assert "la altitud" in ctx.no_evaluadas["DOTACION_NETA"]
        assert {"K1_MAX_HASTA_12500", "K2_MAX_HASTA_12500", "PERDIDAS_MAX"} <= set(ctx.no_evaluadas)

    def test_lavado_es_observacion(self, reglas):
        wn = _wn()
        nodos = {j: j for j in wn.junction_name_list}
        tubos = {p: p for p in wn.pipe_name_list}
        exigente = {**reglas, "LAVADO_V_MIN": {**reglas["LAVADO_V_MIN"], "valor_min": 25.0}}
        ctx = motor.Ctx(exigente, {}, {})
        res = motor.comprobacion_lavado(ctx, wn, wn, nodos, tubos)
        assert res["estado"] == "ejecutado" and res["sin_capacidad"]
        assert all(h["severidad"] == "advertencia" and h["escenario"] == "lavado" for h in ctx.hallazgos)
