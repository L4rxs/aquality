# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F27 · aval profesional del conjunto de reglas e interfaz PAdES.

- sin aval, el dictamen dice "REGLAS SIN AVAL PROFESIONAL";
- solo un ingeniero con perfil validado avala, con declaración y contraseña;
- el aval es de una versión: cambiar una regla lo pierde; el aval es inmutable;
- con aval, el dictamen nombra a quien avaló y su matrícula;
- la firma digital PAdES está preparada pero sin proveedor: pedirla rechaza la firma (503).

Datos claramente ficticios.
"""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.services import digital_signature
from tests.f27_firma_util import CLAVE_ING, auth, texto_pdf
from tests.test_auditoria import _auditar, _regla, auditoria_aislada  # noqa: F401
from tests.test_f27_firma import _firmar, _validar, dictamen_pendiente, firmante  # noqa: F401

AVAL = "/api/v1/firmas/reglas/aval"


@pytest.fixture
def sin_avales(db):
    """Los avales son inmutables: la prueba los limpia desactivando el disparador solo para borrar.

    Primero borra sus revocaciones (también inmutables, F27b): una E2E de aval corrida
    antes sobre la misma base deja avales revocados que, si no, no se pueden borrar.
    """

    def limpiar() -> None:
        db.rollback()
        db.execute(text("ALTER TABLE endorsement_revocations DISABLE TRIGGER tr_endorsement_revocations_immutable"))
        db.execute(text("DELETE FROM endorsement_revocations"))
        db.execute(text("ALTER TABLE endorsement_revocations ENABLE TRIGGER tr_endorsement_revocations_immutable"))
        db.execute(text("ALTER TABLE rule_endorsements DISABLE TRIGGER tr_rule_endorsements_immutable"))
        db.execute(text("DELETE FROM rule_endorsements"))
        db.execute(text("ALTER TABLE rule_endorsements ENABLE TRIGGER tr_rule_endorsements_immutable"))
        db.commit()

    limpiar()
    yield
    limpiar()


def _avalar(client, tok: str, version: str, password: str = CLAVE_ING, acepta: bool = True) -> Any:
    return client.post(
        AVAL, headers=auth(tok), json={"reglas_version": version, "password": password, "acepta_declaracion": acepta}
    )


class TestAvalDeReglas:
    def test_estado_sin_aval(self, client, admin_token, sin_avales):
        r = client.get(AVAL, headers=auth(admin_token))
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["reglas_version"].startswith("R-")
        assert d["aval"]["avalado"] is False
        assert "Declaro que revisé" in d["declaracion"]

    def test_perfil_no_validado_declaracion_contrasena_y_version(self, client, firmante, sin_avales, db):  # noqa: F811
        v = client.get(AVAL, headers=auth(firmante["token"])).json()["reglas_version"]
        assert _avalar(client, firmante["token"], v).status_code == 403  # perfil pendiente de validación
        _validar(client, firmante)
        assert _avalar(client, firmante["token"], v, acepta=False).status_code == 422
        r = _avalar(client, firmante["token"], v, password="otra-clave-ficticia")
        assert r.status_code == 403 and "Contraseña incorrecta" in r.json()["detail"]
        assert _avalar(client, firmante["token"], "R-000000000000").status_code == 409  # versión vieja
        exito = db.execute(
            text("SELECT succeeded AS exito FROM access_logs WHERE action = 'reglas_avaladas' ORDER BY id DESC LIMIT 1")
        ).scalar()
        assert exito is False
        assert db.execute(text("SELECT COUNT(*) FROM rule_endorsements")).scalar() == 0

    def test_aval_dictamen_inmutable_y_cambio_de_regla(
        self,
        client,
        admin_token,
        firmante,  # noqa: F811
        sin_avales,
        dictamen_pendiente,  # noqa: F811
        db,
    ):
        # El dictamen calculado antes del aval sigue diciendo que no lo tenía.
        pdf = client.get(f"/api/v1/firmas/{dictamen_pendiente['doc_id']}/pdf", headers=auth(admin_token))
        assert "REGLAS SIN AVAL PROFESIONAL" in texto_pdf(pdf.content)

        _validar(client, firmante)
        v = client.get(AVAL, headers=auth(firmante["token"])).json()["reglas_version"]
        r = _avalar(client, firmante["token"], v)
        assert r.status_code == 200, r.text
        aval = r.json()["aval"]
        assert aval["avalado"] is True and aval["matricula"] == "PRUEBA-77777-FICT"
        assert _avalar(client, firmante["token"], v).status_code == 409  # ya la avaló
        acciones = [
            a
            for (a,) in db.execute(
                text("SELECT action AS accion FROM access_logs WHERE user_id = :u AND succeeded"), {"u": firmante["id"]}
            )
        ]
        assert "reglas_avaladas" in acciones

        # Un dictamen nuevo con la misma versión nombra el aval y no lleva la marca.
        res = _auditar(client, admin_token, dictamen_pendiente["pid"])
        assert res["firma"]["reglas_version"] == v
        pdf = client.get(f"/api/v1/firmas/{res['firma']['documento_id']}/pdf", headers=auth(admin_token))
        texto = texto_pdf(pdf.content)
        assert "REGLAS SIN AVAL PROFESIONAL" not in texto
        assert "avalado por" in texto and "PRUEBA-77777-FICT" in texto

        # Firmado, el aval queda dentro de lo firmado.
        f = _firmar(client, firmante["token"], res["firma"]["documento_id"])
        assert f.status_code == 200, f.text
        assert f.json()["aval_reglas"]["avalado"] is True

        # El aval es inmutable en la base.
        for sql in ("UPDATE rule_endorsements SET statement = 'x'", "DELETE FROM rule_endorsements"):
            with pytest.raises(DBAPIError, match="aval_inmutable"):
                db.execute(text(sql))
            db.rollback()

        # Cambiar una regla cambia la versión: el aval no se arrastra.
        _regla(client, admin_token, "P_MIN_DIN_HASTA_12500", valor_min=10.5, estado_confirmacion="confirmado")
        d = client.get(AVAL, headers=auth(admin_token)).json()
        assert d["reglas_version"] != v and d["aval"]["avalado"] is False
        assert [h["vigente"] for h in d["historial"]] == [False]


class TestInterfazPades:
    def test_por_defecto_firma_electronica(self, monkeypatch):
        monkeypatch.delenv("FIRMA_DIGITAL_PROVEEDOR", raising=False)
        assert digital_signature.configured_provider() is None
        assert digital_signature.apply("/no/importa.pdf", {}) == "electronica"
        monkeypatch.setenv("FIRMA_DIGITAL_PROVEEDOR", "ninguno")
        assert digital_signature.apply("/no/importa.pdf", {}) == "electronica"

    def test_proveedor_registrado_firma_pades(self, monkeypatch, tmp_path):
        llamadas: list[tuple[str, str]] = []

        class Ficticio:
            name = "ficticio"

            def sign_pdf(self, pdf_path: str, signer: dict[str, Any], reason: str) -> None:
                llamadas.append((pdf_path, signer["matricula"]))

        monkeypatch.setitem(digital_signature.PROVIDERS, "ficticio", Ficticio())
        monkeypatch.setenv("FIRMA_DIGITAL_PROVEEDOR", "ficticio")
        assert digital_signature.apply(str(tmp_path / "x.pdf"), {"matricula": "PRUEBA-1-FICT"}) == "digital_pades"
        assert llamadas == [(str(tmp_path / "x.pdf"), "PRUEBA-1-FICT")]

    def test_pades_sin_proveedor_no_firma(self, client, firmante, dictamen_pendiente, monkeypatch, db):  # noqa: F811
        _validar(client, firmante)
        monkeypatch.setenv("FIRMA_DIGITAL_PROVEEDOR", "entidad-no-instalada")
        r = _firmar(client, firmante["token"], dictamen_pendiente["doc_id"])
        assert r.status_code == 503, r.text
        estado = db.execute(
            text("SELECT status AS estado FROM signed_documents WHERE id = :i"), {"i": dictamen_pendiente["doc_id"]}
        ).scalar()
        assert estado == "pendiente_firma"
