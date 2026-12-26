# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0n: losses per stretch, against flows whose balance is worked out by hand."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.errors import DomainError
from api.services import flow_zones as svc
from api.services import module_attention
from api.services.flow_zones import Meter, Topology, find_interior

NOW = datetime.now(UTC).replace(minute=30, second=0, microsecond=0)
END = svc.last_closed_hour(NOW)
URL = "/api/v1/flow-zones"

# R ─P0─ A ─P1─ B ─P2─ C ─P3─ D ─P4─ E ─P5─ T (tank); B ─PX(closed)─ D
NODES = ["R", "A", "B", "C", "D", "E", "T"]
LINKS = [
    ("P0", "R", "A", False),
    ("P1", "A", "B", False),
    ("P2", "B", "C", False),
    ("P3", "C", "D", False),
    ("P4", "D", "E", False),
    ("P5", "E", "T", False),
    ("PX", "B", "D", True),
]
UPSTREAM = [Meter("A", "P1", "in"), Meter("C", "P3", "out")]  # B, C
DOWNSTREAM = [Meter("C", "P3", "in"), Meter("E", "P5", "out")]  # D, E


def _topology(links=LINKS, sources=("R", "T")) -> Topology:
    return Topology(nodes=list(NODES), links=list(links), sources=set(sources), intakes={"R"})


class TestTopology:
    def test_a_stretch_is_what_its_meters_isolate(self):
        interior = find_interior(_topology(), UPSTREAM)
        assert interior.problem is None
        assert interior.nodes == ["B", "C"] and interior.pipes == ["P2"]
        assert interior.closed_boundaries == ["PX"]

    def test_the_last_stretch_needs_no_outlet(self):
        links = [x for x in LINKS if x[0] != "P5"]
        interior = find_interior(_topology(links), [Meter("C", "P3", "in")])
        assert interior.problem is None and interior.nodes == ["D", "E"]

    @pytest.mark.parametrize(
        ("meters", "links", "expected"),
        [
            (UPSTREAM, [*LINKS[:-1], ("PX", "B", "D", False)], "otro camino sin cruzar el medidor de P3"),
            ([Meter("A", "P1", "in")], LINKS, "Dentro del tramo queda T"),
            ([Meter("C", "P3", "out")], LINKS, "Falta un medidor de entrada"),
            ([Meter("A", "P1", "in"), Meter("C", "P9", "out")], LINKS, "P9 ya no está en la red"),
            ([Meter("E", "P1", "in"), Meter("C", "P3", "out")], LINKS, "E no está en un extremo de la tubería P1"),
            ([Meter("R", "P0", "in"), Meter("B", "P2", "in"), Meter("E", "P5", "out")], LINKS, "no rodean un mismo"),
        ],
    )
    def test_rejected_with_the_reason(self, meters, links, expected):
        assert expected in find_interior(_topology(links), meters).problem

    def test_an_inlet_with_no_source_behind_is_an_outlet(self):
        meters = [Meter("A", "P1", "in"), Meter("C", "P3", "in")]
        assert "márquelo como salida" in find_interior(_topology(sources=["R"]), meters).problem


HOURS = [END - timedelta(hours=h) for h in range(24, 0, -1)]


def _series(value: float, *, skip=()) -> dict[datetime, float]:
    return {h: value for i, h in enumerate(HOURS) if i not in skip}


class TestBalance:
    CONSUMPTION = dict.fromkeys(range(24), 7.0)

    def _total(self, inflow, outflow, consumption=None):
        readings = {("A", 5): inflow, ("C", 5): outflow}
        used = self.CONSUMPTION if consumption is None else consumption
        return svc.period_total(svc.hourly_balance(HOURS, UPSTREAM, readings, used))

    def test_known_loss(self):
        """20 - 10 - 7 = 3 L/s; in 24 h, 3 · 3.6 · 24 = 259.2 m³; 3/20 = 15 %."""
        total = self._total(_series(20.0), _series(10.0))
        assert total["loss_lps"] == pytest.approx(3.0)
        assert total["loss_m3"] == pytest.approx(259.2)
        assert total["loss_pct"] == pytest.approx(15.0)

    @pytest.mark.parametrize("gap", ["meter", "consumption"])
    def test_a_gap_leaves_the_period_without_a_result(self, gap):
        inflow = _series(20.0, skip={5} if gap == "meter" else ())
        used = {h: 7.0 for h in range(23)} if gap == "consumption" else None
        total = self._total(inflow, _series(10.0), used)
        assert total["hours_with_data"] == 23
        assert total["loss_lps"] is total["loss_m3"] is total["loss_pct"] is total["inflow_lps"] is None
        assert svc.zone_state(total, 5.0) == "no_data"

    def test_no_water_in_has_no_percentage(self):
        total = self._total(_series(0.0), _series(0.0), dict.fromkeys(range(24), 0.0))
        assert total["loss_pct"] is None and svc.zone_state(total, 5.0) == "within_tolerance"

    @pytest.mark.parametrize(
        ("outflow", "tolerance", "state"),
        [
            (10.0, None, "no_tolerance"),
            (10.0, 14.0, "loss"),
            (10.0, 16.0, "within_tolerance"),
            (17.0, 10.0, "negative"),
            (14.0, 10.0, "within_tolerance"),
        ],
    )
    def test_state_against_the_tolerance(self, outflow, tolerance, state):
        assert svc.zone_state(self._total(_series(20.0), _series(outflow)), tolerance) == state

    def test_the_hour_closes_when_its_readings_have_arrived(self):
        assert svc.last_closed_hour(datetime(2026, 3, 1, 10, 14, tzinfo=UTC)).hour == 9
        assert svc.last_closed_hour(datetime(2026, 3, 1, 10, 15, tzinfo=UTC)).hour == 10


# ─── With the database ──────────────────────────────────────────────────────


@pytest.fixture()
def network():
    """The line above, with 24 h of simulated demand: B 3, C 4, D 1 and E 1 L/s."""
    with SessionLocal() as db:
        db.execute(text("DELETE FROM networks WHERE code = 'prueba_flow_zones'"))
        network = db.execute(
            text("INSERT INTO networks (code, name) VALUES ('prueba_flow_zones', 'Red de tramos') RETURNING id")
        ).scalar_one()
        for i, n in enumerate(NODES):
            kind = {"R": "reservoir", "T": "tank"}.get(n, "junction")
            db.execute(
                text("""
                INSERT INTO nodes (id, network_id, type, geom)
                VALUES (:n, :r, :t, ST_SetSRID(ST_MakePoint(-75.8 + :i * 0.001, 8.88), 4326))
            """),
                {"n": n, "r": network, "t": kind, "i": i},
            )
        for pipe, a, b, closed in LINKS:
            db.execute(
                text("""
                INSERT INTO pipes (id, network_id, start_node, end_node, initial_status, geom)
                SELECT :p, :r, :a, :b, :s, ST_MakeLine(x.geom, y.geom) FROM nodes x, nodes y
                 WHERE x.network_id = :r AND x.id = :a AND y.network_id = :r AND y.id = :b
            """),
                {"p": pipe, "r": network, "a": a, "b": b, "s": "cerrada" if closed else "abierta"},
            )
        db.execute(
            text("""
            INSERT INTO simulation_results (network_id, node_id, timestamp, demand)
            SELECT :r, d.node, :t - make_interval(hours => h), d.demand
              FROM unnest(CAST(:nodes AS text[]), CAST(:demands AS numeric[])) AS d(node, demand),
                   generate_series(1, 24) h
        """),
            {"r": network, "t": END, "nodes": ["B", "C", "D", "E"], "demands": [3, 4, 1, 1]},
        )
        db.commit()
    yield network
    with SessionLocal() as db:
        db.execute(text("DELETE FROM networks WHERE id = :r"), {"r": network})
        db.commit()


def _feed(db, network, node, value, *, hours=24, every=5, shift_min=0, samples=5) -> None:
    """Readings every ``every`` minutes; ``value`` is a flow or a function of the real hour index."""
    steps = hours * 60 // every
    rows = []
    for i in range(steps):
        start = END - timedelta(minutes=(i + 1) * every)
        flow = value(start) if callable(value) else value
        stamp = start + timedelta(minutes=shift_min)
        rows.append({"r": network, "n": node, "i": stamp, "f": stamp + timedelta(minutes=5), "v": flow, "m": samples})
    db.execute(
        text("""
        INSERT INTO telemetry_averages
               (network_id, node_id, window_start, window_end, sensor_type, mean_value, min_value, max_value, samples)
        VALUES (:r, :n, :i, :f, 'caudal', :v, :v, :v, :m)
    """),
        rows,
    )
    db.commit()


def _user(db) -> int:
    return db.execute(text("SELECT id FROM users ORDER BY id LIMIT 1")).scalar_one()


@pytest.fixture()
def zones(network, db, admin_token):
    """A stretch losing 1 L/s upstream and another losing 6 L/s downstream."""
    user = _user(db)
    first = svc.create(db, network, "Arriba", UPSTREAM, user)
    second = svc.create(db, network, "Abajo", DOWNSTREAM, user)
    _feed(db, network, "A", 20.0)
    _feed(db, network, "C", 12.0)  # 20 - 12 - (3 + 4) = 1
    _feed(db, network, "E", 4.0)  # 12 - 4 - (1 + 1) = 6
    return first, second


def _balance(db, network):
    return svc.balance(db, network, NOW)


def test_the_stretch_that_loses_most_is_first_with_its_value(network, db, zones):
    result = _balance(db, network)
    assert [z["name"] for z in result["zones"]] == ["Abajo", "Arriba"]
    assert [z["last_24h"]["loss_lps"] for z in result["zones"]] == [6.0, 1.0]
    assert result["zones"][0]["last_24h"]["loss_m3"] == pytest.approx(6 * 3.6 * 24)
    assert {z["state"] for z in result["zones"]} == {"no_tolerance"}
    assert not any(z["test_data"] for z in result["zones"])


def test_one_missing_reading_is_no_data_only_where_that_meter_counts(network, db, zones):
    db.execute(
        text("""
        DELETE FROM telemetry_averages WHERE network_id = :r AND node_id = 'A' AND window_start = :t
    """),
        {"r": network, "t": END - timedelta(hours=3)},
    )
    down, up = _balance(db, network)["zones"]
    assert (down["name"], down["state"]) == ("Abajo", "no_tolerance")
    assert (up["name"], up["state"]) == ("Arriba", "no_data")
    assert up["last_24h"]["loss_lps"] is None and up["last_24h"]["hours_with_data"] == 23
    assert [i for i, h in enumerate(up["hourly"]) if h["loss_lps"] is None] == [21]
    assert next(m for m in up["meters"] if m["node_id"] == "A")["hours_without_data"] == 1


def test_a_meter_that_reports_every_15_minutes(network, db):
    meters = [Meter("A", "P1", "in", 15), Meter("C", "P3", "out")]
    svc.create(db, network, "Lento", meters, _user(db))
    _feed(db, network, "A", 20.0, every=15)
    _feed(db, network, "C", 12.0)
    assert _balance(db, network)["zones"][0]["last_24h"]["loss_lps"] == 1.0


def test_a_skewed_clock_is_reported_and_barely_moves_the_day(network, db):
    """The outlet meter reads 60 min ahead: the hour shifts, the 24 h total hardly does."""
    svc.create(db, network, "Arriba", UPSTREAM, _user(db))

    def daily_wave(base):
        import math

        return lambda t: base + 4 * math.sin(2 * math.pi * (t.hour + t.minute / 60) / 24)

    _feed(db, network, "A", daily_wave(20.0), hours=26)
    _feed(db, network, "C", daily_wave(12.0), hours=26, shift_min=60)
    db.execute(
        text("""
        INSERT INTO telemetry_raw (network_id, node_id, timestamp, sensor_type, value, received_at)
        SELECT :r, n, :now - make_interval(mins => i * 5 - late), 'caudal', 1, :now - make_interval(mins => i * 5)
          FROM (VALUES ('A', 0), ('C', 60)) AS v(n, late), generate_series(1, 20) i
    """),
        {"r": network, "now": NOW},
    )
    zone = _balance(db, network)["zones"][0]
    assert {m["node_id"]: m["clock_offset_min"] for m in zone["meters"]} == {"A": None, "C": -60}
    assert zone["last_24h"]["loss_lps"] == pytest.approx(1.0, abs=0.05)
    assert max(abs(h["loss_lps"] - 1.0) for h in zone["hourly"]) > 0.5


def test_without_a_simulation_the_consumption_is_unknown(network, db, zones):
    db.execute(text("DELETE FROM simulation_results WHERE network_id = :r AND node_id = 'B'"), {"r": network})
    states = {z["name"]: (z["state"], z["no_consumption"]) for z in _balance(db, network)["zones"]}
    assert states == {"Abajo": ("no_tolerance", False), "Arriba": ("no_data", True)}


def test_test_readings_are_flagged(network, db):
    svc.create(db, network, "Arriba", UPSTREAM, _user(db))
    _feed(db, network, "A", 20.0, samples=-1)
    _feed(db, network, "C", 12.0)
    assert _balance(db, network)["zones"][0]["test_data"] is True


def test_the_seven_days_are_colombian_days(network, db, zones):
    zone = _balance(db, network)["zones"][0]
    assert len(zone["daily"]) == 7
    yesterday = (END.astimezone(svc.COLOMBIA_TZ) - timedelta(days=1)).date()
    assert zone["daily"][-1]["date"] == yesterday
    assert zone["daily"][0]["loss_lps"] is None  # there were no readings that day


def test_a_reimported_network_without_the_pipe_does_not_give_a_number(network, db, zones):
    db.execute(text("DELETE FROM pipes WHERE network_id = :r AND id = 'P1'"), {"r": network})
    zone = next(z for z in _balance(db, network)["zones"] if z["name"] == "Arriba")
    assert zone["state"] == "invalid" and "P1 ya no está en la red" in zone["problem"]
    assert zone["last_24h"]["loss_lps"] is None and zone["hourly"] == []


class TestShiftBoard:
    @pytest.fixture(autouse=True)
    def _same_hour_as_the_readings(self, monkeypatch):
        monkeypatch.setattr(svc, "last_closed_hour", lambda _now: END)

    def _item(self, db, network):
        return module_attention._flow_zones(db, network)

    def test_nothing_without_stretches(self, network, db):
        assert self._item(db, network) is None

    def test_no_loss_is_announced_without_a_tolerance(self, network, db, zones):
        item = self._item(db, network)
        assert (item.level, item.message) == ("notice", "2 tramos sin tolerancia fijada")

    def test_loss_above_the_tolerance(self, network, db, zones):
        for zone in zones:
            svc.set_tolerance(db, zone, 10.0, _user(db))
        item = self._item(db, network)
        assert (item.level, item.message) == ("warning", "1 tramo con pérdida")
        assert item.details[0].title == "Abajo" and "6,0 L/s" in item.details[0].note

    def test_a_gap_is_no_data(self, network, db, zones):
        db.execute(text("DELETE FROM telemetry_averages WHERE network_id = :r"), {"r": network})
        item = self._item(db, network)
        assert (item.level, item.message) == ("no_data", "2 tramos sin datos completos")


class TestApi:
    BODY = {
        "name": " Tramo norte ",
        "meters": [
            {"node_id": "A", "pipe_id": "P1", "direction": "in"},
            {"node_id": "C", "pipe_id": "P3", "direction": "out", "reading_interval_min": 15},
        ],
    }

    @staticmethod
    def _h(token):
        return {"Authorization": f"Bearer {token}"}

    def test_life_of_a_stretch(self, client, admin_token, network, db):
        h = self._h(admin_token)
        body = {**self.BODY, "network_id": network}
        created = client.post(URL, json=body, headers=h)
        assert created.status_code == 201, created.text
        zone_id = created.json()["id"]
        repeated = client.post(URL, json={**body, "name": "TRAMO NORTE"}, headers=h)
        assert repeated.status_code == 409 and "Ya hay un tramo" in repeated.text

        assert client.put(f"{URL}/{zone_id}/tolerance", json={"tolerance_pct": 4.5}, headers=h).status_code == 204
        zone = client.get(URL, params={"network_id": network}, headers=h).json()["zones"][0]
        assert (zone["name"], zone["tolerance_pct"], zone["state"]) == ("Tramo norte", 4.5, "no_data")
        assert zone["tolerance_set_by"] and zone["tolerance_set_at"]
        assert zone["last_24h"]["loss_lps"] is None
        client.put(f"{URL}/{zone_id}/tolerance", json={"tolerance_pct": None}, headers=h)
        zone = client.get(URL, params={"network_id": network}, headers=h).json()["zones"][0]
        assert zone["tolerance_pct"] is zone["tolerance_set_by"] is zone["tolerance_set_at"] is None

        features = client.get(f"{URL}/map", params={"network_id": network}, headers=h).json()["features"]
        assert {(f["properties"]["pipe_id"], f["properties"]["role"]) for f in features} == {
            ("P1", "in"),
            ("P2", "inside"),
            ("P3", "out"),
        }
        assert client.delete(f"{URL}/{zone_id}", headers=h).status_code == 204
        assert client.delete(f"{URL}/{zone_id}", headers=h).status_code == 404
        assert (
            db.execute(text("SELECT count(*) FROM flow_zone_meters WHERE network_id = :r"), {"r": network}).scalar()
            == 0
        )

    def test_meters_come_from_the_flow_readings(self, client, admin_token, network, db):
        _feed(db, network, "C", 12.0, hours=1)
        r = client.get(f"{URL}/meters", params={"network_id": network}, headers=self._h(admin_token))
        assert r.json()["meters"] == [{"node_id": "C", "pipes": ["P2", "P3"]}]

    def test_a_leaky_definition_is_refused_with_the_reason(self, client, admin_token, network):
        body = {**self.BODY, "network_id": network, "meters": self.BODY["meters"][:1]}
        r = client.post(URL, json=body, headers=self._h(admin_token))
        assert r.status_code == 422 and "Dentro del tramo queda T" in r.text

    def test_the_same_meter_cannot_count_twice(self, client, admin_token, network):
        meters = [self.BODY["meters"][0], {"node_id": "A", "pipe_id": "P0", "direction": "in"}]
        r = client.post(URL, json={**self.BODY, "network_id": network, "meters": meters}, headers=self._h(admin_token))
        assert r.status_code == 422 and "Repitió el medidor A" in r.text

    def test_the_operator_looks_but_does_not_edit(self, client, operator_token, network):
        h = self._h(operator_token)
        assert client.get(URL, params={"network_id": network}, headers=h).status_code == 200
        assert client.post(URL, json={**self.BODY, "network_id": network}, headers=h).status_code == 403
        assert client.put(f"{URL}/1/tolerance", json={"tolerance_pct": 5}, headers=h).status_code == 403
        assert client.delete(f"{URL}/1", headers=h).status_code == 403

    def test_unknown_network(self, client, admin_token, db):
        r = client.get(URL, params={"network_id": 2147483000}, headers=self._h(admin_token))
        assert r.status_code == 404
        with pytest.raises(DomainError):
            svc.set_tolerance(db, 2147483000, 5.0, 1)


def test_migration_goes_down_and_up_over_existing_data():
    import contextlib

    from alembic import command
    from api.core.connection import build_engine
    from scripts import migrations as mig
    from tests.test_f09_alembic import temporary_database

    maker = temporary_database.__wrapped__()
    try:
        url = next(maker)()
        config = mig.configuration(url)
        command.upgrade(config, "0020_presion_baja_alarma")
        engine = build_engine(url)
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO redes (id, codigo, nombre) VALUES (901, 'e0n', 'Red E0n')"))
        command.upgrade(config, "0020a_flow_zones")
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO flow_zones (id, red_id, name) VALUES (1, 901, 'Tramo')"))
            conn.execute(
                text("""
                INSERT INTO flow_zone_meters (zone_id, red_id, node_id, pipe_id, direction)
                VALUES (1, 901, 'N', 'P', 'in')
            """)
            )
            writes = "SELECT has_table_privilege('aquality_rls', :t, 'INSERT')"
            assert conn.execute(text(writes), {"t": "flow_zones"}).scalar()
            assert not conn.execute(text(writes), {"t": "organizaciones"}).scalar()  # revoked by 0016
        command.downgrade(config, "0020_presion_baja_alarma")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT to_regclass('flow_zones'), to_regclass('flow_zone_meters')")).one() == (
                None,
                None,
            )
            assert conn.execute(text("SELECT nombre FROM redes WHERE id = 901")).scalar() == "Red E0n"
        command.upgrade(config, "head")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM flow_zones")).scalar() == 0
        engine.dispose()
    finally:
        with contextlib.suppress(StopIteration):
            next(maker)
