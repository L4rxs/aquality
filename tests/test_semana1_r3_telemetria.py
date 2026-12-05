"""
Semana 1 — R3: la fusión gemelo-sensor compara la medición con la presión
simulada de SU MISMA hora (date_bin 1 h), no con cualquier hora simulada.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from api.tasks.telemetry_tasks import agregar_fusionar_telemetria

NODO = "BQ_BELLA_VISTA"


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def cerete(db):
    mid = db.execute(text("SELECT id FROM municipios WHERE codigo='cerete'")).scalar()
    yield mid
    db.rollback()
    for t in ("telemetria_promedios", "telemetria_raw"):
        db.execute(text(f"DELETE FROM {t} WHERE municipio_id = :m AND nodo_id = :n"), {"m": mid, "n": NODO})
    db.execute(
        text("""
        DELETE FROM alertas WHERE municipio_id = :m AND nodo_id = :n
          AND tipo = 'desviacion_telemetria'
    """),
        {"m": mid, "n": NODO},
    )
    db.execute(
        text("""
        DELETE FROM resultados_simulacion
        WHERE municipio_id = :m AND nodo_id = :n AND simulacion_id IS NULL
    """),
        {"m": mid, "n": NODO},
    )
    db.commit()


def _sim(db, mid, ts, presion):
    db.execute(
        text("""
        INSERT INTO resultados_simulacion (municipio_id, nodo_id, timestamp, presion, demanda)
        VALUES (:m, :n, :t, :p, 0)
        ON CONFLICT (municipio_id, nodo_id, timestamp)
        DO UPDATE SET presion = EXCLUDED.presion, simulacion_id = NULL
    """),
        {"m": mid, "n": NODO, "t": ts, "p": presion},
    )


def _promedio(db, mid, ini, valor):
    db.execute(
        text("""
        INSERT INTO telemetria_promedios
            (municipio_id, nodo_id, ventana_inicio, ventana_fin, tipo_sensor,
             valor_prom, valor_min, valor_max, muestras)
        VALUES (:m, :n, :i, :f, 'presion', :v, :v, :v, 1)
    """),
        {"m": mid, "n": NODO, "i": ini, "f": ini + timedelta(minutes=5), "v": valor},
    )


class TestFusionEndpoint:
    def test_cada_medicion_se_cruza_con_su_hora(self, client, admin_token, db, cerete):
        h = datetime(2025, 3, 10, 14, 0, tzinfo=UTC)
        _sim(db, cerete, h - timedelta(hours=1), 99.0)  # hora anterior: NO debe usarse
        _sim(db, cerete, h, 30.0)
        _sim(db, cerete, h + timedelta(hours=1), 50.0)  # hora siguiente: NO debe usarse
        _promedio(db, cerete, h + timedelta(minutes=10), 31.0)
        _promedio(db, cerete, h + timedelta(minutes=55), 29.0)
        db.commit()

        res = client.get(
            f"/api/v1/telemetria/fusion/{NODO}", params={"municipio_id": cerete}, headers=_auth(admin_token)
        )
        assert res.status_code == 200
        datos = res.json()["datos"]
        # Una fila por ventana medida (sin producto cartesiano con las 3 horas)
        assert len(datos) == 2
        for d in datos:
            assert float(d["simulado"]) == pytest.approx(30.0)
        deltas = sorted(float(d["delta"]) for d in datos)
        assert deltas == pytest.approx([-1.0, 1.0])

    def test_medicion_sin_simulacion_de_su_hora_queda_sin_simulado(self, client, admin_token, db, cerete):
        h = datetime(2025, 3, 11, 3, 0, tzinfo=UTC)
        _sim(db, cerete, h - timedelta(hours=1), 40.0)
        _promedio(db, cerete, h + timedelta(minutes=5), 41.0)
        db.commit()
        datos = client.get(
            f"/api/v1/telemetria/fusion/{NODO}", params={"municipio_id": cerete}, headers=_auth(admin_token)
        ).json()["datos"]
        fila = [d for d in datos if d["tiempo"].startswith("2025-03-11T03:10")]
        assert len(fila) == 1 and fila[0]["simulado"] is None


class TestIngestaValidaNodos:
    def test_nodo_inexistente_se_rechaza_sin_tumbar_el_lote(self, client, admin_token, cerete):
        ts = datetime.now(UTC).isoformat()
        body = [
            {"municipio_id": cerete, "nodo_id": NODO, "timestamp": ts, "tipo_sensor": "presion", "valor": 25.0},
            {
                "municipio_id": cerete,
                "nodo_id": "NODO_FANTASMA",
                "timestamp": ts,
                "tipo_sensor": "presion",
                "valor": 25.0,
            },
        ]
        res = client.post("/api/v1/telemetria/ingesta", json=body, headers=_auth(admin_token))
        assert res.status_code == 200
        data = res.json()
        assert data["recibidos"] == 1
        assert data["rechazados"] == 1
        assert data["errores"][0]["nodo_id"] == "NODO_FANTASMA"
        assert data["errores"][0]["error"] == "nodo_inexistente"


class TestTareaFusion:
    def test_alerta_usa_la_hora_correcta(self, db, cerete):
        """La desviación se mide contra la simulación de la misma hora."""
        ahora = datetime.now(UTC)
        hora = ahora.replace(minute=0, second=0, microsecond=0)
        _sim(db, cerete, hora, 20.0)  # misma hora -> delta 50 %
        _sim(db, cerete, hora + timedelta(hours=5), 30.0)  # "última fila": no debe usarse
        db.execute(
            text("""
            INSERT INTO telemetria_raw (municipio_id, nodo_id, timestamp, tipo_sensor, valor, calidad_dato)
            VALUES (:m, :n, :t, 'presion', 30.0, 'valido')
        """),
            # Dentro de la misma hora aunque la prueba corra en el primer minuto
            {"m": cerete, "n": NODO, "t": max(hora, ahora - timedelta(minutes=1))},
        )
        db.commit()

        r = agregar_fusionar_telemetria()
        assert r["agregados"] == "ok"

        desc = db.execute(
            text("""
            SELECT descripcion FROM alertas
            WHERE municipio_id = :m AND nodo_id = :n AND tipo = 'desviacion_telemetria'
            ORDER BY id DESC LIMIT 1
        """),
            {"m": cerete, "n": NODO},
        ).scalar()
        assert desc is not None, "No se generó alerta por desviación"
        assert "simulado:20.00" in desc
