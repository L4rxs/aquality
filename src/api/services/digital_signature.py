# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""PAdES digital signature interface for the signed PDF (F27; ADR 0014).

Today the platform applies an **electronic signature** (Ley 527 de 1999, Decreto 2364 de
2012): the signer re-authenticates and accepts a statement, the SHA-256 fingerprint includes
the signer, a QR allows public verification and the database keeps it immutable.

The **digital signature** (art. 28 of Ley 527; certificate from a certification body
accredited by ONAC) is prepared but **not implemented**:

- ``DigitalSignatureProvider`` is the contract the accredited body's connector will meet
  (PAdES-B-LT signature of the PDF already drawn, with a time stamp).
- ``FIRMA_DIGITAL_PROVEEDOR`` (environment variable) picks the provider. Empty or
  ``ninguno`` (default): electronic signature, type ``electronica``.
- Any other value requires a provider registered in ``PROVIDERS``; today there is none, so
  the signature is rejected (503) before touching the document instead of silently falling
  back to an electronic signature.

With a provider, ``apply`` returns ``digital_pades`` and the signed PDF is replaced by the
one the body returns (its SHA-256 is computed afterwards).
"""

from __future__ import annotations

import os
from typing import Any, Protocol

from api.core.errors import DomainError

ELECTRONIC_TYPE = "electronica"
DIGITAL_PADES_TYPE = "digital_pades"


class DigitalSignatureProvider(Protocol):
    """Connector of a certification body accredited by ONAC (not implemented)."""

    name: str

    def sign_pdf(self, pdf_path: str, signer: dict[str, Any], reason: str) -> None:
        """Signs ``pdf_path`` in place with PAdES-B-LT (signer's certificate and time stamp).

        ``signer``: name, profession and license number of the validated profile. It must raise an
        exception if the body does not sign; the document then stays pending.
        """
        ...


PROVIDERS: dict[str, DigitalSignatureProvider] = {}


def configured_provider() -> DigitalSignatureProvider | None:
    """The provider in ``FIRMA_DIGITAL_PROVEEDOR``; None for electronic signature. 503 if it does not exist."""
    name = os.getenv("FIRMA_DIGITAL_PROVEEDOR", "").strip().lower()
    if name in ("", "ninguno"):
        return None
    prov = PROVIDERS.get(name)
    if prov is None:
        raise DomainError(
            503,
            "La firma digital PAdES está configurada pero no hay un proveedor acreditado instalado: "
            "no se firmó. Deje vacía FIRMA_DIGITAL_PROVEEDOR para firmar electrónicamente.",
        )
    return prov


def apply(pdf_path: str, signer: dict[str, Any]) -> str:
    """Applies the digital signature to the PDF already drawn if there is a provider; returns the signature type."""
    prov = configured_provider()
    if prov is None:
        return ELECTRONIC_TYPE
    prov.sign_pdf(pdf_path, signer, reason="Dictamen técnico firmado con matrícula profesional")
    return DIGITAL_PADES_TYPE
