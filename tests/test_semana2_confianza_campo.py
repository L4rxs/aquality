"""
Semana 2 — Confianza hidráulica N0–N3 y mediciones de campo.

Cubre: reglas de nivel, banda Monte Carlo reproducible, /red/nodos con
confianza, lectura puntual de manómetro (unidades, GPS, validaciones),
CSV de data-logger, comparación medido vs simulado de la misma hora y
métricas globales.
"""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from api.services import campo as svc
from api.services.confianza import (
    calcular_banda_montecarlo,
    recalcular_confianza,
    recalcular_niveles,
)
from api.tasks.calibration import _obtener_mediciones_presion
from epanet.simulator import get_default_inp_path, simulate_red

NODO = "BQ_BELLA_VISTA"


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def cerete_simulado():
    """Simulación con la hora actual (como el beat): hay presión simulada reciente."""
    r = simulate_red("cerete")
    return r["red_id"]


@pytest.fixture
def cerete(db, cerete_simulado):
    mid = cerete_simulado
    db.execute(text("DELETE FROM field_measurements WHERE network_id = :m"), {"m": mid})
    db.commit()
    recalcular_niveles(db, mid)
    yield mid
    db.rollback()
    db.execute(text("DELETE FROM field_measurements WHERE network_id = :m"), {"m": mid})
    db.commit()
    recalcular_niveles(db, mid)


def _hora_simulada(db, mid, nodo=NODO, horas_atras=3):
    """Una hora con simulación guardada y su presión (para medir 'dentro' de ella)."""
    t = db.execute(
        text("""
        SELECT timestamp, pressure AS presion FROM simulation_results
        WHERE network_id = :m AND node_id = :n
        ORDER BY timestamp DESC OFFSET :o LIMIT 1
    """),
        {"m": mid, "n": nodo, "o": horas_atras},
    ).fetchone()
    return t[0], float(t[1])


def _nivel(db, mid, nodo=NODO):
    return db.execute(
        text(
            "SELECT level AS nivel, confidence_level AS nivel_confianza FROM node_confidence WHERE network_id=:m AND node_id=:n"
        ),
        {"m": mid, "n": nodo},
    ).fetchone()


# ─────────────────────────────── Niveles N0–N3 ───────────────────────────────


class TestNiveles:
    def test_n1_simulado_con_simulacion_reciente(self, db, cerete):
        assert tuple(_nivel(db, cerete)) == (1, "simulado")

    def test_n0_sin_simulacion_reciente(self, db):
        mid = db.execute(text("SELECT id FROM networks WHERE code='san_carlos'")).scalar()
        db.execute(text("DELETE FROM simulation_results WHERE network_id=:m"), {"m": mid})
        db.commit()
        conteo = recalcular_niveles(db, mid)
        total = db.execute(text("SELECT COUNT(*) FROM nodes WHERE network_id=:m AND is_active"), {"m": mid}).scalar()
        assert conteo["topologia"] == total and conteo["simulado"] == 0

    def test_n2_solo_con_calibracion_aprobada(self, db, cerete):
        cal_id = db.execute(
            text("""
            INSERT INTO calibrations (network_id, period_month, period_year, status)
            VALUES (:m, 1, 2026, 'calibrado_solo_facturacion') RETURNING id
        """),
            {"m": cerete},
        ).scalar()
        db.execute(
            text("""
            INSERT INTO adjusted_nodes (calibration_id, node_id, demand_before, demand_after, applied_factor)
            VALUES (:c, :n, 1, 1.2, 1.2)
        """),
            {"c": cal_id, "n": NODO},
        )
        db.commit()
        try:
            recalcular_niveles(db, cerete)
            assert _nivel(db, cerete)[0] == 1, "Un candidato sin aprobar no sube a N2"
            db.execute(text("UPDATE calibrations SET status='aprobado', approved_at=NOW() WHERE id=:c"), {"c": cal_id})
            db.commit()
            recalcular_niveles(db, cerete)
            # F11: una aprobación que no produjo la versión activa del modelo no da N2
            assert _nivel(db, cerete)[0] == 1
            db.execute(
                text("""
                UPDATE calibrations SET model_version_id = (SELECT model_version_id FROM networks WHERE id = :m)
                 WHERE id = :c
            """),
                {"c": cal_id, "m": cerete},
            )
            db.commit()
            recalcular_niveles(db, cerete)
            assert tuple(_nivel(db, cerete)) == (2, "calibrado_facturacion")
        finally:
            db.execute(text("DELETE FROM calibrations WHERE id=:c"), {"c": cal_id})
            db.commit()

    def test_n3_tras_medicion_comparada_y_prevalece(self, db, cerete):
        ts, sim = _hora_simulada(db, cerete)
        r = svc.registrar_puntual(
            db,
            red_id=cerete,
            presion=sim + 1.5,
            unidad="mca",
            fecha_hora=ts + timedelta(minutes=20),
            instrumento_codigo="MAN-T01",
            operario_id=None,
            nodo_id=NODO,
        )
        assert r["confianza_antes"]["nivel"] == 1
        assert r["confianza_despues"] == {"nivel": 3, "nivel_confianza": "validado_campo"}
        fila = db.execute(
            text(
                "SELECT delta_mwc AS delta_mca, last_validation AS ultima_validacion FROM node_confidence WHERE network_id=:m AND node_id=:n"
            ),
            {"m": cerete, "n": NODO},
        ).fetchone()
        assert float(fila[0]) == pytest.approx(1.5, abs=1e-3) and fila[1] is not None


class TestBandaMonteCarlo:
    def test_banda_reproducible_y_con_supuestos(self):
        inp = str(get_default_inp_path("cerete"))
        a = calcular_banda_montecarlo(inp, {}, muestras=10, semilla=7)
        b = calcular_banda_montecarlo(inp, {}, muestras=10, semilla=7)
        assert a["banda"] == b["banda"], "Misma semilla → misma banda"
        assert a["supuestos"]["metodo"] == "montecarlo" and a["supuestos"]["muestras"] == 10
        pmin, pmax, ref = a["banda"][NODO]
        assert pmin <= pmax
        assert pmax - pmin > 0, "Perturbar C y demanda debe producir dispersión"

    def test_recalcular_guarda_banda_en_tabla(self, db, cerete):
        # F24d: sin la huella guardada, el Monte Carlo se repite (si no, la banda sigue vigente)
        db.execute(
            text("UPDATE node_confidence SET band_assumptions = band_assumptions - 'huella' WHERE network_id = :m"),
            {"m": cerete},
        )
        db.commit()
        out = recalcular_confianza(db, cerete, str(get_default_inp_path("cerete")), muestras=8)
        assert out["nodos_con_banda"] > 0
        fila = db.execute(
            text("""
            SELECT estimated_min_pressure AS presion_min_estimada, estimated_max_pressure AS presion_max_estimada, reference_hour AS hora_referencia, band_assumptions AS supuestos_banda
            FROM node_confidence WHERE network_id=:m AND node_id=:n
        """),
            {"m": cerete, "n": NODO},
        ).fetchone()
        assert fila[0] is not None and fila[1] is not None and fila[0] <= fila[1]
        assert fila[3]["nota"].startswith("Banda de sensibilidad")


class TestApiConfianza:
    def test_nodos_incluye_confianza_y_filtra_por_nivel(self, client, admin_token, db, cerete):
        ts, sim = _hora_simulada(db, cerete)
        svc.registrar_puntual(
            db,
            red_id=cerete,
            presion=sim,
            unidad="mca",
            fecha_hora=ts + timedelta(minutes=5),
            instrumento_codigo="MAN-T02",
            operario_id=None,
            nodo_id=NODO,
        )
        res = client.get("/api/v1/red/nodos", params={"red_id": cerete, "limit": 5000}, headers=_auth(admin_token))
        assert res.status_code == 200
        props = {f["properties"]["id"]: f["properties"] for f in res.json()["features"]}
        assert props[NODO]["nivel"] == 3 and props[NODO]["nivel_confianza"] == "validado_campo"
        assert props[NODO]["delta_mca"] == pytest.approx(0.0, abs=1e-3)
        for k in ("presion_min_estimada", "presion_max_estimada", "confianza_calculada"):
            assert k in props[NODO]

        solo3 = client.get(
            "/api/v1/red/nodos", params={"red_id": cerete, "niveles": "3"}, headers=_auth(admin_token)
        ).json()["features"]
        assert [f["properties"]["id"] for f in solo3] == [NODO]

        resumen = client.get(
            "/api/v1/red/confianza/resumen", params={"red_id": cerete}, headers=_auth(admin_token)
        ).json()
        assert resumen["conteo"]["validado_campo"] == 1
        assert resumen["total_nodos"] == len(props)

    def test_niveles_invalidos_400(self, client, admin_token):
        res = client.get("/api/v1/red/nodos", params={"niveles": "7"}, headers=_auth(admin_token))
        assert res.status_code == 400


# ─────────────────────────────── Manómetro puntual ───────────────────────────


class TestManometroPuntual:
    def _post(self, client, token, **kw):
        return client.post("/api/v1/campo/mediciones/puntual", headers=_auth(token), json=kw)

    def test_compara_con_la_simulacion_de_la_misma_hora(self, client, admin_token, db, cerete):
        ts, sim = _hora_simulada(db, cerete)
        res = self._post(
            client,
            admin_token,
            red_id=cerete,
            nodo_id=NODO,
            presion=sim - 2.0,
            fecha_hora=(ts + timedelta(minutes=40)).isoformat(),
            instrumento_codigo="MAN-07",
            observaciones="Hidrante esquina",
        )
        assert res.status_code == 201, res.text
        d = res.json()
        assert d["comparada"] is True
        assert d["presion_simulada_mca"] == pytest.approx(sim, abs=1e-3)
        assert d["delta_mca"] == pytest.approx(-2.0, abs=1e-3)
        assert d["error_porcentual"] == pytest.approx(-2.0 / sim * 100, abs=1e-2)
        assert d["confianza_despues"]["nivel"] == 3

    def test_convierte_psi_a_mca(self, client, admin_token, db, cerete):
        ts, _ = _hora_simulada(db, cerete)
        res = self._post(
            client,
            admin_token,
            red_id=cerete,
            nodo_id=NODO,
            presion=20,
            unidad="psi",
            fecha_hora=ts.isoformat(),
            instrumento_codigo="MAN-PSI",
        )
        assert res.status_code == 201
        assert res.json()["presion_mca"] == pytest.approx(20 * 0.70307, abs=1e-3)

    def test_asignacion_por_gps_al_nudo_mas_cercano(self, client, admin_token, db, cerete):
        lat, lon = db.execute(
            text("SELECT ST_Y(geom), ST_X(geom) FROM nodes WHERE network_id=:m AND id=:n"), {"m": cerete, "n": NODO}
        ).fetchone()
        ts, _ = _hora_simulada(db, cerete)
        res = self._post(
            client,
            admin_token,
            red_id=cerete,
            lat=float(lat) + 0.0001,
            lon=float(lon),
            presion=15,
            fecha_hora=ts.isoformat(),
            instrumento_codigo="MAN-GPS",
        )
        assert res.status_code == 201, res.text
        d = res.json()
        assert d["nodo_id"] == NODO
        assert 5 < d["distancia_nodo_m"] < 20  # ~11 m por 0.0001° de latitud

    def test_gps_lejos_de_la_red_404(self, client, admin_token, cerete):
        res = self._post(
            client,
            admin_token,
            red_id=cerete,
            lat=4.6,
            lon=-74.08,
            presion=15,
            fecha_hora=datetime.now(UTC).isoformat(),
            instrumento_codigo="MAN-X",
        )
        assert res.status_code == 404

    @pytest.mark.parametrize(
        "cambio,codigo",
        [
            ({"presion": 400}, 422),  # fuera de rango físico
            ({"presion": -3}, 422),
            ({"unidad": "atm"}, 422),  # unidad no soportada
            ({"nodo_id": "NO_EXISTE"}, 404),
            ({"fecha_hora": "2099-01-01T00:00:00-05:00"}, 422),  # futuro
            ({"fecha_hora": "2026-01-01T10:00:00"}, 422),  # sin zona horaria
        ],
    )
    def test_validaciones(self, client, admin_token, cerete, cambio, codigo):
        base = dict(
            red_id=cerete,
            nodo_id=NODO,
            presion=15,
            fecha_hora=datetime.now(UTC).isoformat(),
            instrumento_codigo="MAN-V",
        )
        base.update(cambio)
        assert self._post(client, admin_token, **base).status_code == codigo

    def test_sin_simulacion_de_esa_hora_no_valida_el_nodo(self, client, admin_token, db, cerete):
        hace = datetime.now(UTC) - timedelta(days=200)
        res = self._post(
            client,
            admin_token,
            red_id=cerete,
            nodo_id=NODO,
            presion=15,
            fecha_hora=hace.isoformat(),
            instrumento_codigo="MAN-OLD",
        )
        assert res.status_code == 201
        d = res.json()
        assert d["comparada"] is False and d["delta_mca"] is None
        assert d["motivo_sin_comparacion"]
        assert d["confianza_despues"]["nivel"] == 1, "Sin comparación no hay validación de campo"

    def test_rol_gerencia_no_registra(self, client, db, cerete):
        from api.core.security import hash_password
        from tests.auth_util import token_para

        rol = db.execute(text("SELECT id FROM roles WHERE name='gerencia'")).scalar()
        db.execute(
            text("""
            INSERT INTO users (role_id, username, email, hashed_password, is_active)
            VALUES (:r, 'gerente_campo', 'gc@test.local', :h, TRUE)
            ON CONFLICT (username) DO UPDATE SET role_id = EXCLUDED.role_id
        """),
            {"r": rol, "h": hash_password("x-123456")},
        )
        db.commit()
        res = self._post(
            client,
            token_para("gerente_campo"),
            red_id=cerete,
            nodo_id=NODO,
            presion=15,
            fecha_hora=datetime.now(UTC).isoformat(),
            instrumento_codigo="MAN-G",
        )
        assert res.status_code == 403


# ─────────────────────────────── Data-logger CSV ─────────────────────────────


class TestDatalogger:
    def _subir(self, client, token, mid, csv, **form):
        data = {"red_id": str(mid), "instrumento_codigo": "LOG-01", "nodo_id": NODO, **form}
        return client.post(
            "/api/v1/campo/mediciones/datalogger",
            headers=_auth(token),
            data=data,
            files={"file": ("logger.csv", csv.encode(), "text/csv")},
        )

    def test_csv_valida_rechaza_y_deduplica(self, client, admin_token, db, cerete):
        ts, sim = _hora_simulada(db, cerete, horas_atras=4)
        ts2, sim2 = _hora_simulada(db, cerete, horas_atras=3)
        local = timezone(timedelta(hours=-5))
        f1 = (ts + timedelta(minutes=15)).astimezone(local).strftime("%Y-%m-%d %H:%M:%S")
        f2 = (ts2 + timedelta(minutes=15)).astimezone(local).strftime("%Y-%m-%d %H:%M:%S")
        csv = f"fecha_hora;presion_mca\n{f1};{sim + 1.0:.4f}\n{f2};{sim2 - 3.0:.4f}\nno-es-fecha;12\n{f1};-4\n"
        res = self._subir(client, admin_token, cerete, csv)  # fechas sin zona → America/Bogota
        assert res.status_code == 201, res.text
        d = res.json()
        assert d["insertadas"] == 2 and d["comparadas"] == 2
        assert [r["linea"] for r in d["rechazadas"]] == [4, 5]
        assert d["mae_mca"] == pytest.approx(2.0, abs=1e-3)
        assert d["sesgo_mca"] == pytest.approx(-1.0, abs=1e-3)
        assert d["confianza_despues"]["nivel"] == 3

        otra = self._subir(client, admin_token, cerete, csv).json()
        assert otra["insertadas"] == 0 and otra["duplicadas"] == 2

    def test_csv_sin_columnas_validas_400(self, client, admin_token, cerete):
        res = self._subir(client, admin_token, cerete, "a,b\n1,2\n")
        assert res.status_code == 400

    def test_metricas_globales(self, client, admin_token, db, cerete):
        ts, sim = _hora_simulada(db, cerete)
        for delta, minuto in ((1.0, 5), (-3.0, 25)):
            svc.registrar_puntual(
                db,
                red_id=cerete,
                presion=sim + delta,
                unidad="mca",
                fecha_hora=ts + timedelta(minutes=minuto),
                instrumento_codigo=f"MAN-M{minuto}",
                operario_id=None,
                nodo_id=NODO,
            )
        m = client.get("/api/v1/campo/metricas", params={"red_id": cerete}, headers=_auth(admin_token)).json()
        assert m["mediciones"] == 2 and m["comparadas"] == 2
        assert m["mae_mca"] == pytest.approx(2.0, abs=1e-3)
        assert m["rmse_mca"] == pytest.approx((5.0) ** 0.5, abs=1e-3)
        assert m["sesgo_mca"] == pytest.approx(-1.0, abs=1e-3)
        assert m["nodos_medidos"] == 1
        hist = client.get("/api/v1/campo/mediciones", params={"red_id": cerete}, headers=_auth(admin_token)).json()
        assert hist["total"] == 2


def test_calibracion_valida_con_mediciones_de_campo(db, cerete):
    ts, sim = _hora_simulada(db, cerete)
    svc.registrar_puntual(
        db,
        red_id=cerete,
        presion=sim,
        unidad="mca",
        fecha_hora=ts,
        instrumento_codigo="MAN-CAL",
        operario_id=None,
        nodo_id=NODO,
    )
    med = _obtener_mediciones_presion(db, cerete)
    hora_local = ts.astimezone(timezone(timedelta(hours=-5))).hour
    assert med[(NODO, hora_local)] == pytest.approx(sim, abs=1e-3)
