# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Bloque de firma de los PDF firmables (dictamen de auditoría y reporte regulatorio; F27).

Un mismo bloque para los dos documentos:

- **pendiente de firma**: recuadro "PENDIENTE DE FIRMA" (el documento no tiene
  validez técnica hasta que lo firme un ingeniero con matrícula vigente);
- **firmado**: nombre, profesión, matrícula, firma escaneada, fecha y hora,
  versión del conjunto de reglas y su aval, huella SHA-256 de la firma y QR de
  verificación pública.

Siempre lleva el texto de responsabilidad y, si el conjunto de reglas no tiene
aval profesional, la marca visible "reglas sin aval profesional".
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


def texto_responsabilidad(etiqueta: str = "dictamen") -> str:
    """Responsabilidad técnica del documento; ``etiqueta`` es "dictamen" o "reporte" (F27b)."""
    return (
        "Los cálculos los realiza Aquality con base en el modelo cargado y las reglas configuradas. "
        f"La responsabilidad técnica del {etiqueta} corresponde al ingeniero que lo firma con su matrícula profesional."
    )


TEXTO_RESPONSABILIDAD = texto_responsabilidad("dictamen")
SIN_AVAL = "REGLAS SIN AVAL PROFESIONAL"

GRIS = colors.HexColor("#4A5159")
ALARMA = colors.HexColor("#C81E1E")
ADVERT = colors.HexColor("#8A5A00")


def _esc(s: Any) -> str:
    s = "" if s is None else str(s)
    for a, b in {"≤": "<=", "≥": ">=", "·": "-", "→": "->", "■": "[X]", "▲": "[!]"}.items():
        s = s.replace(a, b)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _estilos() -> tuple[ParagraphStyle, ParagraphStyle, ParagraphStyle]:
    ss = getSampleStyleSheet()
    p = ParagraphStyle("fp", parent=ss["Normal"], fontName="Helvetica", fontSize=8.5, leading=11)
    peq = ParagraphStyle("fpeq", parent=p, fontSize=7.5, leading=9.5, textColor=GRIS)
    tit = ParagraphStyle("ftit", parent=p, fontName="Helvetica-Bold", fontSize=11, leading=14)
    return p, peq, tit


def qr(url: str, lado: float = 3.0 * cm) -> Drawing:
    w = QrCodeWidget(url)
    b = w.getBounds()
    d = Drawing(lado, lado, transform=[lado / (b[2] - b[0]), 0, 0, lado / (b[3] - b[1]), 0, 0])
    d.add(w)
    return d


def texto_aval(aval: dict[str, Any] | None, reglas_version: str | None) -> str:
    """Una línea con la versión del conjunto de reglas y su aval (o la marca de que no lo tiene)."""
    version = reglas_version or "sin versión"
    if aval and aval.get("avalado"):
        return (
            f"Conjunto de reglas {version}, avalado por {aval.get('nombre')} (matrícula {aval.get('matricula')}) "
            f"el {aval.get('fecha')}."
        )
    return f"Conjunto de reglas {version}: {SIN_AVAL}."


def marca_sin_aval(aval: dict[str, Any] | None) -> list[Flowable]:
    """Recuadro visible al inicio del documento cuando las reglas no tienen aval profesional."""
    if aval and aval.get("avalado"):
        return []
    p, _, _ = _estilos()
    t = Table(
        [
            [
                Paragraph(
                    f"<font color='{ADVERT.hexval()}'><b>[!] {SIN_AVAL}</b></font>: ningún ingeniero validado ha "
                    "avalado la versión del conjunto de reglas con que se calculó este documento.",
                    p,
                )
            ]
        ],
        colWidths=[17 * cm],
    )
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1, ADVERT), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return [Spacer(1, 4), t, Spacer(1, 4)]


def bloque_firma(
    firma: dict[str, Any] | None,
    aval: dict[str, Any] | None,
    reglas_version: str | None,
    etiqueta: str = "dictamen",
) -> list[Flowable]:
    """Bloque final del documento: pendiente de firma, o los datos del firmante con su QR.

    ``reglas_version`` None (reporte regulatorio, que no aplica reglas de auditoría): sin línea de aval.
    """
    p, peq, tit = _estilos()
    out: list[Flowable] = [Spacer(1, 12)]
    if not firma:
        filas = [
            [Paragraph(f"<font color='{ADVERT.hexval()}'>[!] PENDIENTE DE FIRMA</font>", tit)],
            [
                Paragraph(
                    f"Este {etiqueta} no tiene validez técnica hasta que lo firme electrónicamente un ingeniero con "
                    "perfil profesional validado y matrícula vigente (Ley 527 de 1999, Decreto 2364 de 2012).",
                    p,
                )
            ],
            *([[Paragraph(_esc(texto_aval(aval, reglas_version)), p)]] if reglas_version else []),
            [Paragraph(_esc(texto_responsabilidad(etiqueta)), peq)],
        ]
        t = Table(filas, colWidths=[17 * cm])
        t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1, ADVERT), ("TOPPADDING", (0, 0), (-1, -1), 3)]))
        out.append(KeepTogether(t))
        return out

    firmado_en = firma["firmado_en"]
    if isinstance(firmado_en, str):
        firmado_en = datetime.fromisoformat(firmado_en)
    imagen: Flowable = Paragraph("(firma escaneada no disponible)", peq)
    if firma.get("firma_ruta"):
        img = Image(firma["firma_ruta"])
        escala = min(5.0 * cm / img.imageWidth, 1.8 * cm / img.imageHeight)
        img.drawWidth, img.drawHeight = img.imageWidth * escala, img.imageHeight * escala
        imagen = img
    datos = [
        Paragraph("<b>Firmado electrónicamente</b> (Ley 527 de 1999, Decreto 2364 de 2012)", p),
        imagen,
        Paragraph(f"<b>{_esc(firma['nombre'])}</b>", p),
        Paragraph(_esc(f"{firma['profesion']} · Matrícula profesional {firma['matricula']}"), p),
        Paragraph(
            _esc(f"Fecha y hora de la firma: {fmt_colombia(firmado_en, '%Y-%m-%d %H:%M:%S')} (hora de Colombia)"), p
        ),
        *([Paragraph(_esc(texto_aval(aval, reglas_version)), p)] if reglas_version else []),
        Paragraph(_esc(f"Huella SHA-256 de la firma: {firma['huella_firma']}"), peq),
        Paragraph(_esc("Verifique escaneando el código o en: " + firma["url_verificacion"]), peq),
    ]
    t = Table([[datos, qr(firma["url_verificacion"])]], colWidths=[13.6 * cm, 3.4 * cm])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, GRIS), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    out.append(KeepTogether(t))
    out.append(Spacer(1, 4))
    out.append(Paragraph(_esc("Declaración aceptada por el firmante: " + firma["declaracion"]), peq))
    out.append(Paragraph(_esc(texto_responsabilidad(etiqueta)), peq))
    return out
