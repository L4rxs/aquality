# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F27 · paso 0A: correcciones de la verificación de F25 + F26 + F8 en el PC del usuario.

- teselas por red y por versión (Martin no sirve teselas viejas tras importar);
- nivel de detalle por zoom en las teselas;
- sectores de ``[TAGS]`` importados;
- sugerencia de "red de demostración" según el título;
- guía 5.6: Valkey en un volumen propio y aprovisionamiento idempotente de Grafana.

Todo dentro de una transacción que se revierte: no queda ninguna red nueva.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest
import yaml
from sqlalchemy import text

from api.services.ingestion.import_report import build_report, suggests_demo
from api.services.ingestion.reader import read_inp
from api.services.ingestion.sectors import sectors_from_tags, sectors_summary
from epanet.importer import import_network
from scripts.generate_large_network import CENTER_LONLAT, generate

RAIZ = Path(__file__).resolve().parent.parent


def _tesela(lon: float, lat: float, z: int) -> tuple[int, int, int]:
    n = 2**z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return z, x, y


@pytest.fixture
def red_temporal(db, tmp_path):
    """Una red sintética de ~300 nodos importada en una transacción que se revierte."""
    ruta = tmp_path / "red.inp"
    ruta.write_text(generate(300, hydraulic_step="1:00"), encoding="utf-8")
    mid = db.execute(
        text("""
        INSERT INTO networks (code, name, is_active, georeference, source_crs)
        VALUES ('red_f27_paso0', 'Red F27 paso 0', FALSE, CAST(:g AS JSONB), 'EPSG:9377') RETURNING id
    """),
        {"g": '{"metodo": "epsg", "crs": "EPSG:9377"}'},
    ).scalar_one()
    try:
        yield db, mid, ruta
    finally:
        db.rollback()


def _bytes_tesela(db, funcion: str, z: int, x: int, y: int, red: int) -> int:
    return db.execute(
        text(f"SELECT length({funcion}(:z, :x, :y, json_build_object('red', :r)))"),  # noqa: S608 - nombre fijo
        {"z": z, "x": x, "y": y, "r": red},
    ).scalar_one()


class TestTeselasPorRed:
    def test_la_version_cambia_en_cada_importacion(self, red_temporal):
        db, mid, ruta = red_temporal
        version = lambda: db.execute(  # noqa: E731
            text("SELECT tiles_version AS teselas_version FROM networks WHERE id = :m"), {"m": mid}
        ).scalar_one()
        antes = version()
        import_network(str(ruta), "red_f27_paso0", recreate=True, db=db)
        v1 = version()
        import_network(str(ruta), "red_f27_paso0", recreate=True, db=db)
        assert antes != v1 != version()
        assert len(v1) == 12

    def test_las_teselas_traen_solo_la_red_pedida(self, red_temporal):
        db, mid, ruta = red_temporal
        import_network(str(ruta), "red_f27_paso0", recreate=True, db=db)
        z, x, y = _tesela(*CENTER_LONLAT, 15)
        assert _bytes_tesela(db, "mvt_network_nodes", z, x, y, mid) > 0
        assert _bytes_tesela(db, "mvt_network_pipes", z, x, y, mid) > 0
        assert _bytes_tesela(db, "mvt_network_nodes", z, x, y, -1) == 0

    def test_nivel_de_detalle_por_zoom(self, red_temporal):
        """Por debajo de la z13 no van las uniones ni las tuberías de distribución (< 150 mm)."""
        db, mid, ruta = red_temporal
        import_network(str(ruta), "red_f27_paso0", recreate=True, db=db)
        n13 = db.execute(
            text("""
            SELECT count(*) FROM nodes WHERE network_id = :m AND lower(type) IN ('tank', 'reservoir')
        """),
            {"m": mid},
        ).scalar_one()
        assert n13 == 2
        z, x, y = _tesela(*CENTER_LONLAT, 15)
        alto = _bytes_tesela(db, "mvt_network_nodes", z, x, y, mid)
        z12 = _tesela(*CENTER_LONLAT, 12)
        bajo = _bytes_tesela(db, "mvt_network_nodes", *z12, mid)
        assert bajo < alto / 10
        tub_alto = _bytes_tesela(db, "mvt_network_pipes", *_tesela(*CENTER_LONLAT, 13), mid)
        tub_bajo = _bytes_tesela(db, "mvt_network_pipes", *z12, mid)
        assert tub_bajo < tub_alto

    def test_martin_publica_las_funciones(self):
        config = yaml.safe_load((RAIZ / "martin" / "config.yaml").read_text())
        assert set(config["postgres"]["functions"]) == {"mvt_red_nodos", "mvt_red_tuberias"}
        assert not config["postgres"].get("tables")  # F13: sin las vistas de todas las redes

    def test_api_entrega_la_version(self, client, admin_token):
        r = client.get("/api/v1/redes/", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 200
        assert all(isinstance(red.get("teselas_version"), str) for red in r.json())


class TestSectores:
    def test_sectores_de_tags_se_importan_con_poligono(self, red_temporal):
        db, mid, ruta = red_temporal
        import_network(str(ruta), "red_f27_paso0", recreate=True, db=db)
        filas = db.execute(
            text("""
            SELECT code AS codigo, nodes AS nodos, ST_GeometryType(geom), is_active AS activo FROM hydraulic_sectors
             WHERE network_id = :m ORDER BY code
        """),
            {"m": mid},
        ).fetchall()
        assert [f[0] for f in filas] == ["Z1", "Z2", "Z3", "Z4", "Z5"]
        assert all(f[2] == "ST_Polygon" and f[3] for f in filas)
        con_sector = db.execute(
            text("SELECT count(*) FROM nodes WHERE network_id = :m AND sector IS NOT NULL"), {"m": mid}
        ).scalar_one()
        assert con_sector == sum(f[1] for f in filas)

    def test_informe_previo_cuenta_los_sectores(self):
        leido = read_inp(generate(300).encode())
        resumen = sectors_summary(leido.wn)
        assert resumen["detectados"] == 5 and resumen["codigos"] == ["Z1", "Z2", "Z3", "Z4", "Z5"]
        assert "5 sectores" in resumen["mensaje"]

    def test_hidrantes_no_son_sectores_y_pocas_etiquetas_no_inventan_sectores(self):
        texto = generate(300)
        solo_hidrantes = "\n".join(
            ln.replace("\tZ1", "\tHIDRANTE").replace("\tZ2", "\tHIDRANTE") if ln.startswith("NODE") else ln
            for ln in texto.splitlines()
        )
        wn = read_inp(solo_hidrantes.encode()).wn
        assert "HIDRANTE" not in set(sectors_from_tags(wn).values())
        un_sector = "\n".join(
            ln.split("\t")[0] + "\t" + ln.split("\t")[1] + "\tZ1" if ln.startswith("NODE") else ln
            for ln in texto.splitlines()
        )
        assert sectors_from_tags(read_inp(un_sector.encode()).wn) == {}

    def test_sensores_tanques_y_puntos_aislados_no_son_sectores(self):
        """F27b (D-F11-1): 5 sectores con etiquetas de sensores, la PTAP y puntos sueltos siguen siendo 5."""
        lineas, n = [], 0
        for ln in generate(300).splitlines():
            if ln.startswith("NODE") and n < 22:
                partes = ln.split("\t")
                tag = ["SENSOR_P", "PTAP_", "MP", "TANQUE_"][n % 4] + str(n)
                ln, n = f"{partes[0]}\t{partes[1]}\t{tag}", n + 1
            lineas.append(ln)
        resumen = sectors_summary(read_inp("\n".join(lineas).encode()).wn)
        assert resumen["detectados"] == 5 and resumen["codigos"] == ["Z1", "Z2", "Z3", "Z4", "Z5"]
        assert len(resumen["etiquetas_descartadas"]) == 22
        assert any("un punto, no un sector" in m for m in resumen["etiquetas_descartadas"].values())
        assert any("elemento o instrumento" in m for m in resumen["etiquetas_descartadas"].values())
        assert "no se toman como sector" in resumen["mensaje"]

    def test_modelo_sin_tags_no_declara_sectores(self):
        ejemplo = (RAIZ / "tests" / "corpus" / "sinteticos" / "magna_9377_cerete.inp").read_bytes()
        assert sectors_summary(read_inp(ejemplo).wn)["detectados"] == 0


class TestDemostracion:
    @pytest.mark.parametrize(
        ("titulo", "esperado"),
        [
            ("Red de demostración de Cereté v10", True),
            ("RED DEMOSTRACION", True),
            ("Demo Cereté", True),
            ("Acueducto municipal de Sahagún", False),
            ("Red democrática", False),
        ],
    )
    def test_titulo(self, titulo, esperado):
        texto = generate(60).replace(generate(60).splitlines()[1], titulo, 1)
        assert suggests_demo(read_inp(texto.encode())) is esperado

    def test_informe_lo_propone(self):
        informe = build_report(generate(60).encode(), "red.inp")
        assert informe["sugerir_demostracion"] is True
        assert informe["sectores"]["detectados"] >= 2


class TestAvisosDelInformePrevioF27b:
    """F27b: el nombre no se recorta sin avisar y una red sin cotas se señala con claridad."""

    def test_nombre_largo_se_recorta_con_aviso(self):
        largo = "Acueducto de prueba " + "x" * 120
        texto = generate(60).replace(generate(60).splitlines()[1], largo, 1)
        informe = build_report(texto.encode(), "red.inp")
        assert len(informe["nombre_sugerido"]) <= 100
        aviso = [p for p in informe["diagnostico"]["problemas"] if p["codigo"] == "NOMBRE_RECORTADO"]
        assert aviso and aviso[0]["severidad"] == "advertencia"
        assert f"{len(largo)} caracteres" in aviso[0]["mensaje"]
        assert informe["apto"]

    def test_nombre_corto_sin_aviso(self):
        informe = build_report(generate(60).encode(), "red.inp")
        assert all(p["codigo"] != "NOMBRE_RECORTADO" for p in informe["diagnostico"]["problemas"])

    def test_cota_cero_en_todos_los_nudos(self, tmp_path):
        wn = read_inp(generate(60).encode()).wn
        for j in wn.junction_name_list:
            wn.get_node(j).elevation = 0.0
        import wntr

        ruta = tmp_path / "cota_cero.inp"
        wntr.network.write_inpfile(wn, str(ruta))
        informe = build_report(ruta.read_bytes(), "red.inp")
        codigos = [p["codigo"] for p in informe["diagnostico"]["problemas"]]
        assert "COTA_CERO_EN_TODOS" in codigos and "COTA_CERO" not in codigos


class TestGuia56:
    """Valkey 9 no lee el RDB v12 de Redis 7.4 y Grafana 12 chocaba con las fuentes de Grafana 10."""

    def test_valkey_usa_un_volumen_propio(self):
        prod = yaml.safe_load((RAIZ / "docker-compose.prod.yml").read_text())
        assert prod["services"]["redis"]["volumes"] == ["valkey_data:/data"]
        assert "valkey_data" in prod["volumes"] and "redis_data" not in prod["volumes"]

    def test_grafana_usa_un_volumen_propio_de_grafana12(self):
        """F27b (G1): seguir la guía no migra el volumen de Grafana 10."""
        for archivo in ("docker-compose.prod.yml", "docker-compose.yml"):
            c = yaml.safe_load((RAIZ / archivo).read_text())
            assert "grafana12_data:/var/lib/grafana" in c["services"]["grafana"]["volumes"], archivo
            assert "grafana12_data" in c["volumes"] and "grafana_data" not in c["volumes"], archivo
        guia = (RAIZ / "docs" / "operacion" / "GUIA_BACKUP_RESTORE.md").read_text(encoding="utf-8")
        assert "grafana12_data" in guia

    def test_grafana_borra_las_fuentes_antiguas_antes_de_crear(self):
        ds = yaml.safe_load((RAIZ / "grafana" / "provisioning" / "datasources" / "datasources.yaml").read_text())
        borradas = {d["name"] for d in ds["deleteDatasources"]}
        assert borradas == {"PostgreSQL BlueMetrics", "BlueMetrics PostgreSQL", "BlueMetrics BI (Read-Only)"}
        actuales = {d["name"] for d in ds["datasources"]}
        assert not borradas & actuales
        assert all(d.get("orgId") == 1 for d in ds["deleteDatasources"])

    def test_la_guia_ya_no_dice_que_valkey_lee_redis_data(self):
        guia = (RAIZ / "docs" / "operacion" / "GUIA_BACKUP_RESTORE.md").read_text(encoding="utf-8")
        assert "que dejó Redis 7.2 (probado)" not in guia
        assert "valkey_data" in guia and "deleteDatasources" in guia


class TestCierreRapido:
    """Punto 4 del paso 0A: el cierre simula solo presiones del primer día y reutiliza la base."""

    def test_sin_calidad_24_h_y_base_reutilizada(self, tmp_path, monkeypatch):
        import re

        import wntr

        from api.services import shutdown

        monkeypatch.setattr(shutdown, "BASE_CACHE_DIR", str(tmp_path / "cache"))
        texto = generate(120, hydraulic_step="0:15")
        texto = texto.replace("[OPTIONS]", "[OPTIONS]\n Quality AGE", 1)
        texto = re.sub(r"(?im)^\s*Duration\s+.*$", " Duration 72:00", texto)
        ruta = tmp_path / "red.inp"
        ruta.write_text(texto, encoding="utf-8")
        tubo = wntr.network.WaterNetworkModel(str(ruta)).pipe_name_list[10]
        trabajo = tmp_path / "t"
        trabajo.mkdir()
        primero = shutdown.analyze_shutdown(str(ruta), tubo, 10.0, str(trabajo), 5.0)
        sim = primero["simulacion"]
        assert sim["calidad_omitida"] == "AGE" and sim["duracion_modelo_h"] == 72 and sim["duracion_h"] == 24
        assert sim["base_reutilizada"] is False
        segundo = shutdown.analyze_shutdown(str(ruta), tubo, 10.0, str(trabajo), 5.0)
        assert segundo["simulacion"]["base_reutilizada"] is True
        # F27b (D-F11-3): el desglose de tiempos queda en el resultado
        assert set(segundo["simulacion"]["segundos"]) == {"lectura_y_aislamiento", "base", "cierre", "total_motor"}
        assert segundo["simulacion"]["segundos"]["base"] < sim["segundos"]["base"]
        assert segundo["resumen"] == primero["resumen"], "La base reutilizada da el mismo resultado"
        # Otro modelo (otra huella) no usa la base del anterior
        ruta.write_text(texto.replace("Duration 72:00", "Duration 48:00"), encoding="utf-8")
        assert (
            shutdown.analyze_shutdown(str(ruta), tubo, 10.0, str(trabajo), 5.0)["simulacion"]["base_reutilizada"]
            is False
        )
