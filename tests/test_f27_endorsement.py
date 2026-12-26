# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F27 · professional endorsement of the rule set and PAdES interface.

- without an endorsement, the audit opinion says "REGLAS SIN AVAL PROFESIONAL";
- only an ingeniero with a validated profile endorses, with a declaration and password;
- the endorsement is of one version: changing a rule loses it; the endorsement is immutable;
- with an endorsement, the audit opinion names who endorsed and their licence number;
- the PAdES digital signature is prepared but without a provider: asking for it rejects the signature (503).

Clearly fictitious data.
"""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.services import digital_signature
from tests.f27_signature_util import ENG_PASSWORD, auth, pdf_text
from tests.test_audit import _audit, _rule, isolated_audit  # noqa: F401
from tests.test_f27_signature import _sign, _validate, pending_opinion, signer  # noqa: F401

ENDORSEMENT = "/api/v1/signatures/rules/endorsement"


@pytest.fixture
def without_endorsements(db):
    """The endorsements are immutable: the test clears them by disabling the trigger only to delete.

    It first deletes their revocations (also immutable, F27b): an endorsement E2E run earlier on the same database
    leaves revoked endorsements that otherwise could not be deleted.
    """

    def clean() -> None:
        db.rollback()
        db.execute(text("ALTER TABLE endorsement_revocations DISABLE TRIGGER tr_endorsement_revocations_immutable"))
        db.execute(text("DELETE FROM endorsement_revocations"))
        db.execute(text("ALTER TABLE endorsement_revocations ENABLE TRIGGER tr_endorsement_revocations_immutable"))
        db.execute(text("ALTER TABLE rule_endorsements DISABLE TRIGGER tr_rule_endorsements_immutable"))
        db.execute(text("DELETE FROM rule_endorsements"))
        db.execute(text("ALTER TABLE rule_endorsements ENABLE TRIGGER tr_rule_endorsements_immutable"))
        db.commit()

    clean()
    yield
    clean()


def _endorse(client, tok: str, version: str, password: str = ENG_PASSWORD, accepts: bool = True) -> Any:
    return client.post(
        ENDORSEMENT,
        headers=auth(tok),
        json={"rules_version": version, "password": password, "accepts_statement": accepts},
    )


class TestRuleEndorsement:
    def test_status_without_endorsement(self, client, admin_token, without_endorsements):
        r = client.get(ENDORSEMENT, headers=auth(admin_token))
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["rules_version"].startswith("R-")
        assert d["endorsement"]["is_endorsed"] is False
        assert "Declaro que revisé" in d["statement"]

    def test_unvalidated_profile_statement_password_and_version(self, client, signer, without_endorsements, db):  # noqa: F811
        v = client.get(ENDORSEMENT, headers=auth(signer["token"])).json()["rules_version"]
        assert _endorse(client, signer["token"], v).status_code == 403  # profile pending validation
        _validate(client, signer)
        assert _endorse(client, signer["token"], v, accepts=False).status_code == 422
        r = _endorse(client, signer["token"], v, password="otra-clave-ficticia")
        assert r.status_code == 403 and "Contraseña incorrecta" in r.json()["detail"]
        assert _endorse(client, signer["token"], "R-000000000000").status_code == 409  # old version
        success = db.execute(
            text("SELECT succeeded FROM access_logs WHERE action = 'reglas_avaladas' ORDER BY id DESC LIMIT 1")
        ).scalar()
        assert success is False
        assert db.execute(text("SELECT COUNT(*) FROM rule_endorsements")).scalar() == 0

    def test_endorsement_immutable_opinion_and_rule_change(
        self,
        client,
        admin_token,
        signer,  # noqa: F811
        without_endorsements,
        pending_opinion,  # noqa: F811
        db,
    ):
        # The audit opinion computed before the endorsement still says it had none.
        pdf = client.get(f"/api/v1/signatures/{pending_opinion['doc_id']}/pdf", headers=auth(admin_token))
        assert "REGLAS SIN AVAL PROFESIONAL" in pdf_text(pdf.content)

        _validate(client, signer)
        v = client.get(ENDORSEMENT, headers=auth(signer["token"])).json()["rules_version"]
        r = _endorse(client, signer["token"], v)
        assert r.status_code == 200, r.text
        endorsement = r.json()["endorsement"]
        assert endorsement["is_endorsed"] is True and endorsement["license_number"] == "PRUEBA-77777-FICT"
        assert _endorse(client, signer["token"], v).status_code == 409  # it already endorsed it
        actions = [
            a
            for (a,) in db.execute(
                text("SELECT action FROM access_logs WHERE user_id = :u AND succeeded"), {"u": signer["id"]}
            )
        ]
        assert "reglas_avaladas" in actions

        # A new audit opinion with the same version names the endorsement and does not carry the mark.
        res = _audit(client, admin_token, pending_opinion["pid"])
        assert res["signature"]["rules_version"] == v
        pdf = client.get(f"/api/v1/signatures/{res['signature']['document_id']}/pdf", headers=auth(admin_token))
        text_value = pdf_text(pdf.content)
        assert "REGLAS SIN AVAL PROFESIONAL" not in text_value
        assert "avalado por" in text_value and "PRUEBA-77777-FICT" in text_value

        # Once signed, the endorsement stays inside what was signed.
        f = _sign(client, signer["token"], res["signature"]["document_id"])
        assert f.status_code == 200, f.text
        assert f.json()["rule_endorsement"]["is_endorsed"] is True

        # The endorsement is immutable in the database.
        for sql in ("UPDATE rule_endorsements SET statement = 'x'", "DELETE FROM rule_endorsements"):
            with pytest.raises(DBAPIError, match="aval_inmutable"):
                db.execute(text(sql))
            db.rollback()

        # Changing a rule changes the version: the endorsement is not carried over.
        _rule(client, admin_token, "P_MIN_DIN_HASTA_12500", min_value=10.5, confirmation_status="confirmado")
        d = client.get(ENDORSEMENT, headers=auth(admin_token)).json()
        assert d["rules_version"] != v and d["endorsement"]["is_endorsed"] is False
        assert [h["is_current"] for h in d["history"]] == [False]


class TestPadesInterface:
    def test_electronic_signature_by_default(self, monkeypatch):
        monkeypatch.delenv("FIRMA_DIGITAL_PROVEEDOR", raising=False)
        assert digital_signature.configured_provider() is None
        assert digital_signature.apply("/no/importa.pdf", {}) == "electronica"
        monkeypatch.setenv("FIRMA_DIGITAL_PROVEEDOR", "ninguno")
        assert digital_signature.apply("/no/importa.pdf", {}) == "electronica"

    def test_registered_provider_signs_pades(self, monkeypatch, tmp_path):
        calls: list[tuple[str, str]] = []

        class Fictitious:
            name = "ficticio"

            def sign_pdf(self, pdf_path: str, signer: dict[str, Any], reason: str) -> None:
                calls.append((pdf_path, signer["license_number"]))

        monkeypatch.setitem(digital_signature.PROVIDERS, "ficticio", Fictitious())
        monkeypatch.setenv("FIRMA_DIGITAL_PROVEEDOR", "ficticio")
        assert digital_signature.apply(str(tmp_path / "x.pdf"), {"license_number": "PRUEBA-1-FICT"}) == "digital_pades"
        assert calls == [(str(tmp_path / "x.pdf"), "PRUEBA-1-FICT")]

    def test_pades_without_a_provider_does_not_sign(self, client, signer, pending_opinion, monkeypatch, db):  # noqa: F811
        _validate(client, signer)
        monkeypatch.setenv("FIRMA_DIGITAL_PROVEEDOR", "entidad-no-instalada")
        r = _sign(client, signer["token"], pending_opinion["doc_id"])
        assert r.status_code == 503, r.text
        status = db.execute(
            text("SELECT status FROM signed_documents WHERE id = :i"), {"i": pending_opinion["doc_id"]}
        ).scalar()
        assert status == "pendiente_firma"
