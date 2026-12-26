# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F27 · electronic signature of audit opinions and reports (Law 527 of 1999, Decree 2364 of 2012).

- the audit opinion is born "pendiente de firma" with the responsibility text;
- signing requires a validated and valid profile, an accepted declaration and reauthentication;
- the SHA-256 hash of the signature includes the signer; the QR verifies name and licence number;
- a signed document is immutable (also with a direct UPDATE): only void and replace;
- everything is recorded in the log.

Clearly fictitious data.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.core.column_lists import columns
from api.services import signature
from tests.f27_signature_util import (
    ADMIN_PASSWORD,
    ENG_PASSWORD,
    auth,
    create_user,
    pdf_text,
    profile_data,
    profile_files,
    token,
)
from tests.test_audit import EXAMPLES, _audit, _create, isolated_audit  # noqa: F401

PROFILE = "/api/v1/perfil-profesional"


def _pdf_text(content: bytes) -> str:
    return pdf_text(content)


@pytest.fixture
def signer(client, isolated_audit):  # noqa: F811
    """Fictitious engineer with a profile validated by a fictitious admin.

    F11: it depends on the temporary storage (`isolated_audit`) so the scanned signature of the profile ends
    up in the same storage as the audit opinion.
    """
    uid = create_user("ing_firma_f27", "ingeniero", ENG_PASSWORD)
    # A profile that has already signed is not deleted (immutable documents reference it): the PUT takes it back to
    # "pendiente de validación" with the test data.
    adm = create_user("admin_firma_f27", "admin", ADMIN_PASSWORD)
    t_ing, t_adm = token("ing_firma_f27"), token("admin_firma_f27")
    r = client.put(PROFILE, headers=auth(t_ing), data=profile_data("PRUEBA-77777-FICT"), files=profile_files())
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    return {"id": uid, "token": t_ing, "perfil_id": pid, "admin_token": t_adm, "admin_id": adm}


def _validate(client, f):
    r = client.post(f"{PROFILE}/{f['perfil_id']}/validacion", headers=auth(f["admin_token"]), json={"aprobar": True})
    assert r.status_code == 200, r.text


@pytest.fixture
def pending_opinion(client, admin_token, isolated_audit):  # noqa: F811
    from fixtures.demo_examples import DEMO_DATA, DEMO_POPULATION

    r = _create(
        client,
        admin_token,
        (EXAMPLES / "proyecto_nuevo_epsg9377.inp").read_bytes(),
        poblacion_diseno=str(DEMO_POPULATION),
        **DEMO_DATA,
    )
    assert r.status_code == 201, r.text
    res = _audit(client, admin_token, r.json()["id"])
    assert res["firma"]["estado"] == "pendiente_firma"
    return {"pid": r.json()["id"], "run": res, "doc_id": res["firma"]["documento_id"]}


def _sign(client, tok, doc_id, password=ENG_PASSWORD, accepts=True):
    return client.post(
        f"/api/v1/firmas/{doc_id}/firmar", headers=auth(tok), json={"password": password, "acepta_declaracion": accepts}
    )


class TestRulesVersion:
    def test_changes_with_any_rule(self):
        rules = [{"codigo": "A", "version": 1, "valor_min": 10}, {"codigo": "B", "version": 2, "valor_max": 5}]
        v = signature.rules_version(rules)
        assert v.startswith("R-") and v == signature.rules_version(list(reversed(rules)))
        assert v != signature.rules_version([{**rules[0], "version": 2}, rules[1]])


class TestSignatureFlow:
    def test_pending_says_pending_and_the_responsibility_text(self, client, admin_token, pending_opinion):
        r = client.get(f"/api/v1/firmas/{pending_opinion['doc_id']}/pdf", headers=auth(admin_token))
        assert r.status_code == 200
        text_value = " ".join(_pdf_text(r.content).split())
        assert "PENDIENTE DE FIRMA" in text_value
        assert "La responsabilidad técnica del dictamen corresponde al ingeniero que lo firma" in text_value
        assert "REGLAS SIN AVAL PROFESIONAL" in text_value

    def test_unvalidated_profile_does_not_sign(self, client, signer, pending_opinion):
        r = _sign(client, signer["token"], pending_opinion["doc_id"])
        assert r.status_code == 403 and "validado" in r.json()["detail"]

    def test_without_statement_or_with_a_wrong_password_it_does_not_sign(self, client, signer, pending_opinion, db):
        _validate(client, signer)
        doc = pending_opinion["doc_id"]
        assert _sign(client, signer["token"], doc, accepts=False).status_code == 422
        r = _sign(client, signer["token"], doc, password="incorrecta")
        # 403 and not 401: the session is still valid (a 401 would make the client treat it as expired)
        assert r.status_code == 403 and "Contraseña incorrecta" in r.json()["detail"]
        failed = db.execute(
            text(
                "SELECT succeeded AS exito FROM access_logs WHERE action = 'documento_firma_fallida' ORDER BY id DESC LIMIT 1"
            )
        ).scalar_one()
        assert failed is False

    def test_signature_qr_immutability_and_replacement(self, client, signer, pending_opinion, admin_token, db):
        _validate(client, signer)
        doc_id, pid = pending_opinion["doc_id"], pending_opinion["pid"]
        r = _sign(client, signer["token"], doc_id)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["estado"] == "firmado" and d["firma_tipo"] == "electronica"
        assert d["firmante"] == {
            "nombre": "Ingeniera Ficticia de Pruebas",
            "profesion": "Ingeniera civil (dato de prueba)",
            "matricula": "PRUEBA-77777-FICT",
        }
        # The hash includes the signer: with another signer it would be another one
        query = text(f"SELECT {columns('signed_documents')} FROM signed_documents WHERE id = :i")  # noqa: S608
        row = dict(db.execute(query, {"i": doc_id}).mappings().one())
        from datetime import datetime

        en = row["firmado_en"]
        assert signature.signature_hash(row, row["firmante"], row["aval_reglas"], en) == d["huella_firma"]
        other = {**row["firmante"], "matricula": "OTRA"}
        assert signature.signature_hash(row, other, row["aval_reglas"], en) != d["huella_firma"]
        assert isinstance(en, datetime)

        # Signed PDF: name, licence number and QR; downloading the audit opinion delivers the signed one
        pdf = client.get(f"/api/v1/auditoria/proyectos/{pid}/dictamen.pdf", headers=auth(admin_token))
        assert pdf.status_code == 200 and pdf.headers["X-Huella-SHA256"] == d["huella_firma"]
        text_value = " ".join(_pdf_text(pdf.content).split())
        assert "Ingeniera Ficticia de Pruebas" in text_value and "PRUEBA-77777-FICT" in text_value
        assert "Firmado electrónicamente" in text_value and "PENDIENTE DE FIRMA" not in text_value
        assert d["huella_firma"] in text_value

        # Public verification (target of the QR), without a session
        v = client.get(f"/api/v1/auditoria/verificar/{d['huella_firma']}")
        assert v.status_code == 200 and v.json()["valido"] and v.json()["firmante"]["matricula"] == "PRUEBA-77777-FICT"
        v = client.get(f"/api/v1/auditoria/verificar/{pending_opinion['run']['huella_sha256']}").json()
        assert v["estado_firma"] == "firmado" and v["huella_firma"] == d["huella_firma"]

        # Immutable: neither signing again, nor the API, nor a direct UPDATE
        assert _sign(client, signer["token"], doc_id).status_code == 409
        r = client.patch(f"/api/v1/firmas/{doc_id}", headers=auth(signer["token"]), json={"titulo": "Otro título"})
        assert r.status_code == 409 and "inmutable" in r.json()["detail"]
        with pytest.raises(DBAPIError, match="documento_firmado_inmutable"):
            db.execute(text("UPDATE signed_documents SET title = 'x' WHERE id = :i"), {"i": doc_id})
        db.rollback()
        with pytest.raises(DBAPIError, match="documento_firmado_inmutable"):
            db.execute(text("DELETE FROM signed_documents WHERE id = :i"), {"i": doc_id})
        db.rollback()

        # Void and replace, with a reason
        url = f"/api/v1/firmas/{doc_id}/anular"
        assert client.post(url, headers=auth(signer["token"]), json={"motivo": "x"}).status_code == 422
        r = client.post(url, headers=auth(signer["token"]), json={"motivo": "Error en la población de diseño"})
        assert r.status_code == 200, r.text
        voided, replacement = r.json()["anulado"], r.json()["reemplazo"]
        assert voided["estado"] == "anulado" and voided["reemplazado_por"] == replacement["id"]
        assert replacement["estado"] == "pendiente_firma" and replacement["reemplaza_a"] == doc_id
        v = client.get(f"/api/v1/auditoria/verificar/{d['huella_firma']}").json()
        assert v["valido"] is False and v["estado"] == "anulado" and "población" in v["motivo_anulacion"]
        # A voided one is not modified or voided again either
        assert client.post(url, headers=auth(signer["token"]), json={"motivo": "Otra vez"}).status_code == 409
        assert _sign(client, signer["token"], replacement["id"]).status_code == 200

        actions = {
            a
            for (a,) in db.execute(
                text("SELECT action AS accion FROM access_logs WHERE user_id = :u"), {"u": signer["id"]}
            ).fetchall()
        }
        assert {"documento_firmado", "documento_modificacion_rechazada", "documento_anulado"} <= actions
        details = db.execute(
            text("SELECT detail::text AS detalle FROM access_logs WHERE action LIKE 'documento_%' AND user_id = :u"),
            {"u": signer["id"]},
        ).fetchall()
        assert all("PRUEBA-77777" not in (t or "") and ENG_PASSWORD not in (t or "") for (t,) in details)

    def test_altered_pdf_is_detected(self, client, admin_token, pending_opinion, db):
        path = db.execute(
            text("SELECT base_pdf_path AS pdf_base_ruta FROM signed_documents WHERE id = :i"),
            {"i": pending_opinion["doc_id"]},
        ).scalar_one()
        # F11: the PDF lives in the object storage; it is altered there (pending signature: unlocked)
        from api.services import documents
        from api.services.storage import storage

        storage().save(documents.key_for(path), documents.read(path) + b"%alterado")
        r = client.get(f"/api/v1/firmas/{pending_opinion['doc_id']}/pdf", headers=auth(admin_token))
        assert r.status_code == 409

    def test_expired_does_not_sign(self, client, signer, pending_opinion, db):
        _validate(client, signer)
        db.execute(
            text("""
            UPDATE professional_profiles SET certificate_issued_on = DATE '2019-01-01',
                   certificate_expires_on = DATE '2020-01-01' WHERE id = :p
        """),
            {"p": signer["perfil_id"]},
        )
        db.commit()
        r = _sign(client, signer["token"], pending_opinion["doc_id"])
        assert r.status_code == 403 and "vencido" in r.json()["detail"]

    def test_reauthentication_locks_after_five_failures(self, client, signer, pending_opinion):
        from api.core.sessions import redis_client

        redis_client().delete(f"aq:firma:fallos:{signer['id']}")
        _validate(client, signer)
        for _ in range(signature.MAX_REAUTHENTICATION_FAILURES):
            assert _sign(client, signer["token"], pending_opinion["doc_id"], password="mala").status_code == 403
        assert _sign(client, signer["token"], pending_opinion["doc_id"]).status_code == 429
        redis_client().delete(f"aq:firma:fallos:{signer['id']}")


class TestSignableReport:
    def test_report_starts_pending_with_a_signature_block(self, client, admin_token, db, tmp_path, monkeypatch):
        from api.tasks import report_tasks

        monkeypatch.setenv("REPORTES_DIR", str(tmp_path / "rep"))
        monkeypatch.setenv("AUDIT_DIR", str(tmp_path / "aud"))
        r = report_tasks.generate_weekly_pdf.run("cerete")
        doc = signature.reference_items(db, "reporte_regulatorio", r["reporte_id"])
        assert doc and doc["estado"] == "pendiente_firma" and doc["reglas_version"] is None
        from api.services import documents

        text_value = " ".join(_pdf_text(documents.read(doc["pdf_base_ruta"])).split())
        assert "PENDIENTE DE FIRMA" in text_value and "Elaboró" not in text_value
        h = client.get("/api/v1/reportes/historial?red_codigo=cerete", headers=auth(admin_token)).json()["datos"]
        assert any(x["firma"] and x["firma"]["estado"] == "pendiente_firma" for x in h)
