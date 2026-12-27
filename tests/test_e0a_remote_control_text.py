# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0a: nothing the remote control returns says an order was executed: it is only recorded."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from sqlalchemy import text

from api.main import app
from api.services import remote_control
from tests.auth_util import ADMIN_PASSWORD

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "frontend" / "aquality-web" / "src"
FORBIDDEN = re.compile(r"ejecutad|executed", re.IGNORECASE)


@pytest.fixture
def order(db):
    cid = db.execute(
        text("""
        INSERT INTO scada_commands (valve_id, requested_status, status, user_id, network_id)
        SELECT 'E0A-TXT', 'closed', 'simulacion_exitosa', MIN(id), 1 FROM users RETURNING id
    """)
    ).scalar_one()
    db.commit()
    yield cid
    db.rollback()
    db.execute(text("DELETE FROM scada_commands WHERE id = :i"), {"i": cid})
    db.commit()


def test_no_answer_says_executed(client, admin_token, db, order):
    url = "/api/v1/scada/control/commands"
    headers = {"Authorization": f"Bearer {admin_token}"}
    approved = client.post(f"{url}/{order}/approve", headers=headers, json={"password": ADMIN_PASSWORD})
    assert approved.status_code == 200, approved.text
    assert approved.json()["message"] == "Orden registrada" and approved.json()["status"] == "orden_registrada"
    code = db.execute(text("SELECT code FROM networks WHERE id = 1")).scalar_one()
    detail = client.get(f"{url}/{order}", headers=headers)
    items = client.get(url, headers=headers, params={"network_code": code, "status": "orden_registrada"})
    assert detail.json()["recorded_at"] and order in [c["id"] for c in items.json()]
    again = client.post(f"{url}/{order}/approve", headers=headers, json={"password": ADMIN_PASSWORD})
    rejected = client.post(f"{url}/{order}/reject", headers=headers, json={"reason": "Motivo ficticio"})
    assert again.status_code == rejected.status_code == 400
    for r in (approved, detail, items, again, rejected):
        assert not FORBIDDEN.search(r.text), r.text


def test_the_websocket_summary_carries_the_last_recorded_order(client, admin_token, db, order):
    client.post(
        f"/api/v1/scada/control/commands/{order}/approve",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"password": ADMIN_PASSWORD},
    )
    data = remote_control.real_time_data(db, 1)
    assert data["last_command"].keys() == {"valve_id", "status", "recorded_at"}
    assert data["last_command"]["valve_id"] == "E0A-TXT" and data["last_command"]["recorded_at"]
    assert not FORBIDDEN.search(str(data))


def test_the_api_document_does_not_say_it_either():
    paths = {p: v for p, v in app.openapi()["paths"].items() if "/scada/control" in p}
    assert len(paths) >= 5 and not FORBIDDEN.search(str(paths))


def test_the_interface_does_not_say_it_either():
    files = [
        *(WEB / "features" / "remote-control").glob("*.tsx"),
        *(WEB / "features" / "remote-control").glob("*.md"),
        WEB / "hooks" / "useRemoteControl.ts",
    ]
    assert len(files) >= 5
    said = [f.name for f in files if ".test." not in f.name and FORBIDDEN.search(f.read_text(encoding="utf-8"))]
    assert not said
