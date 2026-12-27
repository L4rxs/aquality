# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
E0b: the map tiles served by the API (ADR 0019).

The two barriers that keep the organizations apart are tested one by one:

1. **Authorization**: asking for the network of another organization answers 403.
2. **RLS**: with the authorization disabled in the test, the same tile comes out empty.

Both also with a user limited to some networks of their own organization. Besides: the session, the
range of z, x and y, the headers that keep one person's tiles away from another on the same computer, and
the number of connections the tiles can take at once.
"""

from __future__ import annotations

import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

from api.core import rls
from api.core.database import SessionLocal, engine
from api.routers import tiles as tiles_router
from api.services import tiles
from tests.test_f13_organizations import ORG_A, _h, org_b  # noqa: F401 - module fixture with the second organization

Z = 15
_N = 2**Z
X = int((-75.8000 + 180) / 360 * _N)
Y = int((1 - math.asinh(math.tan(math.radians(8.8850))) / math.pi) / 2 * _N)
SOURCES = {"mvt_network_nodes": b"QB-N1", "mvt_network_pipes": b"QB-P1"}


def _url(source: str = "mvt_network_nodes", z: int = Z, x: int = X, y: int = Y, **query) -> str:
    return f"/api/v1/tiles/{source}/{z}/{x}/{y}?" + "&".join(f"{k}={v}" for k, v in query.items())


@pytest.fixture
def without_authorization(monkeypatch):
    """The first barrier fails: only RLS is left."""
    monkeypatch.setattr(tiles, "authorize", lambda *_a, **_k: None)


class TestFirstBarrierAuthorization:
    @pytest.mark.parametrize("source", sorted(SOURCES))
    def test_own_network_brings_data(self, client, org_b, source):  # noqa: F811
        r = client.get(_url(source, network=org_b.red), headers=_h(org_b.token))
        assert r.status_code == 200, r.text
        assert r.headers["content-type"] == "application/vnd.mapbox-vector-tile"
        assert SOURCES[source] in r.content and SOURCES[source] + b"-R2" not in r.content

    @pytest.mark.parametrize("source", sorted(SOURCES))
    def test_network_of_another_organization_is_403(self, client, org_b, source):  # noqa: F811
        for query in ({"network": org_b.red}, {"org": org_b.org}, {"network": org_b.red, "org": ORG_A}):
            r = client.get(_url(source, **query), headers=_h(org_b.token_a))
            assert r.status_code == 403, query
            assert r.headers["content-type"].startswith("application/problem+json")

    def test_limited_user_only_their_networks(self, client, org_b):  # noqa: F811
        h = _h(org_b.limited_token)
        assert b"QB-N1" in client.get(_url(network=org_b.red), headers=h).content
        assert client.get(_url(network=org_b.red2), headers=h).status_code == 403
        assert client.get(_url(org=org_b.org), headers=h).status_code == 403

    def test_without_session_is_401(self, client, org_b):  # noqa: F811
        client.cookies.clear()
        assert client.get(_url(network=org_b.red)).status_code == 401
        # neither does an invalid position or source tell anything to whoever has no session
        assert client.get(_url("nodes", z=99)).status_code == 401


class TestSecondBarrierRls:
    """The same requests with the authorization disabled: nothing of another organization comes out."""

    @pytest.mark.parametrize("source", sorted(SOURCES))
    def test_network_of_another_organization_comes_out_empty(self, client, org_b, without_authorization, source):  # noqa: F811
        for query in ({"network": org_b.red}, {"org": org_b.org}):
            r = client.get(_url(source, **query), headers=_h(org_b.token_a))
            assert (r.status_code, r.content) == (200, b""), query
            # and it is not empty because there is no data there: its owner sees it
            assert SOURCES[source] in client.get(_url(source, **query), headers=_h(org_b.token)).content

    def test_limited_user_never_sees_the_other_network(self, client, org_b, without_authorization):  # noqa: F811
        h = _h(org_b.limited_token)
        assert client.get(_url(network=org_b.red2), headers=h).content == b""
        whole = client.get(_url(org=org_b.org), headers=h).content
        assert b"QB-N1" in whole and b"QB-N1-R2" not in whole

    def test_without_any_context_there_are_no_rows(self, org_b):  # noqa: F811
        with rls.context(rls.CLOSED), SessionLocal() as db:
            assert tiles.render(db, "mvt_network_nodes", Z, X, Y, tiles.TileScope(network=org_b.red)) == b""


class TestRequest:
    @pytest.mark.parametrize("z,x,y", [(23, 0, 0), (-1, 0, 0), (2, 4, 0), (2, 0, 4), (2, -1, 0), (0, 1, 0)])
    def test_position_that_does_not_exist(self, client, org_b, z, x, y):  # noqa: F811
        r = client.get(_url(z=z, x=x, y=y, network=org_b.red), headers=_h(org_b.token))
        assert r.status_code == 422, r.text

    @pytest.mark.parametrize("z,x,y", [(0, 0, 0), (22, 2**22 - 1, 2**22 - 1)])
    def test_the_edges_exist(self, client, org_b, z, x, y):  # noqa: F811
        assert client.get(_url(z=z, x=x, y=y, network=org_b.red), headers=_h(org_b.token)).status_code == 200

    @pytest.mark.parametrize("source", ["mvt_nodes", "mvt_pipes", "nodes", "users", "pg_sleep", "mvt_network_nodes;"])
    def test_only_the_allowed_sources(self, client, org_b, source):  # noqa: F811
        r = client.get(_url(source, network=org_b.red), headers=_h(org_b.token))
        assert r.status_code == 403 and "no permitida" in r.json()["detail"]

    @pytest.mark.parametrize("query", ["", "network=abc", "network=1&network=2", "org=0"])
    def test_without_a_valid_scope_is_403(self, client, org_b, query):  # noqa: F811
        r = client.get(f"/api/v1/tiles/mvt_network_nodes/{Z}/{X}/{Y}?{query}", headers=_h(org_b.token))
        assert r.status_code == 403

    def test_all_brings_the_distribution_pipes_at_low_zoom(self, client, db, org_b):  # noqa: F811
        """The shutdown map asks for `all=1`: below z13 only the trunk mains go in without it."""
        db.execute(text("UPDATE pipes SET diameter_mm = 75 WHERE network_id = :r"), {"r": org_b.red})
        db.commit()
        try:
            low = {"z": 12, "x": X >> 3, "y": Y >> 3, "network": org_b.red}
            h = _h(org_b.token)
            assert b"QB-P1" not in client.get(_url("mvt_network_pipes", **low), headers=h).content
            assert b"QB-P1" in client.get(_url("mvt_network_pipes", **low, all=1), headers=h).content
        finally:
            db.execute(text("UPDATE pipes SET diameter_mm = 200 WHERE network_id = :r"), {"r": org_b.red})
            db.commit()


class TestBrowserCache:
    def test_private_and_always_revalidated(self, client, org_b):  # noqa: F811
        r = client.get(_url(network=org_b.red), headers=_h(org_b.token))
        assert r.headers["cache-control"] == "private, no-cache"
        same = client.get(
            _url(network=org_b.red), headers={**_h(org_b.token), "If-None-Match": f'"x", {r.headers["etag"]}'}
        )
        assert (same.status_code, same.content) == (304, b"")
        assert same.headers["cache-control"] == "private, no-cache"

    def test_another_session_on_the_same_computer_does_not_get_a_304(self, client, org_b):  # noqa: F811
        """The browser kept B's tile and offers its ETag: whoever enters next gets 403, and with no session 401."""
        etag = client.get(_url(network=org_b.red), headers=_h(org_b.token)).headers["etag"]
        r = client.get(_url(network=org_b.red), headers={**_h(org_b.token_a), "If-None-Match": etag})
        assert r.status_code == 403
        client.cookies.clear()
        assert client.get(_url(network=org_b.red), headers={"If-None-Match": etag}).status_code == 401

    def test_a_change_in_the_network_changes_the_tile(self, client, db, org_b):  # noqa: F811
        first = client.get(_url(network=org_b.red), headers=_h(org_b.token))
        change = text("UPDATE nodes SET elevation = elevation + :d WHERE network_id = :r AND id = 'QB-N1'")
        db.execute(change, {"d": 3, "r": org_b.red})
        db.commit()
        try:
            r = client.get(_url(network=org_b.red), headers={**_h(org_b.token), "If-None-Match": first.headers["etag"]})
            assert r.status_code == 200 and r.content != first.content
        finally:
            db.execute(change, {"d": -3, "r": org_b.red})
            db.commit()


class TestConnections:
    def test_the_tiles_never_take_the_whole_pool(self, client, org_b, monkeypatch):  # noqa: F811
        """
        40 tiles at once: only `MAX_CONCURRENT_TILES` run, and those waiting hold no connection.
        """
        real, lock = tiles.render, threading.Lock()
        running = peak = peak_connections = 0

        def slow(*args, **kwargs):
            nonlocal running, peak, peak_connections
            with lock:
                running += 1
                peak = max(peak, running)
                peak_connections = max(peak_connections, engine.pool.checkedout())  # type: ignore[attr-defined]
            time.sleep(0.05)
            try:
                return real(*args, **kwargs)
            finally:
                with lock:
                    running -= 1

        monkeypatch.setattr(tiles, "render", slow)
        before = engine.pool.checkedout()  # type: ignore[attr-defined]
        with ThreadPoolExecutor(40) as pool:
            codes = list(
                pool.map(lambda _: client.get(_url(network=org_b.red), headers=_h(org_b.token)).status_code, range(40))
            )
        assert codes == [200] * 40
        assert peak == tiles_router.MAX_CONCURRENT_TILES
        # +2: the session and role checks, which run before the tile and release their connection at once
        assert peak_connections <= before + tiles_router.MAX_CONCURRENT_TILES + 2
        assert engine.pool.checkedout() == before  # type: ignore[attr-defined]

    def test_half_of_the_pool_is_left_for_the_rest(self):
        pool = engine.pool
        assert tiles_router.MAX_CONCURRENT_TILES <= (pool.size() + pool._max_overflow) / 2  # type: ignore[attr-defined]


def test_the_previous_authorization_route_no_longer_exists(client, admin_token):
    assert client.get("/api/v1/auth/tiles", headers=_h(admin_token)).status_code == 404
