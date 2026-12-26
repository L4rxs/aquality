# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Hoja imprimible del plan de visita (F12), con ReportLab como el dictamen.

- Croquis: la red (tramos de `tuberias`) y los puntos numerados dibujados con
  sus coordenadas WGS84. No usa mapa base externo (no se puede dibujar en el
  servidor sin él) ni inventa un fondo.
- Tabla: punto, nodo, coordenadas, acceso, presión esperada y banda a la hora
  de la visita (o "Sin simulación para esa hora"), instrumento y espacio para
  anotar la lectura y la hora.
- QR al enlace en línea de solo lectura del plan.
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

from api.services.auditoria.dictamen import GRIS, LINEA, _num, _t
from api.services.visitas import SIN_SIMULACION, ZONA, agrupar_motivos

PAGINA = landscape(A4)
TUBO = colors.HexColor("#7A828B")
NEGRO = colors.HexColor("#16181B")


AVISO_DEMOSTRACION = "RED DE DEMOSTRACIÓN: no es el modelo del operador; los resultados son ilustrativos."


def _fecha(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone(ZONA).strftime("%d-%m-%Y %H:%M")


# Tamaño de letra de la tabla: 8 pt es lo mínimo cómodo de leer impreso
# (verificación de F12: la columna "Por qué se mide" iba a 6,5 pt).
TAM_CELDA = 8.0
RELLENO_CELDA = 6.0  # padding izquierdo + derecho de ReportLab (3 + 3 pt)


TAM_MINIMO_NODO = 5.5  # letra mínima de la celda del nodo si el id no cabe
SEGMENTO_CORTO = 2  # un segmento de 1-2 caracteres nunca empieza una línea
SEPARADORES = "_-."


def _trozos_identificador(ident: str) -> list[str]:
    """Trozos que terminan en `_`, `-` o `.`; los de 1-2 caracteres se pegan al anterior."""
    trozos: list[str] = []
    actual = ""
    for c in ident:
        actual += c
        if c in SEPARADORES:
            trozos.append(actual)
            actual = ""
    if actual:
        trozos.append(actual)
    # Paso 0 de F10a (verificación de F9): `BQ_EL_PROGRESO_` / `1` partía antes
    # del último dígito. Un segmento corto (sin su separador) va con el anterior.
    unidos: list[str] = []
    for t in trozos:
        if unidos and len(t.rstrip(SEPARADORES)) <= SEGMENTO_CORTO:
            unidos[-1] += t
        else:
            unidos.append(t)
    return unidos


def partir_identificador(ident: str, ancho_pt: float, fuente: str = "Helvetica", tam: float = TAM_CELDA) -> list[str]:
    """
    Parte un id de nodo en líneas que caben en `ancho_pt` sin cortar palabras.

    ReportLab parte por la mitad una palabra más ancha que la columna
    (`BQ_SANTA_TERES` / `A`). Aquí solo se parte después de `_`, `-` o `.`, y
    nunca deja solo en una línea un segmento de 1-2 caracteres (`_1`, `_12`).
    Si un trozo sigue sin caber, se deja entero: `ajustar_identificador` reduce
    entonces la letra de la celda.
    """
    if stringWidth(ident, fuente, tam) <= ancho_pt:
        return [ident]
    trozos = _trozos_identificador(ident)
    lineas: list[str] = []
    linea = ""
    for t in trozos:
        if linea and stringWidth(linea + t, fuente, tam) > ancho_pt:
            lineas.append(linea)
            linea = t
        else:
            linea += t
    if linea:
        lineas.append(linea)
    return lineas


def ajustar_identificador(
    ident: str, ancho_pt: float, fuente: str = "Helvetica", tam: float = TAM_CELDA
) -> tuple[list[str], float]:
    """
    Líneas del id y tamaño de letra con el que todas caben en `ancho_pt`.

    Parte con `partir_identificador` a `tam`; si alguna línea no cabe, baja la
    letra de esa celda de 0,5 en 0,5 pt hasta `TAM_MINIMO_NODO` (paso 0 de F10a).
    """
    t = tam
    while True:
        lineas = partir_identificador(ident, ancho_pt, fuente, t)
        if all(stringWidth(ln, fuente, t) <= ancho_pt for ln in lineas) or t <= TAM_MINIMO_NODO:
            return lineas, t
        t = max(TAM_MINIMO_NODO, t - 0.5)


def croquis(lineas: list[list[list[float]]], puntos: list[dict[str, Any]], ancho: float, alto: float) -> Drawing:
    """Red y puntos en proyección equirectangular local (lon·cos(lat), lat)."""
    d = Drawing(ancho, alto)
    d.add(Rect(0, 0, ancho, alto, strokeColor=GRIS, strokeWidth=0.6, fillColor=None))
    coords = [c for ln in lineas for c in ln] + [[p["lon"], p["lat"]] for p in puntos if p["lat"] is not None]
    if not coords:
        d.add(
            String(
                ancho / 2,
                alto / 2,
                "Sin geometría de la red para dibujar el croquis",
                textAnchor="middle",
                fontName="Helvetica",
                fontSize=9,
                fillColor=GRIS,
            )
        )
        return d
    lat0 = sum(c[1] for c in coords) / len(coords)
    k = math.cos(math.radians(lat0))
    xs = [c[0] * k for c in coords]
    ys = [c[1] for c in coords]
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    margen = 22.0
    esc = min((ancho - 2 * margen) / max(xmax - xmin, 1e-9), (alto - 2 * margen) / max(ymax - ymin, 1e-9))
    ox = margen + ((ancho - 2 * margen) - (xmax - xmin) * esc) / 2
    oy = margen + ((alto - 2 * margen) - (ymax - ymin) * esc) / 2

    def xy(lon: float, lat: float) -> tuple[float, float]:
        return ox + (lon * k - xmin) * esc, oy + (lat - ymin) * esc

    for ln in lineas:
        pts = [v for c in ln for v in xy(c[0], c[1])]
        if len(pts) >= 4:
            d.add(PolyLine(pts, strokeColor=TUBO, strokeWidth=0.7))
    for p in puntos:
        if p["lat"] is None:
            continue
        x, y = xy(p["lon"], p["lat"])
        d.add(Circle(x, y, 6.5, fillColor=colors.white, strokeColor=NEGRO, strokeWidth=1))
        d.add(
            String(
                x,
                y - 2.8,
                str(p["numero"]),
                textAnchor="middle",
                fontName="Helvetica-Bold",
                fontSize=7,
                fillColor=NEGRO,
            )
        )
    # Norte y extremos de coordenadas (sin fondo inventado)
    d.add(Line(ancho - 14, alto - 30, ancho - 14, alto - 12, strokeColor=NEGRO, strokeWidth=1))
    d.add(Line(ancho - 17, alto - 16, ancho - 14, alto - 12, strokeColor=NEGRO, strokeWidth=1))
    d.add(Line(ancho - 11, alto - 16, ancho - 14, alto - 12, strokeColor=NEGRO, strokeWidth=1))
    d.add(String(ancho - 14, alto - 40, "N", textAnchor="middle", fontName="Helvetica-Bold", fontSize=8))
    lon_min, lon_max = xmin / k, xmax / k
    d.add(String(4, 4, f"{ymin:.5f}, {lon_min:.5f}", fontName="Helvetica", fontSize=6.5, fillColor=GRIS))
    d.add(
        String(
            ancho - 4,
            alto - 9,
            f"{ymax:.5f}, {lon_max:.5f}",
            textAnchor="end",
            fontName="Helvetica",
            fontSize=6.5,
            fillColor=GRIS,
        )
    )
    return d


def generar_pdf_plan(
    plan: dict[str, Any], lineas: list[list[list[float]]], enlace: dict[str, Any], generado_por: str
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=PAGINA,
        leftMargin=1.4 * cm,
        rightMargin=1.4 * cm,
        topMargin=1.2 * cm,
        bottomMargin=1.6 * cm,
        title=_t(f"Plan de visita {plan['id']} - {plan['nombre']}"),
        author="AQUALITY",
    )
    est = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=est["Title"], fontName="Helvetica-Bold", fontSize=15, alignment=0, spaceAfter=2)
    p = ParagraphStyle("p", parent=est["Normal"], fontName="Helvetica", fontSize=8.5, leading=11)
    peq = ParagraphStyle("peq", parent=p, fontSize=7, leading=9, textColor=GRIS)
    celda = ParagraphStyle("celda", parent=p, fontSize=TAM_CELDA, leading=TAM_CELDA + 1.6)
    el = []
    sim = plan["simulacion"]
    el.append(Paragraph(_t(f"Plan de visita de campo: {plan['nombre']}"), h1))
    el.append(
        Paragraph(
            _t(
                f"Red: {plan['red']['nombre']} - Visita prevista: {_fecha(plan['fecha_visita'])} (hora de Colombia) - "
                f"{len(plan['puntos'])} puntos - Plan {plan['id']}, generado el "
                f"{datetime.now(ZONA).strftime('%d-%m-%Y %H:%M')} por {generado_por}"
            ),
            p,
        )
    )
    if plan["red"].get("es_demostracion"):
        el.append(Paragraph(_t(AVISO_DEMOSTRACION), p))
    if plan.get("notas"):
        el.append(Paragraph(_t(f"Indicaciones: {plan['notas']}"), p))
    if sim["vigente"]:
        nota_sim = (
            f"Presión esperada: simulación del modelo activo a las {sim['hora']:02d}:00 (hora del patrón del "
            "modelo) y banda p05-p95 Monte Carlo a esa hora. Es una simulación, no una medición: anote "
            "siempre lo que marque el instrumento."
        )
    else:
        nota_sim = f"Presión esperada: {sim['motivo'] or SIN_SIMULACION}"
    el.append(Paragraph(_t(nota_sim), peq))
    el.append(Spacer(1, 6))

    ancho_util = PAGINA[0] - 2.8 * cm
    el.append(croquis(lineas, plan["puntos"], ancho_util, 6.4 * cm))
    el.append(
        Paragraph(
            _t("Croquis esquemático: la red y los puntos numerados según sus coordenadas WGS84, sin mapa de fondo."),
            peq,
        )
    )
    el.append(Spacer(1, 6))

    cab = ParagraphStyle("cab", parent=celda, fontName="Helvetica-Bold")
    filas = [
        [
            Paragraph(_t(c), cab)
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
    # Ancho de cada columna (cm). La de "Por qué se mide" es la más ancha: el
    # texto completo, sin recortes, a 8 pt, un motivo por línea. Ningún
    # encabezado es más ancho que su columna (ReportLab partiría la palabra).
    anchos = [0.7, 3.4, 2.5, 2.5, 2.0, 1.8, 2.2, 2.0, 1.7, 8.1]
    ancho_nodo = anchos[1] * cm - RELLENO_CELDA
    for x in plan["puntos"]:
        if x["presion_esperada_mca"] is not None:
            esperada = f"{_num(x['presion_esperada_mca'], 1)} mca"
            banda = f"{_num(x['banda_min_mca'], 1)} - {_num(x['banda_max_mca'], 1)}"
        else:
            esperada, banda = SIN_SIMULACION, "-"
        coord = f"{x['lat']:.6f},<br/>{x['lon']:.6f}" if x["lat"] is not None else "Sin ubicación"
        # Motivos ya sin repetidos y coherentes con la banda de la fila
        # (services.visitas.motivos_del_punto); se imprimen completos.
        # F24d (D-M2b-1): las alertas, agrupadas por tipo con su conteo.
        motivo = "<br/>".join(_t(m.get("texto", "")) for m in agrupar_motivos(x["motivos"])) or "Agregado a mano"
        lineas_nodo, tam_nodo = ajustar_identificador(x["nodo_id"], ancho_nodo)
        nodo = "<br/>".join(_t(ln) for ln in lineas_nodo)
        estilo_nodo = (
            celda
            if tam_nodo == TAM_CELDA
            else ParagraphStyle(f"celda_{tam_nodo}", parent=celda, fontSize=tam_nodo, leading=tam_nodo + 1.6)
        )
        filas.append(
            [
                str(x["numero"]),
                Paragraph(nodo, estilo_nodo),
                Paragraph(coord, celda),
                Paragraph(_t(x["acceso"] or "Sin indicación"), celda),
                Paragraph(_t(esperada), celda),
                Paragraph(_t(banda), celda),
                Paragraph(_t(x["instrumento"]), celda),
                "",
                "",
                Paragraph(motivo, celda),
            ]
        )
    # F24d (D-M2b-1): una fila más alta que la página se parte entre páginas en lugar de
    # hacer fallar el PDF (LayoutError).
    tabla = Table(filas, colWidths=[a * cm for a in anchos], repeatRows=1, splitInRow=1)
    tabla.setStyle(
        TableStyle(
            [
                ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", TAM_CELDA),
                ("FONT", (0, 1), (-1, -1), "Helvetica", TAM_CELDA),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINEA),
                ("BOX", (7, 1), (8, -1), 0.6, GRIS),
                ("INNERGRID", (7, 1), (8, -1), 0.4, GRIS),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    el.append(tabla)
    el.append(Spacer(1, 10))

    qr = QrCodeWidget(enlace["url"])
    b = qr.getBounds()
    lado = 3.4 * cm
    dib = Drawing(lado, lado, transform=[lado / (b[2] - b[0]), 0, 0, lado / (b[3] - b[1]), 0, 0])
    dib.add(qr)
    texto = [
        Paragraph("<b>Plan en línea (solo lectura)</b>", p),
        Paragraph(
            _t(
                "Escanee el código con el celular: abre este plan sin instalar nada ni iniciar sesión. "
                "El enlace solo muestra este plan, no da acceso a otras pantallas ni a otros datos."
            ),
            celda,
        ),
        Paragraph(
            _t(f"Vence el {_fecha(enlace['vence_en'])}. La oficina puede revocarlo en cualquier momento."), celda
        ),
        Paragraph(_t("Las lecturas se registran en /campo contra este plan (o las transcribe la oficina)."), celda),
        Paragraph(_t("Responsable de la cuadrilla: ______________________   Firma: ______________"), celda),
    ]
    el.append(
        KeepTogether(
            Table(
                [[texto, dib]],
                colWidths=[ancho_util - 4 * cm, 4 * cm],
                style=[("BOX", (0, 0), (-1, -1), 0.6, GRIS), ("VALIGN", (0, 0), (-1, -1), "TOP")],
            )
        )
    )

    def pie(canvas: Any, d: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GRIS)
        demo = " (red de demostración)" if plan["red"].get("es_demostracion") else ""
        canvas.drawString(
            1.4 * cm, 0.9 * cm, _t(f"AQUALITY - Plan de visita {plan['id']} - {plan['red']['nombre']}{demo}")
        )
        canvas.drawRightString(PAGINA[0] - 1.4 * cm, 0.9 * cm, f"Página {d.page}")
        canvas.restoreState()

    doc.build(el, onFirstPage=pie, onLaterPages=pie)
    return buf.getvalue()
