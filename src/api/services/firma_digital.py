# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Interfaz de firma digital PAdES del PDF firmado (F27; ADR 0014).

Hoy la plataforma aplica **firma electrónica** (Ley 527 de 1999, Decreto 2364 de
2012): reautenticación del firmante, declaración aceptada, huella SHA-256 que
incluye al firmante, QR de verificación pública e inmutabilidad en la base.

La **firma digital** (art. 28 de la Ley 527; certificado de una entidad de
certificación acreditada por el ONAC) queda preparada pero **no implementada**:

- ``ProveedorFirmaDigital`` es el contrato que cumplirá el conector de la entidad
  acreditada (firma PAdES-B-LT del PDF ya dibujado, con sello de tiempo).
- ``FIRMA_DIGITAL_PROVEEDOR`` (variable de entorno) elige el proveedor. Vacía o
  ``ninguno`` (por defecto): firma electrónica, tipo ``electronica``.
- Cualquier otro valor exige un proveedor registrado en ``PROVEEDORES``; hoy no
  hay ninguno, así que la firma se rechaza (503) antes de tocar el documento en
  vez de caer en silencio a firma electrónica.

Con proveedor, ``aplicar`` devuelve ``digital_pades`` y el PDF firmado queda
reemplazado por el que devuelve la entidad (su SHA-256 se calcula después).
"""

from __future__ import annotations

import os
from typing import Any, Protocol

from api.core.errores import ErrorDeDominio

TIPO_ELECTRONICA = "electronica"
TIPO_DIGITAL_PADES = "digital_pades"


class ProveedorFirmaDigital(Protocol):
    """Conector de una entidad de certificación acreditada por el ONAC (sin implementación)."""

    nombre: str

    def firmar_pdf(self, ruta_pdf: str, firmante: dict[str, Any], razon: str) -> None:
        """Firma en sitio ``ruta_pdf`` con PAdES-B-LT (certificado del firmante y sello de tiempo).

        ``firmante``: nombre, profesión y matrícula del perfil validado. Debe lanzar una
        excepción si la entidad no firma; el documento sigue entonces pendiente.
        """
        ...


PROVEEDORES: dict[str, ProveedorFirmaDigital] = {}


def proveedor_configurado() -> ProveedorFirmaDigital | None:
    """El proveedor de ``FIRMA_DIGITAL_PROVEEDOR``; None para firma electrónica. 503 si no existe."""
    nombre = os.getenv("FIRMA_DIGITAL_PROVEEDOR", "").strip().lower()
    if nombre in ("", "ninguno"):
        return None
    prov = PROVEEDORES.get(nombre)
    if prov is None:
        raise ErrorDeDominio(
            503,
            "La firma digital PAdES está configurada pero no hay un proveedor acreditado instalado: "
            "no se firmó. Deje vacía FIRMA_DIGITAL_PROVEEDOR para firmar electrónicamente.",
        )
    return prov


def aplicar(ruta_pdf: str, firmante: dict[str, Any]) -> str:
    """Aplica la firma digital al PDF ya dibujado si hay proveedor; devuelve el tipo de firma."""
    prov = proveedor_configurado()
    if prov is None:
        return TIPO_ELECTRONICA
    prov.firmar_pdf(ruta_pdf, firmante, razon="Dictamen técnico firmado con matrícula profesional")
    return TIPO_DIGITAL_PADES
