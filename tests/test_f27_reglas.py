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
        filas = db.execute(
            text(
                "SELECT code AS codigo, source_type AS tipo_fuente, article AS articulo, justification AS justificacion FROM audit_rules"
            )
        ).fetchall()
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

    def test_toda_regla_normativa_esta_cotejada_con_el_texto_literal(self, db):
        """Revisión 0008: cada regla normativa cita el texto literal y queda cotejada y confirmada."""
        filas = db.execute(
            text(
                "SELECT code AS codigo, quoted_text AS texto_citado, literal_text_checked AS texto_literal_cotejado, confirmation_status AS estado_confirmacion FROM audit_rules "
                "WHERE source_type = 'normativa' AND is_active"
            )
        ).fetchall()
        assert filas
        for codigo, cita, cotejado, estado in filas:
            assert cotejado and estado == "confirmado", codigo
            assert "RES_0330_2017_texto_literal.md" in cita, codigo

    def test_cifras_del_texto_literal(self, db):
        valores = dict(
            db.execute(text("SELECT code AS codigo, COALESCE(min_value, max_value) FROM audit_rules")).fetchall()
        )
        esperado = {
            "DOTACION_MAX_BAJA": 140,
            "DOTACION_MAX_MEDIA": 130,
            "DOTACION_MAX_ALTA": 120,
            "K1_MAX_HASTA_12500": 1.3,
            "K2_MAX_HASTA_12500": 1.6,
            "K1_MAX_MAS_12500": 1.2,
            "K2_MAX_MAS_12500": 1.5,
            "PERDIDAS_MAX": 25,
            "D_MIN": 75,
            "D_MIN_RURAL": 50,
            "HIDRANTE_DIAMETRO": 75,
            "HIDRANTE_DIAMETRO_DENSA": 100,
            "HIDRANTE_DIAMETRO_TUB150": 150,
        }
        for codigo, v in esperado.items():
            assert float(valores[codigo]) == v, codigo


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
        # F27b (D-F11-7): el valor de bomberos limita la separación entre hidrantes (J1–J2 a 200 m)
        separacion = [h for h in estricto.hallazgos if h["regla_codigo"] == "HIDRANTE_DIST_MAX"]
        assert res["tramos_excedidos"] >= 1 and separacion[0]["limite"] == 100
        assert all(h["severidad"] == "incumple" for h in separacion)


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
        # Cifras cotejadas con el texto literal (0008): el exceso incumple
        assert all(h["severidad"] == "incumple" for h in ctx.hallazgos)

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


class TestDiametroDelHidrante:
    """Art. 72: 75 mm (residencial < 200 hab/ha), 100 mm (comercial, industrial o densa), 150 mm (tubería ≥ 150)."""

    def test_sin_diametro_declarado_no_se_evalua(self, reglas):
        ctx = motor.Ctx(reglas, {}, {"tipo_zona": "residencial_unifamiliar"})
        assert motor.diametro_hidrante(ctx, _wn()) == {"evaluada": False}
        assert "diámetro" in ctx.no_evaluadas["HIDRANTE_DIAMETRO"]

    def test_residencial_baja_densidad_75_mm(self, reglas):
        ctx = motor.Ctx(
            reglas, {}, {"tipo_zona": "residencial_unifamiliar", "densidad_hab_ha": 120, "diametro_hidrante_mm": 75}
        )
        res = motor.diametro_hidrante(ctx, _wn())
        assert res["faltantes"] == 0 and ctx.hallazgos == [] and "HIDRANTE_DIAMETRO" in ctx.evaluadas

    def test_comercial_exige_100_mm_y_rechaza(self, reglas):
        ctx = motor.Ctx(reglas, {}, {"tipo_zona": "comercial", "diametro_hidrante_mm": 75})
        motor.diametro_hidrante(ctx, _wn())
        assert ctx.hallazgos and all(h["limite"] == 100 and h["severidad"] == "incumple" for h in ctx.hallazgos)

    def test_densidad_alta_en_residencial(self, reglas):
        ctx = motor.Ctx(
            reglas, {}, {"tipo_zona": "residencial_unifamiliar", "densidad_hab_ha": 250, "diametro_hidrante_mm": 75}
        )
        motor.diametro_hidrante(ctx, _wn())
        assert ctx.hallazgos and ctx.hallazgos[0]["limite"] == 100 and ctx.hallazgos[0]["severidad"] == "incumple"

    def test_sin_densidad_el_supuesto_es_observacion(self, reglas):
        ctx = motor.Ctx(reglas, {}, {"tipo_zona": "residencial_multifamiliar", "diametro_hidrante_mm": 75})
        motor.diametro_hidrante(ctx, _wn())
        assert ctx.hallazgos and all(h["severidad"] == "advertencia" for h in ctx.hallazgos)
        assert "no declara la densidad" in ctx.hallazgos[0]["mensaje"]

    def test_tuberia_de_150_mm_exige_hidrante_de_150(self, reglas):
        wn = _wn()
        wn.get_link("T1").diameter = 0.150  # T1 llega a J1
        ctx = motor.Ctx(
            reglas, {}, {"tipo_zona": "residencial_unifamiliar", "densidad_hab_ha": 120, "diametro_hidrante_mm": 100}
        )
        motor.diametro_hidrante(ctx, wn)
        assert [(h["elemento_id"], h["limite"]) for h in ctx.hallazgos] == [("J1", 150)]
