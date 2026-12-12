# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Dictamen Técnico de Auditoría en PDF (ReportLab) — Semana 3.

Integridad:
- `huella_sha256`: SHA-256 del contenido canónico del dictamen (proyecto,
  archivo auditado, reglas aplicadas, escenarios, hallazgos y veredicto). Va
  impreso en el PDF y en su QR; GET /api/v1/auditoria/verificar/{huella}
  devuelve el veredicto y el SHA-256 del archivo PDF.
- El SHA-256 del ARCHIVO PDF no puede ir dentro del propio PDF: se calcula
  después de generarlo y se guarda en auditoria_corridas.pdf_sha256.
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

from api.core.horario import fmt_colombia
from api.services.firma_pdf import bloque_firma, marca_sin_aval

VEREDICTO_TXT = {
    "APROBADO": "APROBADO",
    "APROBADO_CON_OBSERVACIONES": "APROBADO CON OBSERVACIONES",
    "RECHAZADO": "RECHAZADO",
}
ESCENARIO_TXT = {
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
# Helvetica (WinAnsi) no tiene estos glifos: se normalizan para no imprimir cuadros vacíos.
_REEMPLAZOS = {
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

GRIS = colors.HexColor("#4A5159")
LINEA = colors.HexColor("#C9CDD2")
ALARMA = colors.HexColor("#C81E1E")
ADVERT = colors.HexColor("#8A5A00")


TIPO_FUENTE_TXT = {
    "normativa": "Normativa",
    "criterio_tecnico": "Criterio técnico",
    "criterio_operativo": "Criterio operativo",
}


def _t(s) -> str:
    s = "" if s is None else str(s)
    for a, b in _REEMPLAZOS.items():
        s = s.replace(a, b)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _num(v, d=2) -> str:
    if v is None:
        return "-"
    return f"{float(v):,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def sha256_archivo(ruta: str) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(65536), b""):
            h.update(b)
    return h.hexdigest()


def _tolerancia_txt(escenario: dict) -> str:
    """Bandas de tolerancia por área (arts. 61 y 62) en una línea para el dictamen."""
    tol = (escenario.get("tolerancia") or {}).get("bandas")
    if not tol:
        return ""
    partes = [
        f"{b['fraccion'] * 100:.1f} % del área más allá de {b['limite']:.0f} mca (máx. {b['fraccion_max'] * 100:.0f} %)"
        for b in tol
    ]
    return ". Tolerancia por área: " + "; ".join(partes)


CLASE_TXT = {
    "despreciable": "despreciable",
    "menor": "menor",
    "requiere_revision": "requiere revisión",
    "significativa": "significativa",
}


def _area_nueva(b: dict) -> float:
    """Área que el proyecto lleva bajo el límite (>= en A, < en B) (F24d, D-M2b-3).

    ``fraccion_llevada`` está en todos los resultados de F24c; antes de F24d,
    ``aumento_por_proyecto`` era la resta neta y no sirve para esto.
    """
    return float(b.get("fraccion_llevada") or 0.0)


def _variacion_neta(b: dict) -> float:
    """Resta neta de porcentajes del área bajo el límite, con y sin el proyecto."""
    return float(b["fraccion_con_proyecto"]) - float(b["fraccion_sin_proyecto"])


def grupos_impacto(imp: dict) -> tuple[list[tuple[float, list[dict]]], list[dict]]:
    """Cruces de límite agrupados por límite (del absoluto al más alto) y el resto por caída (F24d).

    Se calcula desde la columna ``cruza`` de cada usuario, así que también sirve para los
    resultados de F24c. Un usuario que cruza dos límites aparece en los dos grupos.
    """
    usuarios = imp.get("usuarios") or []
    limites = sorted({float(c) for u in usuarios for c in u.get("cruza") or []} | set(imp.get("limites_mca") or []))
    grupos = []
    for limite in limites:
        filas = [u for u in usuarios if limite in [float(c) for c in u.get("cruza") or []]]
        if filas:
            grupos.append((limite, sorted(filas, key=lambda u: (u["variacion_m"], u["nudo"]))))
    resto = sorted((u for u in usuarios if not u.get("cruza")), key=lambda u: (u["variacion_m"], u["nudo"]))
    return grupos, resto


RESTO_EN_DICTAMEN = 60


def _impacto_txt(imp: dict | None) -> str:
    """Resumen del impacto incremental sobre usuarios existentes (F24c) en una línea."""
    if not imp:
        return ""
    c = imp.get("conteo_por_clase") or {}
    bandas = "; ".join(
        f"bajo {b['limite']:.0f} mca {b['fraccion_sin_proyecto'] * 100:.2f} % -> {b['fraccion_con_proyecto'] * 100:.2f} %"
        f" del área (área nueva por el proyecto {_area_nueva(b) * 100:.3f} %, {b.get('llevados_por_proyecto', 0)}"
        f" usuarios; variación neta {_variacion_neta(b) * 100:+.2f} %)"
        for b in imp.get("bandas") or []
    )
    d = imp.get("deficit_preexistente") or {}
    return (
        f". Impacto incremental (A sin proyecto, B con él, hora de máxima demanda): caídas despreciables "
        f"{c.get('despreciable', 0)}, menores {c.get('menor', 0)}, que requieren revisión "
        f"{c.get('requiere_revision', 0)} y significativas {c.get('significativa', 0)}; {imp.get('rechazan', 0)} "
        f"usuarios llevados bajo el límite absoluto de {imp.get('limite_absoluto_mca', 0):.0f} mca con caída "
        f">= {imp['umbrales_caida_m']['requiere_revision']:.2f} m. Área por banda: {bandas}. Déficit preexistente "
        f"(de la red existente, no del proyecto): {d.get('usuarios', 0)} usuarios, "
        f"{d.get('fraccion_area', 0) * 100:.2f} % del área"
    )


def _impacto_tabla(imp: dict | None, celda: ParagraphStyle, peq: ParagraphStyle) -> list:
    """Usuarios existentes afectados con A, B, variación, clase y los indicadores complementarios.

    F24d (D-M2b-3, ADR 0017): primero, completos y agrupados por límite, los que cruzan un
    límite, aunque su caída sea despreciable; después, el resto por caída, con un tope
    declarado (el listado completo está en la plataforma).
    """
    if not imp or not imp.get("usuarios"):
        return []
    grupos, resto = grupos_impacto(imp)
    cab = ["Usuario", "A (mca)", "B (mca)", "Variación", "Clase / cruza", "Media A/B", "Mínimo A/B", "Resultado"]
    anchos = [3 * cm, 1.5 * cm, 1.5 * cm, 2.2 * cm, 2.6 * cm, 2.1 * cm, 2.1 * cm, 2 * cm]

    def fila(u: dict) -> list:
        pct = f" ({_num(u.get('variacion_pct'))} %)" if u.get("variacion_pct") is not None else ""
        cruza = ", ".join(f"{c:.0f}" for c in u.get("cruza") or [])
        return [
            Paragraph(_t(u["nudo"] + (" (déficit previo)" if u.get("deficit_previo") else "")), celda),
            _num(u["presion_a"]),
            _num(u["presion_b"]),
            Paragraph(_t(f"{_num(u['variacion_m'])} m{pct}"), celda),
            Paragraph(_t(CLASE_TXT.get(u["clase"], u["clase"]) + (f"; cruza {cruza}" if cruza else "")), celda),
            Paragraph(_t(f"{_num(u.get('media_a'))} / {_num(u.get('media_b'))}"), celda),
            Paragraph(_t(f"{_num(u.get('minimo_a'))} / {_num(u.get('minimo_b'))}"), celda),
            Paragraph(_t("Requiere corrección" if u["resultado"] == "rechaza" else "Revisión técnica"), celda),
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
    for limite, filas in grupos:
        out += [
            Spacer(1, 4),
            Paragraph("<b>" + _t(f"Cruzan {limite:.0f} mca: {len(filas)} usuarios") + "</b> (todos)", peq),
            _tabla([cab] + [fila(u) for u in filas], anchos),
        ]
    if resto:
        mostrados = resto[:RESTO_EN_DICTAMEN]
        out += [
            Spacer(1, 4),
            Paragraph(
                "<b>" + _t(f"Resto de usuarios con una caída que requiere revisión: {len(resto)}") + "</b>, por caída",
                peq,
            ),
            _tabla([cab] + [fila(u) for u in mostrados], anchos),
        ]
        if len(resto) > len(mostrados):
            out.append(
                Paragraph(
                    _t(
                        f"Se muestran los {len(mostrados)} de mayor caída de esos {len(resto)}; el listado completo "
                        "está en la plataforma (/auditoria). Los cruces de límite de arriba están completos."
                    ),
                    peq,
                )
            )
    return out


def _tabla(datos: list[list], anchos, cabecera=True, estilos=None) -> Table:
    t = Table(datos, colWidths=anchos, repeatRows=1 if cabecera else 0)
    st = [
        ("FONT", (0, 0), (-1, -1), "Helvetica", 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINEA),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
    ]
    if cabecera:
        st += [
            ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8),
            ("TEXTCOLOR", (0, 0), (-1, 0), GRIS),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, GRIS),
        ]
    t.setStyle(TableStyle(st + (estilos or [])))
    return t


def generar_pdf(ruta_pdf: str, datos: dict) -> None:
    """
    datos: {proyecto, run, reglas (lista snapshot), resultado (motor.auditar),
            huella, url_verificacion, red_existente (nombre o None)} y, desde F27,
            reglas_version, aval (del conjunto de reglas) y firma (None = pendiente).
    """
    ss = getSampleStyleSheet()
    p = ParagraphStyle("p", parent=ss["Normal"], fontName="Helvetica", fontSize=9, leading=12)
    peq = ParagraphStyle("peq", parent=p, fontSize=7.5, leading=10, textColor=GRIS)
    h1 = ParagraphStyle("h1", parent=p, fontName="Helvetica-Bold", fontSize=15, leading=19)
    h2 = ParagraphStyle(
        "h2", parent=p, fontName="Helvetica-Bold", fontSize=11, leading=15, spaceBefore=10, spaceAfter=4
    )
    celda = ParagraphStyle("c", parent=p, fontSize=8, leading=10)

    pr, run, res = datos["proyecto"], datos["run"], datos["resultado"]
    ver = res["veredicto"]
    color_ver = ALARMA if ver == "RECHAZADO" else (ADVERT if ver == "APROBADO_CON_OBSERVACIONES" else colors.black)
    generado = datos.get("generado")
    gen = fmt_colombia(datetime.fromisoformat(generado) if generado else None, "%Y-%m-%d %H:%M") + " (hora de Colombia)"

    doc = SimpleDocTemplate(
        ruta_pdf,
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
    el.append(Spacer(1, 8))
    el.append(
        _tabla(
            [
                [
                    Paragraph("<b>Veredicto global</b>", p),
                    Paragraph(
                        f"<font color='{color_ver.hexval()}'><b>{VEREDICTO_TXT[ver]}</b></font>",
                        ParagraphStyle("v", parent=p, fontSize=14, leading=18),
                    ),
                ]
            ],
            [5 * cm, 12 * cm],
            cabecera=False,
            estilos=[("BOX", (0, 0), (-1, -1), 1, color_ver)],
        )
    )
    exc = res.get("excepcion")
    if exc:
        # F24c: la excepción justificada conserva el veredicto automático original
        el.append(Spacer(1, 4))
        el.append(
            _tabla(
                [
                    [
                        Paragraph("<b>Veredicto automático</b>", p),
                        Paragraph(_t(VEREDICTO_TXT.get(exc["veredicto_automatico"], exc["veredicto_automatico"])), p),
                    ],
                    [
                        Paragraph("<b>Excepción justificada</b>", p),
                        Paragraph(
                            _t(
                                f"Emitida por {exc['nombre']} ({exc['profesion']}, matrícula {exc['matricula']}) el "
                                f"{exc['emitida_en'][:16].replace('T', ' ')} UTC. Usuarios existentes: "
                                f"{', '.join(exc.get('usuarios_existentes') or []) or '-'}."
                            ),
                            celda,
                        ),
                    ],
                    [Paragraph("<b>Justificación técnica</b>", p), Paragraph(_t(exc["justificacion"]), celda)],
                    [Paragraph("<b>Medidas de mitigación</b>", p), Paragraph(_t(exc["mitigacion"]), celda)],
                ],
                [5 * cm, 12 * cm],
                cabecera=False,
                estilos=[("BOX", (0, 0), (-1, -1), 0.8, ADVERT)],
            )
        )
    revision = sorted(
        {
            h["elemento_id"]
            for h in res["hallazgos"]
            if h["escenario"] == "empalme" and h["elemento_tipo"] == "red_existente" and h["severidad"] == "advertencia"
        }
    )
    if revision and ver != "RECHAZADO":
        # F24c: cruces de límite o caídas que requieren revisión en usuarios existentes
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
    el += marca_sin_aval(datos.get("aval"))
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

    # 2. Datos del proyecto
    el.append(Paragraph("1. Identificación del proyecto", h2))
    filas = [
        ["Proyecto", pr["nombre"]],
        ["Tipo", "Ampliación de red existente" if pr["tipo"] == "ampliacion" else "Diseño nuevo"],
        ["Red existente", datos.get("red_existente") or "No aplica"],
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
        _tabla(
            [[Paragraph(_t(a), celda), Paragraph(_t(b), celda)] for a, b in filas],
            [4.5 * cm, 12.5 * cm],
            cabecera=False,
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
    filas = [["Código", "Criterio", "Tipo / norma / artículo", "Mín.", "Máx.", "Unidad", "Estado"]]
    for rg in datos["reglas"]:
        if not rg.get("activo", True):
            continue
        estado = "Confirmado" if rg["estado_confirmacion"] == "confirmado" else "PENDIENTE"
        if rg["codigo"] in r["reglas_no_evaluadas"]:
            estado += " (no evaluada)"
        filas.append(
            [
                Paragraph(_t(rg["codigo"]), celda),
                Paragraph(_t(rg["nombre"]), celda),
                Paragraph(
                    _t(
                        f"{TIPO_FUENTE_TXT.get(rg.get('tipo_fuente') or '', '')}: "
                        f"{rg['norma_referencia']} {rg.get('articulo') or ''}"
                    ),
                    celda,
                ),
                _num(rg.get("valor_min")),
                _num(rg.get("valor_max")),
                _t(rg["unidad"]),
                Paragraph(_t(estado), celda),
            ]
        )
    el.append(_tabla(filas, [3.2 * cm, 4.2 * cm, 3.6 * cm, 1.3 * cm, 1.3 * cm, 1.3 * cm, 2.1 * cm]))
    for cod, motivo in sorted(r["reglas_no_evaluadas"].items()):
        el.append(Paragraph(_t(f"No evaluada {cod}: {motivo}."), peq))

    # 4. Escenarios
    el.append(Paragraph("3. Resultados por escenario", h2))
    filas = [["Escenario", "Estado", "Resultado"]]
    for k in ("estatico", "qmh", "eps72", "incendio", "empalme", "diseno_declarado", "lavado"):
        if k not in res["escenarios"] and k in ("diseno_declarado", "lavado"):
            continue  # dictámenes anteriores a F27
        e = res["escenarios"].get(k, {})
        if k == "estatico":
            det = f"Presión estática máxima {_num(e.get('presion_max_mca'))} mca" + _tolerancia_txt(e)
        elif k == "qmh":
            det = (
                f"Hora {_num(e.get('hora_qmh'), 0)}: presión mínima {_num(e.get('presion_min_mca'))} mca, "
                f"velocidad máxima {_num(e.get('velocidad_max_ms'))} m/s, demanda {_num(e.get('demanda_qmh_lps'))} L/s"
            )
            det += _tolerancia_txt(e)
            if e.get("nota"):
                det += f". {e['nota']}"
        elif k == "eps72":
            det = (
                f"Nodos sin servicio: {e.get('nodos_sin_servicio', '-')}; edad máxima del agua "
                f"{_num(e.get('edad_max_h'), 1)} h"
            )
        elif k == "incendio":
            if e.get("estado") == "ejecutado":
                puntos = e.get("hidrantes") or [e.get("nodo_critico")]
                det = (
                    f"{len(puntos)} × {_num(e.get('caudal_incendio_lps'), 1)} L/s a la vez en {', '.join(map(str, puntos))}"
                    f": presión residual mínima {_num(e.get('presion_residual_min_mca'))} mca (criterio técnico)."
                )
                for extra in [e.get("criterio"), *(e.get("supuestos") or []), e.get("interpretacion")]:
                    if extra:
                        det += f" {extra}"
            else:
                det = e.get("motivo", "")
        elif k == "diseno_declarado":
            partes = [
                f"{c}: {_num(v.get('valor'))} (máx. {_num(v.get('limite'))}, {v.get('regla')})"
                for c, v in e.items()
                if isinstance(v, dict)
            ]
            det = "; ".join(partes) if partes else "El proyecto no declara dotación, K1, K2 ni pérdidas: sin evaluar."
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
                    + _tolerancia_txt({"tolerancia": e.get("tolerancia_existentes")})
                    + _impacto_txt(e.get("impacto_existentes"))
                )
                if e.get("estado") == "ejecutado"
                else e.get("motivo", "")
            )
        filas.append([Paragraph(_t(ESCENARIO_TXT[k]), celda), _t(e.get("estado", "-")), Paragraph(_t(det), celda)])
    el.append(_tabla(filas, [4.2 * cm, 2.2 * cm, 10.6 * cm]))
    el += _impacto_tabla((res["escenarios"].get("empalme") or {}).get("impacto_existentes"), celda, peq)
    for s_ in r.get("supuestos", []):
        el.append(Paragraph(_t(f"Supuesto: {s_}"), peq))
    # F27b: interpretaciones de la norma que aplicó esta auditoría (a confirmar por el firmante)
    for i_ in r.get("interpretaciones", []):
        el.append(Paragraph(_t(f"Interpretación: {i_}"), peq))

    # 5. Hallazgos críticos
    el.append(Paragraph("4. Hallazgos", h2))
    hall = sorted(res["hallazgos"], key=lambda h: (h["severidad"] != "incumple", h["escenario"], h["elemento_id"]))
    if not hall:
        el.append(Paragraph("Sin hallazgos en las reglas evaluadas.", p))
    else:
        filas = [["Severidad", "Escenario", "Elemento", "Regla / art.", "Valor", "Límite", "Detalle"]]
        estilos = []
        for i, h in enumerate(hall[:300], start=1):
            filas.append(
                [
                    "INCUMPLE"
                    if h["severidad"] == "incumple"
                    else ("ADVERTENCIA" if h["severidad"] == "advertencia" else "INFO"),
                    Paragraph(_t(ESCENARIO_TXT.get(h["escenario"], h["escenario"])), celda),
                    Paragraph(_t(f"{h['elemento_tipo']} {h['elemento_id']}"), celda),
                    Paragraph(
                        _t(
                            f"{h.get('regla_codigo') or ''} {h.get('articulo') or ''}"
                            f" ({TIPO_FUENTE_TXT.get(h.get('tipo_fuente') or '', 'sin tipo')})"
                        ),
                        celda,
                    ),
                    _num(h.get("valor")),
                    _num(h.get("limite")),
                    Paragraph(_t(h["mensaje"]), celda),
                ]
            )
            if h["severidad"] == "incumple":
                estilos.append(("TEXTCOLOR", (0, i), (0, i), ALARMA))
            elif h["severidad"] == "advertencia":
                estilos.append(("TEXTCOLOR", (0, i), (0, i), ADVERT))
        el.append(_tabla(filas, [2 * cm, 2.4 * cm, 2.6 * cm, 2.6 * cm, 1.4 * cm, 1.4 * cm, 4.6 * cm], estilos=estilos))
        if len(hall) > 300:
            el.append(
                Paragraph(
                    _t(f"Se muestran 300 de {len(hall)} hallazgos; el listado completo está en la plataforma."), peq
                )
            )

    # 6. Integridad y verificación
    qr = QrCodeWidget(datos["url_verificacion"])
    b = qr.getBounds()
    lado = 3.2 * cm
    dib = Drawing(lado, lado, transform=[lado / (b[2] - b[0]), 0, 0, lado / (b[3] - b[1]), 0, 0])
    dib.add(qr)
    integ = [
        Paragraph("<b>Integridad y verificación</b>", p),
        Paragraph(_t(f"Huella SHA-256 del contenido del dictamen: {datos['huella']}"), celda),
        Paragraph(_t(f"SHA-256 del archivo auditado: {pr['archivo_sha256']}"), celda),
        Paragraph(_t("Verifique escaneando el código o en: " + datos["url_verificacion"]), celda),
        Paragraph("El SHA-256 del archivo PDF se registra al generarlo y se consulta en la misma dirección.", peq),
    ]
    el.append(Spacer(1, 10))
    el.append(
        KeepTogether(
            _tabla(
                [[integ, dib]], [13.4 * cm, 3.6 * cm], cabecera=False, estilos=[("BOX", (0, 0), (-1, -1), 0.6, GRIS)]
            )
        )
    )
    # 7. Firma electrónica del ingeniero responsable (F27): pendiente o firmada
    el += bloque_firma(datos.get("firma"), datos.get("aval"), datos.get("reglas_version"), "dictamen")

    def pie(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GRIS)
        canvas.drawString(
            2 * cm,
            1.1 * cm,
            _t(f"Dictamen auditoría {run.get('id_visible') or run['id']} - huella {datos['huella'][:16]}…"),
        )
        canvas.drawRightString(letter[0] - 2 * cm, 1.1 * cm, f"Página {d.page}")
        canvas.restoreState()

    doc.build(el, onFirstPage=pie, onLaterPages=pie)
