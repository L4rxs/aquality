"""
Semana 1 — R1: la serie de 24 h debe conservar la curva diaria real.

Antes: cada corrida horaria escribía las horas EPANET 0..23 sobre una ventana
movil con ON CONFLICT DO NOTHING; solo entraba la hora nueva, siempre la hora
23 del patrón, y la serie quedaba plana y desfasada del reloj.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from epanet.simulator import (
    COL_TZ,
    SimulationError,
    calcular_ventana,
    extract_results,
    get_default_inp_path,
    run_simulation,
    simulate_municipio,
)

NOW_FIJO = datetime(2026, 1, 15, 10, 30, tzinfo=COL_TZ)


class TestVentana:
    def test_ventana_termina_en_ultima_hora_completa(self):
        v = calcular_ventana(NOW_FIJO, 24)
        assert v["base"] == datetime(2026, 1, 14, 10, 0, tzinfo=COL_TZ)
        ultima = v["base"] + timedelta(hours=23)
        assert ultima < NOW_FIJO  # nunca timestamps futuros

    def test_simulacion_arranca_a_medianoche_para_alinear_patron(self):
        v = calcular_ventana(NOW_FIJO, 24)
        assert v["epoch"] == datetime(2026, 1, 14, 0, 0, tzinfo=COL_TZ)
        assert v["offset_horas"] == 10
        assert v["duracion_sim_horas"] == 34

    def test_ventana_convierte_desde_utc(self):
        now_utc = datetime(2026, 1, 15, 15, 30, tzinfo=UTC)  # 10:30 COT
        assert calcular_ventana(now_utc, 24)["base"] == calcular_ventana(NOW_FIJO, 24)["base"]

    def test_now_sin_tz_es_error(self):
        with pytest.raises(ValueError):
            calcular_ventana(datetime(2026, 1, 15, 10, 30), 24)


class TestExtraccion:
    def test_hora_inexistente_lanza_error_en_vez_de_ceros(self):
        sim = run_simulation(str(get_default_inp_path("cerete")), 2)
        with pytest.raises(SimulationError):
            extract_results(sim["results"], sim["wn"], 50)


class TestPersistencia24h:
    @pytest.fixture
    def ventana_cerete(self, db):
        v = calcular_ventana(NOW_FIJO, 24)
        mid = db.execute(text("SELECT id FROM municipios WHERE codigo='cerete'")).scalar()
        yield v, mid
        db.execute(
            text("""
            DELETE FROM resultados_simulacion
            WHERE municipio_id = :m AND timestamp >= :a AND timestamp < :b
        """),
            {"m": mid, "a": v["base"], "b": v["base"] + timedelta(hours=24)},
        )
        db.execute(
            text("""
            DELETE FROM simulaciones WHERE municipio_id = :m AND timestamp = :a
        """),
            {"m": mid, "a": v["base"]},
        )
        db.commit()

    def test_guarda_24_horas_distintas_con_curva_no_plana(self, db, ventana_cerete):
        v, mid = ventana_cerete
        r = simulate_municipio("cerete", now=NOW_FIJO)
        assert r["success"] is True

        rows = db.execute(
            text("""
            SELECT COUNT(DISTINCT timestamp), MAX(sd) FROM (
                SELECT timestamp, STDDEV(presion) OVER (PARTITION BY nodo_id) AS sd
                FROM resultados_simulacion
                WHERE municipio_id = :m AND timestamp >= :a AND timestamp < :b
            ) t
        """),
            {"m": mid, "a": v["base"], "b": v["base"] + timedelta(hours=24)},
        ).fetchone()
        assert rows[0] == 24
        assert rows[1] > 0.1, "La serie quedó plana: R1 sin corregir"

    def test_hora_del_reloj_coincide_con_hora_del_patron(self, db, ventana_cerete):
        """El valor guardado a las 07:00 locales es la hora 7 del patrón EPANET."""
        v, mid = ventana_cerete
        simulate_municipio("cerete", now=NOW_FIJO)

        # La simulación arranca el 14-ene 00:00; las 07:00 del 15-ene son
        # t = 31 h (hora 7 del patrón en el segundo día del periodo extendido).
        sim = run_simulation(str(get_default_inp_path("cerete")), v["duracion_sim_horas"])
        assert (31 % 24) == 7
        esperado = sim["results"].node["pressure"].loc[31 * 3600]

        ts_7am = datetime(2026, 1, 15, 7, 0, tzinfo=COL_TZ)
        filas = db.execute(
            text("""
            SELECT nodo_id, presion FROM resultados_simulacion
            WHERE municipio_id = :m AND timestamp = :t
        """),
            {"m": mid, "t": ts_7am},
        ).fetchall()
        assert filas, "No hay fila para las 07:00"
        for nodo_id, presion in filas:
            assert float(presion) == pytest.approx(float(esperado[nodo_id]), abs=1e-3)

    def test_rerun_actualiza_en_vez_de_descartar(self, db, ventana_cerete):
        """ON CONFLICT DO UPDATE: al reescribir la ventana, la última simulación prevalece en las 24 h.

        Desde F8 la corrida con el mismo modelo solo escribe las horas nuevas
        (aquí ninguna); la ventana se reescribe si cambia el modelo o con
        ``incremental=False``.
        """
        v, mid = ventana_cerete
        r1 = simulate_municipio("cerete", now=NOW_FIJO)
        assert simulate_municipio("cerete", now=NOW_FIJO)["registros"] == 0
        r2 = simulate_municipio("cerete", now=NOW_FIJO, incremental=False)
        assert r2["registros"] == r1["registros"]

        ids = db.execute(
            text("""
            SELECT DISTINCT simulacion_id FROM resultados_simulacion
            WHERE municipio_id = :m AND timestamp >= :a AND timestamp < :b
        """),
            {"m": mid, "a": v["base"], "b": v["base"] + timedelta(hours=24)},
        ).fetchall()
        assert [i[0] for i in ids] == [r2["simulacion_id"]]


class TestErroresVisibles:
    def test_municipio_sin_inp_lanza_excepcion(self):
        with pytest.raises(SimulationError):
            simulate_municipio("municipio_que_no_existe_xyz")
