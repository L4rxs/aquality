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
from epanet.cartografia import caudales_medios, guardar_caudales, red_sin_caudales
from epanet.importer import importar
from scripts.generar_red_grande import CENTRO_LONLAT, generar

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


def _red_con_elementos() -> str:
    """Red sintética con una PRV, una TCV cerrada en [STATUS] y un hidrante en [TAGS]."""
    texto = generar(300, paso_hidraulico="1:00")
    texto = texto.replace(" VA00001\tJ0_0\tVN00001\t250\tTCV\t0\t0", " VA00001\tJ0_0\tVN00001\t250\tPRV\t30\t0", 1)
    texto = texto.replace(" VA00003\tJ0_1\tVN00003\t75\tTCV\t0\t0", " VA00003\tJ0_1\tVN00003\t75\tTCV\t4.5\t0", 1)
    texto = texto.replace("[TAGS]\nNODE\tJ0_0\tZ1\n", "[TAGS]\nNODE\tJ0_0\tHidrante esquina\n", 1)
    return texto.replace("[TAGS]", "[STATUS]\n VA00002\tClosed\n\n[TAGS]", 1)


@pytest.fixture
def red_f24a(db, tmp_path):
    """La red de ``_red_con_elementos`` importada en una transacción que se revierte."""
    ruta = tmp_path / "red.inp"
    ruta.write_text(_red_con_elementos(), encoding="utf-8")
    rid = db.execute(
        text("""
        INSERT INTO networks (code, name, is_active, georeference, source_crs)
        VALUES ('red_f24a', 'Red F24a', FALSE, CAST(:g AS JSONB), 'EPSG:9377') RETURNING id
    """),
        {"g": '{"metodo": "epsg", "crs": "EPSG:9377"}'},
    ).scalar_one()
    try:
        importar(str(ruta), "red_f24a", recreate=True, db=db)
        yield db, rid
    finally:
        db.rollback()


class TestMigracion0017:
    def test_columnas_y_tabla(self, db):
        columnas = {
            (t, c)
            for t, c in db.execute(
                text("""
                SELECT table_name, column_name FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name IN ('pipes', 'nodes', 'pipe_flows')
            """)
            )
        }
        assert {
            ("pipes", "valve_type"),
            ("pipes", "initial_status"),
            ("pipes", "setpoint"),
            ("nodes", "tag"),
            ("pipe_flows", "flow_lps"),
            ("pipe_flows", "velocity_ms"),
        } <= columnas

    def test_caudales_con_rls_por_red(self, db):
        rls = db.execute(text("SELECT relrowsecurity FROM pg_class WHERE relname = 'pipe_flows'")).scalar_one()
        assert rls is True
        politica = db.execute(
            text("SELECT qual FROM pg_policies WHERE tablename = 'pipe_flows' AND policyname = 'aq_isolation'")
        ).scalar_one()
        assert "aq_visible_networks" in politica


class TestAtributosImportados:
    def test_valvulas_estado_y_consigna(self, red_f24a):
        db, rid = red_f24a
        filas = {
            f.id: f
            for f in db.execute(
                text("""
                SELECT id, valve_type AS tipo_valvula, initial_status AS estado_inicial, setpoint AS consigna FROM pipes
                 WHERE network_id = :r AND id IN ('VA00001', 'VA00002', 'VA00003', 'VA00004')
            """),
                {"r": rid},
            )
        }
        assert filas["VA00001"].tipo_valvula == "PRV" and float(filas["VA00001"].consigna) == pytest.approx(30)
        assert filas["VA00002"].estado_inicial == "cerrada"
        assert filas["VA00003"].tipo_valvula == "TCV" and float(filas["VA00003"].consigna) == pytest.approx(4.5)
        # TCV de consigna 0: válvula de cierre (el mapa la dibuja desde la z17)
        assert filas["VA00004"].tipo_valvula == "TCV" and float(filas["VA00004"].consigna) == 0

    def test_etiqueta_del_hidrante_y_no_es_sector(self, red_f24a):
        db, rid = red_f24a
        etiqueta, sector = db.execute(
            text("SELECT tag AS etiqueta, sector FROM nodes WHERE network_id = :r AND id = 'J0_0'"), {"r": rid}
        ).one()
        assert etiqueta == "Hidrante esquina"
        assert sector is None


class TestCaudales:
    def test_caudales_medios_con_signo_y_ventana(self):
        pd = pytest.importorskip("pandas")

        class Resultados:
            link = {
                "flowrate": pd.DataFrame(
                    {"P1": [0.001, 0.003, 0.010], "P2": [-0.002, -0.002, float("nan")], "P3": [float("nan")] * 3},
                    index=[0, 3600, 7200],
                ),
                "velocity": pd.DataFrame(
                    {"P1": [0.1, -0.3, 1.0], "P2": [-0.2, -0.2, 0.2], "P3": [float("nan")] * 3}, index=[0, 3600, 7200]
                ),
            }

        medios = caudales_medios(Resultados(), 0, 7200)
        assert medios["P1"] == (pytest.approx(2.0), pytest.approx(0.2))
        assert medios["P2"] == (pytest.approx(-2.0), pytest.approx(0.2))
        # Un enlace sin ningún valor no se guarda (un paso NaN suelto no cuenta en la media)
        assert "P3" not in medios
        # Ventana sin pasos: toda la simulación
        todo = caudales_medios(Resultados(), 90000, 99000)
        assert todo["P1"][0] == pytest.approx(14 / 3) and todo["P2"][0] == pytest.approx(-2.0)

    def test_guardar_cambia_la_version_de_teselas_y_las_teselas_lo_traen(self, red_f24a):
        db, rid = red_f24a
        assert red_sin_caudales(db, rid)
        antes = db.execute(
            text("SELECT tiles_version AS teselas_version FROM networks WHERE id = :r"), {"r": rid}
        ).scalar_one()
        n = guardar_caudales(db, rid, None, {"VA00001": (12.5, 0.8), "NO_EXISTE": (1.0, 1.0)})
        assert n == 2
        assert not red_sin_caudales(db, rid)
        assert db.execute(text("SELECT count(*) FROM pipe_flows WHERE network_id = :r"), {"r": rid}).scalar_one() == 1
        despues = db.execute(
            text("SELECT tiles_version AS teselas_version FROM networks WHERE id = :r"), {"r": rid}
        ).scalar_one()
        assert despues != antes
        tuberias = db.execute(
            text("SELECT mvt_network_pipes(:z, :x, :y, json_build_object('red', :r))"),
            dict(zip("zxy", _tesela(*CENTRO_LONLAT, 14), strict=True), r=rid),
        ).scalar_one()
        for clave in (b"caudal_lps", b"velocidad_ms", b"tipo_valvula", b"estado_inicial", b"consigna"):
            assert clave in bytes(tuberias)

    def test_teselas_de_nodos_traen_el_elemento(self, red_f24a):
        db, rid = red_f24a
        lon, lat = db.execute(
            text("SELECT ST_X(geom), ST_Y(geom) FROM nodes WHERE network_id = :r AND id = 'J0_0'"), {"r": rid}
        ).one()
        nodos = db.execute(
            text("SELECT mvt_network_nodes(:z, :x, :y, json_build_object('red', :r))"),
            dict(zip("zxy", _tesela(lon, lat, 16), strict=True), r=rid),
        ).scalar_one()
        assert b"elemento" in bytes(nodos) and b"hidrante" in bytes(nodos)


class TestSectoresApi:
    def _red_con_sectores(self, client, admin_token):
        r = client.get("/api/v1/redes/", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 200
        return r.json()

    def test_geojson_de_sectores(self, client, admin_token):
        redes = self._red_con_sectores(client, admin_token)
        if not redes:
            pytest.skip("sin redes en la base de pruebas")
        r = client.get(f"/api/v1/redes/{redes[0]['id']}/sectores", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 200
        cuerpo = r.json()
        assert cuerpo["type"] == "FeatureCollection"
        for f in cuerpo["features"]:
            assert set(f["properties"]) == {"codigo", "nombre", "nodos"}
            assert f["geometry"]["type"] in ("Polygon", "MultiPolygon")

    def test_red_inexistente_404(self, client, admin_token):
        r = client.get("/api/v1/redes/987654321/sectores", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 404

    def test_sin_sesion_401(self, client):
        assert client.get("/api/v1/redes/1/sectores").status_code == 401

    def test_operador_puede_leer(self, client, admin_token, operador_token):
        redes = self._red_con_sectores(client, admin_token)
        if not redes:
            pytest.skip("sin redes en la base de pruebas")
        r = client.get(
            f"/api/v1/redes/{redes[0]['id']}/sectores", headers={"Authorization": f"Bearer {operador_token}"}
        )
        assert r.status_code in (200, 404)  # 404 si el operador es de otra organización (RLS)
