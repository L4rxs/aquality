# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0i4: the tiles change their layer, attribute and parameter names, and nothing else."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from sqlalchemy import text

from alembic import command
from api.core.connection import build_engine
from scripts import compare_schemas as cmp
from scripts import migrations as mig
from tests.test_0020b_english_schema import new_database  # noqa: F401 (fixture)

BEFORE = "0020b_english_schema"
AFTER = "0020c_mvt_english"
STYLES = Path(__file__).resolve().parents[1] / "frontend/aquality-web/src/lib/maplibre/styles.ts"

NODES = {"id", "network_id", "type", "elevation", "sector", "element"}
PIPES = {
    "id",
    "network_id",
    "type",
    "diameter_mm",
    "material",
    "risk_score",
    "installation_year",
    "valve_type",
    "initial_status",
    "setpoint",
    "flow_lps",
    "velocity_ms",
}

# Every attribute of the tiles has a value
DATA = """
INSERT INTO networks (id, code, name, is_active) VALUES (901, 'e0i4', 'Red E0i4', TRUE);
INSERT INTO nodes (id, network_id, type, elevation, sector, tag, geom) VALUES
    ('N1', 901, 'junction', 10, 'Norte', 'HIDRANTE 1', ST_SetSRID(ST_MakePoint(-75.8, 8.88), 4326)),
    ('N2', 901, 'junction', 11, 'Norte', NULL, ST_SetSRID(ST_MakePoint(-75.799, 8.881), 4326));
INSERT INTO pipes (id, network_id, start_node, end_node, type, diameter_mm, material, past_breaks,
    installation_year, valve_type, initial_status, setpoint, geom)
    VALUES ('P1', 901, 'N1', 'N2', 'pipe', 100, 'PVC', 3, 2001, 'PRV', 'cerrada', 30,
    ST_SetSRID(ST_MakeLine(ST_MakePoint(-75.8, 8.88), ST_MakePoint(-75.799, 8.881)), 4326));
INSERT INTO pipe_flows (network_id, pipe_id, flow_lps, velocity_ms) VALUES (901, 'P1', 2.5, 0.4)
"""


def _fields(data: bytes):
    """Fields of a protobuf message: ``(number, value)``."""
    i = 0

    def varint() -> int:
        nonlocal i
        value = shift = 0
        while True:
            byte = data[i]
            i += 1
            value |= (byte & 0x7F) << shift
            shift += 7
            if byte < 0x80:
                return value

    while i < len(data):
        tag = varint()
        if tag & 7 == 0:
            yield tag >> 3, varint()
        else:
            size = {1: 8, 5: 4}.get(tag & 7) or varint()
            yield tag >> 3, data[i : i + size]
            i += size


def layers(tile: bytes) -> dict[str, set[str]]:
    """``{layer: attribute names}`` of a vector tile."""
    found = {}
    for number, layer in _fields(tile):
        if number == 3:
            parts = list(_fields(layer))
            name = next(v for n, v in parts if n == 1).decode()
            found[name] = {v.decode() for n, v in parts if n == 3}
    return found


def _tile(url: str, function: str, query: str) -> dict[str, set[str]]:
    engine = build_engine(url)
    with engine.connect() as conn:
        tile = conn.execute(
            text(f"""
            SELECT {function}(15, floor((-75.8 + 180) / 360 * 32768)::int,
                floor((1 - ln(tan(radians(8.88)) + 1 / cos(radians(8.88))) / pi()) / 2 * 32768)::int, CAST(:q AS json))
        """),
            {"q": query},
        ).scalar()
    engine.dispose()
    return layers(bytes(tile or b""))


def _schema(url: str) -> dict:
    engine = build_engine(url)
    with engine.connect() as conn:
        found = cmp.snapshot(conn)
    engine.dispose()
    return found


@pytest.fixture
def database(new_database):  # noqa: F811
    url = new_database()
    command.upgrade(mig.configuration(url), BEFORE)
    engine = build_engine(url)
    with engine.begin() as conn:
        for statement in DATA.split(";\n"):
            conn.execute(text(statement))
    engine.dispose()
    return url


def test_tiles_speak_english_and_the_downgrade_gives_back_the_old_ones(database):
    old_schema = _schema(database)
    old = {f: _tile(database, f, '{"red": 901}') for f in ("mvt_network_nodes", "mvt_network_pipes")}
    assert set(old["mvt_network_nodes"]) == {"mvt_nodos"}
    assert "red_id" in old["mvt_network_pipes"]["mvt_tuberias"]

    for _ in range(2):  # upgrade, downgrade and upgrade again
        command.upgrade(mig.configuration(database), AFTER)
        assert _tile(database, "mvt_network_nodes", '{"network": 901}') == {"mvt_nodes": NODES}
        assert _tile(database, "mvt_network_pipes", '{"network": 901, "all": 1}') == {"mvt_pipes": PIPES}
        new_schema = _schema(database)
        command.downgrade(mig.configuration(database), BEFORE)
        assert {f: _tile(database, f, '{"red": 901}') for f in old} == old
        assert _schema(database) == old_schema
    changed = {part for part in old_schema if old_schema[part] != new_schema[part]}
    assert changed <= {"funciones"}, changed


def test_the_map_style_only_reads_attributes_that_the_tiles_have():
    """A wrong attribute or layer leaves the map empty without any error."""
    style = STYLES.read_text(encoding="utf-8")
    read = set(re.findall(r'\["get", "(\w+)"\]', style))
    # The pressures only travel in the tiles of the demo mode; the rest comes with the simulation
    assert read - NODES - PIPES <= {"avg_pressure", "current_pressure", "presion_prom", "presion_actual"}
    assert set(re.findall(r'"source-layer": "(\w+)"', style)) == {"mvt_nodes", "mvt_pipes"}
