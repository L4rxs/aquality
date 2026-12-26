"""
F4: análisis de cierres en el backend (WNTR + networkx) en vez de epanet-js.

- El resultado cubre TODOS los nodos del modelo, sin el corte de 1000 nodos
  del análisis WASM: se prueba con v9 (1592 nodos), directo y por la API con
  un worker Celery real en la cola `simulacion_interactiva`.
- Las válvulas de aislamiento salen de la topología del modelo; si no hay
  válvulas que aíslen el tramo, el resultado lo dice y solo cierra la tubería.
- v9 se registra solo en la base de pruebas (si no está), leyendo su
  red_activa.inp sin escribirlo; la fixture de sesión de conftest comprueba
  que su hash no cambie.
"""

import shutil
import time
from pathlib import Path

import pytest
from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.security import hash_password
from tests.auth_util import token_para

RAIZ = Path(__file__).resolve().parents[1]
V9 = "red_cerete_profesional_v9"
INP_V9 = RAIZ / "epanet" / "modelos" / V9 / "red_activa.inp"
# Tubería de v9 cuya salida deja sin fuente al sector Cor. Martínez (72 nodos)
TUBO_PUENTE_V9 = "ACR_COR_MARTINEZ"


def _modelo(tmp_path, nombre="m.inp"):
    destino = tmp_path / nombre
    shutil.copy2(INP_V9, destino)
    return str(destino)


# ── Red sintética con válvulas reales (solo en tmp, nunca en epanet/modelos) ──


def _red_con_valvulas(tmp_path, fuente_en_segmento=False):
    """
    R ─P0─ A ─V1─ B ─P1(objetivo)─ C ─V2─ D ─P3─ A (anillo)
    y un ramal E colgado de C por P2. Con `fuente_en_segmento`, un tanque T
    se conecta a B con P4 (dentro del segmento: las válvulas ya no aíslan).
    """
    import wntr

    wn = wntr.network.WaterNetworkModel()
    wn.add_reservoir("R", base_head=60, coordinates=(0, 0))
    for i, n in enumerate("ABCDE"):
        wn.add_junction(n, base_demand=0.002, elevation=10, coordinates=(i + 1, 0))
    wn.add_pipe("P0", "R", "A", length=100, diameter=0.3, roughness=120)
    wn.add_valve("V1", "A", "B", diameter=0.3, valve_type="TCV", initial_setting=0)
    wn.add_pipe("P1", "B", "C", length=100, diameter=0.2, roughness=120)
    wn.add_pipe("P2", "C", "E", length=100, diameter=0.15, roughness=120)
    wn.add_valve("V2", "C", "D", diameter=0.2, valve_type="TCV", initial_setting=0)
    wn.add_pipe("P3", "D", "A", length=100, diameter=0.2, roughness=120)
    if fuente_en_segmento:
        wn.add_tank("T", elevation=30, init_level=5, min_level=0, max_level=10, diameter=10, coordinates=(2, 1))
        wn.add_pipe("P4", "T", "B", length=50, diameter=0.2, roughness=120)
    wn.options.time.duration = 4 * 3600
    ruta = tmp_path / ("sintetica_t.inp" if fuente_en_segmento else "sintetica.inp")
    wntr.network.write_inpfile(wn, str(ruta))
    return str(ruta)


class TestValvulasDeAislamiento:
    def test_encuentra_las_valvulas_reales_y_aisla_el_segmento(self, tmp_path):
        import wntr

        from api.services.cierre import buscar_aislamiento

        wn = wntr.network.WaterNetworkModel(_red_con_valvulas(tmp_path))
        a = buscar_aislamiento(wn, "P1")
        assert a["modo"] == "valvulas_del_modelo"
        assert [e["id"] for e in a["elementos_cerrados"]] == ["V1", "V2"]
        assert all(e["tipo"] == "valvula" for e in a["elementos_cerrados"])
        assert a["segmento"]["nodos"] == ["B", "C", "E"]
        assert a["segmento"]["tuberias"] == ["P1", "P2"]

    def test_si_el_segmento_tiene_una_fuente_lo_dice_y_no_inventa(self, tmp_path):
        import wntr

        from api.services.cierre import buscar_aislamiento

        wn = wntr.network.WaterNetworkModel(_red_con_valvulas(tmp_path, fuente_en_segmento=True))
        a = buscar_aislamiento(wn, "P1")
        assert a["modo"] == "solo_tuberia"
        # T se alcanza sin pasar por una válvula, pero no es extremo del tramo
        # cerrado (paso 0 de F6: antes se nombraba como "fuente del tramo")
        assert a["fuentes_alcanzables_sin_valvula"] == ["T"]
        assert a["fuentes_en_segmento"] == []
        assert [e["id"] for e in a["elementos_cerrados"]] == ["P1"]
        assert "no aíslan" in a["mensaje"] and "no están en el modelo" in a["mensaje"]

    def test_v9_no_tiene_valvulas_y_se_cierra_solo_la_tuberia(self, tmp_path):
        import wntr

        from api.services.cierre import buscar_aislamiento

        wn = wntr.network.WaterNetworkModel(_modelo(tmp_path))
        assert wn.num_valves == 0
        a = buscar_aislamiento(wn, TUBO_PUENTE_V9)
        assert a["modo"] == "solo_tuberia"
        # Su frontera son bombas (no hay válvulas) y desde la tubería se llega a
        # las fuentes sin válvula; ninguna es extremo del tramo cerrado
        assert a["frontera"] and all(f["tipo"] == "bomba" for f in a["frontera"])
        assert a["fuentes_alcanzables_sin_valvula"]
        assert a["fuentes_en_segmento"] == []
        assert a["elementos_cerrados"] == [
            {
                "id": TUBO_PUENTE_V9,
                "tipo": "tuberia",
                "nodo_inicio": "PTAP_DESCARGA",
                "nodo_fin": "BOMBEO_COR_MARTINEZ",
                "motivo": "cierre de la tubería sola (no hay válvulas del modelo que la aíslen)",
            }
        ]
        assert a["mensaje"].startswith("El modelo de la red no tiene válvulas")

    def test_rechaza_lo_que_no_es_una_tuberia(self, tmp_path):
        import wntr

        from api.services.cierre import buscar_aislamiento

        wn = wntr.network.WaterNetworkModel(_red_con_valvulas(tmp_path))
        with pytest.raises(ValueError, match="no existe"):
            buscar_aislamiento(wn, "NO-EXISTE")
        with pytest.raises(ValueError, match="no una tubería"):
            buscar_aislamiento(wn, "V1")


class TestAnalisis:
    def test_valvulas_reales_dejan_sin_servicio_solo_el_segmento(self, tmp_path):
        from api.services.cierre import analizar_cierre

        r = analizar_cierre(_red_con_valvulas(tmp_path), "P1", 10.0, str(tmp_path))
        estados = {n["id"]: n["estado"] for n in r["nodos"]}
        assert {k for k, v in estados.items() if v == "sin_servicio"} == {"B", "C", "E"}
        assert estados["R"] == "fuente"
        assert estados["A"] != "sin_servicio" and estados["D"] != "sin_servicio"
        # Sin servicio: sin presión inventada (EPANET da valores sin sentido ahí)
        for n in r["nodos"]:
            if n["estado"] == "sin_servicio":
                assert n["presion_cierre_min_mca"] is None and n["delta_peor_mca"] is None
        assert r["resumen"]["demanda_sin_servicio_ls"] == pytest.approx(6.0)

    def test_v9_completo_cubre_todos_los_nodos(self, tmp_path):
        """El "Hecho cuando" de F4: más de 1000 nodos, todos en el resultado."""
        import wntr

        from api.services.cierre import analizar_cierre

        modelo = _modelo(tmp_path)
        wn = wntr.network.WaterNetworkModel(modelo)
        assert wn.num_nodes > 1000
        r = analizar_cierre(modelo, TUBO_PUENTE_V9, 15.0, str(tmp_path))
        ids = [n["id"] for n in r["nodos"]]
        assert len(ids) == len(set(ids)) == wn.num_nodes == r["resumen"]["total_nodos"]
        assert set(ids) == set(wn.node_name_list)
        assert sum(r["resumen"]["por_estado"].values()) == wn.num_nodes
        assert r["resumen"]["por_estado"]["sin_servicio"] == 72
        assert r["resumen"]["por_estado"]["fuente"] == wn.num_reservoirs + wn.num_tanks
        assert r["simulacion"]["pasos"] > 1
        caidas = [
            n
            for n in r["nodos"]
            if n["delta_peor_mca"] is not None and n["delta_peor_mca"] <= -0.1 and n["estado"] != "fuente"
        ]
        assert r["resumen"]["nodos_con_caida"] == len(caidas)

    def test_sin_presion_minima_no_clasifica_contra_un_valor_supuesto(self, tmp_path):
        from api.services.cierre import analizar_cierre

        r = analizar_cierre(_red_con_valvulas(tmp_path), "P1", None, str(tmp_path))
        assert r["presion_minima_mca"] is None
        assert r["resumen"]["por_estado"]["bajo_minimo"] == 0
        assert r["resumen"]["por_estado"]["ya_bajo_minimo"] == 0


class TestColaYLimites:
    def test_va_a_simulacion_interactiva_con_su_limite(self):
        from core.celery_app import LIMITES, celery_app

        nombre = "api.tasks.scenarios.analizar_cierre"
        assert nombre in celery_app.tasks
        ruta = celery_app.amqp.router.route({}, nombre)
        assert ruta["queue"].name == "simulacion_interactiva"
        assert nombre in LIMITES

    def test_presion_minima_sale_de_auditoria_reglas(self, db):
        from api.services.normativo import ServicioNormativo

        presion_minima_red = lambda db, pob: ServicioNormativo(db).presion_minima(pob)  # noqa: E731

        reglas = {
            r.codigo: float(r.valor_min)
            for r in db.execute(
                text("SELECT code AS codigo, min_value AS valor_min FROM audit_rules WHERE code LIKE 'P_MIN_DIN%'")
            )
        }
        assert presion_minima_red(db, 85000)["valor"] == reglas["P_MIN_DIN_MAS_12500"]
        assert presion_minima_red(db, 8000)["valor"] == reglas["P_MIN_DIN_HASTA_12500"]
        sin = presion_minima_red(db, None)
        assert sin["valor"] is None and "población" in sin["nota"]


# ── Por la API, con un worker real (como el resto de pruebas de Celery) ──────


@pytest.fixture(scope="module")
def red_v9():
    """Registra v9 en la base de pruebas si no está (sin tocar su red_activa.inp)."""
    from epanet.importer import importar

    creada = False
    with SessionLocal() as s:
        fila = s.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": V9}).first()
        if not fila:
            s.execute(
                text("""
                INSERT INTO networks (code, name, department, is_active)
                VALUES (:c, 'Cereté v9 (pruebas F4)', 'Córdoba', TRUE)
            """),
                {"c": V9},
            )
            s.commit()
            creada = True
        red_id = s.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": V9}).scalar()
        nodos = s.execute(text("SELECT count(*) FROM nodes WHERE network_id = :m"), {"m": red_id}).scalar()
    if not nodos:
        importar(str(INP_V9), V9)
    yield red_id
    if creada:
        with SessionLocal() as s:
            s.execute(text("DELETE FROM async_tasks WHERE network_id = :m"), {"m": red_id})
            s.execute(text("DELETE FROM networks WHERE id = :m"), {"m": red_id})
            s.commit()


@pytest.fixture(scope="module")
def ingeniero_token(client):
    with SessionLocal() as s:
        rol = s.execute(text("SELECT id FROM roles WHERE name = 'ingeniero'")).scalar()
        s.execute(
            text("""
            INSERT INTO users (username, email, hashed_password, role_id, is_active)
            VALUES ('test_ingeniero_f04', 'ingeniero_f04@test.local', :h, :r, TRUE)
            ON CONFLICT (username) DO UPDATE SET role_id = EXCLUDED.role_id, is_active = TRUE
        """),
            {"h": hash_password("ClaveIngenieroF04!"), "r": rol},
        )
        s.commit()
    return token_para("test_ingeniero_f04")


def _esperar(client, token, task_id, limite_s=150):
    fin = time.monotonic() + limite_s
    while time.monotonic() < fin:
        r = client.get(f"/api/v1/tareas/{task_id}", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        d = r.json()
        if d["estado_db"] in ("COMPLETED", "FAILED"):
            return d
        time.sleep(1)
    pytest.fail(f"La tarea {task_id} no terminó en {limite_s} s (¿worker de simulacion_interactiva corriendo?)")


class TestEndpoint:
    def test_tuberias_de_v9_sin_limite(self, client, red_v9, ingeniero_token):
        import wntr

        r = client.get(
            "/api/v1/escenarios/cierre/tuberias",
            params={"red_id": red_v9},
            headers={"Authorization": f"Bearer {ingeniero_token}"},
        )
        assert r.status_code == 200
        wn = wntr.network.WaterNetworkModel(str(INP_V9))
        assert r.json()["count"] == wn.num_pipes > 1000

    def test_analiza_un_cierre_sobre_v9_completo(self, client, red_v9, ingeniero_token):
        r = client.post(
            "/api/v1/escenarios/cierre",
            json={"red_id": red_v9, "tuberia_id": TUBO_PUENTE_V9},
            headers={"Authorization": f"Bearer {ingeniero_token}"},
        )
        assert r.status_code == 202, r.text
        d = _esperar(client, ingeniero_token, r.json()["task_id"])
        assert d["estado_db"] == "COMPLETED", d
        res = d["result"]
        assert res["estado"] == "completado"
        assert res["resumen"]["total_nodos"] == 1592 == len(res["nodos"])
        assert res["nodos_sin_ubicacion"] == 0
        assert all(n["lon"] is not None and n["lat"] is not None for n in res["nodos"])
        assert res["aislamiento"]["modo"] == "solo_tuberia"
        assert [e["id"] for e in res["aislamiento"]["elementos_cerrados"]] == [TUBO_PUENTE_V9]
        assert res["usuarios_afectados"] is None and "Sin datos" in res["nota_usuarios"]
        # Paso 0A de F27: la zona de cierre (envolvente del segmento aislado) para el mapa
        zona = res["zona_cierre"]
        assert zona["geometria"]["type"] == "Polygon" and zona["tuberias_con_geometria"] == 1
        assert res["simulacion"]["base_reutilizada"] in (True, False)
        # F24c (D-M2-7): desglose de la tarea completa, además del del motor
        etapas = res["simulacion"]["segundos_tarea"]
        assert {"copia_modelo", "motor", "ubicacion", "total_tarea"} <= set(etapas)
        assert etapas["total_tarea"] == res["duracion_s"]
        with SessionLocal() as s:
            fila = s.execute(
                text(
                    "SELECT task_type AS tipo_tarea, task_name AS nombre_tarea, attempts AS intentos FROM async_tasks WHERE id = :i"
                ),
                {"i": r.json()["task_id"]},
            ).first()
        assert fila == ("cierre", "api.tasks.scenarios.analizar_cierre", 1)

    def test_tuberia_inexistente_404(self, client, red_v9, ingeniero_token):
        r = client.post(
            "/api/v1/escenarios/cierre",
            json={"red_id": red_v9, "tuberia_id": "NO-EXISTE"},
            headers={"Authorization": f"Bearer {ingeniero_token}"},
        )
        assert r.status_code == 404

    def test_red_inexistente_404(self, client, ingeniero_token):
        r = client.post(
            "/api/v1/escenarios/cierre",
            json={"red_id": 999999, "tuberia_id": "X"},
            headers={"Authorization": f"Bearer {ingeniero_token}"},
        )
        assert r.status_code == 404

    def test_sin_sesion_401_y_operador_puede(self, client, red_v9, operador_token):
        assert (
            client.post("/api/v1/escenarios/cierre", json={"red_id": red_v9, "tuberia_id": TUBO_PUENTE_V9}).status_code
            == 401
        )
        r = client.get(
            "/api/v1/escenarios/cierre/tuberias",
            params={"red_id": red_v9},
            headers={"Authorization": f"Bearer {operador_token}"},
        )
        assert r.status_code == 200


class TestSinWasmNiPwa:
    """Decisión de producto (plan §1.2): sin motor WASM ni modo offline."""

    FRONT = RAIZ / "frontend" / "aquality-web"

    def test_frontend_sin_epanet_js(self):
        omitir = {"node_modules", ".next", "test-results", "playwright-report"}
        encontrados = []
        for ruta in self.FRONT.rglob("*"):
            if any(p in omitir for p in ruta.relative_to(self.FRONT).parts) or not ruta.is_file():
                continue
            try:
                if "epanet-js" in ruta.read_text(encoding="utf-8"):
                    encontrados.append(str(ruta.relative_to(RAIZ)))
            except UnicodeDecodeError, OSError:
                continue
        assert encontrados == []

    def test_motor_del_navegador_retirado(self):
        assert not (self.FRONT / "src" / "lib" / "watermain").exists()
        assert not (self.FRONT / "src" / "lib" / "epanet").exists()
        for archivo in ("WASM_ENGINE.md", "PWA_OFFLINE.md"):
            assert not (RAIZ / "docs" / archivo).exists()
            assert (RAIZ / "docs" / "archive" / "wasm-pwa" / archivo).exists()
        assert not (RAIZ / "scripts" / "validate-wasm-parity.py").exists()
        assert (RAIZ / "docs" / "archive" / "wasm-pwa" / "README.md").exists()

    def test_sin_pwa(self):
        publico = self.FRONT / "public"
        assert not any(publico.rglob("manifest*.json")) and not any(publico.rglob("*.webmanifest"))
        assert not any(publico.rglob("sw.js")) and not any(publico.rglob("workbox-*.js"))
        paquete = (self.FRONT / "package.json").read_text(encoding="utf-8")
        assert "next-pwa" not in paquete and "workbox" not in paquete

    def test_sync_offline_retirado(self, client):
        from api.main import app

        rutas = {getattr(r, "path", "") for r in app.routes}
        assert not any(r.startswith("/api/v1/sync") for r in rutas)
