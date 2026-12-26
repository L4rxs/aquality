# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F24d (D-M2b-1, D-M2b-2): grouped reasons of the visit plan, with names for people, and a PDF that does not
fail even if a point has many reasons.

Case of the M2b recheck: plan 44 included BQ_20_DE_JULIO with 38 reasons "Alerta vigente de
desviacion_telemetria por telemetría #…"; the row measured 738 pt and the page frame 504 pt, and ReportLab
answered LayoutError (500).
"""

from __future__ import annotations

import re

from api.services import visits
from api.services.visit_pdf import generate_plan_pdf
from tests.f27_signature_util import pdf_text


def _alerts(n: int, since: int = 100, kind: str = "desviacion_telemetria", source: str = "telemetría") -> list[dict]:
    """Reasons as the platform stored them before F24d (only the text and the id)."""
    return [
        {
            "tipo": "alerta",
            "alerta_id": since + i,
            "texto": f"Alerta vigente de {kind} por {source} #{since + i}: entre los peores nodos.",
        }
        for i in range(n)
    ]


def _plan(reasons: list[dict]) -> dict:
    point = {
        "id": 1,
        "numero": 1,
        "nodo_id": "BQ_20_DE_JULIO",
        "origen": "sugerido",
        "motivos": reasons,
        "acceso": "Andén norte",
        "instrumento": "Manómetro",
        "lat": 8.99,
        "lon": -75.8,
        "presion_esperada_mca": 9.1,
        "banda_min_mca": 8.5,
        "banda_max_mca": 9.6,
    }
    return {
        "id": 44,
        "nombre": "Plan de prueba F24d",
        "fecha_visita": "2026-12-13T08:00:00-05:00",
        "red": {"nombre": "Red de prueba", "es_demostracion": True},
        "notas": None,
        "simulacion": {"vigente": True, "hora": 8, "motivo": None},
        "puntos": [point],
    }


def _text(pdf: bytes) -> str:
    return pdf_text(pdf)


def _pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type /Page\b", pdf))


def test_38_alerts_of_the_same_type_are_one_reason_with_its_count():
    m = visits.group_reasons(_alerts(38))
    assert len(m) == 1
    assert m[0]["conteo"] == 38
    assert m[0]["texto"].startswith("Desviación entre telemetría y modelo × 38: alertas vigentes por telemetría")
    assert "desviacion_telemetria" not in m[0]["texto"]
    assert "#100, #101 … #137" in m[0]["texto"]


def test_groups_by_type_and_source_and_keeps_the_other_reasons_in_order():
    conf = {"tipo": "confianza", "texto": "N1 · simulado: nunca se ha medido."}
    reasons = [conf, *_alerts(3), *_alerts(2, 500, "presión baja", "simulación"), *_alerts(1, 900)]
    m = visits.group_reasons(reasons)
    assert [x["tipo"] for x in m] == ["confianza", "alerta", "alerta"]
    assert m[1]["nombre"] == "Desviación entre telemetría y modelo" and m[1]["conteo"] == 4
    assert m[2]["nombre"] == "Presión baja" and m[2]["conteo"] == 2


def test_a_single_alert_carries_its_name_and_value():
    m = visits.group_reasons(
        [
            {
                "tipo": "alerta",
                "alerta_id": 7,
                "texto": "Alerta vigente de presión baja por simulación #7: entre los peores nodos (8,4 mca).",
            }
        ]
    )
    assert m[0]["texto"] == "Presión baja: alerta vigente por simulación #7; el nodo está entre los peores (8,4 mca)."


def test_pdf_with_50_reasons_at_one_point_does_not_fail():
    pdf = generate_plan_pdf(
        _plan(_alerts(50)),
        [],
        {"url": "https://ejemplo.invalid/v/abc", "vence_en": "2026-12-20T08:00:00-05:00"},
        "prueba",
    )
    text_value = _text(pdf)
    assert "Desviación entre telemetría y modelo × 50" in text_value.replace("\n", " ")


def test_pdf_with_a_row_taller_than_the_page_splits_it_across_pages():
    # 50 different reasons that are not grouped (e.g. audit findings): the row does not fit on a page and is split
    # instead of failing with LayoutError.
    others = [
        {
            "tipo": "auditoria",
            "texto": f"Hallazgo de auditoría número {i} con un texto largo para ocupar espacio en la celda.",
        }
        for i in range(50)
    ]
    pdf = generate_plan_pdf(
        _plan(others), [], {"url": "https://ejemplo.invalid/v/abc", "vence_en": "2026-12-20T08:00:00-05:00"}, "prueba"
    )
    assert _pages(pdf) >= 2
    text_value = _text(pdf)
    assert "número 0 " in text_value and "número 49 " in text_value


# ─────────────────────────── D-M2b-2: panel and link ───────────────────────────


def test_point_reasons_group_and_name_for_the_panel_and_the_link():
    m = visits.point_reasons(_alerts(38), None, None, None)
    assert len(m) == 1 and m[0]["texto"].startswith("Desviación entre telemetría y modelo × 38")


def test_grouping_is_idempotent():
    one = visits.group_reasons(_alerts(5))
    assert visits.group_reasons(one) == one


def test_suggestions_with_telemetry_alerts_use_the_name_and_are_grouped(db):
    from sqlalchemy import text

    network = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar()
    node = db.execute(
        text("SELECT id FROM nodes WHERE network_id = :r AND is_active ORDER BY id LIMIT 1"), {"r": network}
    ).scalar()
    ids = [
        db.execute(
            text("""
            INSERT INTO alerts (network_id, node_id, type, severity, description, origin, is_active)
            VALUES (:r, :n, 'desviacion_telemetria', 'alta', 'prueba F24d', 'telemetria', TRUE) RETURNING id
        """),
            {"r": network, "n": node},
        ).scalar()
        for _ in range(6)
    ]
    db.commit()
    try:
        cand: dict = {}
        visits._alert_reasons(db, network, cand)
        raw_values = [m for m in cand[node]["motivos"] if m.get("alerta_id") in ids]
        assert len(raw_values) == 6
        assert all("desviacion_telemetria" not in m["texto"] for m in raw_values)
        assert all(m["tipo_alerta"] == "desviacion_telemetria" for m in raw_values)
        grouped_items = [m for m in visits.group_reasons(raw_values)]
        assert len(grouped_items) == 1 and grouped_items[0]["conteo"] == 6
        assert grouped_items[0]["texto"].startswith(
            "Desviación entre telemetría y modelo × 6: alertas vigentes por telemetría"
        )
    finally:
        db.execute(text("DELETE FROM alerts WHERE id = ANY(:i)"), {"i": ids})
        db.commit()
