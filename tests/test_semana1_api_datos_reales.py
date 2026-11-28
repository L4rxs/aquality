"""
Semana 1 — endpoints que alimentan el frontend sin mocks:

- GET /alertas filtra por municipio_id (antes lo ignoraba) y trae lat/lon
  reales del nodo (el frontend usaba coordenadas inventadas).
- GET /calidad/cloro devuelve null cuando no hay dato (antes 0.0 = "sin cloro").
- GET /escenarios/{id} incluye las coordenadas reales de cada nodo afectado.
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from api.tasks.scenarios import run_scenario_simulation


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def ids(db):
    rows = dict(
        db.execute(text("SELECT codigo, id FROM municipios WHERE codigo IN ('cerete','cienaga_de_oro')")).fetchall()
    )
    return rows["cerete"], rows["cienaga_de_oro"]


class TestAlertas:
    @pytest.fixture
    def alertas(self, db, ids):
        cer, cie = ids
        nodo_cie = db.execute(text("SELECT id FROM nodos WHERE municipio_id=:m LIMIT 1"), {"m": cie}).scalar()
        creadas = []
        for m, n in ((cer, "BQ_BELLA_VISTA"), (cie, nodo_cie)):
            creadas.append(
                db.execute(
                    text("""
                INSERT INTO alertas (municipio_id, nodo_id, tipo, severidad, descripcion)
                VALUES (:m, :n, 'presion_baja', 'warning', 'test semana1')
                RETURNING id
            """),
                    {"m": m, "n": n},
                ).scalar()
            )
        db.commit()
        yield creadas
        db.execute(text("DELETE FROM alertas WHERE id = ANY(:i)"), {"i": creadas})
        db.commit()

    def test_filtra_por_municipio_y_trae_coordenadas_reales(self, client, admin_token, db, ids, alertas):
        cer, _ = ids
        res = client.get("/api/v1/alertas/", params={"municipio_id": cer, "limit": 200}, headers=_auth(admin_token))
        assert res.status_code == 200
        datos = res.json()["alertas"]
        assert datos and all(a["municipio_id"] == cer for a in datos)
        mia = next(a for a in datos if a["id"] == alertas[0])
        lat, lon = db.execute(
            text("""
            SELECT ST_Y(geom), ST_X(geom) FROM nodos WHERE municipio_id=:m AND id='BQ_BELLA_VISTA'
        """),
            {"m": cer},
        ).fetchone()
        assert mia["lat"] == pytest.approx(float(lat))
        assert mia["lon"] == pytest.approx(float(lon))
        assert alertas[1] not in [a["id"] for a in datos]


class TestCalidad:
    @pytest.fixture
    def muestra_sin_cloro(self, db, ids):
        cer, _ = ids
        rid = db.execute(
            text("""
            INSERT INTO resultados_calidad (municipio_id, nodo_id, timestamp, cloro_residual,
                                            edad_agua_horas, cumple_norma)
            VALUES (:m, 'BQ_BELLA_VISTA', :t, NULL, NULL, NULL) RETURNING id
        """),
            {"m": cer, "t": datetime(2099, 1, 1, tzinfo=UTC)},
        ).scalar()
        db.commit()
        yield rid
        db.execute(text("DELETE FROM resultados_calidad WHERE id=:i"), {"i": rid})
        db.commit()

    def test_sin_dato_es_null_no_cero(self, client, admin_token, muestra_sin_cloro):
        res = client.get("/api/v1/calidad/cloro", params={"municipio": "cerete"}, headers=_auth(admin_token))
        assert res.status_code == 200
        fila = res.json()["datos"][0]  # orden DESC: la de 2099 va primero
        assert fila["cloro_mg"] is None and fila["edad_h"] is None
        assert fila["lat"] is not None and fila["lon"] is not None


class TestEscenarioCoordenadas:
    def test_resultados_incluyen_lat_lon_del_nodo(self, client, admin_token, db, ids):
        cer, _ = ids
        res = client.post(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json={
                "nombre": "Test semana1 coordenadas",
                "municipio_codigo": "cerete",
                "modificaciones": [{"tipo": "cerrar_bomba", "elemento_id": "BOMBA_PTAP", "parametros": {}}],
            },
        )
        assert res.status_code == 201, res.text
        esc_id = res.json()["id"]
        try:
            r = run_scenario_simulation(esc_id, cer, "cerete", None)
            assert r.get("estado") in ("completado", None) or r.get("success") is not False
            det = client.get(f"/api/v1/escenarios/{esc_id}", headers=_auth(admin_token)).json()
            assert det["estado"] == "completado", det
            assert det["resultados"], "Cerrar la bomba de la PTAP debe afectar presiones"
            con_geom = [x for x in det["resultados"] if x["lat"] is not None and x["lon"] is not None]
            assert len(con_geom) == len(det["resultados"])
        finally:
            client.delete(f"/api/v1/escenarios/{esc_id}", headers=_auth(admin_token))


class TestScadaSimulacionPrevia:
    """Flujo real de telecontrol: comando → simulación previa WNTR → aprobar."""

    def test_comando_bomba_cerete_simula_y_se_aprueba(self, client, admin_token, db):
        from api.tasks.scada_tasks import simular_antes_de_operar

        res = client.post(
            "/api/v1/scada/control/valvula/BOMBA_PTAP",
            headers=_auth(admin_token),
            json={"estado": "closed", "confirmar": True, "municipio_codigo": "cerete"},
        )
        assert res.status_code == 202, res.text
        cmd_id = res.json()["comando_id"]
        try:
            mid = db.execute(text("SELECT id FROM municipios WHERE codigo='cerete'")).scalar()
            out = simular_antes_de_operar(
                comando_id=cmd_id,
                valvula_id="BOMBA_PTAP",
                nuevo_estado="closed",
                municipio_id=mid,
                municipio_codigo="cerete",
                usuario_id=None,
            )
            assert out["estado"] != "simulacion_fallida", out
            det = client.get(f"/api/v1/scada/control/comandos/{cmd_id}", headers=_auth(admin_token)).json()
            assert det["estado"] in ("simulacion_exitosa", "rechazado")
            assert det["simulacion_previa"] is not None
            if det["estado"] == "simulacion_exitosa":
                ok = client.post(f"/api/v1/scada/control/comandos/{cmd_id}/aprobar", headers=_auth(admin_token))
                assert ok.status_code == 200 and ok.json()["estado"] == "ejecutado"
        finally:
            db.execute(text("DELETE FROM comandos_scada WHERE id = :i"), {"i": cmd_id})
            db.commit()
