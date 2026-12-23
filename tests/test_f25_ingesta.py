# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F25 · Servicio único de ingesta: codificación, sistemas de coordenadas,
fidelidad del modelo, informe previo, pasos de tiempo y escala.

Usa los casos sintéticos versionados de ``tests/corpus/sinteticos`` (obra
propia) y las redes que trae WNTR instalado (Revised BSD).
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import wntr
from pyproj import CRS
from sqlalchemy import text

from api.services.ingesta import codificacion, crs
from api.services.ingesta.informe import construir_informe, resolver_georreferencia
from api.services.ingesta.lector import ErrorLectura, leer_inp
from epanet import importer
from epanet.simulator import PASO_RESULTADOS_S, ajustar_tiempos, extract_results

RAIZ = Path(__file__).resolve().parent.parent
SINTETICOS = RAIZ / "tests" / "corpus" / "sinteticos"
WNTR_REDES = Path(wntr.__file__).parent / "library" / "networks"
FRONT = RAIZ / "frontend" / "aquality-web" / "src"


def _leer(nombre: str) -> bytes:
    return (SINTETICOS / nombre).read_bytes()


def _informe(nombre: str) -> dict:
    return construir_informe(_leer(nombre), nombre)


# ─── Corpus sintético ───────────────────────────────────────────────────────


def test_los_sinteticos_versionados_son_los_que_genera_el_script():
    r = subprocess.run(
        [sys.executable, str(RAIZ / "tests" / "corpus" / "generar_sinteticos.py"), "--revisar"],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr


# ─── Medidas que el modelo no trae ──────────────────────────────────────────


def _cerete_with(old: str, new: str) -> bytes:
    text = _leer("magna_9377_cerete.inp").decode("utf-8")
    assert text.count(old) == 1
    return text.replace(old, new).encode("utf-8")


class TestMissingMeasures:
    """E0p: válvulas y bombas se guardaban con 100 m, 100 mm y C=120 que el .inp no trae."""

    WITH_VALVE = _cerete_with("[EMITTERS]", " V1  N1  N6  150  TCV  0  0\n\n[EMITTERS]")

    def test_valves_and_pumps_keep_missing_measures_empty(self, tmp_path):
        inp = tmp_path / "con_valvula.inp"
        inp.write_bytes(self.WITH_VALVE)
        links = {e.id: e for e in importer.leer_modelo(inp).enlaces}
        measures = {i: (links[i].longitud_m, links[i].diametro_mm, links[i].rugosidad) for i in ("B1", "V1", "T1")}
        assert measures["B1"] == (None, None, None)
        assert measures["V1"] == (None, pytest.approx(150), None)
        assert measures["T1"] == pytest.approx((150, 150, 140))

    def test_empty_measures_are_stored_as_null(self, db, tmp_path):
        inp = tmp_path / "con_valvula.inp"
        inp.write_bytes(self.WITH_VALVE)
        db.execute(text("INSERT INTO redes (nombre, codigo) VALUES ('E0p medidas', 'e0p_medidas')"))
        importer.importar(str(inp), "e0p_medidas", db=db)
        rows = db.execute(
            text("""
            SELECT t.tipo, count(*), count(longitud_m), count(diametro_mm), count(diametro_pulgadas), count(rugosidad)
              FROM tuberias t JOIN redes r ON r.id = t.red_id
             WHERE r.codigo = 'e0p_medidas' GROUP BY t.tipo ORDER BY t.tipo
        """)
        ).all()
        assert [tuple(r) for r in rows] == [
            ("pipe", 18, 18, 18, 18, 18),
            ("pump", 1, 0, 0, 0, 0),
            ("valve", 1, 0, 1, 1, 0),
        ]

    def test_report_says_which_measures_are_missing(self):
        report = construir_informe(self.WITH_VALVE, "con_valvula.inp")
        said = [r for r in report["respetado"] if "«Sin datos»" in r]
        assert len(said) == 2 and said[0].startswith("Válvulas (1)") and said[1].startswith("Bombas (1)")

    def test_report_names_the_valve_without_diameter(self):
        contents = self.WITH_VALVE.replace(b" V1  N1  N6  150", b" V1  N1  N6  0")
        problems = {p["codigo"]: p for p in construir_informe(contents, "v.inp")["diagnostico"]["problemas"]}
        assert problems["VALVULA_SIN_DIAMETRO"]["ejemplos"] == ["V1"]

    @pytest.mark.parametrize(
        ("row", "code"),
        [
            ("0  150  140.0", "LONGITUD_NO_POSITIVA"),
            ("150  150  0", "RUGOSIDAD_NO_POSITIVA"),
        ],
    )
    def test_pipe_with_zero_measure_blocks_the_import(self, row, code):
        contents = _cerete_with("T1  N1  N2  150  150  140.0", f"T1  N1  N2  {row}")
        report = construir_informe(contents, "t.inp")
        assert not report["apto"]
        assert {p["codigo"]: p["ejemplos"] for p in report["diagnostico"]["problemas"]}[code] == ["T1"]

    @pytest.mark.parametrize("row", ["150  150", "150", "150  0  140.0"])
    def test_pipe_with_missing_column_or_zero_diameter_is_not_read(self, row):
        with pytest.raises(ErrorLectura):
            leer_inp(_cerete_with("T1  N1  N2  150  150  140.0  0  Open", f"T1  N1  N2  {row}"))


# ─── Codificación ───────────────────────────────────────────────────────────


class TestCodificacion:
    @pytest.mark.parametrize(
        ("contenido", "esperada"),
        [
            (b"[TITLE]\nRed\n", "UTF-8"),
            ("[TITLE]\nCañería\n".encode(), "UTF-8"),
            (b"\xef\xbb\xbf[TITLE]\nRed\n", "UTF-8"),
            ("[TITLE]\nCañería\n".encode("latin-1"), "ISO-8859-1 (Latin-1)"),
            ("[TITLE]\n“Red” – Cali\n".encode("cp1252"), "Windows-1252"),
            ("[TITLE]\nRed\n".encode("utf-16"), "UTF-16"),
        ],
    )
    def test_detecta(self, contenido, esperada):
        d = codificacion.decodificar(contenido)
        assert d.codificacion == esperada
        assert d.texto.lstrip("﻿").startswith("[TITLE]")

    def test_identificadores_latin1_exactos(self):
        leido = leer_inp(_leer("magna_3116_bogota_latin1.inp"))
        assert "Nudo_Ñ1" in leido.wn.node_name_list and "Cañería2" in leido.wn.node_name_list

    def test_identificadores_cp1252_exactos(self):
        leido = leer_inp(_leer("magna_3115_cali_cp1252.inp"))
        assert "N–1" in leido.wn.node_name_list
        assert leido.decodificado.codificacion == "Windows-1252"

    def test_el_modelo_guardado_es_utf8(self):
        # El .inp operativo se guarda en UTF-8 (WNTR solo lee UTF-8) con los mismos ids
        leido = leer_inp(_leer("magna_3116_bogota_latin1.inp"))
        assert "Nudo_Ñ1" in leido.texto_wntr
        leer_inp(leido.texto_wntr.encode("utf-8"))


# ─── Sistemas de coordenadas ────────────────────────────────────────────────


class TestCatalogoCRS:
    def test_cada_codigo_coincide_con_pyproj(self):
        cat = crs.catalogo()
        assert len(cat) >= 51
        for codigo, sistema in cat.items():
            oficial = CRS.from_user_input(codigo)
            assert sistema.nombre == oficial.name, codigo

    def test_estan_todos_los_origenes_vigentes(self):
        cat = crs.catalogo()
        for epsg in (9377, 3114, 3115, 3116, 3117, 3118, 4686, 4326, *range(6244, 6276)):
            assert f"EPSG:{epsg}" in cat
        assert "Origen-Nacional" in cat["EPSG:9377"].nombre

    def test_normaliza_codigos(self):
        assert crs.normalizar_codigo("epsg 3116") == "EPSG:3116"
        assert crs.normalizar_codigo("9377") == "EPSG:9377"

    def test_sistema_fuera_del_catalogo(self):
        with pytest.raises(crs.ErrorCRS, match="no soportado"):
            crs.validar_elegido("EPSG:2154", [(1e6, 1e6)])

    def test_sistema_que_saca_la_red_de_colombia(self):
        with pytest.raises(crs.ErrorCRS):
            crs.validar_elegido("EPSG:4326", [(2.35, 48.85), (2.36, 48.86)])


@pytest.mark.parametrize(
    ("archivo", "estado", "codigo", "lon", "lat"),
    [
        ("magna_9377_cerete.inp", "detectado", "EPSG:9377", -75.7924, 8.8842),
        ("wgs84_monteria_gpm_dw_emisores.inp", "detectado", "EPSG:4326", -75.8814, 8.7479),
        ("magna_3116_bogota_latin1.inp", "ambiguo", "EPSG:3116", -74.0817, 4.6097),
        ("magna_3115_cali_cp1252.inp", "ambiguo", "EPSG:3115", -76.5320, 3.4516),
        ("magna_3117_arauca.inp", "ambiguo", "EPSG:3117", -70.7617, 7.0847),
        ("magna_3118_puerto_carreno.inp", "ambiguo", "EPSG:3118", -67.4859, 6.1890),
        ("magna_3114_tumaco.inp", "ambiguo", "EPSG:3114", -78.7650, 1.8000),
    ],
)
def test_candidatos_y_ubicacion(archivo, estado, codigo, lon, lat):
    inf = _informe(archivo)
    c = inf["coordenadas"]
    assert c["estado"] == estado
    [cand] = [x for x in c["candidatos"] if x["codigo"] == codigo]
    # El primer nudo está en el punto de partida del caso; el centro de la red, a pocos cientos de metros
    assert cand["centro"]["lon"] == pytest.approx(lon, abs=0.01)
    assert cand["centro"]["lat"] == pytest.approx(lat, abs=0.01)
    leido = leer_inp(_leer(archivo))
    geo = resolver_georreferencia(leido, codigo, None, False)
    a_wgs = crs.transformador(geo)
    assert a_wgs is not None
    x, y = leido.wn.get_node(next(n for n in leido.wn.junction_name_list)).coordinates
    lon1, lat1 = a_wgs(x, y)
    assert lon1 == pytest.approx(lon, abs=1e-5) and lat1 == pytest.approx(lat, abs=1e-5)


def test_grilla_urbana_coincide_con_su_origen():
    # La grilla urbana de Medellín (EPSG:6257) coincide a < 10 m con el origen
    # Bogotá en esa ciudad: se ofrece como equivalente, no como otro sitio.
    c = _informe("magna_6257_medellin_urbana.inp")["coordenadas"]
    [bogota] = [x for x in c["candidatos"] if x["codigo"] == "EPSG:3116"]
    assert "EPSG:6257" in bogota["equivalentes"]


def test_puntos_de_control():
    leido = leer_inp(_leer("coordenadas_locales.inp"))
    puntos = [
        {"nodo": "N1", "lon": -75.7924, "lat": 8.8842},
        {"nodo": "N4", "lon": -75.788288, "lat": 8.8842},
    ]
    geo = resolver_georreferencia(leido, None, puntos, False)
    assert geo["metodo"] == "puntos_control" and geo["escala"] == pytest.approx(3, rel=0.01)
    with pytest.raises(crs.ErrorCRS):
        resolver_georreferencia(leido, None, puntos[:1], False)


# ─── Informe previo y fidelidad ─────────────────────────────────────────────


# Factor de cada unidad de caudal de EPANET a m³/s (manual de EPANET 2.2, tabla de unidades)
FACTOR_M3S = {
    "LPS": 1e-3,
    "LPM": 1e-3 / 60,
    "MLD": 1e3 / 86400,
    "CMH": 1 / 3600,
    "CMD": 1 / 86400,
    "CFS": 0.0283168466,
    "GPM": 6.30901964e-5,
    "MGD": 0.0438126364,
    "IMGD": 0.0526167824,
    "AFD": 0.0142764101,
}


@pytest.mark.parametrize("unidad", list(FACTOR_M3S))
def test_las_diez_unidades_de_caudal_se_leen_convierten_y_simulan(unidad):
    """El mismo modelo con cada unidad: el informe la nombra, la demanda se convierte y simula."""
    texto = _leer("magna_9377_cerete.inp").decode("utf-8").replace(" UNITS LPS", f" UNITS {unidad}")
    inf = construir_informe(texto.encode("utf-8"), f"unidades_{unidad}.inp")
    assert inf["modelo"]["unidades_caudal"] == unidad
    assert inf["simulacion_prueba"]["ok"], inf["simulacion_prueba"]
    leido = leer_inp(texto.encode("utf-8"))
    original = leer_inp(_leer("magna_9377_cerete.inp"))
    for nombre in original.wn.junction_name_list:
        base_lps = original.wn.get_node(nombre).demand_timeseries_list[0].base_value / 1e-3
        base = leido.wn.get_node(nombre).demand_timeseries_list[0].base_value
        assert base == pytest.approx(base_lps * FACTOR_M3S[unidad], rel=1e-4)


class TestFidelidad:
    def test_gpm_dw_emisores_valvulas_reglas_edad(self):
        inf = _informe("wgs84_monteria_gpm_dw_emisores.inp")
        m, e = inf["modelo"], inf["elementos"]
        assert (m["unidades_caudal"], m["formula_perdidas"]) == ("GPM", "D-W")
        assert e["valvulas_por_tipo"] == {"PRV": 1, "PSV": 1, "PBV": 1, "FCV": 1, "TCV": 1, "GPV": 1}
        assert e["emisores"] == 2 and e["reglas"] == 1 and e["controles"] == 2
        assert m["calidad"]["parametro"] == "AGE"
        assert m["tiempos"]["paso_hidraulico_s"] == 900
        assert inf["simulacion_prueba"]["ok"] and inf["apto"]
        assert not [n for n in inf["no_soportado"] if n["elemento"] == "Avisos de lectura"]
        assert [n for n in inf["no_soportado"] if n["elemento"] == "Duración"]  # pide 48 h

    def test_pdd_y_cloro(self):
        inf = _informe("magna_9377_cmh_pdd_cloro.inp")
        assert inf["modelo"]["modelo_demanda"] == "PDA"
        assert inf["modelo"]["pdd"] == {"presion_minima": 2.0, "presion_requerida": 15.0, "exponente": 0.5}
        assert inf["modelo"]["calidad"]["parametro"] == "CHEMICAL"
        assert any("PDA" in r for r in inf["respetado"])
        assert not [n for n in inf["no_soportado"] if n["elemento"] == "Duración"]  # 24 h justas

    def test_leakage_se_declara_y_no_impide_importar(self):
        inf = _informe("epanet23_leakage.inp")
        [leak] = [n for n in inf["no_soportado"] if n["elemento"] == "[LEAKAGE]"]
        assert "EPANET 2.3" in leak["detalle"]
        assert inf["apto"]

    def test_bloqueante(self):
        inf = _informe("bloqueante_sin_fuente.inp")
        assert not inf["apto"] and not inf["simulacion_prueba"]["ok"]
        assert inf["diagnostico"]["bloqueantes"] >= 1

    def test_sin_coordenadas(self):
        inf = _informe("sin_coordenadas.inp")
        assert inf["coordenadas"]["estado"] == "sin_coordenadas"
        assert inf["apto"]

    @pytest.mark.parametrize("red", ["Net1.inp", "Net2.inp", "Net3.inp", "Net6.inp", "ky10.inp", "ky4.inp"])
    def test_redes_de_wntr(self, red):
        inf = construir_informe((WNTR_REDES / red).read_bytes(), red)
        assert inf["apto"], inf["diagnostico"]
        assert inf["coordenadas"]["estado"] in ("locales", "sin_coordenadas")

    def test_archivo_que_no_es_un_modelo(self):
        with pytest.raises(ErrorLectura):
            leer_inp(b"[TITLE]\nnada\n")
        with pytest.raises(ErrorLectura):
            leer_inp(b"")


# ─── Importador y simulador ─────────────────────────────────────────────────


class TestImportadorYSimulador:
    def test_dw_se_guarda_en_mm(self):
        leido = leer_inp(_leer("wgs84_monteria_gpm_dw_emisores.inp"))
        modelo = importer.modelo_desde_wntr(leido.wn)
        t1 = next(e for e in modelo.enlaces if e.id == "T1")
        # 5 milipiés (D-W en GPM) = 1.524 mm
        assert t1.rugosidad == pytest.approx(1.524, rel=1e-3)

    def test_sin_coordenadas_no_inventa_cero_cero(self):
        leido = leer_inp(_leer("sin_coordenadas.inp"))
        modelo = importer.modelo_desde_wntr(leido.wn, con_coordenadas=set())
        assert modelo.nodos_sin_coordenadas == len(modelo.nodos)
        assert all(n.x is None and n.y is None for n in modelo.nodos)

    def test_no_fuerza_el_paso_hidraulico(self):
        wn = leer_inp(_leer("wgs84_monteria_gpm_dw_emisores.inp")).wn
        ajustar_tiempos(wn, 24)
        assert wn.options.time.hydraulic_timestep == 900
        assert wn.options.time.report_timestep == PASO_RESULTADOS_S
        assert wn.options.time.duration == 24 * 3600

    def test_paso_mayor_de_una_hora_se_reduce(self):
        wn = wntr.network.WaterNetworkModel(str(WNTR_REDES / "Net1.inp"))
        wn.options.time.hydraulic_timestep = 7200
        ajustar_tiempos(wn, 24)
        assert wn.options.time.hydraulic_timestep == PASO_RESULTADOS_S

    def test_resultados_horarios_con_paso_de_15_min_y_edad_del_agua(self, tmp_path):
        wn = leer_inp(_leer("wgs84_monteria_gpm_dw_emisores.inp")).wn
        ajustar_tiempos(wn, 24)
        res = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=str(tmp_path / "sim"))
        for hora in (0, 1, 12, 23):
            filas = extract_results(res, wn, hora)
            assert len(filas) == len(wn.node_name_list)
        filas = extract_results(res, wn, 12)
        edades = [f["edad_agua"] for f in filas if f["edad_agua"] is not None]
        assert edades and max(edades) > 0
        assert all(f["calidad"] is None for f in filas)

    def test_cloro_se_guarda_como_calidad(self, tmp_path):
        wn = leer_inp(_leer("magna_9377_cmh_pdd_cloro.inp")).wn
        ajustar_tiempos(wn, 24)
        filas = extract_results(wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=str(tmp_path / "sim")), wn, 6)
        assert any((f["calidad"] or 0) > 0 for f in filas)
        assert all(f["edad_agua"] is None for f in filas)


# ─── Escala ─────────────────────────────────────────────────────────────────


class TestEscala:
    def test_frontend_sin_topes_fijos(self):
        nodos = (FRONT / "hooks/useNodosRed.ts").read_text(encoding="utf-8")
        tele = (FRONT / "hooks/useTelecontrol.ts").read_text(encoding="utf-8")
        assert "limit: 5000" not in nodos and "traerTodasLasPaginas" in nodos
        assert "limit: 1000" not in tele and "traerTodasLasPaginas" in tele
        # useTelecontrol.ts conserva sus finales de línea CRLF
        assert b"\r\n" in (FRONT / "hooks/useTelecontrol.ts").read_bytes()

    def test_paginacion_por_cursor(self, client, admin_token):
        h = {"Authorization": f"Bearer {admin_token}"}
        vistos: list[str] = []
        cursor = None
        for _ in range(100):
            params = {"red_id": 1, "limit": 500, **({"despues_de": cursor} if cursor else {})}
            r = client.get("/api/v1/red/nodos", params=params, headers=h)
            assert r.status_code == 200, r.text
            d = r.json()
            vistos += [f["properties"]["id"] for f in d["features"]]
            cursor = d["siguiente"]
            if cursor is None:
                break
        assert len(vistos) == len(set(vistos))
        total = client.get("/api/v1/red/nodos", params={"red_id": 1, "limit": 10000}, headers=h).json()
        assert total["count"] == len(vistos)
        assert total["count"] > 0

    def test_enlaces_paginados(self, client, admin_token):
        h = {"Authorization": f"Bearer {admin_token}"}
        r = client.get("/api/v1/red/tuberias", params={"red_id": 1, "limit": 2}, headers=h).json()
        assert r["count"] == 2 and r["siguiente"] == r["features"][-1]["properties"]["id"]
        r2 = client.get(
            "/api/v1/red/tuberias", params={"red_id": 1, "limit": 2, "despues_de": r["siguiente"]}, headers=h
        ).json()
        assert not {f["properties"]["id"] for f in r2["features"]} & {f["properties"]["id"] for f in r["features"]}

    def test_el_limite_ya_no_es_5000(self, client, admin_token):
        h = {"Authorization": f"Bearer {admin_token}"}
        assert client.get("/api/v1/red/nodos", params={"limit": 10000}, headers=h).status_code == 200
        assert client.get("/api/v1/red/tuberias", params={"limit": 10000}, headers=h).status_code == 200

    def test_martin_sirve_las_capas_base(self):
        martin = (RAIZ / "martin" / "config.yaml").read_text(encoding="utf-8")
        assert "mvt_nodos" in martin and "mvt_tuberias" in martin


# ─── Reglas del plan ────────────────────────────────────────────────────────


def test_router_de_redes_sin_sql():
    fuente = (RAIZ / "src" / "api" / "routers" / "redes.py").read_text(encoding="utf-8")
    assert not re.search(r"\btext\(|execute\(|SELECT |INSERT |UPDATE ", fuente)
    assert fuente.count("require_role") >= 7


def test_no_queda_el_endpoint_viejo():
    for raiz in (RAIZ / "src", FRONT):
        for p in raiz.rglob("*.py" if raiz.name == "src" else "*.ts*"):
            assert "upload-inp" not in p.read_text(encoding="utf-8", errors="ignore"), p


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="requiere la base")
def test_migracion_0003_marca_cereté_como_demostracion(db):
    from sqlalchemy import text

    filas = dict(
        db.execute(
            text("SELECT codigo, es_demostracion FROM redes WHERE codigo IN ('cerete', 'red_cerete_profesional_v9')")
        ).all()
    )
    assert filas and all(filas.values())
