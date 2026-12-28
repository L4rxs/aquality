"""
F10b — Single data layer (SQLAlchemy 2 + psycopg 3).

- A single data access: the *engine* uses psycopg 3; no psycopg2 is left in `src/` or in the
  dependencies; `SessionLocal()` is only opened in `api.core.database` (routers with
  `Depends(get_db)`, services with the session as a parameter, tasks with `task_session`).
- `task_session` commits on a good exit and rolls back on an exception.
- Binary `COPY` (`api.core.bulk_copy`) inside the transaction of the session.
- Simulator: results with COPY + upsert; the record, the results and the alerts are committed
  together.
- Importer: reading (`NetworkModel`, F25's connection point) separated from persistence; same
  data as before.
- `/auth/refresh` with an invalid refresh deletes the cookies in the 401.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from api.core import connection
from api.core.database import SessionLocal, engine, task_session
from tests.owner_db import owner_session

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"


def _sources(folder: Path) -> list[Path]:
    return [p for p in folder.rglob("*.py") if "__pycache__" not in p.parts]


# ── 1. A single data access ─────────────────────────────────────────────────


class TestSingleAccess:
    def test_engine_uses_psycopg3(self):
        assert engine.dialect.driver == "psycopg"
        assert engine.url.drivername == "postgresql+psycopg"

    @pytest.mark.parametrize(
        "url",
        [
            "postgresql://u:c@h:5432/b",
            "postgres://u:c@h:5432/b",
            "postgresql+psycopg" + "2://u:c@h:5432/b",
            "postgresql+psycopg://u:c@h:5432/b",
        ],
    )
    def test_url_is_translated_to_the_psycopg_driver(self, url):
        u = connection.url_sqlalchemy(url)
        assert u.drivername == "postgresql+psycopg"
        assert (u.username, u.password, u.host, u.port, u.database) == ("u", "c", "h", 5432, "b")
        # For pg_dump/psql it goes back to the libpq format
        assert connection.url_libpq(u) == "postgresql://u:c@h:5432/b"

    def test_url_of_another_engine_is_rejected(self):
        with pytest.raises(ValueError, match="PostgreSQL"):
            connection.url_sqlalchemy("mysql://u:c@h/b")

    def test_no_psycopg2_left_in_src_or_dependencies(self):
        """ "Hecho cuando" criterion of F10b: `grep -r psycopg2 src/` returns nothing."""
        # __pycache__ is not versioned (Python generates it on import)
        in_src = [
            str(p)
            for p in SRC.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and b"psycopg2" in p.read_bytes()
        ]
        assert in_src == []
        for req in ROOT.glob("requirements*.txt"):
            assert "psycopg2" not in req.read_text(encoding="utf-8"), req.name
        assert "psycopg[binary]" in (ROOT / "requirements-core.txt").read_text(encoding="utf-8")

    def test_src_db_removed(self):
        assert not (SRC / "db").exists()

    def test_sessionlocal_only_in_the_database_module(self):
        open_items = [
            str(p.relative_to(ROOT))
            for p in _sources(SRC)
            if p != SRC / "api" / "core" / "database.py" and "SessionLocal" in p.read_text(encoding="utf-8")
        ]
        assert open_items == []

    def test_routers_only_use_depends_get_db(self):
        for p in _sources(SRC / "api" / "routers"):
            source = p.read_text(encoding="utf-8")
            assert "task_session" not in source, p.name
            assert "engine" not in re.findall(r"from api\.core\.database import (.+)", source), p.name

    def test_services_receive_the_session(self):
        for p in _sources(SRC / "api" / "services"):
            source = p.read_text(encoding="utf-8")
            assert "api.core.database" not in source, f"{p.name} abre su propia sesión"

    def test_there_is_only_one_get_db(self):
        from api import deps
        from api.core import database

        assert deps.get_db is database.get_db


# ── 2. task_session ──────────────────────────────────────────────────────


@pytest.fixture
def trial_table():
    name = f"f10b_prueba_{uuid.uuid4().hex[:8]}"
    with owner_session() as owner:
        owner.execute(text(f"CREATE TABLE {name} (id integer PRIMARY KEY, valor text)"))
        owner.execute(text(f"GRANT SELECT, INSERT ON {name} TO aquality_system"))
    try:
        yield name
    finally:
        with owner_session() as owner:
            owner.execute(text(f"DROP TABLE IF EXISTS {name}"))


def _rows(table: str) -> list[tuple]:
    with engine.connect() as conn:
        return [tuple(r) for r in conn.execute(text(f"SELECT id, valor FROM {table} ORDER BY id"))]


class TestTaskSession:
    def test_commits_on_exit_without_error(self, trial_table):
        with task_session() as db:
            db.execute(text(f"INSERT INTO {trial_table} VALUES (1, 'a')"))
        assert _rows(trial_table) == [(1, "a")]

    def test_rolls_back_on_an_exception_and_propagates_it(self, trial_table):
        with pytest.raises(RuntimeError, match="falla"), task_session() as db:
            db.execute(text(f"INSERT INTO {trial_table} VALUES (1, 'a')"))
            raise RuntimeError("falla")
        assert _rows(trial_table) == []

    def test_keeps_what_was_committed_before_the_error(self, trial_table):
        """Pattern of the tasks: they record the `error` status, commit and raise again."""
        with pytest.raises(RuntimeError), task_session() as db:
            db.execute(text(f"INSERT INTO {trial_table} VALUES (1, 'error registrado')"))
            db.commit()
            db.execute(text(f"INSERT INTO {trial_table} VALUES (2, 'sin confirmar')"))
            raise RuntimeError("falla")
        assert _rows(trial_table) == [(1, "error registrado")]


# ── 3. COPY binario ─────────────────────────────────────────────────────────


class TestCopy:
    COLS = (("id", "integer"), ("valor", "text"))

    def test_copies_in_the_session_transaction(self, trial_table):
        from api.core.bulk_copy import copy_rows

        with task_session() as db:
            assert copy_rows(db, trial_table, self.COLS, [(1, "á"), (2, None)]) == 2
        assert _rows(trial_table) == [(1, "á"), (2, None)]

    def test_the_rollback_undoes_the_copy(self, trial_table):
        from api.core.bulk_copy import copy_rows

        with SessionLocal() as db:
            copy_rows(db, trial_table, self.COLS, [(1, "a")])
            db.rollback()
        assert _rows(trial_table) == []

    def test_data_error_propagates(self, trial_table):
        from api.core.bulk_copy import copy_rows

        with pytest.raises(IntegrityError), task_session() as db:
            copy_rows(db, trial_table, self.COLS, [(1, "a"), (1, "b")])
            db.flush()
            db.execute(text("SELECT 1"))
        assert _rows(trial_table) == []

    def test_unsupported_type_and_temporary_is_deleted_on_confirm(self):
        from api.core.bulk_copy import create_temp_table

        with SessionLocal() as db:
            with pytest.raises(ValueError, match="no admitido"):
                create_temp_table(db, "_t", [("a", "text; DROP TABLE nodos")])
            create_temp_table(db, "_t_f10b", [("a", "text")])
            db.commit()
            assert db.execute(text("SELECT to_regclass('pg_temp._t_f10b')")).scalar() is None


# ── 4. Simulador ────────────────────────────────────────────────────────────


@pytest.fixture
def temporary_network(db):
    """Test network with two nodes, inside a transaction that is rolled back."""
    mid = db.execute(
        text("INSERT INTO networks (code, name, is_active) VALUES (:c, 'F10b', FALSE) RETURNING id"),
        {"c": f"f10b_{uuid.uuid4().hex[:6]}"},
    ).scalar_one()
    for n in ("N1", "N2"):
        db.execute(
            text(
                "INSERT INTO nodes (id, network_id, type, geom) VALUES (:n, :m, 'junction', ST_SetSRID(ST_MakePoint(0,0),4326))"
            ),
            {"n": n, "m": mid},
        )
    try:
        yield mid
    finally:
        db.rollback()


class TestSimulator:
    def test_saving_results_copies_and_updates_on_conflict(self, db, temporary_network):
        from epanet.simulator import create_simulation_record, save_results

        ts = datetime(2020, 1, 1, tzinfo=UTC)
        sid1 = create_simulation_record(db, temporary_network, ts, 2, "x.inp", 2)
        hours = [
            (
                ts + timedelta(hours=h),
                [
                    {"nodo_id": n, "presion": 10.0 + h, "demanda": 1.5, "calidad": None, "edad_agua": None}
                    for n in ("N1", "N2")
                ],
            )
            for h in range(2)
        ]
        assert save_results(db, temporary_network, sid1, hours) == 4
        # The same window again: the most recent simulation wins
        sid2 = create_simulation_record(db, temporary_network, ts, 2, "x.inp", 2)
        hours[0][1][0]["presion"] = 99.5
        assert save_results(db, temporary_network, sid2, hours) == 4
        rows = db.execute(
            text(
                "SELECT node_id AS nodo_id, timestamp, simulation_id AS simulacion_id, pressure AS presion, demand AS demanda FROM simulation_results "
                "WHERE network_id = :m ORDER BY timestamp, node_id"
            ),
            {"m": temporary_network},
        ).all()
        assert len(rows) == 4
        assert {f.simulacion_id for f in rows} == {sid2}
        assert float(rows[0].presion) == 99.5 and float(rows[0].demanda) == 1.5
        assert rows[0].timestamp == ts

    def test_simulation_with_a_session_does_not_commit(self):
        """With `db`, simulate_network writes in the caller's transaction."""
        from epanet.simulator import simulate_network

        with SessionLocal() as db:
            before = db.execute(text("SELECT COUNT(*) FROM simulations")).scalar()
            # Full window: another test may have simulated this hour already (F8 only writes new hours)
            r = simulate_network("san_carlos", db=db, incremental=False)
            assert r["registros"] > 0
            assert db.execute(text("SELECT COUNT(*) FROM simulations")).scalar() == before + 1
            db.rollback()
        with SessionLocal() as db:
            assert db.execute(text("SELECT COUNT(*) FROM simulations")).scalar() == before

    def test_simulation_without_a_session_commits_record_and_results(self):
        from epanet.simulator import simulate_network

        r = simulate_network("san_carlos", incremental=False)
        with SessionLocal() as db:
            n = db.execute(
                text("SELECT COUNT(*) FROM simulation_results WHERE simulation_id = :s"), {"s": r["simulacion_id"]}
            ).scalar()
        assert n == r["registros"] and n > 0


# ── 5. Importador ───────────────────────────────────────────────────────────


class TestImporter:
    def test_reading_separate_from_the_database(self):
        import wntr

        from epanet.importer import get_default_inp_path, read_model

        path = get_default_inp_path("cerete")
        model = read_model(path)
        wn = wntr.network.WaterNetworkModel(str(path))
        assert model.srid == 4326
        assert len(model.nodes) == wn.num_nodes
        assert len(model.links) == wn.num_links
        assert model.skipped == {"nodos": 0, "enlaces": 0, "patrones": 0}
        pipe = next(e for e in model.links if e.kind == "pipe")
        assert pipe.diameter_mm == pytest.approx(wn.get_link(pipe.id).diameter * 1000)

    def test_persisted_model_equals_the_imported_network(self, db, temporary_network):
        """The network imported into the database (init) and the one persisted now have the same data."""
        from epanet.importer import get_default_inp_path, persist_model, read_model

        cerete = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar_one()
        count_value = persist_model(db, temporary_network, read_model(get_default_inp_path("cerete")), recreate=True)
        assert count_value["nodos"] > 0 and count_value["tuberias"] > 0

        def nodes(m):
            return db.execute(
                text(
                    "SELECT id, type, elevation, base_demand, demand_pattern, initial_quality, ST_AsText(geom) "
                    "FROM nodes WHERE network_id = :m ORDER BY id"
                ),
                {"m": m},
            ).all()

        def pipes(m):
            return db.execute(
                text(
                    "SELECT id, start_node, end_node, length_m, diameter_mm, diameter_in, roughness, type, "
                    "ST_AsText(geom) FROM pipes WHERE network_id = :m ORDER BY id"
                ),
                {"m": m},
            ).all()

        def patterns(m):
            return db.execute(
                text("SELECT name, multipliers::text FROM demand_patterns WHERE network_id = :m ORDER BY name"),
                {"m": m},
            ).all()

        assert nodes(temporary_network) == nodes(cerete)
        assert pipes(temporary_network) == pipes(cerete)
        # The cerete database may have seeded patterns that do not come from the .inp
        assert set(patterns(temporary_network)) <= set(patterns(cerete)) and patterns(temporary_network)

    def test_reimporting_is_idempotent(self, db, temporary_network):
        from epanet.importer import get_default_inp_path, persist_model, read_model

        model = read_model(get_default_inp_path("cerete"))
        persist_model(db, temporary_network, model, recreate=True)
        persist_model(db, temporary_network, model)
        n = db.execute(text("SELECT COUNT(*) FROM nodes WHERE network_id = :m"), {"m": temporary_network}).scalar()
        assert n == len(model.nodes)

    def test_srid_ready_for_f25(self, db, temporary_network):
        """F25 will only report the SRID: the persistence already reprojects to 4326."""
        from epanet.importer import ModelNode, NetworkModel, persist_model

        # Point in MAGNA-SIRGAS / Colombia Bogotá (EPSG:3116) near Cereté
        model = NetworkModel(
            nodes=[ModelNode("P1", "junction", 0.0, 0.0, None, 1.0, 811_000.0, 1_474_000.0)], srid=3116
        )
        persist_model(db, temporary_network, model)
        lon, lat = db.execute(
            text("SELECT ST_X(geom), ST_Y(geom) FROM nodes WHERE network_id = :m AND id = 'P1'"),
            {"m": temporary_network},
        ).one()
        assert -77 < lon < -74 and 7 < lat < 10

    def test_importing_with_a_session_does_not_commit(self):
        from epanet.importer import get_default_inp_path, import_network

        with SessionLocal() as db:
            mid = db.execute(
                text("INSERT INTO networks (code, name, is_active) VALUES ('f10b_imp', 'F10b', FALSE) RETURNING id")
            ).scalar_one()
            r = import_network(str(get_default_inp_path("cerete")), "f10b_imp", db=db)
            assert r["red_id"] == mid and r["nodos"] > 0
            db.rollback()
        with SessionLocal() as db:
            assert db.execute(text("SELECT 1 FROM networks WHERE code = 'f10b_imp'")).first() is None

    def test_unknown_network(self):
        from epanet.importer import get_default_inp_path, import_network

        with pytest.raises(ValueError, match="no encontrado"):
            import_network(str(get_default_inp_path("cerete")), "no_existe_f10b")


# ── 6. An invalid /auth/refresh deletes the cookies ─────────────────────────


class TestRefreshClearsCookies:
    USER = "f10b_refresh"
    PASSWORD = "ClaveRefreshF10b!2026"

    @staticmethod
    def _cleared_cookies(r) -> None:
        assert r.status_code == 401
        assert r.headers["content-type"].startswith("application/problem+json")
        cookies = r.headers.get_list("set-cookie")
        access = next(c for c in cookies if c.startswith("access_token="))
        refresh = next(c for c in cookies if c.startswith("refresh_token="))
        for c in (access, refresh):
            assert "Max-Age=0" in c and "HttpOnly" in c and "SameSite=lax" in c
        assert re.search(r"Path=/(;|$)", access)
        assert "Path=/api/v1/auth" in refresh

    def test_without_a_cookie_it_also_answers_with_the_clearing(self, client):
        client.cookies.clear()
        self._cleared_cookies(client.post("/api/v1/auth/refresh"))

    def test_revoked_session_clears_the_client_cookies(self, client):
        from tests.test_f02_access_security import _create_user, _login

        _create_user(self.USER, self.PASSWORD, "ingeniero")
        client.cookies.clear()
        access = _login(client, self.USER, self.PASSWORD).json()["access_token"]
        assert client.cookies.get("refresh_token")
        # The session is revoked on the server (another device, password change…)
        jar = client.cookies
        client.cookies = {}
        assert client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {access}"}).status_code == 204
        client.cookies = jar
        r = client.post("/api/v1/auth/refresh")
        self._cleared_cookies(r)
        # The client no longer keeps either of them: it does not resend the invalid refresh
        assert client.cookies.get("refresh_token") is None
        assert client.cookies.get("access_token") is None
        client.cookies.clear()


# ── 7. BI tasks ─────────────────────────────────────────────────────────────


def test_vacuum_bi_runs_outside_a_transaction():
    from api.core.bi_views import BI_VIEWS
    from api.tasks.bi_maintenance_tasks import vacuum_analyze_bi

    with engine.connect() as conn:
        existing_items = conn.execute(
            text("SELECT COUNT(*) FROM pg_matviews WHERE matviewname = ANY(:v)"), {"v": list(BI_VIEWS)}
        ).scalar()
    assert existing_items == len(BI_VIEWS) == 6  # created by 0025_bi_views (E0c); before, none existed
    assert vacuum_analyze_bi() == f"VACUUM ANALYZE completado para {existing_items} de {len(BI_VIEWS)} vistas"


def test_parameters_bound_in_the_client():
    """The same parameter in contexts of different types works as with psycopg2."""
    with engine.connect() as conn:
        assert conn.execute(
            text("SELECT CAST(:u AS varchar(20)), :u || '@x', :n IS NULL"), {"u": "a", "n": None}
        ).one() == (
            "a",
            "a@x",
            True,
        )
