# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Technical audit opinion in PDF (ReportLab) — week 3.

Integrity:
- `fingerprint_sha256`: SHA-256 of the opinion's canonical content (project, audited file,
  applied rules, scenarios, findings and verdict). It is printed in the PDF and its QR;
  GET /api/v1/audits/verify/{fingerprint} returns the verdict and the PDF's SHA-256.
- The SHA-256 of the PDF FILE cannot go inside the PDF itself: it is computed after
  generating it and stored in audit_runs.pdf_sha256.
"""

from __future__ import annotations

import hashlib
from datetime import datetime

from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from api.core.local_time import fmt_colombia
from api.services.demo_networks import DEMO_NOTICE
from api.services.signature_pdf import no_endorsement_mark, signature_block

VERDICT_TEXT = {
    "APROBADO": "APROBADO",
    "APROBADO_CON_OBSERVACIONES": "APROBADO CON OBSERVACIONES",
    "RECHAZADO": "RECHAZADO",
}
SCENARIO_TEXT = {
    "estatico": "Estático / demanda mínima",
    "qmh": "Hora de máximo consumo (QMH)",
    "eps72": "Simulación extendida 72 h",
    "incendio": "Prueba de incendio",
    "empalme": "Impacto de empalme",
    "topologia": "Saneamiento topológico",
    "diseno": "Criterios de diseño",
    "diseno_declarado": "Valores de diseño declarados",
    "lavado": "Capacidad de lavado (art. 92A)",
}
# Helvetica (WinAnsi) lacks these glyphs: they are normalized so no empty boxes are printed.
_REPLACEMENTS = {
    "≤": "<=",
    "≥": ">=",
    "Δ": "Delta ",
    "↔": "<->",
    "→": "->",
    "■": "[X]",
    "▲": "[!]",
    "−": "-",
    "·": "-",
    "±": "+/-",
}

GREY = colors.HexColor("#4A5159")
LINE_COLOR = colors.HexColor("#C9CDD2")
ALARM_COLOR = colors.HexColor("#C81E1E")
WARN_COLOR = colors.HexColor("#8A5A00")


SOURCE_TYPE_TEXT = {
    "normativa": "Normativa",
    "criterio_tecnico": "Criterio técnico",
    "criterio_operativo": "Criterio operativo",
}


def _t(s) -> str:
    s = "" if s is None else str(s)
    for a, b in _REPLACEMENTS.items():
        s = s.replace(a, b)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _num(v, d=2) -> str:
    if v is None:
        return "-"
    return f"{float(v):,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(65536), b""):
            h.update(b)
    return h.hexdigest()


def _tolerance_text(scenario: dict) -> str:
    """Tolerance bands by area (arts. 61 and 62) in one line for the opinion."""
    tol = (scenario.get("tolerancia") or {}).get("bandas")
    if not tol:
        return ""
    parts = [
        f"{b['fraccion'] * 100:.1f} % del área más allá de {b['limite']:.0f} mca (máx. {b['fraccion_max'] * 100:.0f} %)"
        for b in tol
    ]
    return ". Tolerancia por área: " + "; ".join(parts)


CATEGORY_TEXT = {
    "despreciable": "despreciable",
    "menor": "menor",
    "requiere_revision": "requiere revisión",
    "significativa": "significativa",
}


def _new_area(b: dict) -> float:
    """Area the project takes below the limit (>= in A, < in B) (F24d, D-M2b-3).

    ``fraccion_llevada`` is in every F24c result; before F24d, ``aumento_por_proyecto`` was the
    net difference and is no use for this.
    """
    return float(b.get("fraccion_llevada") or 0.0)


def _net_variation(b: dict) -> float:
    """Net difference of the percentages of area below the limit, with and without the project."""
    return float(b["fraccion_con_proyecto"]) - float(b["fraccion_sin_proyecto"])


def impact_groups(imp: dict) -> tuple[list[tuple[float, list[dict]]], list[dict]]:
    """Limit crossings grouped by limit (from the absolute to the highest) and the rest by drop (F24d).

    Computed from each user's ``cruza`` column, so it also works for F24c results. A user who
    crosses two limits appears in both groups.
    """
    users = imp.get("usuarios") or []
    limits = sorted({float(c) for u in users for c in u.get("cruza") or []} | set(imp.get("limites_mca") or []))
    groups = []
    for limit in limits:
        rows = [u for u in users if limit in [float(c) for c in u.get("cruza") or []]]
        if rows:
            groups.append((limit, sorted(rows, key=lambda u: (u["variacion_m"], u["nudo"]))))
    rest = sorted((u for u in users if not u.get("cruza")), key=lambda u: (u["variacion_m"], u["nudo"]))
    return groups, rest


REST_IN_OPINION = 60


def _impact_text(imp: dict | None) -> str:
    """Summary of the incremental impact on existing users (F24c) in one line."""
    if not imp:
        return ""
    c = imp.get("conteo_por_clase") or {}
    bands = "; ".join(
        f"bajo {b['limite']:.0f} mca {b['fraccion_sin_proyecto'] * 100:.2f} % -> {b['fraccion_con_proyecto'] * 100:.2f} %"
        f" del área (área nueva por el proyecto {_new_area(b) * 100:.3f} %, {b.get('llevados_por_proyecto', 0)}"
        f" usuarios; variación neta {_net_variation(b) * 100:+.2f} %)"
        for b in imp.get("bandas") or []
    )
    d = imp.get("deficit_preexistente") or {}
    return (
        f". Impacto incremental (A sin proyecto, B con él, hora de máxima demanda): caídas despreciables "
        f"{c.get('despreciable', 0)}, menores {c.get('menor', 0)}, que requieren revisión "
        f"{c.get('requiere_revision', 0)} y significativas {c.get('significativa', 0)}; {imp.get('rechazan', 0)} "
        f"usuarios llevados bajo el límite absoluto de {imp.get('limite_absoluto_mca', 0):.0f} mca con caída "
        f">= {imp['umbrales_caida_m']['requiere_revision']:.2f} m. Área por banda: {bands}. Déficit preexistente "
        f"(de la red existente, no del proyecto): {d.get('usuarios', 0)} usuarios, "
        f"{d.get('fraccion_area', 0) * 100:.2f} % del área"
    )


def _impact_table(imp: dict | None, cell: ParagraphStyle, peq: ParagraphStyle) -> list:
    """Existing users affected, with A, B, change, class and the complementary indicators.

    F24d (D-M2b-3, ADR 0017): first, complete and grouped by limit, those who cross a limit,
    even if their drop is negligible; then the rest by drop, with a stated cap (the full list
    is in the platform).
    """
    if not imp or not imp.get("usuarios"):
        return []
    groups, rest = impact_groups(imp)
    header = ["Usuario", "A (mca)", "B (mca)", "Variación", "Clase / cruza", "Media A/B", "Mínimo A/B", "Resultado"]
    widths = [3 * cm, 1.5 * cm, 1.5 * cm, 2.2 * cm, 2.6 * cm, 2.1 * cm, 2.1 * cm, 2 * cm]

    def row(u: dict) -> list:
        pct = f" ({_num(u.get('variacion_pct'))} %)" if u.get("variacion_pct") is not None else ""
        crosses = ", ".join(f"{c:.0f}" for c in u.get("cruza") or [])
        return [
            Paragraph(_t(u["nudo"] + (" (déficit previo)" if u.get("deficit_previo") else "")), cell),
            _num(u["presion_a"]),
            _num(u["presion_b"]),
            Paragraph(_t(f"{_num(u['variacion_m'])} m{pct}"), cell),
            Paragraph(_t(CATEGORY_TEXT.get(u["clase"], u["clase"]) + (f"; cruza {crosses}" if crosses else "")), cell),
            Paragraph(_t(f"{_num(u.get('media_a'))} / {_num(u.get('media_b'))}"), cell),
            Paragraph(_t(f"{_num(u.get('minimo_a'))} / {_num(u.get('minimo_b'))}"), cell),
            Paragraph(_t("Requiere corrección" if u["resultado"] == "rechaza" else "Revisión técnica"), cell),
        ]

    out: list = [
        Spacer(1, 6),
        Paragraph(
            _t(
                "Impacto incremental sobre usuarios existentes (criterio técnico del ingeniero civil revisor): presión "
                "en la hora de máxima demanda sin el proyecto (A) y con él (B). Primero, completos, los usuarios que "
                "cruzan un límite del art. 61, sea cual sea su caída; después, el resto por caída. La media diaria y el "
                "mínimo del periodo simulado son indicadores complementarios: no deciden el veredicto."
            ),
            peq,
        ),
    ]
    for limit, rows in groups:
        out += [
            Spacer(1, 4),
            Paragraph("<b>" + _t(f"Cruzan {limit:.0f} mca: {len(rows)} usuarios") + "</b> (todos)", peq),
            _table([header] + [row(u) for u in rows], widths),
        ]
    if rest:
        shown_items = rest[:REST_IN_OPINION]
        out += [
            Spacer(1, 4),
            Paragraph(
                "<b>" + _t(f"Resto de usuarios con una caída que requiere revisión: {len(rest)}") + "</b>, por caída",
                peq,
            ),
            _table([header] + [row(u) for u in shown_items], widths),
        ]
        if len(rest) > len(shown_items):
            out.append(
                Paragraph(
                    _t(
                        f"Se muestran los {len(shown_items)} de mayor caída de esos {len(rest)}; el listado completo "
                        "está en la plataforma (/audits). Los cruces de límite de arriba están completos."
                    ),
                    peq,
                )
            )
    return out


def _table(data: list[list], widths, header=True, styles=None) -> Table:
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    st = [
        ("FONT", (0, 0), (-1, -1), "Helvetica", 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE_COLOR),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
    ]
    if header:
        st += [
            ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8),
            ("TEXTCOLOR", (0, 0), (-1, 0), GREY),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, GREY),
        ]
    t.setStyle(TableStyle(st + (styles or [])))
    return t


def generate_pdf(pdf_path: str, data: dict) -> None:
    """
    data: {proyecto, run, reglas (snapshot list), resultado (rules_engine.audit), huella,
    verification URL, red_existente (name or None)} and, since F27, the rules version, the
    endorsement of the rule set and the signature (None = pending).
    """
    ss = getSampleStyleSheet()
    p = ParagraphStyle("p", parent=ss["Normal"], fontName="Helvetica", fontSize=9, leading=12)
    peq = ParagraphStyle("peq", parent=p, fontSize=7.5, leading=10, textColor=GREY)
    h1 = ParagraphStyle("h1", parent=p, fontName="Helvetica-Bold", fontSize=15, leading=19)
    h2 = ParagraphStyle(
        "h2", parent=p, fontName="Helvetica-Bold", fontSize=11, leading=15, spaceBefore=10, spaceAfter=4
    )
    cell = ParagraphStyle("c", parent=p, fontSize=8, leading=10)

    pr, run, res = data["proyecto"], data["run"], data["resultado"]
    view = res["veredicto"]
    verdict_color = (
        ALARM_COLOR if view == "RECHAZADO" else (WARN_COLOR if view == "APROBADO_CON_OBSERVACIONES" else colors.black)
    )
    generated = data.get("generado")
    gen = (
        fmt_colombia(datetime.fromisoformat(generated) if generated else None, "%Y-%m-%d %H:%M") + " (hora de Colombia)"
    )

    doc = SimpleDocTemplate(
        pdf_path,
        pagesize=letter,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title=f"Dictamen técnico - {pr['nombre']}",
        author="AQUALITY",
    )
    el = []

    # 1. Encabezado institucional
    el.append(Paragraph("AQUALITY · Gemelo digital hidráulico", peq))
    el.append(Paragraph("Dictamen Técnico de Auditoría e Interventoría Hidráulica", h1))
    el.append(Paragraph(_t(f"Auditoría {run.get('id_visible') or run['id']} · Generado {gen}"), peq))
    if data.get("red_existente_demostracion"):
        el.append(Spacer(1, 4))
        el.append(Paragraph(f"<b>{_t(DEMO_NOTICE)}</b>", p))
    el.append(Spacer(1, 8))
    el.append(
        _table(
            [
                [
                    Paragraph("<b>Veredicto global</b>", p),
                    Paragraph(
                        f"<font color='{verdict_color.hexval()}'><b>{VERDICT_TEXT[view]}</b></font>",
                        ParagraphStyle("v", parent=p, fontSize=14, leading=18),
                    ),
                ]
            ],
            [5 * cm, 12 * cm],
            header=False,
            styles=[("BOX", (0, 0), (-1, -1), 1, verdict_color)],
        )
    )
    exc = res.get("excepcion")
    if exc:
        # F24c: the justified exception keeps the original automatic verdict
        el.append(Spacer(1, 4))
        el.append(
            _table(
                [
                    [
                        Paragraph("<b>Veredicto automático</b>", p),
                        Paragraph(_t(VERDICT_TEXT.get(exc["veredicto_automatico"], exc["veredicto_automatico"])), p),
                    ],
                    [
                        Paragraph("<b>Excepción justificada</b>", p),
                        Paragraph(
                            _t(
                                f"Emitida por {exc['nombre']} ({exc['profesion']}, matrícula {exc['matricula']}) el "
                                f"{exc['emitida_en'][:16].replace('T', ' ')} UTC. Usuarios existentes: "
                                f"{', '.join(exc.get('usuarios_existentes') or []) or '-'}."
                            ),
                            cell,
                        ),
                    ],
                    [Paragraph("<b>Justificación técnica</b>", p), Paragraph(_t(exc["justificacion"]), cell)],
                    [Paragraph("<b>Medidas de mitigación</b>", p), Paragraph(_t(exc["mitigacion"]), cell)],
                ],
                [5 * cm, 12 * cm],
                header=False,
                styles=[("BOX", (0, 0), (-1, -1), 0.8, WARN_COLOR)],
            )
        )
    revision = sorted(
        {
            h["elemento_id"]
            for h in res["hallazgos"]
            if h["escenario"] == "empalme" and h["elemento_tipo"] == "red_existente" and h["severidad"] == "advertencia"
        }
    )
    if revision and view != "RECHAZADO":
        # F24c: limit crossings or drops that need review in existing users
        el.append(
            Paragraph(
                _t(
                    f"<b>Requiere revisión técnica</b> ({len(revision)} usuarios existentes): "
                    + ", ".join(revision[:40])
                    + ("…" if len(revision) > 40 else "")
                    + "."
                )
                .replace("&lt;b&gt;", "<b>")
                .replace("&lt;/b&gt;", "</b>"),
                p,
            )
        )
    el += no_endorsement_mark(data.get("aval"))
    r = res["resumen"]
    el.append(
        Paragraph(
            _t(
                f"{r['incumplimientos']} incumplimientos de reglas normativas confirmadas, "
                f"{r['advertencias']} advertencias (observaciones), "
                f"{len(r['reglas_no_evaluadas'])} reglas no evaluadas y {len(r['reglas_pendientes'])} parámetros "
                "pendientes de confirmación del ingeniero civil."
            ),
            p,
        )
    )

    # 2. Project data
    el.append(Paragraph("1. Identificación del proyecto", h2))
    rows = [
        ["Proyecto", pr["nombre"]],
        ["Tipo", "Ampliación de red existente" if pr["tipo"] == "ampliacion" else "Diseño nuevo"],
        ["Red existente", data.get("red_existente") or "No aplica"],
        ["Población de diseño", _num(pr.get("poblacion_diseno"), 0) + " hab."],
        [
            "Zona / tipo de zona",
            f"{pr.get('zona') or 'sin declarar'} / {(pr.get('tipo_zona') or 'sin declarar').replace('_', ' ')}",
        ],
        [
            "Hidrantes (art. 72)",
            (
                f"{_num(pr.get('diametro_hidrante_mm'), 0)} mm"
                if pr.get("diametro_hidrante_mm")
                else "diámetro sin declarar"
            )
            + (f"; densidad {_num(pr.get('densidad_hab_ha'), 0)} hab/ha" if pr.get("densidad_hab_ha") else ""),
        ],
        ["Contratista / Interventor", f"{pr.get('contratista') or '-'} / {pr.get('interventor') or '-'}"],
        ["Archivo auditado", f"{pr['archivo_nombre']} (SHA-256 {pr['archivo_sha256']})"],
        [
            "Sistema de coordenadas",
            f"{pr['crs_origen']} ({'detectado' if pr['crs_detectado'] else 'indicado por el usuario'}) -> EPSG:4326",
        ],
        ["Unidades / pérdidas", f"{pr.get('unidades_inp') or '-'} / {pr.get('formula_perdidas') or '-'}"],
        ["Modo hidráulico", res["modo"]],
    ]
    el.append(
        _table(
            [[Paragraph(_t(a), cell), Paragraph(_t(b), cell)] for a, b in rows],
            [4.5 * cm, 12.5 * cm],
            header=False,
        )
    )

    # 3. Reglas aplicadas
    el.append(Paragraph("2. Reglas aplicadas", h2))
    el.append(
        Paragraph(
            "<b>Tipo de fuente</b> (F27): solo una regla <b>normativa</b> (Res. 0330 de 2017 y sus modificaciones, "
            "con su artículo) puede producir RECHAZADO. Los <b>criterios técnicos u operativos</b> producen "
            "observaciones. Parámetros marcados <b>PENDIENTE</b> no han sido confirmados por el ingeniero civil "
            "responsable: sus incumplimientos se reportan como advertencias y no producen rechazo. "
            "Una regla sin valor no se evalúa. Las presiones de los arts. 61 y 62 admiten tolerancias por área "
            "(área de cada nudo = mitad de la longitud de sus tuberías).",
            peq,
        )
    )
    rows = [["Código", "Criterio", "Tipo / norma / artículo", "Mín.", "Máx.", "Unidad", "Estado"]]
    for rg in data["reglas"]:
        if not rg.get("activo", True):
            continue
        status = "Confirmado" if rg["estado_confirmacion"] == "confirmado" else "PENDIENTE"
        if rg["codigo"] in r["reglas_no_evaluadas"]:
            status += " (no evaluada)"
        rows.append(
            [
                Paragraph(_t(rg["codigo"]), cell),
                Paragraph(_t(rg["nombre"]), cell),
                Paragraph(
                    _t(
                        f"{SOURCE_TYPE_TEXT.get(rg.get('tipo_fuente') or '', '')}: "
                        f"{rg['norma_referencia']} {rg.get('articulo') or ''}"
                    ),
                    cell,
                ),
                _num(rg.get("valor_min")),
                _num(rg.get("valor_max")),
                _t(rg["unidad"]),
                Paragraph(_t(status), cell),
            ]
        )
    el.append(_table(rows, [3.2 * cm, 4.2 * cm, 3.6 * cm, 1.3 * cm, 1.3 * cm, 1.3 * cm, 2.1 * cm]))
    for code, reason in sorted(r["reglas_no_evaluadas"].items()):
        el.append(Paragraph(_t(f"No evaluada {code}: {reason}."), peq))

    # 4. Escenarios
    el.append(Paragraph("3. Resultados por escenario", h2))
    rows = [["Escenario", "Estado", "Resultado"]]
    for k in ("estatico", "qmh", "eps72", "incendio", "empalme", "diseno_declarado", "lavado"):
        if k not in res["escenarios"] and k in ("diseno_declarado", "lavado"):
            continue  # opinions from before F27
        e = res["escenarios"].get(k, {})
        if k == "estatico":
            det = f"Presión estática máxima {_num(e.get('presion_max_mca'))} mca" + _tolerance_text(e)
        elif k == "qmh":
            det = (
                f"Hora {_num(e.get('hora_qmh'), 0)}: presión mínima {_num(e.get('presion_min_mca'))} mca, "
                f"velocidad máxima {_num(e.get('velocidad_max_ms'))} m/s, demanda {_num(e.get('demanda_qmh_lps'))} L/s"
            )
            det += _tolerance_text(e)
            if e.get("nota"):
                det += f". {e['nota']}"
        elif k == "eps72":
            det = (
                f"Nodos sin servicio: {e.get('nodos_sin_servicio', '-')}; edad máxima del agua "
                f"{_num(e.get('edad_max_h'), 1)} h"
            )
        elif k == "incendio":
            if e.get("estado") == "ejecutado":
                points = e.get("hidrantes") or [e.get("nodo_critico")]
                det = (
                    f"{len(points)} × {_num(e.get('caudal_incendio_lps'), 1)} L/s a la vez en {', '.join(map(str, points))}"
                    f": presión residual mínima {_num(e.get('presion_residual_min_mca'))} mca (criterio técnico)."
                )
                for extra in [e.get("criterio"), *(e.get("supuestos") or []), e.get("interpretacion")]:
                    if extra:
                        det += f" {extra}"
            else:
                det = e.get("motivo", "")
        elif k == "diseno_declarado":
            parts = [
                f"{c}: {_num(v.get('valor'))} (máx. {_num(v.get('limite'))}, {v.get('regla')})"
                for c, v in e.items()
                if isinstance(v, dict)
            ]
            det = "; ".join(parts) if parts else "El proyecto no declara dotación, K1, K2 ni pérdidas: sin evaluar."
        elif k == "lavado":
            det = (
                f"{e.get('criterio')}: {e.get('puntos')} puntos, {len(e.get('sin_capacidad') or [])} sin capacidad"
                + (f" ({e['puntos_omitidos']} puntos más sin simular)" if e.get("puntos_omitidos") else "")
                + ". Regla de operación: produce observaciones, no rechaza."
                if e.get("estado") == "ejecutado"
                else e.get("motivo", "Sin evaluar")
            )
        else:
            det = (
                (
                    f"Caída máxima {_num(e.get('caida_max_mca'))} mca en {e.get('usuarios_existentes')} usuarios existentes; "
                    f"{e.get('usuarios_bajo_minimo_por_proyecto', '-')} quedan bajo el mínimo por el proyecto"
                    + (
                        f" ({e['usuarios_bajo_minimo_antes_del_proyecto']} ya estaban bajo el mínimo sin el proyecto)"
                        if e.get("usuarios_bajo_minimo_antes_del_proyecto")
                        else ""
                    )
                    + _tolerance_text({"tolerancia": e.get("tolerancia_existentes")})
                    + _impact_text(e.get("impacto_existentes"))
                )
                if e.get("estado") == "ejecutado"
                else e.get("motivo", "")
            )
        rows.append([Paragraph(_t(SCENARIO_TEXT[k]), cell), _t(e.get("estado", "-")), Paragraph(_t(det), cell)])
    el.append(_table(rows, [4.2 * cm, 2.2 * cm, 10.6 * cm]))
    el += _impact_table((res["escenarios"].get("empalme") or {}).get("impacto_existentes"), cell, peq)
    for s_ in r.get("supuestos", []):
        el.append(Paragraph(_t(f"Supuesto: {s_}"), peq))
    # F27b: interpretations of the standard applied by this audit (to be confirmed by the signer)
    for i_ in r.get("interpretaciones", []):
        el.append(Paragraph(_t(f"Interpretación: {i_}"), peq))

    # 5. Critical findings
    el.append(Paragraph("4. Hallazgos", h2))
    hall = sorted(res["hallazgos"], key=lambda h: (h["severidad"] != "incumple", h["escenario"], h["elemento_id"]))
    if not hall:
        el.append(Paragraph("Sin hallazgos en las reglas evaluadas.", p))
    else:
        rows = [["Severidad", "Escenario", "Elemento", "Regla / art.", "Valor", "Límite", "Detalle"]]
        styles = []
        for i, h in enumerate(hall[:300], start=1):
            rows.append(
                [
                    "INCUMPLE"
                    if h["severidad"] == "incumple"
                    else ("ADVERTENCIA" if h["severidad"] == "advertencia" else "INFO"),
                    Paragraph(_t(SCENARIO_TEXT.get(h["escenario"], h["escenario"])), cell),
                    Paragraph(_t(f"{h['elemento_tipo']} {h['elemento_id']}"), cell),
                    Paragraph(
                        _t(
                            f"{h.get('regla_codigo') or ''} {h.get('articulo') or ''}"
                            f" ({SOURCE_TYPE_TEXT.get(h.get('tipo_fuente') or '', 'sin tipo')})"
                        ),
                        cell,
                    ),
                    _num(h.get("valor")),
                    _num(h.get("limite")),
                    Paragraph(_t(h["mensaje"]), cell),
                ]
            )
            if h["severidad"] == "incumple":
                styles.append(("TEXTCOLOR", (0, i), (0, i), ALARM_COLOR))
            elif h["severidad"] == "advertencia":
                styles.append(("TEXTCOLOR", (0, i), (0, i), WARN_COLOR))
        el.append(_table(rows, [2 * cm, 2.4 * cm, 2.6 * cm, 2.6 * cm, 1.4 * cm, 1.4 * cm, 4.6 * cm], styles=styles))
        if len(hall) > 300:
            el.append(
                Paragraph(
                    _t(f"Se muestran 300 de {len(hall)} hallazgos; el listado completo está en la plataforma."), peq
                )
            )

    # 6. Integrity and verification
    qr = QrCodeWidget(data["url_verificacion"])
    b = qr.getBounds()
    side = 3.2 * cm
    drawing = Drawing(side, side, transform=[side / (b[2] - b[0]), 0, 0, side / (b[3] - b[1]), 0, 0])
    drawing.add(qr)
    integ = [
        Paragraph("<b>Integridad y verificación</b>", p),
        Paragraph(_t(f"Huella SHA-256 del contenido del dictamen: {data['huella']}"), cell),
        Paragraph(_t(f"SHA-256 del archivo auditado: {pr['archivo_sha256']}"), cell),
        Paragraph(_t("Verifique escaneando el código o en: " + data["url_verificacion"]), cell),
        Paragraph("El SHA-256 del archivo PDF se registra al generarlo y se consulta en la misma dirección.", peq),
    ]
    el.append(Spacer(1, 10))
    el.append(
        KeepTogether(
            _table(
                [[integ, drawing]], [13.4 * cm, 3.6 * cm], header=False, styles=[("BOX", (0, 0), (-1, -1), 0.6, GREY)]
            )
        )
    )
    # 7. Electronic signature of the responsible engineer (F27): pending or signed
    el += signature_block(data.get("firma"), data.get("aval"), data.get("reglas_version"), "dictamen")

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GREY)
        canvas.drawString(
            2 * cm,
            1.1 * cm,
            _t(f"Dictamen auditoría {run.get('id_visible') or run['id']} - huella {data['huella'][:16]}…"),
        )
        canvas.drawRightString(letter[0] - 2 * cm, 1.1 * cm, f"Página {d.page}")
        canvas.restoreState()

    doc.build(el, onFirstPage=footer, onLaterPages=footer)
