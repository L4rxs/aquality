# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Weekly regulatory report (NRW + water quality) in PDF.

Week 4 (MinVivienda pilot):
  - No made-up data: if there is no water balance or quality in the period, the PDF and the
    history say "Sin datos"; never 0,0 %.
  - The computed indicators are stored in generated_reports.indicators_snapshot so the history
    shows each report's coverage without opening the PDF.
  - One file per report (time stamp): a 'bloqueado' report is immutable and its SHA-256 must
    keep matching the file.
  - F11: the PDF goes to the object storage (reportes/reporte_<network>_<REP-…>.pdf).
"""

import hashlib
import logging
import tempfile
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from celery import shared_task
from sqlalchemy import text

from api.core.database import task_session
from api.core.local_time import COLOMBIA_TZ, fmt_colombia

logger = logging.getLogger(__name__)

PERIOD_DAYS = 7


def _stats(row) -> dict | None:
    """(n, avg, min, max, from, to) → dict, or None if there are no records."""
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


def compute_indicators(db, network_id: int, start: date, end: date) -> dict:
    """Indicators of the period [start, end] ONLY with real records."""
    p = {"m": network_id, "i": start, "f": end + timedelta(days=1)}
    nrw = db.execute(
        text("""
        SELECT COUNT(*), AVG(nrw_pct), MIN(nrw_pct), MAX(nrw_pct), MIN(timestamp), MAX(timestamp)
        FROM water_balance
        WHERE network_id = :m AND nrw_source = 'macromedicion' AND nrw_pct IS NOT NULL AND timestamp >= :i AND timestamp < :f
    """),
        p,
    ).fetchone()
    chlorine = db.execute(
        text("""
        SELECT COUNT(*), AVG(residual_chlorine), MIN(residual_chlorine), MAX(residual_chlorine), MIN(timestamp), MAX(timestamp),
               COUNT(*) FILTER (WHERE is_compliant IS FALSE)
        FROM quality_results
        WHERE network_id = :m AND residual_chlorine IS NOT NULL AND timestamp >= :i AND timestamp < :f
    """),
        p,
    ).fetchone()
    quality = _stats(chlorine)
    if quality is not None:
        quality["registros_no_cumplen"] = int(chlorine[6])
    return {
        "periodo_inicio": start.isoformat(),
        "periodo_fin": end.isoformat(),
        "ianc_pct": _stats(nrw),
        "cloro_residual_mg_l": quality,
    }


def _build_pdf(
    path: Path,
    network: dict,
    ind: dict,
    generated: datetime,
    signature: dict | None = None,
    endorsement: dict | None = None,
    rules_version: str | None = None,
) -> None:
    """PDF of the report. F27: it ends with the signature block (pending or signed) instead of blank lines."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from api.services.signature_pdf import signature_block

    st = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=st["Title"], fontSize=16, alignment=0, spaceAfter=4)
    sub = ParagraphStyle("sub", parent=st["Normal"], fontSize=9, textColor=colors.HexColor("#555555"))
    h2 = ParagraphStyle("h2", parent=st["Heading2"], fontSize=12, spaceBefore=10)
    nor = ParagraphStyle("n", parent=st["Normal"], fontSize=10, leading=13)

    def footer(c, d):
        c.saveState()
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#555555"))
        c.drawString(
            2 * cm,
            1.2 * cm,
            f"Aquality · Reporte regulatorio semanal · {network['nombre']}"
            f"{' (red de demostración)' if network.get('es_demostracion') else ''} · "
            f"generado {fmt_colombia(generated, '%Y-%m-%d %H:%M')} (hora de Colombia)",
        )
        c.drawRightString(letter[0] - 2 * cm, 1.2 * cm, f"Página {d.page}")
        c.restoreState()

    def row(name, s, unit):
        if s is None:
            return [name, "Sin datos registrados en el periodo", "", "", "0"]
        return [
            name,
            f"{s['promedio']:.2f} {unit}",
            f"{s['minimo']:.2f}",
            f"{s['maximo']:.2f}",
            str(s["registros"]),
        ]

    story = [
        Paragraph("Reporte regulatorio semanal", h1),
        Paragraph("Índice de agua no contabilizada (IANC) y calidad del agua en la red", sub),
        Spacer(1, 10),
    ]
    if network.get("es_demostracion"):
        story.insert(
            2,
            Paragraph(
                "<b>RED DE DEMOSTRACIÓN:</b> no es el modelo del operador; los indicadores son ilustrativos.", nor
            ),
        )
    data = Table(
        [
            ["Red hidráulica", f"{network['nombre']} ({network['codigo']})"],
            ["Periodo", f"{ind['periodo_inicio']} a {ind['periodo_fin']} ({PERIOD_DAYS} días)"],
            ["Generado", f"{fmt_colombia(generated, '%Y-%m-%d %H:%M')} (hora de Colombia)"],
        ],
        colWidths=[4 * cm, 12.5 * cm],
    )
    data.setStyle(
        TableStyle(
            [
                ("FONT", (0, 0), (0, -1), "Helvetica-Bold", 10),
                ("FONT", (1, 0), (1, -1), "Helvetica", 10),
                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#CCCCCC")),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story += [data, Paragraph("1. Indicadores del periodo", h2)]
    table = Table(
        [
            ["Indicador", "Promedio", "Mínimo", "Máximo", "Registros"],
            row("IANC (balance hídrico)", ind["ianc_pct"], "%"),
            row("Cloro residual", ind["cloro_residual_mg_l"], "mg/L"),
        ],
        colWidths=[4.5 * cm, 5.5 * cm, 2.2 * cm, 2.2 * cm, 2.1 * cm],
    )
    table.setStyle(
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
    story.append(table)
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

    missing = [
        n for n, k in (("balance hídrico", "ianc_pct"), ("calidad del agua", "cloro_residual_mg_l")) if ind[k] is None
    ]
    story.append(Paragraph("2. Cobertura y fuentes", h2))
    if missing:
        story.append(
            Paragraph(
                f"<b>Sin registros de {' ni de '.join(missing)} en el periodo.</b> Este reporte no estima ni "
                'completa valores faltantes: un indicador sin registros se reporta como "sin datos".',
                nor,
            )
        )
    story.append(
        Paragraph(
            "IANC: promedio de los balances hídricos medidos con macromedición y facturación (tabla water_balance) "
            "con fecha dentro del periodo. El modelo hidráulico no puede medir pérdidas y no se usa para este índice. "
            "Cloro residual: resultados de calidad registrados (tabla quality_results). "
            "La huella SHA-256 de este archivo queda registrada en el historial de reportes y no puede incluirse "
            "dentro del propio documento.",
            nor,
        )
    )
    # F27: the blank lines of "Elaboró / Revisó" become the electronic signature block
    story += signature_block(signature, endorsement, rules_version, "reporte")

    SimpleDocTemplate(
        str(path),
        pagesize=letter,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title=f"Reporte regulatorio semanal - {network['nombre']}",
    ).build(story, onFirstPage=footer, onLaterPages=footer)


@shared_task(name="api.tasks.report_tasks.generate_weekly_pdf", bind=True)
def generate_weekly_pdf(self, network_code: str):
    # F3: a redelivered task_id does not generate a second report
    task_id = getattr(self.request, "id", None)
    if task_id:
        with task_session() as db:
            previous = db.execute(
                text("SELECT id, sha256 FROM generated_reports WHERE task_id = :t"), {"t": task_id}
            ).fetchone()
        if previous:
            logger.info("[REPORTE] La tarea %s ya generó el reporte %s", task_id, previous[0])
            return {"estado": "exitoso", "reporte_id": previous[0], "sha256": previous[1]}

    from api.tasks.progress import report

    report(self, 5, "red", "Leyendo la red")
    generated = datetime.now(UTC)
    end = generated.astimezone(COLOMBIA_TZ).date()  # the day in Colombia, not in UTC
    start = end - timedelta(days=PERIOD_DAYS - 1)  # 7 calendar days, both included

    with task_session() as db:
        row = db.execute(
            text("SELECT id, code, name, is_demo FROM networks WHERE code = :c"),
            {"c": network_code},
        ).fetchone()
        if not row:
            logger.error("[REPORTE] Red %s no encontrada", network_code)
            return {"error": "Red no encontrada"}
        network = {"id": row[0], "codigo": row[1], "nombre": row[2], "es_demostracion": bool(row[3])}
        report(self, 20, "indicadores", "Calculando IANC y cloro residual del periodo")
        ind = compute_indicators(db, network["id"], start, end)

        # F11: non-sequential visible identifier and PDF in the object storage
        visible_id = "REP-" + uuid.uuid4().hex[:12].upper()
        with tempfile.TemporaryDirectory(prefix="aq_reporte_") as work:
            local = Path(work) / f"reporte_{network['codigo']}_{visible_id}.pdf"
            report(self, 50, "pdf", "Construyendo el PDF")
            _build_pdf(local, network, ind, generated)
            report(self, 75, "almacen", "Guardando el PDF con su huella SHA-256")
            sha = hashlib.sha256(local.read_bytes()).hexdigest()
            from api.services import documents

            path = documents.save_file(local, f"reportes/{local.name}", content_type="application/pdf")

        import json

        from api.services import signature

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
                "m": network["id"],
                "i": start,
                "f": end,
                "r": path,
                "h": sha,
                "ind": json.dumps(ind),
                "t": task_id,
                "v": visible_id,
            },
        ).scalar_one()
        report(self, 92, "firma", "Registrando el reporte para firma")
        # F27: the report is left pending signature; its content fingerprint covers network, period and indicators
        render_data = json.loads(
            json.dumps({"red": network, "ind": ind, "generado": generated.isoformat()}, default=str)
        )
        signature.register_pending(
            db,
            kind="reporte_regulatorio",
            reference_id=int(rid),
            title=f"Reporte regulatorio semanal {visible_id} · {network['nombre']} · {start} a {end}",
            content_hash=hashlib.sha256(
                json.dumps(render_data, sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest(),
            render_data=render_data,
            base_pdf_path=path,
        )
        db.commit()

    logger.info("[REPORTE] Reporte %s generado para %s en %s", rid, network_code, path)
    return {"estado": "exitoso", "reporte_id": rid, "id_visible": visible_id, "sha256": sha}
