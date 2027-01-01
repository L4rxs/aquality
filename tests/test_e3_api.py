# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E3a: the routes of the assistant. Off by default, personal, with limits and errors in Spanish."""

from __future__ import annotations

import uuid

import pytest

from core.config import Settings, settings
from tests import assistant_env as env
from tests.auth_util import token_for
from tests.owner_db import owner_sql


@pytest.fixture(scope="module")
def org(stack: env.Stack):
    with env.organization() as a, env.organization(networks=0) as b:
        yield a, b


def _problem(answer, status: int, text: str) -> None:
    """RFC 9457, in Spanish."""
    assert answer.status_code == status, answer.text
    assert answer.headers["content-type"].startswith("application/problem+json")
    body = answer.json()
    assert body["status"] == status and text in body["detail"]


def test_off_by_default(client, org) -> None:
    assert Settings.model_fields["assistant_enabled"].default is False
    assert Settings.model_fields["assistant_provider"].default == ""
    assert not settings.assistant_enabled
    headers = {"Authorization": f"Bearer {token_for(org[0].names['admin'])}"}
    any_id = uuid.uuid4()
    for method, path, body in (
        ("POST", "/sessions", None),
        ("GET", "/sessions", None),
        ("GET", f"/sessions/{any_id}", None),
        ("DELETE", f"/sessions/{any_id}", None),
        ("POST", f"/sessions/{any_id}/questions", {"question": "¿Hola?"}),
        ("GET", f"/questions/{any_id}", None),
        ("POST", f"/approvals/{any_id}/decision", {"decision": "aprobar", "password": "x"}),
        ("GET", "/retention", None),
        ("PUT", "/retention", {"retention_days": 30}),
    ):
        path = f"/api/v1/assistant{path}"
        assert client.request(method, path, json=body, headers={"Cookie": ""}).status_code == 401, path
        _problem(client.request(method, path, json=body, headers=headers), 503, "El asistente está apagado")


def test_on_but_without_a_model(client, org, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "assistant_enabled", True)
    headers = {"Authorization": f"Bearer {token_for(org[0].names['operador'])}"}
    session = client.post("/api/v1/assistant/sessions", headers=headers).json()["id"]
    answer = client.post(
        f"/api/v1/assistant/sessions/{session}/questions", json={"question": "¿Hola?"}, headers=headers
    )
    _problem(answer, 503, "no está disponible")
    assert not owner_sql("SELECT 1 FROM assistant_messages WHERE session_id = :s", s=session)


def test_a_session_from_start_to_end(stack: env.Stack, org) -> None:
    person = env.Person(stack, org[0].names["ingeniero"])
    created = person.http.post("/assistant/sessions")
    assert created.status_code == 201 and created.headers["cache-control"] == "no-store"
    session = created.json()["id"]
    sent = person.http.post(
        f"/assistant/sessions/{session}/questions",
        json={"question": f"¿Qué pasa? [cierre red={org[0].networks[0]} tubo={env.PIPE}]"},
    )
    assert sent.status_code == 202
    assert sent.json()["status"] in ("en_cola", "en_curso") and sent.json()["answer"] is None
    final = person.wait(sent.json()["id"])
    assert final["status"] == "respondida" and final["figures"] and final["sources"]
    (listed,) = [s for s in person.http.get("/assistant/sessions").json()["sessions"] if s["id"] == session]
    assert listed["question_count"] == 1 and listed["title"].startswith("¿Qué pasa?")
    assert person.http.get(f"/assistant/sessions/{session}").json()["questions"] == [final]
    assert person.http.delete(f"/assistant/sessions/{session}").status_code == 204
    _problem(person.http.get(f"/assistant/sessions/{session}"), 404, "no existe")
    _problem(person.http.get(f"/assistant/questions/{final['id']}"), 404, "no existe")
    _problem(person.http.delete(f"/assistant/sessions/{session}"), 404, "no existe")


def test_a_blocked_answer_has_no_text(stack: env.Stack, org) -> None:
    person = env.Person(stack, org[0].names["gerencia"])
    final = person.wait(person.ask("[inventa]")["id"])
    assert (final["status"], final["answer"], final["figures"]) == ("bloqueada", None, [])
    assert final["message"].startswith("La respuesta se bloqueó") and "23,7" not in env.json_text(final)


def test_somebody_else_does_not_see_the_session(stack: env.Stack, org) -> None:
    a, b = org
    owner = env.Person(stack, a.names["operador"])
    question = owner.ask("[otra]")
    session = question["session_id"]
    owner.wait(question["id"])
    for name in (a.names["admin"], a.names["ingeniero"], b.names["admin"], b.names["operador"]):
        other = env.Person(stack, name)
        assert other.http.get(f"/assistant/sessions/{session}").status_code == 404
        assert other.http.get(f"/assistant/questions/{question['id']}").status_code == 404
        assert other.http.delete(f"/assistant/sessions/{session}").status_code == 404
        asked = other.http.post(f"/assistant/sessions/{session}/questions", json={"question": "¿Hola?"})
        assert asked.status_code == 404
        assert session not in other.http.get("/assistant/sessions").text
    assert owner.http.get(f"/assistant/sessions/{session}").status_code == 200


def test_size_and_shape_of_the_question(stack: env.Stack, org) -> None:
    person = env.Person(stack, org[0].names["operador"])
    session = person.http.post("/assistant/sessions").json()["id"]
    for body in (
        {"question": "a" * 2001},
        {"question": "  "},
        {"question": "hola\u0000"},
        {"question": "hola\u202e al revés"},
        {"question": "hola", "user_id": 1},
        {},
    ):
        answer = person.http.post(f"/assistant/sessions/{session}/questions", json=body)
        assert answer.status_code == 422, body
        assert "aaaa" not in answer.text  # the error does not repeat the question


def test_one_question_at_a_time_and_a_limit_per_hour(stack: env.Stack, org) -> None:
    person = env.Person(stack, org[0].names["operador"])
    question = person.ask("[lento segundos=2]")
    again = person.http.post(f"/assistant/sessions/{question['session_id']}/questions", json={"question": "¿Y?"})
    _problem(again, 409, "ya tiene una pregunta en proceso")
    person.wait(question["id"])
    key = f"aq:asistente:preguntas:{org[0].users['operador']}"
    assert int(stack.valkey.get(key)) >= 2
    stack.valkey.set(key, settings.assistant_questions_per_hour, ex=3600)
    session = question["session_id"]
    limited = person.http.post(f"/assistant/sessions/{session}/questions", json={"question": "¿Y?"})
    _problem(limited, 429, "preguntas por hora")
    assert 0 < int(limited.headers["retry-after"]) <= 3600
    stack.valkey.delete(key)


def test_retention_between_30_and_365(stack: env.Stack, org) -> None:
    admin = env.Person(stack, org[0].names["admin"])
    assert admin.http.get("/assistant/retention").json() == {"retention_days": 90}
    for days in (29, 366):
        assert admin.http.put("/assistant/retention", json={"retention_days": days}).status_code == 422
    assert admin.http.put("/assistant/retention", json={"retention_days": 30}).json() == {"retention_days": 30}
    assert owner_sql(
        "SELECT detail->>'days' FROM access_logs WHERE organization_id = :o AND action = 'asistente_conservacion_cambiada'",
        o=org[0].id,
    ) == [("30",)]
    for role in ("gerencia", "ingeniero", "operador"):
        person = env.Person(stack, org[0].names[role])
        assert person.http.get("/assistant/retention").json() == {"retention_days": 30}
        assert person.http.put("/assistant/retention", json={"retention_days": 365}).status_code == 403
    other = env.Person(stack, org[1].names["admin"])
    assert other.http.get("/assistant/retention").json() == {"retention_days": 90}
