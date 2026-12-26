# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F24b · módulos con gráficas y progreso real.

- Telemetría: tarjetas solo con mediciones (fixture de prueba), estados
  normal/bajo/sin conexión, banda y "Sin datos de sensores" sin series simuladas.
- Centro de operaciones: series de la simulación rotuladas como simulación.
- Progreso: ``informar`` publica etapa y porcentaje; ``/tareas/{id}`` los devuelve.
- Calidad: la simulación ya no da cloro 0 ni edad 0 en todos los nudos.

Lo que el fixture siembra se borra al terminar (``muestras = -1``).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from api.core.database import SessionLocal
from api.services import telemetria_resumen
from api.tasks import progreso
from api.tasks.quality_tasks import _fila_de_la_hora, _simular_red
from scripts import sembrar_telemetria_prueba as fixture

RAIZ = Path(__file__).resolve().parent.parent


def _red(db, codigo: str) -> int | None:
    return db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": codigo}).scalar()


@pytest.fixture
def red_con_telemetria():
    """Red de Cereté con 24 h de telemetría de prueba; se borra al final."""
    with SessionLocal() as db:
        red_id = _red(db, "cerete")
        if red_id is None:
            pytest.skip("La base de pruebas no tiene la red de Cereté")
        sembrado = fixture.sembrar(db, red_id)
        db.commit()
    yield red_id, sembrado
    with SessionLocal() as db:
        fixture.limpiar(db, red_id)
        db.commit()


class TestTelemetria:
    def test_tarjetas_con_estados_y_banda(self, red_con_telemetria):
        red_id, sembrado = red_con_telemetria
        with SessionLocal() as db:
            r = telemetria_resumen.resumen(db, red_id)
        assert r["sin_datos"] is False
        por_nodo = {s["nodo_id"]: s for s in r["sensores"]}
        casos = {s["caso"]: s["nodo_id"] for s in sembrado["sensores"]}
        assert len(r["horas"]) == 24
        normal = por_nodo[casos["presion_normal"]]
        assert normal["estado"] == "normal" and normal["unidad"] == "mca"
        assert normal["banda"]["min"] is not None and len(normal["serie"]) == 24
        assert por_nodo[casos["presion_cae"]]["estado"] == "bajo"
        assert por_nodo[casos["presion_cortada"]]["estado"] == "sin_conexion"
        caudal = por_nodo[casos["caudal"]]
        assert caudal["banda"]["min"] is None and caudal["banda"]["max"] is None and caudal["unidad"] == "L/s"
        assert por_nodo[casos["cloro_normal"]]["banda"]["min"] is not None
        # Huecos: el sensor cortado no inventa lecturas en las últimas horas
        assert por_nodo[casos["presion_cortada"]]["serie"][-1] is None
        assert all(s["lon"] is not None for s in r["sensores"])

    def test_red_sin_lecturas_dice_sin_datos_y_no_trae_series(self):
        with SessionLocal() as db:
            red_id = db.execute(text("SELECT id FROM networks ORDER BY id DESC LIMIT 1")).scalar()
            fixture.limpiar(db, red_id)
            db.commit()
            hay = db.execute(
                text(
                    "SELECT count(*) FROM telemetry_averages WHERE network_id = :r AND window_start > now() - interval '24 hours'"
                ),
                {"r": red_id},
            ).scalar()
            if hay:
                pytest.skip("La última red tiene telemetría real")
            r = telemetria_resumen.resumen(db, red_id)
        assert r["sin_datos"] is True and r["sensores"] == [] and r["horas"] == []
        assert "Sin datos de sensores" in r["mensaje"]

    def test_endpoint_exige_sesion_y_devuelve_tarjetas(self, client, admin_token, red_con_telemetria):
        red_id, _ = red_con_telemetria
        assert client.get(f"/api/v1/telemetria/sensores?red_id={red_id}").status_code == 401
        resp = client.get(
            f"/api/v1/telemetria/sensores?red_id={red_id}", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert resp.status_code == 200, resp.text
        assert len(resp.json()["sensores"]) == len(fixture.CASOS)

    def test_fixture_solo_borra_lo_suyo(self, red_con_telemetria):
        red_id, _ = red_con_telemetria
        with SessionLocal() as db:
            nodo = db.execute(
                text("SELECT id FROM nodes WHERE network_id = :r ORDER BY id DESC LIMIT 1"), {"r": red_id}
            ).scalar()
            t = datetime.now(UTC) - timedelta(days=400)
            db.execute(
                text("""
                INSERT INTO telemetry_averages (network_id, node_id, window_start, window_end, sensor_type, mean_value, samples)
                VALUES (:r, :n, :t, :t + interval '5 minutes', 'presion', 20, 12)
            """),
                {"r": red_id, "n": nodo, "t": t},
            )
            fixture.limpiar(db, red_id)
            quedan = db.execute(
                text(
                    "SELECT count(*) FROM telemetry_averages WHERE network_id = :r AND samples = 12 AND window_start = :t"
                ),
                {"r": red_id, "t": t},
            ).scalar()
            db.rollback()
        assert quedan == 1

    def test_fixture_no_corre_en_produccion(self, monkeypatch):
        monkeypatch.setenv("APP_ENV", "production")
        assert fixture.main(["--red", "1"]) == 2


class TestSeriesSimulacion:
    def test_series_rotuladas_como_simulacion(self, client, admin_token):
        with SessionLocal() as db:
            red_id = _red(db, "cerete")
        if red_id is None:
            pytest.skip("Sin red de Cereté")
        resp = client.get(
            f"/api/v1/overview/series?red_id={red_id}", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert resp.status_code == 200, resp.text
        datos = resp.json()
        assert datos["origen"] == "simulacion"
        if not datos["sin_datos"]:
            assert {"horas", "demanda_lps", "presion_min_mca", "presion_media_mca"} <= set(datos)


class TestProgreso:
    def test_informar_publica_etapa_y_porcentaje(self):
        llamadas = []
        tarea = SimpleNamespace(request=SimpleNamespace(id="t-1"), update_state=lambda **kw: llamadas.append(kw))
        progreso.informar(tarea, 40, "pdf", "Construyendo el PDF")
        assert llamadas == [
            {"state": "IN_PROGRESS", "meta": {"progress": 40, "etapa": "pdf", "mensaje": "Construyendo el PDF"}}
        ]

    def test_informar_sin_tarea_o_con_error_no_rompe(self):
        progreso.informar(None, 10, "x", "y")
        progreso.informar(SimpleNamespace(request=SimpleNamespace(id=None)), 10, "x", "y")

        def falla(**_):
            raise RuntimeError("backend caído")

        progreso.informar(SimpleNamespace(request=SimpleNamespace(id="t"), update_state=falla), 10, "x", "y")

    def test_tareas_devuelve_etapa_y_mensaje_en_curso(self, client, admin_token, monkeypatch):
        import api.routers.tareas as rt

        class Falso:
            def __init__(self, *_a, **_k):
                self.state, self.result = "IN_PROGRESS", None
                self.info = {"progress": 50, "etapa": "pdf", "mensaje": "Construyendo el PDF"}

            def ready(self):
                return False

            def failed(self):
                return False

        monkeypatch.setattr(rt, "AsyncResult", Falso)
        tid = f"f24b-{uuid.uuid4()}"
        with SessionLocal() as db:
            red_id = db.execute(text("SELECT id FROM networks ORDER BY id LIMIT 1")).scalar()
            org = db.execute(
                text("SELECT organization_id AS organizacion_id FROM networks WHERE id = :r"), {"r": red_id}
            ).scalar()
            db.execute(
                text("""
                INSERT INTO async_tasks (id, task_type, reference_id, network_id, status, organization_id)
                VALUES (:t, 'reporte', :r, :r, 'IN_PROGRESS', :o)
            """),
                {"t": tid, "r": red_id, "o": org},
            )
            db.commit()
        try:
            datos = client.get(f"/api/v1/tareas/{tid}", headers={"Authorization": f"Bearer {admin_token}"}).json()
            assert datos["progress"] == 50 and datos["etapa"] == "pdf" and datos["mensaje"] == "Construyendo el PDF"
        finally:
            with SessionLocal() as db:
                db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
                db.commit()


class TestCalidad:
    def test_fila_de_la_hora_es_del_ultimo_dia(self):
        indice = [h * 3600.0 for h in range(0, 73)]  # 72 h horarias
        assert indice[_fila_de_la_hora(indice, 0)] == 48 * 3600
        assert indice[_fila_de_la_hora(indice, 13)] == 61 * 3600

    def test_simulacion_de_cereté_no_da_ceros(self):
        inp = RAIZ / "epanet" / "modelos" / "cerete" / "red_activa.inp"
        if not inp.exists():
            pytest.skip("Sin modelo de Cereté")
        with SessionLocal() as db:
            if _red(db, "cerete") is None:
                pytest.skip("Sin red de Cereté")
            ts = datetime(2026, 6, 1, 17, 0, tzinfo=UTC)  # mediodía en Bogotá
            n = _simular_red(db, "cerete", str(inp), ts)
            filas = db.execute(
                text("""
                SELECT residual_chlorine AS cloro_residual, water_age_hours AS edad_agua_horas FROM quality_results
                 WHERE network_id = (SELECT id FROM networks WHERE code = 'cerete') AND timestamp = :t
            """),
                {"t": ts},
            ).fetchall()
            db.rollback()
        assert n and len(filas) == n
        cloros = [float(f[0]) for f in filas]
        edades = [float(f[1]) for f in filas]
        assert max(cloros) > 0.2, "el cloro no puede ser cero en toda la red"
        assert max(cloros) <= 1.0 + 1e-6, "una fuente en tanque no debe duplicar la dosis"
        assert max(edades) > 0


class TestWatermainSinGeoJSONCompleto:
    """Pendiente de F24a: /watermain no descarga la geometría de toda la red."""

    def test_lista_sin_geometria_y_geometria_solo_de_los_ids(self, client, admin_token):
        with SessionLocal() as db:
            red_id = _red(db, "cerete")
        if red_id is None:
            pytest.skip("Sin red de Cereté")
        h = {"Authorization": f"Bearer {admin_token}"}
        lista = client.get(f"/api/v1/escenarios/cierre/tuberias?red_id={red_id}", headers=h).json()
        assert lista["count"] > 2 and all(f["geometry"] is None for f in lista["features"])
        dos = [f["properties"]["id"] for f in lista["features"][:2]]
        geo = client.get(
            f"/api/v1/escenarios/cierre/tuberias?red_id={red_id}&geometria=true&ids={','.join(dos)}", headers=h
        ).json()
        assert geo["count"] == 2 and sorted(f["properties"]["id"] for f in geo["features"]) == sorted(dos)
        assert all(f["geometry"]["type"] == "LineString" for f in geo["features"])

    def test_tesela_con_todas_trae_las_tuberias_de_distribucion_bajo_la_z13(self):
        with SessionLocal() as db:
            fila = db.execute(
                text("""
                SELECT p.network_id AS red_id, ST_X(c), ST_Y(c) FROM pipes p,
                       LATERAL (SELECT ST_Centroid(ST_Transform(p.geom, 3857)) AS c) g
                 WHERE p.is_active AND p.geom IS NOT NULL AND COALESCE(p.type, 'pipe') = 'pipe'
                   AND COALESCE(p.diameter_mm, 0) < 150
                 ORDER BY p.network_id LIMIT 1
            """)
            ).first()
            if fila is None:
                pytest.skip("Sin tuberías de distribución con geometría")
            red_id, mx, my = fila
            z = 11
            mitad = 20037508.342789244
            x = int((mx + mitad) / (2 * mitad) * 2**z)
            y = int((mitad - my) / (2 * mitad) * 2**z)

            def tesela(consulta: str) -> bytes:
                return bytes(
                    db.execute(
                        text("SELECT mvt_network_pipes(:z, :x, :y, CAST(:q AS json))"),
                        {"z": z, "x": x, "y": y, "q": consulta},
                    ).scalar()
                    or b""
                )

            troncales = tesela(f'{{"red": "{red_id}"}}')
            todas = tesela(f'{{"red": "{red_id}", "todas": "1"}}')
        assert len(todas) > len(troncales), "con todas=1 la tesela debe traer las tuberías de distribución"
