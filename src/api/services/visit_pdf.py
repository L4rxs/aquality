# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Printable sheet of the visit plan (F12), with ReportLab like the opinion.

- Sketch: the network (its stretches) and the numbered points drawn with their WGS84
  coordinates. It uses no external base map (it cannot be drawn on the server without one) and
  makes up no background.
- Table: point, node, coordinates, access, expected pressure and band at the time of the visit
  (or "Sin simulación para esa hora"), instrument and room to write the reading and the time.
- QR to the read-only online link of the plan.
"""

from __future__ import annotations

import io
import math
from datetime import datetime
from typing import Any

from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from api.services.audit.opinion import GREY, LINE_COLOR, _num, _t
from api.services.visits import NO_SIMULATION, TZ, group_reasons

PAGE_SIZE = landscape(A4)
PIPE = colors.HexColor("#7A828B")
BLACK = colors.HexColor("#16181B")


DEMO_NOTICE = "RED DE DEMOSTRACIÓN: no es el modelo del operador; los resultados son ilustrativos."


def _date(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone(TZ).strftime("%d-%m-%Y %H:%M")


# Font size of the table: 8 pt is the smallest comfortable to read in print (F12 check: the "Por qué se mide" column
# was at 6.5 pt).
CELL_SIZE = 8.0
CELL_PADDING = 6.0  # left + right padding, in pt; the table sets it (ReportLab's own is 6 + 6)


MIN_NODE_SIZE = 5.5  # minimum font size of the node's cell if the id does not fit
SHORT_SEGMENT = 2  # a segment of 1-2 characters never starts a line
SEPARATORS = "_-."


def _identifier_chunks(ident: str) -> list[str]:
    """Chunks ending in `_`, `-` or `.`; those of 1-2 characters are joined to the previous one."""
    chunks: list[str] = []
    current = ""
    for c in ident:
        current += c
        if c in SEPARATORS:
            chunks.append(current)
            current = ""
    if current:
        chunks.append(current)
    # F10a step 0 (F9 check): `BQ_EL_PROGRESO_` / `1` broke before the last digit. A short segment (without its
    # separator) goes with the previous one.
    merged: list[str] = []
    for t in chunks:
        if merged and len(t.rstrip(SEPARATORS)) <= SHORT_SEGMENT:
            merged[-1] += t
        else:
            merged.append(t)
    return merged


def split_identifier(ident: str, width_pt: float, source: str = "Helvetica", size: float = CELL_SIZE) -> list[str]:
    """
    Splits a node id into lines that fit in `width_pt` without cutting words.

    ReportLab cuts in half a word wider than the column (`BQ_SANTA_TERES` / `A`). Here it is only
    split after `_`, `-` or `.`, and a segment of 1-2 characters (`_1`, `_12`) is never left alone
    on a line. If a chunk still does not fit, it is left whole: `fit_identifier` then reduces the
    cell's font.
    """
    if stringWidth(ident, source, size) <= width_pt:
        return [ident]
    chunks = _identifier_chunks(ident)
    lines: list[str] = []
    line = ""
    for t in chunks:
        if line and stringWidth(line + t, source, size) > width_pt:
            lines.append(line)
            line = t
        else:
            line += t
    if line:
        lines.append(line)
    return lines


def fit_identifier(
    ident: str, width_pt: float, source: str = "Helvetica", size: float = CELL_SIZE
) -> tuple[list[str], float]:
    """
    Lines of the id and font size at which they all fit in `width_pt`.

    Splits with `split_identifier` at ``size``; if a line does not fit, it lowers that cell's font
    by 0.5 pt at a time down to `MIN_NODE_SIZE` (F10a step 0).
    """
    t = size
    while True:
        lines = split_identifier(ident, width_pt, source, t)
        if all(stringWidth(ln, source, t) <= width_pt for ln in lines) or t <= MIN_NODE_SIZE:
            return lines, t
        t = max(MIN_NODE_SIZE, t - 0.5)


def sketch(lines: list[list[list[float]]], points: list[dict[str, Any]], width: float, height: float) -> Drawing:
    """Network and points in local equirectangular projection (lon·cos(lat), lat)."""
    d = Drawing(width, height)
    d.add(Rect(0, 0, width, height, strokeColor=GREY, strokeWidth=0.6, fillColor=None))
    coords = [c for ln in lines for c in ln] + [[p["lon"], p["lat"]] for p in points if p["lat"] is not None]
    if not coords:
        d.add(
            String(
                width / 2,
                height / 2,
                "Sin geometría de la red para dibujar el croquis",
                textAnchor="middle",
                fontName="Helvetica",
                fontSize=9,
                fillColor=GREY,
            )
        )
        return d
    lat0 = sum(c[1] for c in coords) / len(coords)
    k = math.cos(math.radians(lat0))
    xs = [c[0] * k for c in coords]
    ys = [c[1] for c in coords]
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    margin = 22.0
    scenario = min((width - 2 * margin) / max(xmax - xmin, 1e-9), (height - 2 * margin) / max(ymax - ymin, 1e-9))
    ox = margin + ((width - 2 * margin) - (xmax - xmin) * scenario) / 2
    oy = margin + ((height - 2 * margin) - (ymax - ymin) * scenario) / 2

    def xy(lon: float, lat: float) -> tuple[float, float]:
        return ox + (lon * k - xmin) * scenario, oy + (lat - ymin) * scenario

    for ln in lines:
        pts = [v for c in ln for v in xy(c[0], c[1])]
        if len(pts) >= 4:
            d.add(PolyLine(pts, strokeColor=PIPE, strokeWidth=0.7))
    for p in points:
        if p["lat"] is None:
            continue
        x, y = xy(p["lon"], p["lat"])
        d.add(Circle(x, y, 6.5, fillColor=colors.white, strokeColor=BLACK, strokeWidth=1))
        d.add(
            String(
                x,
                y - 2.8,
                str(p["number"]),
                textAnchor="middle",
                fontName="Helvetica-Bold",
                fontSize=7,
                fillColor=BLACK,
            )
        )
    # North and coordinate extremes (no made-up background)
    d.add(Line(width - 14, height - 30, width - 14, height - 12, strokeColor=BLACK, strokeWidth=1))
    d.add(Line(width - 17, height - 16, width - 14, height - 12, strokeColor=BLACK, strokeWidth=1))
    d.add(Line(width - 11, height - 16, width - 14, height - 12, strokeColor=BLACK, strokeWidth=1))
    d.add(String(width - 14, height - 40, "N", textAnchor="middle", fontName="Helvetica-Bold", fontSize=8))
    lon_min, lon_max = xmin / k, xmax / k
    d.add(String(4, 4, f"{ymin:.5f}, {lon_min:.5f}", fontName="Helvetica", fontSize=6.5, fillColor=GREY))
    d.add(
        String(
            width - 4,
            height - 9,
            f"{ymax:.5f}, {lon_max:.5f}",
            textAnchor="end",
            fontName="Helvetica",
            fontSize=6.5,
            fillColor=GREY,
        )
    )
    return d


def generate_plan_pdf(
    plan: dict[str, Any], lines: list[list[list[float]]], link: dict[str, Any], generated_by: str
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=PAGE_SIZE,
        leftMargin=1.4 * cm,
        rightMargin=1.4 * cm,
        topMargin=1.2 * cm,
        bottomMargin=1.6 * cm,
        title=_t(f"Plan de visita {plan['id']} - {plan['name']}"),
        author="AQUALITY",
    )
    estimate = getSampleStyleSheet()
    h1 = ParagraphStyle(
        "h1", parent=estimate["Title"], fontName="Helvetica-Bold", fontSize=15, alignment=0, spaceAfter=2
    )
    p = ParagraphStyle("p", parent=estimate["Normal"], fontName="Helvetica", fontSize=8.5, leading=11)
    peq = ParagraphStyle("peq", parent=p, fontSize=7, leading=9, textColor=GREY)
    cell = ParagraphStyle("celda", parent=p, fontSize=CELL_SIZE, leading=CELL_SIZE + 1.6)
    el = []
    sim = plan["simulation"]
    el.append(Paragraph(_t(f"Plan de visita de campo: {plan['name']}"), h1))
    el.append(
        Paragraph(
            _t(
                f"Red: {plan['network']['name']} - Visita prevista: {_date(plan['visit_date'])} (hora de Colombia) - "
                f"{len(plan['points'])} puntos - Plan {plan['id']}, generado el "
                f"{datetime.now(TZ).strftime('%d-%m-%Y %H:%M')} por {generated_by}"
            ),
            p,
        )
    )
    if plan["network"].get("is_demo"):
        el.append(Paragraph(_t(DEMO_NOTICE), p))
    if plan.get("notes"):
        el.append(Paragraph(_t(f"Indicaciones: {plan['notes']}"), p))
    if sim["is_current"]:
        sim_note = (
            f"Presión esperada: simulación del modelo activo a las {sim['hour']:02d}:00 (hora del patrón del "
            "modelo) y banda p05-p95 Monte Carlo a esa hora. Es una simulación, no una medición: anote "
            "siempre lo que marque el instrumento."
        )
    else:
        sim_note = f"Presión esperada: {sim['reason'] or NO_SIMULATION}"
    el.append(Paragraph(_t(sim_note), peq))
    el.append(Spacer(1, 6))

    usable_width = PAGE_SIZE[0] - 2.8 * cm
    el.append(sketch(lines, plan["points"], usable_width, 6.4 * cm))
    el.append(
        Paragraph(
            _t("Croquis esquemático: la red y los puntos numerados según sus coordenadas WGS84, sin mapa de fondo."),
            peq,
        )
    )
    el.append(Spacer(1, 6))

    header = ParagraphStyle("cab", parent=cell, fontName="Helvetica-Bold")
    rows = [
        [
            Paragraph(_t(c), header)
            for c in (
                "#",
                "Nodo",
                "Coordenadas (lat, lon)",
                "Acceso",
                "Presión esperada",
                "Banda p05-p95 (mca)",
                "Instrumento",
                "Lectura (mca)",
                "Hora de la lectura",
                "Por qué se mide",
            )
        ]
    ]
    # Width of each column (cm). "Por qué se mide" is the widest: the full text, uncut, at 8 pt, one reason per line.
    # No header is wider than its column (ReportLab would break the word).
    widths = [0.7, 3.4, 2.5, 2.5, 2.0, 1.8, 2.2, 2.0, 1.7, 8.1]
    node_width = widths[1] * cm - CELL_PADDING
    for x in plan["points"]:
        if x["expected_pressure_mwc"] is not None:
            expected = f"{_num(x['expected_pressure_mwc'], 1)} mca"
            band = f"{_num(x['band_min_mwc'], 1)} - {_num(x['band_max_mwc'], 1)}"
        else:
            expected, band = NO_SIMULATION, "-"
        coord = f"{x['lat']:.6f},<br/>{x['lon']:.6f}" if x["lat"] is not None else "Sin ubicación"
        # Reasons already without repeats and consistent with the row's band (services.visits.point_reasons); printed
        # in full. F24d (D-M2b-1): the alerts, grouped by type with their count.
        reason = "<br/>".join(_t(m.get("texto", "")) for m in group_reasons(x["reasons"])) or "Agregado a mano"
        node_lines, node_size = fit_identifier(x["node_id"], node_width)
        node = "<br/>".join(_t(ln) for ln in node_lines)
        node_style = (
            cell
            if node_size == CELL_SIZE
            else ParagraphStyle(f"celda_{node_size}", parent=cell, fontSize=node_size, leading=node_size + 1.6)
        )
        rows.append(
            [
                str(x["number"]),
                Paragraph(node, node_style),
                Paragraph(coord, cell),
                Paragraph(_t(x["access"] or "Sin indicación"), cell),
                Paragraph(_t(expected), cell),
                Paragraph(_t(band), cell),
                Paragraph(_t(x["instrument"]), cell),
                "",
                "",
                Paragraph(reason, cell),
            ]
        )
    # F24d (D-M2b-1): a row taller than the page is split between pages instead of making the PDF fail (LayoutError).
    table = Table(rows, colWidths=[a * cm for a in widths], repeatRows=1, splitInRow=1)
    table.setStyle(
        TableStyle(
            [
                ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", CELL_SIZE),
                ("FONT", (0, 1), (-1, -1), "Helvetica", CELL_SIZE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE_COLOR),
                ("BOX", (7, 1), (8, -1), 0.6, GREY),
                ("INNERGRID", (7, 1), (8, -1), 0.4, GREY),
                # E0e: without these two, a name that fit_identifier() measured as fitting was broken in the middle
                ("LEFTPADDING", (0, 0), (-1, -1), CELL_PADDING / 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), CELL_PADDING / 2),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    el.append(table)
    el.append(Spacer(1, 10))

    qr = QrCodeWidget(link["url"])
    b = qr.getBounds()
    side = 3.4 * cm
    drawing = Drawing(side, side, transform=[side / (b[2] - b[0]), 0, 0, side / (b[3] - b[1]), 0, 0])
    drawing.add(qr)
    text_value = [
        Paragraph("<b>Plan en línea (solo lectura)</b>", p),
        Paragraph(
            _t(
                "Escanee el código con el celular: abre este plan sin instalar nada ni iniciar sesión. "
                "El enlace solo muestra este plan, no da acceso a otras pantallas ni a otros datos."
            ),
            cell,
        ),
        Paragraph(_t(f"Vence el {_date(link['expires_at'])}. La oficina puede revocarlo en cualquier momento."), cell),
        Paragraph(
            _t("Las lecturas se registran en el módulo Campo contra este plan (o las transcribe la oficina)."), cell
        ),
        Paragraph(_t("Responsable de la cuadrilla: ______________________   Firma: ______________"), cell),
    ]
    el.append(
        KeepTogether(
            Table(
                [[text_value, drawing]],
                colWidths=[usable_width - 4 * cm, 4 * cm],
                style=[("BOX", (0, 0), (-1, -1), 0.6, GREY), ("VALIGN", (0, 0), (-1, -1), "TOP")],
            )
        )
    )

    def footer(canvas: Any, d: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GREY)
        demo = " (red de demostración)" if plan["network"].get("is_demo") else ""
        canvas.drawString(
            1.4 * cm, 0.9 * cm, _t(f"AQUALITY - Plan de visita {plan['id']} - {plan['network']['name']}{demo}")
        )
        canvas.drawRightString(PAGE_SIZE[0] - 1.4 * cm, 0.9 * cm, f"Página {d.page}")
        canvas.restoreState()

    doc.build(el, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
