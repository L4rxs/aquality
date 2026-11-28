"""
F6, paso 0: correcciones de la verificación de F4 en el PC del usuario.

1. ALTA — clasificación del cierre. Al cerrar `P_MATRIZ_02` en Cereté, 17
   nodos bajaban hasta −18 mca y el resultado decía "0 sin servicio, 0 bajo el
   mínimo" porque ya estaban bajo 15 mca antes del cierre. Ahora:
   - presión ≤ 0 con el cierre (o sin fuente) → `sin_servicio`, sea cual sea
     la presión base;
   - ya bajo la mínima y empeora más que `CAIDA_CRITICA_OPERACION` →
     `empeora_bajo_minimo` (afectado, ▲ en el mapa y en el panel).
2. MEDIA — los scripts de restauración dicen qué proyecto de compose tocan y
   la guía documenta `COMPOSE_PROJECT_NAME`.
3. BAJA — `fuentes_en_segmento` ya no nombra un tanque que no es del tramo
   (`TORRE_DIST`), y `/watermain` exige y muestra la red.

Se trabaja sobre COPIAS del modelo en tmp; `red_activa.inp` no se escribe.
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
INP_CERETE = RAIZ / "epanet" / "modelos" / "cerete" / "red_activa.inp"
TUBO = "P_MATRIZ_02"
FRONT = RAIZ / "frontend" / "aquality-web" / "src"


def _copia(tmp_path):
    destino = tmp_path / "cerete.inp"
    shutil.copy2(INP_CERETE, destino)
    return str(destino)


def _reglas(db):
    from api.services.normativo import ServicioNormativo

    s = ServicioNormativo(db)
    return s.presion_minima(85000)["valor"], s.caida_critica()["valor"]


class TestClasificacionPura:
    def test_presion_nula_es_sin_servicio_aunque_ya_estuviera_bajo_la_minima(self):
        from api.services.cierre import clasificar_nodo

        assert clasificar_nodo(10.6, -4.7, -18.3, 15.0, 5.0) == ("sin_servicio", "presion_nula")
        assert clasificar_nodo(30.0, 0.0, -30.0, 15.0, 5.0) == ("sin_servicio", "presion_nula")
        # Sin regla de presión mínima, la presión ≤ 0 sigue siendo sin servicio
        assert clasificar_nodo(10.6, -4.7, -18.3, None, None) == ("sin_servicio", "presion_nula")

    def test_ya_sin_presion_y_sin_cambio_no_se_atribuye_al_cierre(self):
        from api.services.cierre import clasificar_nodo

        assert clasificar_nodo(-1.0, -1.0, 0.0, 15.0, 5.0)[0] == "ya_bajo_minimo"

    def test_empeora_bajo_minimo_segun_el_umbral_de_audit_rules(self):
        from api.services.cierre import clasificar_nodo

        assert clasificar_nodo(12.1, 6.0, -5.8, 15.0, 5.0)[0] == "empeora_bajo_minimo"
        assert clasificar_nodo(11.1, 7.8, -3.8, 15.0, 5.0)[0] == "ya_bajo_minimo"
        # Sin valor de la regla: cualquier caída por encima de la tolerancia
        assert clasificar_nodo(11.1, 7.8, -3.8, 15.0, None)[0] == "empeora_bajo_minimo"
        assert clasificar_nodo(11.1, 11.05, -0.05, 15.0, None)[0] == "ya_bajo_minimo"

    def test_los_demas_estados_no_cambian(self):
        from api.services.cierre import clasificar_nodo

        assert clasificar_nodo(20.0, 12.0, -8.0, 15.0, 5.0)[0] == "bajo_minimo"
        assert clasificar_nodo(30.0, 25.0, -5.0, 15.0, 5.0)[0] == "con_caida"
        assert clasificar_nodo(30.0, 30.0, 0.0, 15.0, 5.0)[0] == "sin_cambio"


class TestCereteMatriz02:
    """El caso de la verificación: P_MATRIZ_02 en Cereté (copia del modelo)."""

    def test_reproduce_el_caso_y_ya_no_dice_cero_afectados(self, tmp_path, db):
        from api.services.cierre import analizar_cierre

        minimo, caida = _reglas(db)
        assert minimo == 15.0 and caida is not None
        r = analizar_cierre(_copia(tmp_path), TUBO, minimo, str(tmp_path), caida)
        por = r["resumen"]["por_estado"]
        nodos = {n["id"]: n for n in r["nodos"]}

        # Antes: 0 sin servicio, 0 bajo el mínimo, 17 "ya bajo el mínimo"
        assert por["sin_servicio"] > 0
        assert r["resumen"]["afectados"] == por["sin_servicio"] + por["bajo_minimo"] + por["empeora_bajo_minimo"]
        assert r["resumen"]["afectados"] >= 16

        # Todo nodo con presión ≤ 0 con el cierre es sin servicio (motivo presion_nula)
        for n in r["nodos"]:
            if n["estado"] != "fuente" and n["presion_cierre_min_mca"] is not None and n["presion_cierre_min_mca"] <= 0:
                assert n["estado"] == "sin_servicio" and n["motivo_estado"] == "presion_nula", n
        assert nodos["BQ_SAN_JOSE_1"]["estado"] == "sin_servicio"
        assert nodos["BQ_SAN_JOSE_1"]["delta_peor_mca"] == pytest.approx(-18.34, abs=0.05)
        assert r["resumen"]["sin_servicio_por_presion_nula"] == por["sin_servicio"]

        # Ya bajo la mínima y empeora más que CAIDA_CRITICA_OPERACION → afectado
        for n in r["nodos"]:
            if n["estado"] == "empeora_bajo_minimo":
                assert n["presion_base_min_mca"] < minimo and -n["delta_peor_mca"] > caida
            if n["estado"] == "ya_bajo_minimo":
                assert n["presion_base_min_mca"] < minimo and -(n["delta_peor_mca"] or 0) <= caida
        assert nodos["PTAP_DESCARGA"]["estado"] == "empeora_bajo_minimo"
        assert nodos["BQ_BELLA_VISTA"]["estado"] == "ya_bajo_minimo"  # baja 3,8 mca < 5
        assert r["caida_umbral_mca"] == caida
        # La demanda sin servicio incluye los nodos con presión nula
        assert r["resumen"]["demanda_sin_servicio_ls"] > 0

    def test_torre_dist_no_es_fuente_del_tramo(self, tmp_path):
        from api.services.cierre import analizar_cierre

        r = analizar_cierre(_copia(tmp_path), TUBO, 15.0, str(tmp_path), 5.0)
        a = r["aislamiento"]
        assert a["modo"] == "solo_tuberia"
        assert a["segmento"]["nodos"] == ["BQ_SAN_JOSE_1", "PTAP_DESCARGA"]
        assert a["fuentes_en_segmento"] == []
        assert "TORRE_DIST" in a["fuentes_alcanzables_sin_valvula"]
        assert "TORRE_DIST" not in a["mensaje"]


# ── Por la API, con el worker real ───────────────────────────────────────────


@pytest.fixture(scope="module")
def ingeniero_token(client):
    usuario = "test_ingeniero_f06_paso0"
    with SessionLocal() as s:
        rol = s.execute(text("SELECT id FROM roles WHERE nombre = 'ingeniero'")).scalar()
        s.execute(
            text("""
            INSERT INTO usuarios (username, email, hashed_password, rol_id, activo)
            VALUES (:u, :u || '@test.local', :h, :r, TRUE)
            ON CONFLICT (username) DO UPDATE SET rol_id = EXCLUDED.rol_id, activo = TRUE
        """),
            {"u": usuario, "h": hash_password("ClaveIngenieroF06!"), "r": rol},
        )
        s.commit()
    return token_para(usuario)


def test_api_cierre_de_cerete_marca_los_afectados(client, ingeniero_token):
    with SessionLocal() as s:
        red_id = s.execute(text("SELECT id FROM municipios WHERE codigo = 'cerete'")).scalar()
    if red_id is None:
        pytest.skip("la base de pruebas no tiene la red cerete")
    h = {"Authorization": f"Bearer {ingeniero_token}"}
    r = client.post("/api/v1/escenarios/cierre", json={"red_id": red_id, "tuberia_id": TUBO}, headers=h)
    assert r.status_code == 202, r.text
    tid = r.json()["task_id"]
    fin = time.monotonic() + 120
    while time.monotonic() < fin:
        d = client.get(f"/api/v1/tareas/{tid}", headers=h).json()
        if d.get("estado_db") in ("COMPLETED", "FAILED"):
            break
        time.sleep(0.5)
    assert d["estado_db"] == "COMPLETED", d
    res = d["result"]
    assert res["regla_caida"]["regla"] == "CAIDA_CRITICA_OPERACION"
    assert res["resumen"]["por_estado"]["sin_servicio"] > 0
    assert res["resumen"]["por_estado"]["empeora_bajo_minimo"] > 0
    assert res["aislamiento"]["fuentes_en_segmento"] == []


# ── Restauración: proyecto de compose explícito ──────────────────────────────


class TestRestauracionProyecto:
    def test_restore_describe_el_proyecto_antes_de_confirmar(self):
        s = (RAIZ / "scripts" / "restore.sh").read_text(encoding="utf-8")
        i_desc, i_conf = s.index("describir_proyecto"), s.index("Escriba RESTAURAR")
        assert i_desc < i_conf
        lib = (RAIZ / "scripts" / "lib_respaldo.sh").read_text(encoding="utf-8")
        assert "describir_proyecto()" in lib and "COMPOSE_PROJECT_NAME=<nombre>" in lib

    def test_respaldo_tambien_dice_el_proyecto(self):
        s = (RAIZ / "scripts" / "respaldo.sh").read_text(encoding="utf-8")
        assert "describir_proyecto" in s

    def test_guia_documenta_compose_project_name_en_5_1(self):
        g = (RAIZ / "docs" / "operacion" / "GUIA_BACKUP_RESTORE.md").read_text(encoding="utf-8")
        sec = g[g.index("### 5.1") : g.index("### 5.2")]
        assert "COMPOSE_PROJECT_NAME" in sec
        assert "docker compose ls" in sec


# ── /watermain exige y muestra la red ────────────────────────────────────────


class TestWatermainRed:
    def test_barra_no_ofrece_todas_las_redes_en_watermain(self):
        tb = (FRONT / "components" / "layout" / "TopBar.tsx").read_text(encoding="utf-8")
        assert 'RUTAS_CON_RED = ["/watermain"' in tb

    def test_panel_muestra_la_red_y_el_hook_no_supone_un_id(self):
        hook = (FRONT / "hooks" / "useShutdownAnalysis.ts").read_text(encoding="utf-8")
        assert "useMunicipioActivoId" not in hook
        assert "redId: number | null" in hook
        panel = (FRONT / "features" / "watermain" / "ShutdownPanel.tsx").read_text(encoding="utf-8")
        assert 'data-testid="cierre-red"' in panel
        res = (FRONT / "features" / "watermain" / "ShutdownResults.tsx").read_text(encoding="utf-8")
        assert "empeora_bajo_minimo" in res and "no atribuibles" not in res
