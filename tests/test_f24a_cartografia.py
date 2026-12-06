# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F24a · sistema visual y cartografía de la red.

- etiquetas completas de ``[TAGS]`` (con espacios, con o sin comillas) y su aviso;
- atributos de cartografía del importador (tipo, estado y consigna de válvulas, etiqueta);
- caudales medios por tubería y su versión de teselas;
- teselas con elemento, caudal y velocidad; polígonos de sector por la API.

Todo lo que escribe en la base va en una transacción que se revierte.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest
from sqlalchemy import text

from api.services.ingesta.informe import construir_informe
from api.services.ingesta.lector import leer_inp
from api.services.ingesta.sectores import aviso_tags_sin_comillas, leer_tags, resumen_sectores
from scripts.generar_red_grande import generar

RAIZ = Path(__file__).resolve().parent.parent


def _con_tags(texto: str, nuevo: dict[str, str]) -> str:
    """Cambia la etiqueta de los nudos de ``generar`` según su sector (Z1…Z5 → ``nuevo``)."""
    salida = []
    for ln in texto.splitlines():
        if ln.startswith("NODE"):
            partes = ln.split("\t")
            ln = f"{partes[0]}\t{partes[1]}\t{nuevo.get(partes[2], partes[2])}"
        salida.append(ln)
    return "\n".join(salida)


class TestEtiquetasCompletas:
    """Corrección de la verificación de F24a: en v9 los sectores salían como "San", "Bella", "20"."""

    def test_nombres_con_espacios_sin_comillas_se_leen_enteros_y_se_avisan(self):
        texto = _con_tags(generar(300), {"Z1": "San Jose", "Z2": "Bella  Vista", "Z3": "20 de Julio"})
        leido = leer_inp(texto.encode())
        codigos = resumen_sectores(leido.wn)["codigos"]
        assert {"San Jose", "Bella Vista", "20 de Julio"} <= set(codigos)
        assert not {"San", "Bella", "20"} & set(codigos)
        assert leido.tags_sin_comillas and all(" " in x["etiqueta"] for x in leido.tags_sin_comillas)
        aviso = aviso_tags_sin_comillas(leido.tags_sin_comillas)
        assert aviso is not None and aviso["codigo"] == "ETIQUETAS_CON_ESPACIOS"
        assert aviso["severidad"] == "advertencia" and "comillas" in aviso["mensaje"]
        assert aviso["ejemplos"][0].startswith("línea ")

    def test_nombres_entre_comillas_se_leen_sin_comillas_y_sin_aviso(self):
        texto = _con_tags(generar(300), {"Z1": '"San Jose"', "Z2": '"Bella Vista"'})
        leido = leer_inp(texto.encode())
        codigos = resumen_sectores(leido.wn)["codigos"]
        assert {"San Jose", "Bella Vista"} <= set(codigos)
        assert not any('"' in c for c in codigos)
        assert leido.tags_sin_comillas == []
        assert aviso_tags_sin_comillas(leido.tags_sin_comillas) is None

    def test_una_palabra_no_cambia_ni_avisa(self):
        leido = leer_inp(generar(300).encode())
        assert resumen_sectores(leido.wn)["codigos"] == ["Z1", "Z2", "Z3", "Z4", "Z5"]
        assert leido.tags_sin_comillas == []

    def test_leer_tags_enlaces_y_lineas_raras(self):
        class Sec:
            secciones = {
                "[TAGS]": [
                    (10, 'LINK  P1  "Tramo norte"'),
                    (11, "NODE  N1  Hidrante   esquina"),
                    (12, "NODE  N2"),
                    (13, "OTRO  X  y"),
                    (14, 'NODE  N3  "sin cierre'),
                ]
            }

        etiquetas, avisos = leer_tags(Sec())
        assert etiquetas == {
            ("LINK", "P1"): "Tramo norte",
            ("NODE", "N1"): "Hidrante esquina",
            ("NODE", "N3"): "sin cierre",
        }
        assert [a["linea"] for a in avisos] == [11]

    def test_el_informe_previo_lo_avisa(self):
        texto = _con_tags(generar(300), {"Z1": "San Jose"})
        informe = construir_informe(texto.encode(), "red.inp")
        codigos = [p["codigo"] for p in informe["diagnostico"]["problemas"]]
        assert "ETIQUETAS_CON_ESPACIOS" in codigos
        assert "San Jose" in informe["sectores"]["codigos"]

    def test_red_de_demostracion_v9_tiene_nombres_completos(self):
        inp = RAIZ / "epanet" / "modelos" / "red_cerete_profesional_v9" / "red_activa.inp"
        if not inp.exists():
            pytest.skip("la red v9 no está en este entorno")
        codigos = resumen_sectores(leer_inp(inp.read_bytes()).wn)["codigos"]
        assert {"San Jose", "Bella Vista", "20 de Julio", "Zona Comercial"} <= set(codigos)


def _tesela(lon: float, lat: float, z: int) -> tuple[int, int, int]:
    n = 2**z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return z, x, y
