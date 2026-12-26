# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F24d (D-M2b-1, D-M2b-2): motivos del plan de visita agrupados, con nombre para personas,
y un PDF que no falla aunque un punto tenga muchos motivos.

Caso de la reverificación M2b: el plan 44 incluía BQ_20_DE_JULIO con 38 motivos
"Alerta vigente de desviacion_telemetria por telemetría #…"; la fila medía 738 pt y el
marco de la página 504 pt, y ReportLab respondía LayoutError (500).
"""

from __future__ import annotations

import re

from api.services import visitas
from api.services.visitas_pdf import generar_pdf_plan
from tests.f27_firma_util import texto_pdf


def _alertas(n: int, desde: int = 100, tipo: str = "desviacion_telemetria", origen: str = "telemetría") -> list[dict]:
    """Motivos como los guardaba la plataforma antes de F24d (solo el texto y el id)."""
    return [
        {
            "tipo": "alerta",
            "alerta_id": desde + i,
            "texto": f"Alerta vigente de {tipo} por {origen} #{desde + i}: entre los peores nodos.",
        }
        for i in range(n)
    ]


def _plan(motivos: list[dict]) -> dict:
    punto = {
        "id": 1,
        "numero": 1,
        "nodo_id": "BQ_20_DE_JULIO",
        "origen": "sugerido",
        "motivos": motivos,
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
        "puntos": [punto],
    }


def _texto(pdf: bytes) -> str:
    return texto_pdf(pdf)


def _paginas(pdf: bytes) -> int:
    return len(re.findall(rb"/Type /Page\b", pdf))


def test_38_alertas_del_mismo_tipo_son_un_motivo_con_su_conteo():
    m = visitas.agrupar_motivos(_alertas(38))
    assert len(m) == 1
    assert m[0]["conteo"] == 38
    assert m[0]["texto"].startswith("Desviación entre telemetría y modelo × 38: alertas vigentes por telemetría")
    assert "desviacion_telemetria" not in m[0]["texto"]
    assert "#100, #101 … #137" in m[0]["texto"]


def test_agrupa_por_tipo_y_origen_y_conserva_los_otros_motivos_en_orden():
    conf = {"tipo": "confianza", "texto": "N1 · simulado: nunca se ha medido."}
    motivos = [conf, *_alertas(3), *_alertas(2, 500, "presión baja", "simulación"), *_alertas(1, 900)]
    m = visitas.agrupar_motivos(motivos)
    assert [x["tipo"] for x in m] == ["confianza", "alerta", "alerta"]
    assert m[1]["nombre"] == "Desviación entre telemetría y modelo" and m[1]["conteo"] == 4
    assert m[2]["nombre"] == "Presión baja" and m[2]["conteo"] == 2


def test_una_sola_alerta_lleva_su_nombre_y_su_valor():
    m = visitas.agrupar_motivos(
        [
            {
                "tipo": "alerta",
                "alerta_id": 7,
                "texto": "Alerta vigente de presión baja por simulación #7: entre los peores nodos (8,4 mca).",
            }
        ]
    )
    assert m[0]["texto"] == "Presión baja: alerta vigente por simulación #7; el nodo está entre los peores (8,4 mca)."


def test_pdf_con_50_motivos_en_un_punto_no_falla():
    pdf = generar_pdf_plan(
        _plan(_alertas(50)),
        [],
        {"url": "https://ejemplo.invalid/v/abc", "vence_en": "2026-12-20T08:00:00-05:00"},
        "prueba",
    )
    texto = _texto(pdf)
    assert "Desviación entre telemetría y modelo × 50" in texto.replace("\n", " ")


def test_pdf_con_una_fila_mas_alta_que_la_pagina_la_parte_entre_paginas():
    # 50 motivos distintos que no se agrupan (p. ej. hallazgos de auditoría): la fila no cabe
    # en una página y se parte en lugar de fallar con LayoutError.
    otros = [
        {
            "tipo": "auditoria",
            "texto": f"Hallazgo de auditoría número {i} con un texto largo para ocupar espacio en la celda.",
        }
        for i in range(50)
    ]
    pdf = generar_pdf_plan(
        _plan(otros), [], {"url": "https://ejemplo.invalid/v/abc", "vence_en": "2026-12-20T08:00:00-05:00"}, "prueba"
    )
    assert _paginas(pdf) >= 2
    texto = _texto(pdf)
    assert "número 0 " in texto and "número 49 " in texto


# ─────────────────────────── D-M2b-2: panel y enlace ───────────────────────────


def test_motivos_del_punto_agrupan_y_nombran_para_el_panel_y_el_enlace():
    m = visitas.motivos_del_punto(_alertas(38), None, None, None)
    assert len(m) == 1 and m[0]["texto"].startswith("Desviación entre telemetría y modelo × 38")


def test_agrupar_es_idempotente():
    una = visitas.agrupar_motivos(_alertas(5))
    assert visitas.agrupar_motivos(una) == una


def test_sugerencias_con_alertas_de_telemetria_usan_el_nombre_y_se_agrupan(db):
    from sqlalchemy import text

    red = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar()
    nodo = db.execute(
        text("SELECT id FROM nodes WHERE network_id = :r AND is_active ORDER BY id LIMIT 1"), {"r": red}
    ).scalar()
    ids = [
        db.execute(
            text("""
            INSERT INTO alerts (network_id, node_id, type, severity, description, origin, is_active)
            VALUES (:r, :n, 'desviacion_telemetria', 'alta', 'prueba F24d', 'telemetria', TRUE) RETURNING id
        """),
            {"r": red, "n": nodo},
        ).scalar()
        for _ in range(6)
    ]
    db.commit()
    try:
        cand: dict = {}
        visitas._motivos_alertas(db, red, cand)
        crudos = [m for m in cand[nodo]["motivos"] if m.get("alerta_id") in ids]
        assert len(crudos) == 6
        assert all("desviacion_telemetria" not in m["texto"] for m in crudos)
        assert all(m["tipo_alerta"] == "desviacion_telemetria" for m in crudos)
        agrupados = [m for m in visitas.agrupar_motivos(crudos)]
        assert len(agrupados) == 1 and agrupados[0]["conteo"] == 6
        assert agrupados[0]["texto"].startswith(
            "Desviación entre telemetría y modelo × 6: alertas vigentes por telemetría"
        )
    finally:
        db.execute(text("DELETE FROM alerts WHERE id = ANY(:i)"), {"i": ids})
        db.commit()
