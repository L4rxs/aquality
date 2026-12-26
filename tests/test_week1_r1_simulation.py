"""
Week 1 — R1: the 24 h series must keep the real daily curve.

Before: each hourly run wrote the EPANET hours 0..23 on a moving window with ON CONFLICT DO NOTHING; only the new
hour got in, always hour 23 of the pattern, and the series came out flat and out of step with the clock.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from epanet.simulator import (
    COL_TZ,
    SimulationError,
    compute_window,
    extract_results,
    get_default_inp_path,
    run_simulation,
    simulate_network,
)

FIXED_NOW = datetime(2026, 1, 15, 10, 30, tzinfo=COL_TZ)


class TestWindow:
    def test_window_ends_at_the_last_full_hour(self):
        v = compute_window(FIXED_NOW, 24)
        assert v["base"] == datetime(2026, 1, 14, 10, 0, tzinfo=COL_TZ)
        latest = v["base"] + timedelta(hours=23)
        assert latest < FIXED_NOW  # never future timestamps

    def test_simulation_starts_at_midnight_to_align_the_pattern(self):
        v = compute_window(FIXED_NOW, 24)
        assert v["epoch"] == datetime(2026, 1, 14, 0, 0, tzinfo=COL_TZ)
        assert v["offset_horas"] == 10
        assert v["duracion_sim_horas"] == 34

    def test_window_converts_from_utc(self):
        now_utc = datetime(2026, 1, 15, 15, 30, tzinfo=UTC)  # 10:30 COT
        assert compute_window(now_utc, 24)["base"] == compute_window(FIXED_NOW, 24)["base"]

    def test_now_without_tz_is_an_error(self):
        with pytest.raises(ValueError):
            compute_window(datetime(2026, 1, 15, 10, 30), 24)


class TestExtraction:
    def test_unknown_hour_raises_instead_of_zeros(self):
        sim = run_simulation(str(get_default_inp_path("cerete")), 2)
        with pytest.raises(SimulationError):
            extract_results(sim["results"], sim["wn"], 50)


class TestPersistence24h:
    @pytest.fixture
    def cerete_window(self, db):
        v = compute_window(FIXED_NOW, 24)
        mid = db.execute(text("SELECT id FROM networks WHERE code='cerete'")).scalar()
        yield v, mid
        db.execute(
            text("""
            DELETE FROM simulation_results
            WHERE network_id = :m AND timestamp >= :a AND timestamp < :b
        """),
            {"m": mid, "a": v["base"], "b": v["base"] + timedelta(hours=24)},
        )
        db.execute(
            text("""
            DELETE FROM simulations WHERE network_id = :m AND timestamp = :a
        """),
            {"m": mid, "a": v["base"]},
        )
        db.commit()

    def test_saves_24_distinct_hours_with_a_non_flat_curve(self, db, cerete_window):
        v, mid = cerete_window
        r = simulate_network("cerete", now=FIXED_NOW)
        assert r["success"] is True

        rows = db.execute(
            text("""
            SELECT COUNT(DISTINCT timestamp), MAX(sd) FROM (
                SELECT timestamp, STDDEV(pressure) OVER (PARTITION BY node_id) AS sd
                FROM simulation_results
                WHERE network_id = :m AND timestamp >= :a AND timestamp < :b
            ) t
        """),
            {"m": mid, "a": v["base"], "b": v["base"] + timedelta(hours=24)},
        ).fetchone()
        assert rows[0] == 24
        assert rows[1] > 0.1, "La serie quedó plana: R1 sin corregir"

    def test_clock_hour_matches_pattern_hour(self, db, cerete_window):
        """The value stored at 07:00 local time is hour 7 of the EPANET pattern."""
        v, mid = cerete_window
        simulate_network("cerete", now=FIXED_NOW)

        # The simulation starts on 14 Jan at 00:00; 07:00 on 15 Jan is t = 31 h (hour 7 of the pattern on the second
        # day of the extended period).
        sim = run_simulation(str(get_default_inp_path("cerete")), v["duracion_sim_horas"])
        assert (31 % 24) == 7
        expected = sim["results"].node["pressure"].loc[31 * 3600]

        ts_7am = datetime(2026, 1, 15, 7, 0, tzinfo=COL_TZ)
        rows = db.execute(
            text("""
            SELECT node_id AS nodo_id, pressure AS presion FROM simulation_results
            WHERE network_id = :m AND timestamp = :t
        """),
            {"m": mid, "t": ts_7am},
        ).fetchall()
        assert rows, "No hay fila para las 07:00"
        for node_id, pressure in rows:
            assert float(pressure) == pytest.approx(float(expected[node_id]), abs=1e-3)

    def test_rerun_updates_instead_of_discarding(self, db, cerete_window):
        """ON CONFLICT DO UPDATE: when the window is rewritten, the last simulation wins over the 24 h.

        Since F8 the run with the same model only writes the new hours (here none); the window is rewritten if the
        model
        changes or with ``incremental=False``.
        """
        v, mid = cerete_window
        r1 = simulate_network("cerete", now=FIXED_NOW)
        assert simulate_network("cerete", now=FIXED_NOW)["registros"] == 0
        r2 = simulate_network("cerete", now=FIXED_NOW, incremental=False)
        assert r2["registros"] == r1["registros"]

        ids = db.execute(
            text("""
            SELECT DISTINCT simulation_id AS simulacion_id FROM simulation_results
            WHERE network_id = :m AND timestamp >= :a AND timestamp < :b
        """),
            {"m": mid, "a": v["base"], "b": v["base"] + timedelta(hours=24)},
        ).fetchall()
        assert [i[0] for i in ids] == [r2["simulacion_id"]]


class TestVisibleErrors:
    def test_network_without_inp_raises(self):
        with pytest.raises(SimulationError):
            simulate_network("red_que_no_existe_xyz")
