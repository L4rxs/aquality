# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Reporte regulatorio semanal (IANC + calidad del agua) en PDF.

Semana 4 (piloto MinVivienda):
  - Cero datos inventados: si no hay balance hídrico o calidad en el periodo,
    el PDF y el historial dicen "Sin datos"; nunca 0,0 %.
  - Los indicadores calculados se guardan en generated_reports.indicadores_snapshot
    para que el historial muestre la cobertura de cada reporte sin abrir el PDF.
  - Un archivo por reporte (marca de tiempo): un reporte 'bloqueado' es
    inmutable y su SHA-256 debe seguir coincidiendo con el archivo.
  - F11: el PDF va al almacén de objetos (reportes/reporte_<red>_<REP-…>.pdf).
"""

import hashlib
import logging
import tempfile
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from celery import shared_task
from sqlalchemy import text

from api.core.database import sesion_de_tarea
from api.core.horario import ZONA_COLOMBIA, fmt_colombia

logger = logging.getLogger(__name__)

DIAS_PERIODO = 7


def _stats(row) -> dict | None:
    """(n, avg, min, max, desde, hasta) → dict, o None si no hay registros."""
    if not row or not row[0]:
        return None
    return {
        "registros": int(row[0]),
        "promedio": round(float(row[1]), 3),
        "minimo": round(float(row[2]), 3),
        "maximo": round(float(row[3]), 3),
        "desde": row[4].isoformat() if row[4] else None,
        "hasta": row[5].isoformat() if row[5] else None,
    }


def calcular_indicadores(db, red_id: int, inicio: date, fin: date) -> dict:
    """Indicadores del periodo [inicio, fin] SOLO con registros reales."""
    p = {"m": red_id, "i": inicio, "f": fin + timedelta(days=1)}
    ianc = db.execute(
        text("""
        SELECT COUNT(*), AVG(nrw_pct), MIN(nrw_pct), MAX(nrw_pct), MIN(timestamp), MAX(timestamp)
        FROM water_balance
        WHERE network_id = :m AND nrw_pct IS NOT NULL AND timestamp >= :i AND timestamp < :f
    """),
        p,
    ).fetchone()
    cloro = db.execute(
        text("""
        SELECT COUNT(*), AVG(residual_chlorine), MIN(residual_chlorine), MAX(residual_chlorine), MIN(timestamp), MAX(timestamp),
               COUNT(*) FILTER (WHERE is_compliant IS FALSE)
        FROM quality_results
        WHERE network_id = :m AND residual_chlorine IS NOT NULL AND timestamp >= :i AND timestamp < :f
    """),
        p,
    ).fetchone()
    calidad = _stats(cloro)
    if calidad is not None:
        calidad["registros_no_cumplen"] = int(cloro[6])
    return {
        "periodo_inicio": inicio.isoformat(),
        "periodo_fin": fin.isoformat(),
        "ianc_pct": _stats(ianc),
        "cloro_residual_mg_l": calidad,
    }


def _construir_pdf(
    ruta: Path,
    red: dict,
    ind: dict,
    generado: datetime,
    firma: dict | None = None,
    aval: dict | None = None,
    reglas_version: str | None = None,
) -> None:
    """PDF del reporte. F27: termina con el bloque de firma (pendiente o firmado) en lugar de líneas en blanco."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from api.services.firma_pdf import bloque_firma

    st = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=st["Title"], fontSize=16, alignment=0, spaceAfter=4)
    sub = ParagraphStyle("sub", parent=st["Normal"], fontSize=9, textColor=colors.HexColor("#555555"))
    h2 = ParagraphStyle("h2", parent=st["Heading2"], fontSize=12, spaceBefore=10)
    nor = ParagraphStyle("n", parent=st["Normal"], fontSize=10, leading=13)

    def pie(c, d):
        c.saveState()
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#555555"))
        c.drawString(
            2 * cm,
            1.2 * cm,
            f"Aquality · Reporte regulatorio semanal · {red['nombre']}"
            f"{' (red de demostración)' if red.get('es_demostracion') else ''} · "
            f"generado {fmt_colombia(generado, '%Y-%m-%d %H:%M')} (hora de Colombia)",
        )
        c.drawRightString(letter[0] - 2 * cm, 1.2 * cm, f"Página {d.page}")
        c.restoreState()

    def fila(nombre, s, unidad):
        if s is None:
            return [nombre, "Sin datos registrados en el periodo", "", "", "0"]
        return [
            nombre,
            f"{s['promedio']:.2f} {unidad}",
            f"{s['minimo']:.2f}",
            f"{s['maximo']:.2f}",
            str(s["registros"]),
        ]

    story = [
        Paragraph("Reporte regulatorio semanal", h1),
        Paragraph("Índice de agua no contabilizada (IANC) y calidad del agua en la red", sub),
        Spacer(1, 10),
    ]
    if red.get("es_demostracion"):
        story.insert(
            2,
            Paragraph(
                "<b>RED DE DEMOSTRACIÓN:</b> no es el modelo del operador; los indicadores son ilustrativos.", nor
            ),
        )
    datos = Table(
        [
            ["Red hidráulica", f"{red['nombre']} ({red['codigo']})"],
            ["Periodo", f"{ind['periodo_inicio']} a {ind['periodo_fin']} ({DIAS_PERIODO} días)"],
            ["Generado", f"{fmt_colombia(generado, '%Y-%m-%d %H:%M')} (hora de Colombia)"],
        ],
        colWidths=[4 * cm, 12.5 * cm],
    )
    datos.setStyle(
        TableStyle(
            [
                ("FONT", (0, 0), (0, -1), "Helvetica-Bold", 10),
                ("FONT", (1, 0), (1, -1), "Helvetica", 10),
                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#CCCCCC")),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story += [datos, Paragraph("1. Indicadores del periodo", h2)]
    tabla = Table(
        [
            ["Indicador", "Promedio", "Mínimo", "Máximo", "Registros"],
            fila("IANC (balance hídrico)", ind["ianc_pct"], "%"),
            fila("Cloro residual", ind["cloro_residual_mg_l"], "mg/L"),
        ],
        colWidths=[4.5 * cm, 5.5 * cm, 2.2 * cm, 2.2 * cm, 2.1 * cm],
    )
    tabla.setStyle(
        TableStyle(
            [
                ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9),
                ("FONT", (0, 1), (-1, -1), "Helvetica", 9),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE")),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#BBBBBB")),
                ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
            ]
        )
    )
    story.append(tabla)
    if ind["cloro_residual_mg_l"] is not None:
        c = ind["cloro_residual_mg_l"]
        story.append(Spacer(1, 6))
        story.append(
            Paragraph(
                f"Resultados de calidad marcados como no conformes por el motor de calidad: "
                f"<b>{c['registros_no_cumplen']}</b> de {c['registros']}.",
                nor,
            )
        )

    faltan = [
        n for n, k in (("balance hídrico", "ianc_pct"), ("calidad del agua", "cloro_residual_mg_l")) if ind[k] is None
    ]
    story.append(Paragraph("2. Cobertura y fuentes", h2))
    if faltan:
        story.append(
            Paragraph(
                f"<b>Sin registros de {' ni de '.join(faltan)} en el periodo.</b> Este reporte no estima ni "
                'completa valores faltantes: un indicador sin registros se reporta como "sin datos".',
                nor,
            )
        )
    story.append(
        Paragraph(
            "IANC: promedio de los balances hídricos calculados por la plataforma (tabla balance_hidrico) con "
            "fecha dentro del periodo. Cloro residual: resultados de calidad registrados (tabla resultados_calidad). "
            "La huella SHA-256 de este archivo queda registrada en el historial de reportes y no puede incluirse "
            "dentro del propio documento.",
            nor,
        )
    )
    # F27: las líneas en blanco de "Elaboró / Revisó" pasan a ser el bloque de firma electrónica
    story += bloque_firma(firma, aval, reglas_version, "reporte")

    SimpleDocTemplate(
        str(ruta),
        pagesize=letter,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title=f"Reporte regulatorio semanal - {red['nombre']}",
    ).build(story, onFirstPage=pie, onLaterPages=pie)


@shared_task(name="api.tasks.report_tasks.generar_pdf_semanal", bind=True)
def generar_pdf_semanal(self, red_codigo: str):
    # F3: un task_id reentregado no genera un segundo reporte
    task_id = getattr(self.request, "id", None)
    if task_id:
        with sesion_de_tarea() as db:
            previo = db.execute(
                text("SELECT id, sha256 AS sha256_hash FROM generated_reports WHERE task_id = :t"), {"t": task_id}
            ).fetchone()
        if previo:
            logger.info("[REPORTE] La tarea %s ya generó el reporte %s", task_id, previo[0])
            return {"estado": "exitoso", "reporte_id": previo[0], "sha256": previo[1]}

    from api.tasks.progreso import informar

    informar(self, 5, "red", "Leyendo la red")
    generado = datetime.now(UTC)
    fin = generado.astimezone(ZONA_COLOMBIA).date()  # el día de Colombia, no el de UTC
    inicio = fin - timedelta(days=DIAS_PERIODO - 1)  # 7 días calendario, ambos inclusive

    with sesion_de_tarea() as db:
        row = db.execute(
            text("SELECT id, code AS codigo, name AS nombre, is_demo AS es_demostracion FROM networks WHERE code = :c"),
            {"c": red_codigo},
        ).fetchone()
        if not row:
            logger.error("[REPORTE] Red %s no encontrada", red_codigo)
            return {"error": "Red no encontrada"}
        red = {"id": row[0], "codigo": row[1], "nombre": row[2], "es_demostracion": bool(row[3])}
        informar(self, 20, "indicadores", "Calculando IANC y cloro residual del periodo")
        ind = calcular_indicadores(db, red["id"], inicio, fin)

        # F11: identificador visible no secuencial y PDF en el almacén de objetos
        id_vis = "REP-" + uuid.uuid4().hex[:12].upper()
        with tempfile.TemporaryDirectory(prefix="aq_reporte_") as trabajo:
            local = Path(trabajo) / f"reporte_{red['codigo']}_{id_vis}.pdf"
            informar(self, 50, "pdf", "Construyendo el PDF")
            _construir_pdf(local, red, ind, generado)
            informar(self, 75, "almacen", "Guardando el PDF con su huella SHA-256")
            sha = hashlib.sha256(local.read_bytes()).hexdigest()
            from api.services import documentos

            ruta = documentos.guardar_archivo(local, f"reportes/{local.name}", tipo_contenido="application/pdf")

        import json

        from api.services import firma

        rid = db.execute(
            text("""
            INSERT INTO generated_reports (network_id, template_id, period_start, period_end,
                                            file_path, sha256, status, indicators_snapshot, task_id,
                                            public_id)
            VALUES (:m, (SELECT id FROM report_templates WHERE type = 'semanal' ORDER BY id LIMIT 1),
                    :i, :f, :r, :h, 'bloqueado', CAST(:ind AS JSONB), :t, :v)
            RETURNING id
        """),
            {
                "m": red["id"],
                "i": inicio,
                "f": fin,
                "r": ruta,
                "h": sha,
                "ind": json.dumps(ind),
                "t": task_id,
                "v": id_vis,
            },
        ).scalar_one()
        informar(self, 92, "firma", "Registrando el reporte para firma")
        # F27: el reporte queda pendiente de firma; la huella de su contenido cubre red, periodo e indicadores
        datos_render = json.loads(json.dumps({"red": red, "ind": ind, "generado": generado.isoformat()}, default=str))
        firma.registrar_pendiente(
            db,
            tipo="reporte_regulatorio",
            referencia_id=int(rid),
            titulo=f"Reporte regulatorio semanal {id_vis} · {red['nombre']} · {inicio} a {fin}",
            huella_contenido=hashlib.sha256(
                json.dumps(datos_render, sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest(),
            datos_render=datos_render,
            pdf_base_ruta=ruta,
        )
        db.commit()

    logger.info("[REPORTE] Reporte %s generado para %s en %s", rid, red_codigo, ruta)
    return {"estado": "exitoso", "reporte_id": rid, "id_visible": id_vis, "sha256": sha}
