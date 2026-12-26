"""
F5 — Honestidad de la IA y umbrales únicos.

Hecho cuando:
- no existe ningún umbral de presión fijo fuera de `auditoria_reglas`;
- una red sin telemetría no produce alertas de IA.

La telemetría sintética de estas pruebas vive SOLO en la base de pruebas y se
borra al terminar (sensor `SENSOR_PRUEBA_F5`).
"""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import text

from api.core.database import SessionLocal
from api.services.regulatory import RegulatoryService, choose_min_pressure

RAIZ = Path(__file__).resolve().parents[1]
SENSOR = None  # unión de san_carlos elegida por la fixture sensor_sintetico


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.rollback()
    s.close()


def _red(db, codigo):
    return (
        db.execute(text("SELECT id, population AS poblacion FROM networks WHERE code = :c"), {"c": codigo})
        .mappings()
        .first()
    )


# ── 1. Umbrales únicos ──────────────────────────────────────────────────────

# Comparaciones de presión contra un número literal, umbrales con nombre y el
# texto "N mca" en mensajes.
_PATRONES = [
    # (comparar con 0 es el signo, no un umbral; *_pct es relativo)
    re.compile(r"(presion|pressure|delta)(?!\w*pct)\w*\s*(<|>|<=|>=)\s*-?(?!0\b)\d+(\.\d+)?\b", re.I),
    re.compile(r"\bUMBRAL\w*\s*=\s*-?\d", re.I),
    re.compile(r"\bumbral(_alta)?\s*=\s*\d", re.I),
    re.compile(r"\(\d+ mca\)"),
]


class TestSinUmbralesFijos:
    def test_ningun_umbral_de_presion_fijo_en_el_backend(self):
        hallazgos = []
        for py in (RAIZ / "src").rglob("*.py"):
            for n, linea in enumerate(py.read_text(encoding="utf-8").splitlines(), 1):
                codigo = linea.split("#", 1)[0]
                if any(p.search(codigo) for p in _PATRONES):
                    hallazgos.append(f"{py.relative_to(RAIZ)}:{n}: {linea.strip()}")
        assert not hallazgos, "Umbral de presión fijo fuera de auditoria_reglas:\n" + "\n".join(hallazgos)

    def test_vistas_sql_vigentes_leen_auditoria_reglas(self, db):
        for vista in ("critical_nodes_view", "network_summary_view"):
            d = db.execute(text("SELECT pg_get_viewdef(CAST(:v AS regclass), true)"), {"v": vista}).scalar()
            assert "network_min_pressure" in d, vista
            assert not re.search(r"pressure\s*[<>]\s*\(?\d", d), f"{vista} tiene un umbral fijo"

    def test_lectores_usan_el_servicio_normativo(self):
        for ruta in (
            "src/epanet/simulator.py",
            "src/api/tasks/scenarios.py",
            "src/api/tasks/scada_tasks.py",
            "src/api/tasks/ai_tasks.py",
            "src/api/services/audit/service.py",
            "src/api/services/audit/rules_engine.py",
        ):
            fuente = (RAIZ / ruta).read_text(encoding="utf-8")
            assert "regulatory" in fuente, ruta
        # Un solo lector: solo el servicio (y la edición de reglas) leen la tabla
        lectores = [
            p for p in (RAIZ / "src").rglob("*.py") if re.search(r"FROM\s+audit_rules", p.read_text(encoding="utf-8"))
        ]
        assert [p.name for p in lectores] == ["regulatory.py"]

    @pytest.mark.parametrize("poblacion", [None, 1000, 12500, 12501, 85000])
    def test_sql_y_python_eligen_la_misma_presion_minima(self, db, poblacion):
        rid = db.execute(
            text("""
            INSERT INTO networks (code, name, department, population)
            VALUES ('prueba_f5_pob', 'Prueba F5', 'Prueba', :p) RETURNING id"""),
            {"p": poblacion},
        ).scalar()
        sql = db.execute(text("SELECT network_min_pressure(:r)"), {"r": rid}).scalar()
        py = RegulatoryService(db).network_pressure_thresholds(rid)["minima"]["valor"]
        assert (float(sql) if sql is not None else None) == py
        # rollback en la fixture: la red no queda

    def test_reglas_operativas_y_auditoria_separadas(self, db):
        n = RegulatoryService(db)
        assert n.critical_drop()["valor"] == 5 and n.critical_drop()["estado"] == "pendiente_revision_ingeniero"
        assert n.remote_control_risk_drop()["valor"] == 10
        assert not any(r["escenario"] == "operacion" for r in n.audit_rules().values())
        assert {"CAIDA_CRITICA_OPERACION", "CAIDA_RIESGO_TELECONTROL"} <= set(n.rules())

    def test_panel_de_reglas_lista_las_operativas(self, client, admin_token):
        r = client.get("/api/v1/auditoria/reglas", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 200
        assert "CAIDA_RIESGO_TELECONTROL" in {x["codigo"] for x in r.json()["reglas"]}

    def test_presion_minima_pura_coincide_con_el_servicio(self, db):
        reglas = RegulatoryService(db).rules()
        for pob in (5000, 50000):
            assert choose_min_pressure(reglas, pob)["valor_min"] == RegulatoryService(db).min_pressure(pob)["valor"]


# ── 2. Alertas de la simulación: agrupadas y con la regla vigente ───────────


def _alertas_simulacion(db, red_id):
    return (
        db.execute(
            text("""
        SELECT type AS tipo, node_id AS nodo_id, threshold_used AS umbral_utilizado, description AS descripcion, detail AS detalle
          FROM alerts WHERE network_id = :r AND origin = 'simulacion' AND is_active
         ORDER BY type"""),
            {"r": red_id},
        )
        .mappings()
        .all()
    )


class TestAlertasSimulacion:
    def test_una_alerta_por_red_y_tipo(self, db):
        from epanet.simulator import simulate_network

        red = _red(db, "cerete")
        simulate_network("cerete")
        db.commit()
        filas = _alertas_simulacion(db, red["id"])
        tipos = [f["tipo"] for f in filas]
        assert len(tipos) == len(set(tipos)), "una sola alerta vigente por tipo"
        minimo = RegulatoryService(db).network_pressure_thresholds(red["id"])["minima"]
        for f in filas:
            assert f["nodo_id"] is None
            d = f["detalle"]
            assert d["evidencia"] == "simulacion" and d["nodos_evaluados"] > 0
            assert 1 <= len(d["peores"]) <= 5 and d["nodos_afectados"] >= len(d["peores"])
            if f["tipo"] == "presion_baja":
                assert float(f["umbral_utilizado"]) == minimo["valor"] and d["regla"] == minimo["regla"]
                assert f"{d['nodos_afectados']} de {d['nodos_evaluados']} nodos" in f["descripcion"]
        # Solo uniones: embalses y tanques no cuentan
        nodos = {p["nodo_id"] for f in filas for p in f["detalle"]["peores"]}
        tipos_nodo = {
            r[0]
            for r in db.execute(
                text("SELECT DISTINCT type AS tipo FROM nodes WHERE network_id = :r AND id = ANY(:ids)"),
                {"r": red["id"], "ids": list(nodos)},
            )
        }
        assert tipos_nodo <= {"junction"}

    def test_cambiar_una_regla_confirmada_cambia_las_alertas(self, db):
        """Hecho de F5: la siguiente simulación usa el valor nuevo de auditoria_reglas."""
        from epanet.simulator import simulate_network

        red = _red(db, "cerete")
        codigo = RegulatoryService(db).min_pressure(red["poblacion"])["regla"]
        original = (
            db.execute(text("SELECT min_value AS valor_min, version FROM audit_rules WHERE code = :c"), {"c": codigo})
            .mappings()
            .first()
        )
        try:
            simulate_network("cerete")
            antes = {f["tipo"]: f for f in _alertas_simulacion(db, red["id"])}
            db.commit()
            db.execute(text("UPDATE audit_rules SET min_value = 1.0 WHERE code = :c"), {"c": codigo})
            db.commit()
            simulate_network("cerete")
            despues = {f["tipo"]: f for f in _alertas_simulacion(db, red["id"])}
            db.commit()
            assert "presion_baja" in antes
            nuevo = despues.get("presion_baja")
            assert nuevo is None or float(nuevo["umbral_utilizado"]) == 1.0
            assert (
                nuevo is None
                or nuevo["detalle"]["nodos_afectados"] < antes["presion_baja"]["detalle"]["nodos_afectados"]
            )
        finally:
            db.execute(
                text("UPDATE audit_rules SET min_value = :v, version = :ver WHERE code = :c"),
                {"v": original["valor_min"], "ver": original["version"], "c": codigo},
            )
            db.commit()
            simulate_network("cerete")

    def test_red_sin_poblacion_no_evalua_presion_minima(self, db):
        from epanet.simulator import check_alerts

        # F10b: check_alertas escribe en la sesión recibida y no confirma
        antes = db.execute(text("SELECT COUNT(*) FROM alerts WHERE network_id = 1")).scalar()
        sin = {"valor": None, "regla": None, "nota": "sin población", "estado": None}
        try:
            n = check_alerts(db, 1, datetime.now(UTC), thresholds={"minima": sin, "maxima": sin})
            despues = db.execute(text("SELECT COUNT(*) FROM alerts WHERE network_id = 1")).scalar()
            assert n == 0 and despues == antes
        finally:
            db.rollback()


# ── 3. IA solo sobre telemetría real ────────────────────────────────────────


@pytest.fixture
def sensor_sintetico():
    """
    Telemetría horaria de 7 días en una unión de san_carlos (solo en la base
    de pruebas; se borra al terminar). Devuelve (red_id, nodo).
    """
    global SENSOR
    with SessionLocal() as s:
        red_id = _red(s, "san_carlos")["id"]
        SENSOR = s.execute(
            text("SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' ORDER BY id LIMIT 1"),
            {"r": red_id},
        ).scalar()
        assert not s.execute(
            text("SELECT 1 FROM telemetry_averages WHERE network_id = :r AND node_id = :n"),
            {"r": red_id, "n": SENSOR},
        ).first(), "el nodo de prueba ya tiene telemetría"

    def cargar(valores):
        ahora = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        n = len(valores)
        with SessionLocal() as s:
            s.execute(
                text("DELETE FROM telemetry_averages WHERE network_id = :r AND node_id = :n"),
                {"r": red_id, "n": SENSOR},
            )
            s.execute(
                text("""
                INSERT INTO telemetry_averages (network_id, node_id, window_start, window_end, sensor_type,
                                                  mean_value, min_value, max_value, samples)
                VALUES (:r, :n, :ini, :fin, 'presion', :v, :v, :v, 12)"""),
                [
                    {
                        "r": red_id,
                        "n": SENSOR,
                        "ini": ahora - timedelta(hours=n - 1 - i),
                        "fin": ahora - timedelta(hours=n - 2 - i),
                        "v": float(v),
                    }
                    for i, v in enumerate(valores)
                ],
            )
            s.commit()
        return red_id

    yield cargar
    with SessionLocal() as s:
        s.execute(
            text("DELETE FROM telemetry_averages WHERE network_id = :r AND node_id = :n"),
            {"r": red_id, "n": SENSOR},
        )
        s.execute(
            text("DELETE FROM alerts WHERE network_id = :r AND node_id = :n AND origin = 'ia_telemetria'"),
            {"r": red_id, "n": SENSOR},
        )
        s.commit()


def _serie(seed=0, caida=0.0):
    h = np.arange(24 * 7)
    x = 30 + 8 * np.sin(2 * np.pi * h / 24) + np.random.default_rng(seed).normal(0, 0.5, len(h))
    if caida:
        x[-10:] -= caida
    return x


class TestIASoloTelemetria:
    def test_red_sin_telemetria_no_produce_alertas_de_ia(self, db, client, admin_token):
        from api.tasks.ai_tasks import detectar_anomalias_stumpy

        con_datos = {
            r[0]
            for r in db.execute(
                text("SELECT DISTINCT network_id AS red_id FROM telemetry_averages WHERE sensor_type = 'presion'")
            )
        }
        antes = db.execute(text("SELECT COUNT(*) FROM alerts WHERE origin = 'ia_telemetria'")).scalar()
        res = detectar_anomalias_stumpy()
        assert res["estado"] == "completado"
        for r in res["redes"]:
            if r["red_id"] not in con_datos:
                assert r["estado"] == "sin_datos" and r["alertas"] == 0
                assert r["mensaje"] == "Sin datos de sensores: la detección requiere telemetría real"
        assert db.execute(text("SELECT COUNT(*) FROM alerts WHERE origin = 'ia_telemetria'")).scalar() == antes

        red = _red(db, "cerete")["id"]
        e = client.get(f"/api/v1/ia/estado?red_id={red}", headers={"Authorization": f"Bearer {admin_token}"})
        assert e.status_code == 200
        if red not in con_datos:
            assert e.json()["deteccion"] == {
                **e.json()["deteccion"],
                "disponible": False,
                "mensaje": "Sin datos de sensores: la detección requiere telemetría real",
            }

    def test_estado_ia_exige_sesion_y_red_existente(self, client, admin_token):
        assert client.get("/api/v1/ia/estado?red_id=1").status_code == 401
        r = client.get("/api/v1/ia/estado?red_id=999999", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 404

    def test_sin_telemetria_no_hay_pronostico(self, db, client, admin_token):
        from api.tasks.ai_tasks import entrenar_nhits

        red = _red(db, "cerete")["id"]
        r = client.get(
            f"/api/v1/kpis/prediccion_demanda?nodos=J-1&red_id={red}",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r.status_code == 200 and r.json()["sin_telemetria"] is True
        assert r.json()["predicciones"] == [] and "telemetría real" in r.json()["mensaje"]
        if not db.execute(text("SELECT 1 FROM telemetry_averages WHERE sensor_type = 'caudal' LIMIT 1")).first():
            assert "sin entrenar" in entrenar_nhits()

    def test_la_ia_no_lee_resultados_de_simulacion(self):
        for ruta in ("src/api/tasks/ai_tasks.py", "src/api/routers/kpis.py"):
            assert not re.search(r"FROM\s+simulation_results", (RAIZ / ruta).read_text(encoding="utf-8")), ruta

    def test_patron_repetido_no_es_anomalia(self, sensor_sintetico):
        """Con el percentil 95 anterior, cualquier serie tenía 'anomalías'."""
        from api.tasks.ai_tasks import detectar_anomalias_stumpy

        red = sensor_sintetico(_serie(seed=1))
        res = next(r for r in detectar_anomalias_stumpy()["redes"] if r["red_id"] == red)
        assert res["estado"] == "evaluada" and res["sensores"] >= 1
        with SessionLocal() as s:
            assert (
                s.execute(
                    text("SELECT COUNT(*) FROM alerts WHERE node_id = :n AND origin = 'ia_telemetria'"), {"n": SENSOR}
                ).scalar()
                == 0
            )

    def test_caida_en_telemetria_genera_alerta_con_evidencia(self, sensor_sintetico):
        from api.tasks.ai_tasks import detectar_anomalias_stumpy

        red = sensor_sintetico(_serie(seed=2, caida=12))
        detectar_anomalias_stumpy()
        with SessionLocal() as s:
            filas = (
                s.execute(
                    text(
                        "SELECT type AS tipo, origin AS origen, detail AS detalle FROM alerts WHERE node_id = :n AND origin = 'ia_telemetria'"
                    ),
                    {"n": SENSOR},
                )
                .mappings()
                .all()
            )
            minimo = RegulatoryService(s).network_pressure_thresholds(red)["minima"]
        assert len(filas) == 1 and filas[0]["origen"] == "ia_telemetria"
        d = filas[0]["detalle"]
        assert d["evidencia"] == "telemetria" and d["puntaje"] > d["factor"] * d["referencia"]
        assert d["regla_presion_minima"]["valor"] == minimo["valor"]
        # La segunda pasada no duplica
        detectar_anomalias_stumpy()
        with SessionLocal() as s:
            assert (
                s.execute(
                    text("SELECT COUNT(*) FROM alerts WHERE node_id = :n AND origin = 'ia_telemetria'"), {"n": SENSOR}
                ).scalar()
                == 1
            )

    @pytest.mark.parametrize("seed", range(10))
    def test_discordia_sintetica(self, seed):
        from api.tasks.ai_tasks import evaluar_discordia

        assert evaluar_discordia(_serie(seed)) is None
        assert evaluar_discordia(_serie(seed, caida=12)) is not None

    def test_serie_corta_no_se_evalua(self):
        from api.tasks.ai_tasks import evaluar_discordia

        assert evaluar_discordia(_serie()[:48]) is None


# ── 4. Histórico rotulado y datos honestos ──────────────────────────────────


class TestHistoricoYResumen:
    def test_alertas_de_ia_sobre_simulacion_inactivas(self, db):
        assert (
            db.execute(text("SELECT COUNT(*) FROM alerts WHERE origin = 'ia_sobre_simulacion' AND is_active")).scalar()
            == 0
        )
        assert db.execute(text("SELECT COUNT(*) FROM alerts WHERE origin IS NULL")).scalar() == 0

    def test_listado_filtra_por_origen(self, client, admin_token):
        r = client.get(
            "/api/v1/alertas/?origen=simulacion&limit=200", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert r.status_code == 200
        assert all(a["origen"] == "simulacion" for a in r.json()["alertas"])

    def test_resumen_sin_desglose_inventado(self, client, admin_token, db):
        red = _red(db, "cerete")["id"]
        r = client.get(f"/api/v1/overview/dashboard?red_id={red}", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 200
        ia = r.json()["ia"]
        if not ia["deteccion_disponible"]:
            assert ia["stumpy_anomalias_7d"] is None and ia["stumpy_breakdown"] is None
            assert ia["mensaje_sin_sensores"].startswith("Sin datos de sensores")
        assert r.json()["ia_precision_mape"] is None or isinstance(r.json()["ia_precision_mape"], float)

    def test_kpis_resumen_de_ejemplo_retirado(self, client, admin_token):
        assert client.get("/api/v1/kpis/resumen", headers={"Authorization": f"Bearer {admin_token}"}).status_code == 404


class TestUmbralesDelMapa:
    def test_umbrales_presion_de_la_red_salen_de_auditoria_reglas(self, client, admin_token, db):
        red = _red(db, "cerete")
        r = client.get(
            f"/api/v1/red/umbrales-presion?red_id={red['id']}", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert r.status_code == 200
        esperado = RegulatoryService(db).network_pressure_thresholds(red["id"])
        assert r.json()["minima"]["valor"] == esperado["minima"]["valor"]
        assert r.json()["maxima"]["regla"] == "P_MAX_EST"
        assert client.get(f"/api/v1/red/umbrales-presion?red_id={red['id']}").status_code == 401

    def test_frontend_sin_umbrales_de_presion_fijos(self):
        src = RAIZ / "frontend" / "aquality-web" / "src"
        hallazgos = []
        patron = re.compile(r"PRESION_(ALARMA|ADVERTENCIA)_MCA|\"presion_actual\"\]\s*,\s*\d")
        for f in list(src.rglob("*.ts")) + list(src.rglob("*.tsx")):
            if "lib/demo" in f.as_posix():
                continue  # datos de la demostración rotulada
            for n, linea in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if patron.search(linea):
                    hallazgos.append(f"{f.relative_to(RAIZ)}:{n}")
        assert not hallazgos, hallazgos


class TestOverviewSinContradicciones:
    """F27b: "Modelo calibrado" solo con una calibración aprobada; la última carga es la del modelo."""

    def test_calibrado_sale_de_una_calibracion_aprobada(self, client, admin_token, db):
        red = _red(db, "cerete")["id"]
        aprobada = (
            db.execute(
                text("SELECT 1 FROM calibrations WHERE network_id = :m AND approved_at IS NOT NULL"), {"m": red}
            ).first()
            is not None
        )
        r = client.get(f"/api/v1/overview/dashboard?red_id={red}", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 200
        m = r.json()["modelo_epanet"]
        assert m["calibrado"] is aprobada
        ultima = db.execute(
            text("SELECT max(created_at) FROM model_versions WHERE network_id = :m"), {"m": red}
        ).scalar()
        assert m["ultima_carga_inp"] == (ultima.isoformat() if ultima else None)
