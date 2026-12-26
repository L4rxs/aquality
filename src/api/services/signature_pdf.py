# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Signature block of the signable PDFs (audit opinion and regulatory report; F27).

One block for both documents:

- **pending signature**: box "PENDIENTE DE FIRMA" (the document has no technical validity
  until an engineer with a current license signs it);
- **signed**: name, profession, license number, scanned signature, date and time, version of
  the rule set and its endorsement, SHA-256 fingerprint of the signature and QR for the public
  verification.

It always carries the responsibility text and, if the rule set has no professional
endorsement, the visible mark "reglas sin aval profesional".
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Flowable, Image, KeepTogether, Paragraph, Spacer, Table, TableStyle

from api.core.local_time import fmt_colombia


def responsibility_text(tag: str = "dictamen") -> str:
    """Technical responsibility for the document; the label is "dictamen" or "reporte" (F27b)."""
    return (
        "Los cálculos los realiza Aquality con base en el modelo cargado y las reglas configuradas. "
        f"La responsabilidad técnica del {tag} corresponde al ingeniero que lo firma con su matrícula profesional."
    )


RESPONSIBILITY_TEXT = responsibility_text("dictamen")
NO_ENDORSEMENT = "REGLAS SIN AVAL PROFESIONAL"

GREY = colors.HexColor("#4A5159")
ALARM_COLOR = colors.HexColor("#C81E1E")
WARN_COLOR = colors.HexColor("#8A5A00")


def _escape(s: Any) -> str:
    s = "" if s is None else str(s)
    for a, b in {"≤": "<=", "≥": ">=", "·": "-", "→": "->", "■": "[X]", "▲": "[!]"}.items():
        s = s.replace(a, b)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _styles() -> tuple[ParagraphStyle, ParagraphStyle, ParagraphStyle]:
    ss = getSampleStyleSheet()
    p = ParagraphStyle("fp", parent=ss["Normal"], fontName="Helvetica", fontSize=8.5, leading=11)
    peq = ParagraphStyle("fpeq", parent=p, fontSize=7.5, leading=9.5, textColor=GREY)
    tit = ParagraphStyle("ftit", parent=p, fontName="Helvetica-Bold", fontSize=11, leading=14)
    return p, peq, tit


def qr(url: str, side: float = 3.0 * cm) -> Drawing:
    w = QrCodeWidget(url)
    b = w.getBounds()
    d = Drawing(side, side, transform=[side / (b[2] - b[0]), 0, 0, side / (b[3] - b[1]), 0, 0])
    d.add(w)
    return d


def endorsement_text(endorsement: dict[str, Any] | None, rules_version: str | None) -> str:
    """One line with the version of the rule set and its endorsement (or the mark that it has none)."""
    version = rules_version or "sin versión"
    if endorsement and endorsement.get("avalado"):
        return (
            f"Conjunto de reglas {version}, avalado por {endorsement.get('nombre')} (matrícula {endorsement.get('matricula')}) "
            f"el {endorsement.get('fecha')}."
        )
    return f"Conjunto de reglas {version}: {NO_ENDORSEMENT}."


def no_endorsement_mark(endorsement: dict[str, Any] | None) -> list[Flowable]:
    """Visible box at the start of the document when the rules have no professional endorsement."""
    if endorsement and endorsement.get("avalado"):
        return []
    p, _, _ = _styles()
    t = Table(
        [
            [
                Paragraph(
                    f"<font color='{WARN_COLOR.hexval()}'><b>[!] {NO_ENDORSEMENT}</b></font>: ningún ingeniero validado ha "
                    "avalado la versión del conjunto de reglas con que se calculó este documento.",
                    p,
                )
            ]
        ],
        colWidths=[17 * cm],
    )
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1, WARN_COLOR), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return [Spacer(1, 4), t, Spacer(1, 4)]


def signature_block(
    signature: dict[str, Any] | None,
    endorsement: dict[str, Any] | None,
    rules_version: str | None,
    tag: str = "dictamen",
) -> list[Flowable]:
    """Final block of the document: pending signature, or the signer's data with its QR.

    ``rules_version`` None (regulatory report, which applies no audit rules): no endorsement line.
    """
    p, peq, tit = _styles()
    out: list[Flowable] = [Spacer(1, 12)]
    if not signature:
        rows = [
            [Paragraph(f"<font color='{WARN_COLOR.hexval()}'>[!] PENDIENTE DE FIRMA</font>", tit)],
            [
                Paragraph(
                    f"Este {tag} no tiene validez técnica hasta que lo firme electrónicamente un ingeniero con "
                    "perfil profesional validado y matrícula vigente (Ley 527 de 1999, Decreto 2364 de 2012).",
                    p,
                )
            ],
            *([[Paragraph(_escape(endorsement_text(endorsement, rules_version)), p)]] if rules_version else []),
            [Paragraph(_escape(responsibility_text(tag)), peq)],
        ]
        t = Table(rows, colWidths=[17 * cm])
        t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1, WARN_COLOR), ("TOPPADDING", (0, 0), (-1, -1), 3)]))
        out.append(KeepTogether(t))
        return out

    signed_at = signature["firmado_en"]
    if isinstance(signed_at, str):
        signed_at = datetime.fromisoformat(signed_at)
    image: Flowable = Paragraph("(firma escaneada no disponible)", peq)
    if signature.get("firma_ruta"):
        img = Image(signature["firma_ruta"])
        scale = min(5.0 * cm / img.imageWidth, 1.8 * cm / img.imageHeight)
        img.drawWidth, img.drawHeight = img.imageWidth * scale, img.imageHeight * scale
        image = img
    data = [
        Paragraph("<b>Firmado electrónicamente</b> (Ley 527 de 1999, Decreto 2364 de 2012)", p),
        image,
        Paragraph(f"<b>{_escape(signature['nombre'])}</b>", p),
        Paragraph(_escape(f"{signature['profesion']} · Matrícula profesional {signature['matricula']}"), p),
        Paragraph(
            _escape(f"Fecha y hora de la firma: {fmt_colombia(signed_at, '%Y-%m-%d %H:%M:%S')} (hora de Colombia)"), p
        ),
        *([Paragraph(_escape(endorsement_text(endorsement, rules_version)), p)] if rules_version else []),
        Paragraph(_escape(f"Huella SHA-256 de la firma: {signature['huella_firma']}"), peq),
        Paragraph(_escape("Verifique escaneando el código o en: " + signature["url_verificacion"]), peq),
    ]
    t = Table([[data, qr(signature["url_verificacion"])]], colWidths=[13.6 * cm, 3.4 * cm])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, GREY), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    out.append(KeepTogether(t))
    out.append(Spacer(1, 4))
    out.append(Paragraph(_escape("Declaración aceptada por el firmante: " + signature["declaracion"]), peq))
    out.append(Paragraph(_escape(responsibility_text(tag)), peq))
    return out
