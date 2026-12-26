"""
F12 — Preparación de visitas de campo desde la oficina.

- Sugerencias con su porqué (confianza y banda Monte Carlo, auditoría, alertas
  agrupadas de F5 y cierres recientes); quitar y agregar puntos a mano.
- Presión esperada: simulación del modelo activo a la hora prevista con su
  banda; sin ella, "Sin simulación para esa hora".
- PDF imprimible con tabla, coordenadas, presión y banda, instrumento, espacio
  para lectura y hora, croquis y QR al enlace en línea.
- Enlace de solo lectura: token limitado al plan, con vencimiento, revocable,
  en bitacora_accesos y sin acceso a nada más (ver también el test
  transversal de F2).
- Lecturas en /campo contra el plan y cierre con lo cubierto, lo pendiente y
  el cambio de confianza. Roles: ingeniero/admin editan, operador consulta.
- "Hecho cuando": un plan de 15 puntos se crea, se imprime y se cierra con sus
  lecturas, y el resumen de confianza refleja los nodos en N3.

Los datos que se crean (planes, lecturas, hallazgos, alertas y tareas de
prueba) se borran al terminar y se recalcula la confianza de la red.
"""

import json
import os
import shutil
import subprocess
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text

from api.core.database import SessionLocal
from api.services import visitas as svc
from api.services.confianza import recalcular_niveles
from tests.auth_util import token_para
from tests.test_f02_seguridad_acceso import _crear_usuario

RAIZ = Path(__file__).resolve().parent.parent
CODIGO_RED = "cienaga_de_oro"  # 21 nudos: cabe un plan de 15 puntos


def _h(tok):
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture(scope="module")
def red_id():
    with SessionLocal() as db:
        rid = db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": CODIGO_RED}).scalar()
        if rid is None:
            pytest.skip(f"La red {CODIGO_RED} no está importada en la base de pruebas")
        n = db.execute(
            text("SELECT COUNT(*) FROM nodes WHERE network_id = :r AND type = 'junction'"), {"r": rid}
        ).scalar()
        assert n >= 15
    return rid


@pytest.fixture(scope="module")
def tokens():
    out = {}
    for rol in ("ingeniero", "operador", "gerencia", "admin"):
        u = f"f12_{rol}"
        _crear_usuario(u, f"ClaveF12{rol.title()}!2026", rol)
        out[rol] = token_para(u)
    return out


@pytest.fixture
def limpiar(red_id):
    """Borra lo que el test crea en la red y recalcula su confianza."""
    creados = {"planes": [], "alertas": [], "proyectos": [], "tareas": []}
    yield creados
    with SessionLocal() as db:
        db.execute(text("DELETE FROM field_measurements WHERE visit_plan_id = ANY(:p)"), {"p": creados["planes"]})
        db.execute(text("DELETE FROM visit_plans WHERE id = ANY(:p)"), {"p": creados["planes"]})
        db.execute(text("DELETE FROM alerts WHERE id = ANY(:a)"), {"a": creados["alertas"]})
        db.execute(text("DELETE FROM audit_projects WHERE id = ANY(:a)"), {"a": creados["proyectos"]})
        db.execute(text("DELETE FROM async_tasks WHERE id = ANY(:t)"), {"t": creados["tareas"]})
        db.commit()
        recalcular_niveles(db, red_id)


def _crear(client, tok, red_id, limpiar, **extra):
    body = {"red_id": red_id, "nombre": "Plan de prueba F12", "fecha_visita": "2026-11-25T09:00:00-05:00"}
    body.update(extra)
    r = client.post("/api/v1/visitas/planes", headers=_h(tok), json=body)
    assert r.status_code == 201, r.text
    limpiar["planes"].append(r.json()["id"])
    return r.json()


def _esperar_tarea_del_plan(plan_id, limite_s=120.0):
    """
    Espera a que termine la simulación que el alta del plan encoló en el worker.

    Sin esto, un worker real que termina después de la simulación en proceso
    reescribe el estado del plan (p. ej. la huella del modelo que el test
    alteró a propósito) y el resultado depende de quién llegue último. Sin
    worker la tarea queda PENDIENTE: se deja de esperar al límite.
    """
    import time

    fin = time.monotonic() + limite_s
    while time.monotonic() < fin:
        with SessionLocal() as db:
            estado = db.execute(
                text("""
                SELECT t.status AS estado FROM visit_plans p JOIN async_tasks t ON t.id = p.simulation_task_id
                 WHERE p.id = :p
            """),
                {"p": plan_id},
            ).scalar()
        if estado is None or estado in ("COMPLETED", "FAILED"):
            return
        time.sleep(0.5)


def _simular(plan_id):
    """Corre la simulación del plan en el proceso, después de la del worker si la hay."""
    from api.services.auditoria.dictamen import sha256_archivo
    from api.tasks.scenarios import _obtener_ruta_inp_base

    _esperar_tarea_del_plan(plan_id)
    ruta = _obtener_ruta_inp_base(CODIGO_RED)
    with SessionLocal() as db:
        return svc.simular(db, plan_id, ruta, sha256_archivo(ruta))


# =============================================================================
# Esquema y despliegue
# =============================================================================


class TestEsquema:
    def test_migracion_en_la_revision_base(self):
        # F9: la 027 quedó como la última de la cadena legada y dentro de la revisión base de Alembic
        assert (RAIZ / "sql" / "legacy" / "027_planes_visita.sql").exists()
        from scripts.esquema_legado import ORDEN_SQL

        assert ORDEN_SQL[-1] == "027_planes_visita.sql"
        base = (RAIZ / "alembic" / "sql" / "0001_esquema_base.sql").read_text(encoding="utf-8")
        assert "CREATE TABLE public.planes_visita_enlaces" in base

    def test_nombres_nuevos_sin_municipio(self):
        sql = (RAIZ / "sql" / "legacy" / "027_planes_visita.sql").read_text().lower()
        # Solo se REFERENCIA la tabla y columna existentes hasta F13
        restos = sql.replace("municipios(id)", "").replace("nodos(municipio_id, id)", "")
        lineas = [ln for ln in restos.splitlines() if "municipio" in ln and not ln.strip().startswith("--")]
        assert not lineas, lineas
        for f in ("src/api/services/visitas.py", "src/api/routers/visitas.py", "src/api/services/visitas_pdf.py"):
            codigo = (RAIZ / f).read_text()
            assert "municipio_id:" not in codigo and "def municipio" not in codigo, f

    def test_tarea_en_cola_interactiva_con_limite(self):
        from core.celery_app import LIMITES, celery_app

        nombre = "api.tasks.visitas_tasks.simular_plan_visita"
        assert nombre in LIMITES
        ruta = celery_app.amqp.router.route({}, nombre)
        assert ruta["queue"].name == "simulacion_interactiva"


# =============================================================================
# Sugerencias
# =============================================================================


class TestSugerencias:
    def test_motivos_de_cada_fuente(self, client, tokens, red_id, limpiar):
        with SessionLocal() as db:
            nodos = [
                r[0]
                for r in db.execute(
                    text("SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' AND is_active ORDER BY id"),
                    {"r": red_id},
                )
            ]
            banda_ancha, banda_estrecha, n_aud, n_alerta, n_cierre = nodos[:5]
            db.execute(
                text("""
                UPDATE node_confidence SET estimated_min_pressure = :a, estimated_max_pressure = :b, reference_hour = 7
                 WHERE network_id = :r AND node_id = :n
            """),
                [
                    {"a": 10, "b": 19, "r": red_id, "n": banda_ancha},
                    {"a": 10, "b": 11, "r": red_id, "n": banda_estrecha},
                ],
            )
            pid = db.execute(
                text("""
                INSERT INTO audit_projects (name, type, target_network_id, file_name, file_sha256,
                                            file_path, source_crs, detected_crs, diagnosis, network_geojson)
                VALUES ('Ampliación F12', 'ampliacion', :r, 'x.inp', :h, '/tmp/x.inp', 'EPSG:4326', TRUE, '{}', '{}')
                RETURNING id
            """),
                {"r": red_id, "h": "0" * 64},
            ).scalar()
            limpiar["proyectos"].append(pid)
            run = db.execute(
                text("""
                INSERT INTO audit_runs (project_id, status, completed_at) VALUES (:p, 'completado', NOW()) RETURNING id
            """),
                {"p": pid},
            ).scalar()
            db.execute(
                text("""
                INSERT INTO audit_findings (run_id, project_id, scenario, severity, element_type, element_id, message)
                VALUES (:run, :p, 'empalme', 'incumple', 'red_existente', :n, 'Queda bajo la presión mínima con el empalme')
            """),
                {"run": run, "p": pid, "n": n_aud},
            )
            aid = db.execute(
                text("""
                INSERT INTO alerts (network_id, type, severity, description, origin, detail)
                VALUES (:r, 'presion_baja', 'warning', 'prueba F12', 'simulacion', CAST(:d AS JSONB)) RETURNING id
            """),
                {"r": red_id, "d": json.dumps({"peores": [{"nodo_id": n_alerta, "presion_mca": 9.1}]})},
            ).scalar()
            limpiar["alertas"].append(aid)
            tid = f"f12-cierre-{uuid.uuid4()}"
            db.execute(
                text("""
                INSERT INTO async_tasks (id, task_type, reference_id, network_id, status, result)
                VALUES (:t, 'cierre', :r, :r, 'COMPLETED', CAST(:res AS JSONB))
            """),
                {
                    "t": tid,
                    "r": red_id,
                    "res": json.dumps(
                        {
                            "estado": "completado",
                            "tuberia_id": "P_F12",
                            "nodos": [
                                {"id": n_cierre, "estado": "sin_servicio"},
                                {"id": nodos[6], "estado": "sin_cambio"},
                            ],
                        }
                    ),
                },
            )
            limpiar["tareas"].append(tid)
            # El mismo tramo analizado otra vez (más antiguo) no duplica el motivo
            tid2 = f"f12-cierre-{uuid.uuid4()}"
            db.execute(
                text("""
                INSERT INTO async_tasks (id, task_type, reference_id, network_id, status, result, created_at)
                VALUES (:t, 'cierre', :r, :r, 'COMPLETED', CAST(:res AS JSONB), NOW() - INTERVAL '1 day')
            """),
                {
                    "t": tid2,
                    "r": red_id,
                    "res": json.dumps(
                        {
                            "estado": "completado",
                            "tuberia_id": "P_F12",
                            "nodos": [{"id": n_cierre, "estado": "sin_servicio"}],
                        }
                    ),
                },
            )
            limpiar["tareas"].append(tid2)
            db.commit()
        try:
            r = client.get(f"/api/v1/visitas/sugerencias?red_id={red_id}&limite=60", headers=_h(tokens["ingeniero"]))
            assert r.status_code == 200, r.text
            por = {s["nodo_id"]: s for s in r.json()["sugerencias"]}
            tipos = lambda n: {m["tipo"] for m in por[n]["motivos"]}  # noqa: E731
            texto = lambda n: " ".join(m["texto"] for m in por[n]["motivos"])  # noqa: E731
            assert "puesto 1 de" in texto(banda_ancha) and "9,0 mca" in texto(banda_ancha)
            assert por[banda_ancha]["puntaje"] > por[banda_estrecha]["puntaje"]
            assert "auditoria" in tipos(n_aud) and "■ Incumple" in texto(n_aud)
            assert "alerta" in tipos(n_alerta) and f"#{aid}" in texto(n_alerta)
            assert "cierre" in tipos(n_cierre) and "P_F12" in texto(n_cierre) and "sin servicio" in texto(n_cierre)
            assert sum(1 for m in por[n_cierre]["motivos"] if m["tipo"] == "cierre") == 1
            assert "cierre" not in tipos(nodos[6]) if nodos[6] in por else True
            # Sin evidencia inventada: cada sugerencia tiene al menos un motivo
            assert all(s["motivos"] for s in r.json()["sugerencias"])
        finally:
            with SessionLocal() as db:
                db.execute(
                    text("""
                    UPDATE node_confidence SET estimated_min_pressure = NULL, estimated_max_pressure = NULL,
                           reference_hour = NULL WHERE network_id = :r AND node_id = ANY(:n)
                """),
                    {"r": red_id, "n": [banda_ancha, banda_estrecha]},
                )
                db.commit()

    def test_n3_no_se_sugiere_por_confianza(self, red_id):
        with SessionLocal() as db:
            cand = {}
            svc._motivos_confianza(db, red_id, cand)
            n3 = {
                r[0]
                for r in db.execute(
                    text("SELECT node_id AS nodo_id FROM node_confidence WHERE network_id = :r AND level >= 2"),
                    {"r": red_id},
                )
            }
            assert not (n3 & set(cand))

    def test_roles(self, client, tokens, red_id):
        assert (
            client.get(f"/api/v1/visitas/sugerencias?red_id={red_id}", headers=_h(tokens["operador"])).status_code
            == 403
        )
        assert (
            client.get(f"/api/v1/visitas/sugerencias?red_id={red_id}", headers=_h(tokens["admin"])).status_code == 200
        )
        assert client.get("/api/v1/visitas/sugerencias?red_id=999999", headers=_h(tokens["admin"])).status_code == 404


# =============================================================================
# Plan: creación, edición y roles
# =============================================================================


class TestPlan:
    def test_crear_con_sugerencias_y_editar_puntos_a_mano(self, client, tokens, red_id, limpiar):
        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=5)
        assert len(d["puntos"]) == 5 and all(p["origen"] == "sugerido" for p in d["puntos"])
        assert d["hora_local"] == 9 and d["estado"] == "abierto"
        assert d["confianza_inicial"]["conteo"]
        # quitar uno
        quitado = d["puntos"][0]
        r = client.delete(f"/api/v1/visitas/planes/{d['id']}/puntos/{quitado['id']}", headers=_h(tokens["ingeniero"]))
        assert r.status_code == 200 and quitado["nodo_id"] not in [p["nodo_id"] for p in r.json()["puntos"]]
        # agregar a mano uno que no estaba
        with SessionLocal() as db:
            libre = db.execute(
                text("""
                SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' AND is_active
                   AND id <> ALL(:ya) ORDER BY id DESC LIMIT 1
            """),
                {"r": red_id, "ya": [p["nodo_id"] for p in r.json()["puntos"]]},
            ).scalar()
        r = client.post(
            f"/api/v1/visitas/planes/{d['id']}/puntos",
            headers=_h(tokens["ingeniero"]),
            json={"nodo_id": libre, "acceso": "Hidrante frente a la iglesia", "instrumento": "Manómetro 0-60 mca"},
        )
        assert r.status_code == 201, r.text
        nuevo = next(p for p in r.json()["puntos"] if p["nodo_id"] == libre)
        assert nuevo["origen"] == "manual" and nuevo["acceso"] == "Hidrante frente a la iglesia"
        assert r.json()["simulacion"]["vigente"] is False  # agregar un punto obliga a simular de nuevo
        # repetido → 409; tanque → 422; inexistente → 404
        assert (
            client.post(
                f"/api/v1/visitas/planes/{d['id']}/puntos", headers=_h(tokens["ingeniero"]), json={"nodo_id": libre}
            ).status_code
            == 409
        )
        with SessionLocal() as db:
            tanque = db.execute(
                text("SELECT id FROM nodes WHERE network_id = :r AND type <> 'junction' LIMIT 1"), {"r": red_id}
            ).scalar()
        assert (
            client.post(
                f"/api/v1/visitas/planes/{d['id']}/puntos", headers=_h(tokens["ingeniero"]), json={"nodo_id": tanque}
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/api/v1/visitas/planes/{d['id']}/puntos",
                headers=_h(tokens["ingeniero"]),
                json={"nodo_id": "NO_EXISTE_F12"},
            ).status_code
            == 404
        )
        # editar acceso e instrumento
        r = client.patch(
            f"/api/v1/visitas/planes/{d['id']}/puntos/{nuevo['id']}",
            headers=_h(tokens["ingeniero"]),
            json={"acceso": "", "instrumento": "Data-logger"},
        )
        p = next(x for x in r.json()["puntos"] if x["id"] == nuevo["id"])
        assert p["acceso"] is None and p["instrumento"] == "Data-logger"

    def test_crear_con_nodos_elegidos(self, client, tokens, red_id, limpiar):
        with SessionLocal() as db:
            nodos = [
                r[0]
                for r in db.execute(
                    text("SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' ORDER BY id LIMIT 3"),
                    {"r": red_id},
                )
            ]
        d = _crear(client, tokens["admin"], red_id, limpiar, nodos=nodos)
        assert [p["nodo_id"] for p in d["puntos"]] == nodos
        assert (
            client.post(
                "/api/v1/visitas/planes",
                headers=_h(tokens["admin"]),
                json={"red_id": red_id, "nombre": "Sin zona", "fecha_visita": "2026-11-25T09:00:00", "nodos": nodos},
            ).status_code
            == 422
        )

    def test_roles(self, client, tokens, red_id, limpiar):
        body = {"red_id": red_id, "nombre": "Plan operador", "fecha_visita": "2026-11-25T09:00:00-05:00"}
        assert client.post("/api/v1/visitas/planes", headers=_h(tokens["operador"]), json=body).status_code == 403
        assert client.post("/api/v1/visitas/planes", headers=_h(tokens["gerencia"]), json=body).status_code == 403
        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=2)
        pid = d["id"]
        op = _h(tokens["operador"])
        assert client.get(f"/api/v1/visitas/planes/{pid}", headers=op).status_code == 200
        assert client.get(f"/api/v1/visitas/planes?red_id={red_id}", headers=op).status_code == 200
        assert client.get(f"/api/v1/visitas/planes/{pid}", headers=_h(tokens["gerencia"])).status_code == 403
        for metodo, url, body in [
            ("PATCH", f"/api/v1/visitas/planes/{pid}", {"nombre": "otro"}),
            ("POST", f"/api/v1/visitas/planes/{pid}/puntos", {"nodo_id": "x"}),
            ("POST", f"/api/v1/visitas/planes/{pid}/enlaces", {"dias": 1}),
            ("POST", f"/api/v1/visitas/planes/{pid}/pdf", {}),
            ("POST", f"/api/v1/visitas/planes/{pid}/simular", None),
            ("POST", f"/api/v1/visitas/planes/{pid}/cerrar", {"confirmar_pendientes": True}),
            ("DELETE", f"/api/v1/visitas/planes/{pid}/puntos/{d['puntos'][0]['id']}", None),
        ]:
            assert client.request(metodo, url, headers=op, json=body).status_code == 403, url
        listado = client.get(f"/api/v1/visitas/planes?red_id={red_id}", headers=op).json()["planes"]
        assert any(p["id"] == pid and p["puntos"] == 2 for p in listado)


# =============================================================================
# Presión esperada a la hora de la visita
# =============================================================================


class TestPresionEsperada:
    def test_simulacion_a_la_hora_de_la_visita_con_banda(self, client, tokens, red_id, limpiar):
        import wntr

        from api.tasks.scenarios import _obtener_ruta_inp_base

        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=4, fecha_visita="2026-11-25T14:30:00-05:00")
        res = _simular(d["id"])
        assert res["hora"] == 14 and not res["sin_resultado"]
        d = client.get(f"/api/v1/visitas/planes/{d['id']}", headers=_h(tokens["operador"])).json()
        assert d["simulacion"]["vigente"] and d["simulacion"]["hora"] == 14
        assert d["simulacion"]["supuestos"]["criterio_hora"] == "hora_objetivo"
        # Mismo valor que una corrida independiente del modelo a las 14:00
        wn = wntr.network.WaterNetworkModel(_obtener_ruta_inp_base(CODIGO_RED))
        wn.options.time.duration = 24 * 3600
        wn.options.time.hydraulic_timestep = wn.options.time.report_timestep = 3600
        tmp = Path(os.environ.get("TMPDIR", "/tmp")) / f"f12_{uuid.uuid4().hex}"
        tmp.mkdir()
        try:
            pres = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=str(tmp / "x")).node["pressure"].loc[14 * 3600]
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        for p in d["puntos"]:
            assert p["presion_esperada_mca"] == pytest.approx(float(pres[p["nodo_id"]]), abs=1e-3)
            assert p["banda_min_mca"] <= p["banda_max_mca"]
            assert p["sin_simulacion"] is None

    def test_sin_simulacion_lo_dice_y_no_estima(self, client, tokens, red_id, limpiar):
        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=2)
        _esperar_tarea_del_plan(d["id"])
        with SessionLocal() as db:
            db.execute(
                text("UPDATE visit_plans SET simulation_status = 'error', simulation_error = 'prueba' WHERE id = :p"),
                {"p": d["id"]},
            )
            db.commit()
        d2 = client.get(f"/api/v1/visitas/planes/{d['id']}", headers=_h(tokens["ingeniero"])).json()
        for p in d2["puntos"]:
            assert p["presion_esperada_mca"] is None and p["banda_min_mca"] is None
            assert p["sin_simulacion"].startswith("Sin simulación para esa hora")

    def test_modelo_cambiado_invalida_la_simulacion(self, client, tokens, red_id, limpiar):
        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=2)
        _simular(d["id"])
        with SessionLocal() as db:
            db.execute(
                text("UPDATE visit_plans SET simulation_model_sha256 = :s WHERE id = :p"),
                {"s": "f" * 64, "p": d["id"]},
            )
            db.commit()
        d2 = client.get(f"/api/v1/visitas/planes/{d['id']}", headers=_h(tokens["ingeniero"])).json()
        assert not d2["simulacion"]["vigente"] and "modelo activo cambió" in d2["simulacion"]["motivo"]
        assert all(p["presion_esperada_mca"] is None for p in d2["puntos"])

    def test_cambiar_la_hora_pide_simular_de_nuevo(self, client, tokens, red_id, limpiar):
        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=2)
        _simular(d["id"])
        r = client.patch(
            f"/api/v1/visitas/planes/{d['id']}",
            headers=_h(tokens["ingeniero"]),
            json={"fecha_visita": "2026-11-25T16:00:00-05:00"},
        )
        assert r.status_code == 200 and r.json()["hora_local"] == 16
        assert r.json()["simulacion"]["vigente"] is False

    def test_tarea_falla_sin_modelo_y_deja_el_motivo(self, red_id, limpiar):
        from api.tasks import visitas_tasks

        with SessionLocal() as db:
            plan = svc.crear_plan(
                db,
                red_id=red_id,
                nombre="Sin modelo",
                fecha_visita=datetime.now(UTC),
                notas=None,
                nodos=None,
                limite=1,
                usuario_id=None,
            )
            db.commit()
        limpiar["planes"].append(plan["id"])
        import api.tasks.scenarios as esc

        real = esc._obtener_ruta_inp_base
        esc._obtener_ruta_inp_base = lambda codigo: None
        try:
            r = visitas_tasks.simular_plan_visita.run(plan["id"])
        finally:
            esc._obtener_ruta_inp_base = real
        assert r["estado"] == "error"
        with SessionLocal() as db:
            d = svc.detalle_plan(db, plan["id"])
        assert d["simulacion"]["estado"] == "error"
        assert d["simulacion"]["motivo"].startswith("Sin simulación para esa hora")


# =============================================================================
# Enlace de solo lectura
# =============================================================================


def _acciones(plan_id):
    with SessionLocal() as db:
        return [
            r[0]
            for r in db.execute(
                text("SELECT action AS accion FROM access_logs WHERE detail->>'plan_id' = :p ORDER BY id"),
                {"p": str(plan_id)},
            )
        ]


class TestEnlace:
    def test_enlace_vigente_solo_muestra_su_plan(self, client, tokens, red_id, limpiar):
        a = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=2, nombre="Plan A")
        b = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=3, nombre="Plan B")
        r = client.post(f"/api/v1/visitas/planes/{a['id']}/enlaces", headers=_h(tokens["ingeniero"]), json={"dias": 2})
        assert r.status_code == 201
        e = r.json()
        assert e["url"].endswith(f"/visita#t={e['token']}") and len(e["token"]) >= 40
        # Solo el hash se guarda
        with SessionLocal() as db:
            fila = db.execute(text("SELECT token_sha256 FROM visit_plan_links WHERE id = :i"), {"i": e["id"]}).scalar()
        assert fila == svc.hash_token(e["token"]) and e["token"] not in fila
        client.cookies.clear()
        v = client.post("/api/v1/visitas/enlace", json={"token": e["token"]})
        assert v.status_code == 200
        datos = v.json()
        assert datos["nombre"] == "Plan A" and len(datos["puntos"]) == 2
        assert set(datos) == {
            "nombre",
            "red",
            "fecha_visita",
            "hora_local",
            "notas",
            "estado",
            "simulacion",
            "enlace_vence_en",
            "puntos",
        }
        assert set(datos["puntos"][0]) == {
            "numero",
            "nodo_id",
            "lat",
            "lon",
            "acceso",
            "instrumento",
            "presion_esperada_mca",
            "banda_min_mca",
            "banda_max_mca",
            "sin_simulacion",
            "motivos",
        }
        assert "Plan B" not in v.text and b["puntos"][-1]["nodo_id"] not in [p["nodo_id"] for p in datos["puntos"]]
        # El token no es una sesión
        assert client.get(f"/api/v1/visitas/planes/{a['id']}", headers=_h(e["token"])).status_code == 401
        assert {"enlace_visita_creado", "enlace_visita_usado"} <= set(_acciones(a["id"]))
        detalle = client.get(f"/api/v1/visitas/planes/{a['id']}", headers=_h(tokens["operador"])).json()
        assert detalle["enlaces"][0]["usos"] == 1 and detalle["enlaces"][0]["vigente"]
        assert "token" not in detalle["enlaces"][0]

    def test_vencido_y_revocado_no_abren(self, client, tokens, red_id, limpiar):
        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=1)
        ing = _h(tokens["ingeniero"])
        e1 = client.post(f"/api/v1/visitas/planes/{d['id']}/enlaces", headers=ing, json={"dias": 1}).json()
        e2 = client.post(f"/api/v1/visitas/planes/{d['id']}/enlaces", headers=ing, json={"dias": 1}).json()
        with SessionLocal() as db:
            db.execute(
                text("UPDATE visit_plan_links SET expires_at = NOW() - INTERVAL '1 minute' WHERE id = :i"),
                {"i": e1["id"]},
            )
            db.commit()
        assert client.post("/api/v1/visitas/enlace", json={"token": e1["token"]}).status_code == 404
        assert client.post("/api/v1/visitas/enlace", json={"token": e2["token"]}).status_code == 200
        r = client.post(f"/api/v1/visitas/planes/{d['id']}/enlaces/{e2['id']}/revocar", headers=ing)
        assert r.status_code == 200
        assert client.post("/api/v1/visitas/enlace", json={"token": e2["token"]}).status_code == 404
        assert (
            client.post(f"/api/v1/visitas/planes/{d['id']}/enlaces/{e2['id']}/revocar", headers=ing).status_code == 404
        )
        assert "enlace_visita_revocado" in _acciones(d["id"])
        with SessionLocal() as db:
            rech = db.execute(
                text("""
                SELECT COUNT(*) FROM access_logs WHERE action = 'enlace_visita_rechazado'
                   AND detail->>'token_sha256_prefijo' = :h
            """),
                {"h": svc.hash_token(e2["token"])[:12]},
            ).scalar()
            # El token nunca se escribe en la bitácora
            crudo = db.execute(
                text("SELECT COUNT(*) FROM access_logs WHERE detail::text LIKE :t"), {"t": f"%{e2['token']}%"}
            ).scalar()
        assert rech >= 1 and crudo == 0

    def test_vigencia_configurable_y_acotada(self, client, tokens, red_id, limpiar):
        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=1)
        ing = _h(tokens["ingeniero"])
        e = client.post(f"/api/v1/visitas/planes/{d['id']}/enlaces", headers=ing, json={"dias": 3}).json()
        vence = datetime.fromisoformat(e["vence_en"])
        assert timedelta(days=2, hours=23) < vence - datetime.now(UTC) <= timedelta(days=3)
        assert (
            client.post(
                f"/api/v1/visitas/planes/{d['id']}/enlaces", headers=ing, json={"dias": svc.ENLACE_DIAS_MAX + 1}
            ).status_code
            == 422
        )


# =============================================================================
# PDF
# =============================================================================


class TestPdf:
    def test_pdf_con_tabla_croquis_y_qr(self, client, tokens, red_id, limpiar):
        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=4)
        _simular(d["id"])
        r = client.post(f"/api/v1/visitas/planes/{d['id']}/pdf", headers=_h(tokens["ingeniero"]), json={"dias": 2})
        assert r.status_code == 200 and r.content[:5] == b"%PDF-"
        url = r.headers["x-enlace-visita"]
        token = url.split("#t=")[1]
        assert client.post("/api/v1/visitas/enlace", json={"token": token}).status_code == 200
        # Reusar un enlace vigente: no crea otro (paso 0 de F10a: devuelve el
        # mismo enlace, que el servidor puede volver a escribir)
        r2 = client.post(
            f"/api/v1/visitas/planes/{d['id']}/pdf", headers=_h(tokens["ingeniero"]), json={"token": token}
        )
        assert r2.status_code == 200 and r2.headers["x-enlace-visita"] == url
        assert r2.headers["x-enlace-visita-nuevo"] == "0"
        assert (
            client.post(
                f"/api/v1/visitas/planes/{d['id']}/pdf", headers=_h(tokens["ingeniero"]), json={"token": "y" * 43}
            ).status_code
            == 422
        )
        if shutil.which("pdftotext"):
            txt = subprocess.run(
                ["pdftotext", "-layout", "-", "-"], input=r.content, capture_output=True
            ).stdout.decode()
            # Los encabezados de la tabla se parten en varias líneas: se buscan sus palabras
            for esperado in (
                "Plan de visita de campo",
                "Lectura",
                "Hora",
                "Banda",
                "p05-p95",
                "Coordenadas",
                "Instrumento",
                "Presión",
                "esperada",
                "Manómetro",
                "Croquis esquemático",
                "sin mapa de fondo",
                "solo lectura",
            ):
                assert esperado in txt, esperado
            for p in d["puntos"]:
                assert p["nodo_id"] in txt.replace("\n", "")
            assert "mca" in txt

    def test_pdf_sin_simulacion_lo_dice(self, client, tokens, red_id, limpiar):
        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=2)
        _esperar_tarea_del_plan(d["id"])
        with SessionLocal() as db:
            db.execute(
                text("UPDATE visit_plans SET simulation_status = 'error', simulation_error = 'prueba' WHERE id = :p"),
                {"p": d["id"]},
            )
            db.commit()
        r = client.post(f"/api/v1/visitas/planes/{d['id']}/pdf", headers=_h(tokens["ingeniero"]), json={})
        assert r.status_code == 200
        if shutil.which("pdftotext"):
            txt = subprocess.run(["pdftotext", "-", "-"], input=r.content, capture_output=True).stdout.decode()
            assert "Sin simulación para esa hora" in txt

    def test_croquis_sin_geometria_no_inventa_fondo(self):
        from api.services.visitas_pdf import croquis

        d = croquis([], [], 300, 120)
        textos = [getattr(x, "text", "") for x in d.contents]
        assert any("Sin geometría" in t for t in textos)


# =============================================================================
# Lecturas contra el plan y cierre ("Hecho cuando")
# =============================================================================


def _hora_simulada(red_id, nodo):
    with SessionLocal() as db:
        return db.execute(
            text("""
            SELECT MAX(timestamp) FROM simulation_results WHERE network_id = :r AND node_id = :n
        """),
            {"r": red_id, "n": nodo},
        ).scalar()


class TestLecturasYCierre:
    def test_validaciones_de_lectura(self, client, tokens, red_id, limpiar):
        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=2)
        op = _h(tokens["operador"])
        en_plan = d["puntos"][0]["nodo_id"]
        with SessionLocal() as db:
            fuera = db.execute(
                text("""
                SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' AND id <> ALL(:ya) LIMIT 1
            """),
                {"r": red_id, "ya": [p["nodo_id"] for p in d["puntos"]]},
            ).scalar()
            otra = db.execute(
                text("SELECT id FROM networks WHERE id <> :r ORDER BY id LIMIT 1"), {"r": red_id}
            ).scalar()
            nodo_otra = db.execute(
                text("SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' LIMIT 1"), {"r": otra}
            ).scalar()
        base = {
            "presion": 20,
            "unidad": "mca",
            "fecha_hora": datetime.now(UTC).isoformat(),
            "instrumento_codigo": "MAN-F12",
            "plan_visita_id": d["id"],
        }
        r = client.post(
            "/api/v1/campo/mediciones/puntual", headers=op, json={**base, "red_id": red_id, "nodo_id": fuera}
        )
        assert r.status_code == 422 and "no es un punto del plan" in r.json()["detail"]
        r = client.post(
            "/api/v1/campo/mediciones/puntual", headers=op, json={**base, "red_id": otra, "nodo_id": nodo_otra}
        )
        assert r.status_code == 422 and "otra red" in r.json()["detail"]
        r = client.post(
            "/api/v1/campo/mediciones/puntual",
            headers=op,
            json={**base, "red_id": red_id, "nodo_id": en_plan, "plan_visita_id": 999999},
        )
        assert r.status_code == 404
        r = client.post(
            "/api/v1/campo/mediciones/puntual", headers=op, json={**base, "red_id": red_id, "nodo_id": en_plan}
        )
        assert r.status_code == 201 and r.json()["plan_visita_id"] == d["id"]
        hist = client.get(f"/api/v1/campo/mediciones?red_id={red_id}&nodo_id={en_plan}", headers=op).json()
        assert hist["mediciones"][0]["plan_visita_id"] == d["id"]
        # Con lectura, el punto no se puede quitar
        r = client.delete(
            f"/api/v1/visitas/planes/{d['id']}/puntos/{d['puntos'][0]['id']}", headers=_h(tokens["ingeniero"])
        )
        assert r.status_code == 409

    def test_datalogger_contra_el_plan(self, client, tokens, red_id, limpiar):
        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=1)
        nodo = d["puntos"][0]["nodo_id"]
        t = _hora_simulada(red_id, nodo)
        csv = f"fecha_hora,presion_mca\n{t.isoformat()},18.2\n".encode()
        r = client.post(
            "/api/v1/campo/mediciones/datalogger",
            headers=_h(tokens["operador"]),
            data={"red_id": red_id, "instrumento_codigo": "LOG-F12", "nodo_id": nodo, "plan_visita_id": d["id"]},
            files={"file": ("l.csv", csv, "text/csv")},
        )
        assert r.status_code == 201, r.text
        d2 = client.get(f"/api/v1/visitas/planes/{d['id']}", headers=_h(tokens["operador"])).json()
        assert d2["cobertura"] == {"total": 1, "cubiertos": 1, "pendientes": 0}

    def test_hecho_cuando_plan_de_15_puntos(self, client, tokens, red_id, limpiar):
        """Se crea, se imprime y se cierra con sus lecturas; el resumen refleja los nodos en N3."""
        ing = _h(tokens["ingeniero"])
        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=15, nombre="Campaña F12 15 puntos")
        assert len(d["puntos"]) == 15
        _simular(d["id"])
        r = client.post(f"/api/v1/visitas/planes/{d['id']}/pdf", headers=ing, json={})
        assert r.status_code == 200 and r.content[:5] == b"%PDF-"
        token = r.headers["x-enlace-visita"].split("#t=")[1]
        assert len(client.post("/api/v1/visitas/enlace", json={"token": token}).json()["puntos"]) == 15

        # Lecturas: 14 por el operador en /campo, transcritas a la hora simulada
        op = _h(tokens["operador"])
        for p in d["puntos"][:14]:
            t = _hora_simulada(red_id, p["nodo_id"]) + timedelta(minutes=10)
            r = client.post(
                "/api/v1/campo/mediciones/puntual",
                headers=op,
                json={
                    "red_id": red_id,
                    "nodo_id": p["nodo_id"],
                    "presion": 17.5,
                    "unidad": "mca",
                    "fecha_hora": t.isoformat(),
                    "instrumento_codigo": "MAN-F12",
                    "plan_visita_id": d["id"],
                },
            )
            assert r.status_code == 201, r.text
            assert r.json()["comparada"] and r.json()["confianza_despues"]["nivel"] == 3
        parcial = client.get(f"/api/v1/visitas/planes/{d['id']}", headers=op).json()
        assert parcial["cobertura"] == {"total": 15, "cubiertos": 14, "pendientes": 1}

        # Cerrar con un pendiente exige confirmación
        r = client.post(f"/api/v1/visitas/planes/{d['id']}/cerrar", headers=ing, json={})
        assert r.status_code == 409 and d["puntos"][14]["nodo_id"] in r.json()["detail"]
        # La oficina transcribe la última y cierra
        p = d["puntos"][14]
        t = _hora_simulada(red_id, p["nodo_id"]) + timedelta(minutes=5)
        assert (
            client.post(
                "/api/v1/campo/mediciones/puntual",
                headers=ing,
                json={
                    "red_id": red_id,
                    "nodo_id": p["nodo_id"],
                    "presion": 16.0,
                    "unidad": "mca",
                    "fecha_hora": t.isoformat(),
                    "instrumento_codigo": "MAN-F12",
                    "plan_visita_id": d["id"],
                },
            ).status_code
            == 201
        )
        r = client.post(f"/api/v1/visitas/planes/{d['id']}/cerrar", headers=ing, json={})
        assert r.status_code == 200, r.text
        cerrado = r.json()
        assert cerrado["estado"] == "cerrado" and cerrado["cerrado_por"] == "f12_ingeniero"
        res = cerrado["resumen_cierre"]
        assert res["puntos"] == 15 and res["cubiertos"] == 15 and res["pendientes"] == []
        assert res["en_n3"] == 15 and res["comparados"] == 15
        antes_n3 = {x["nodo_id"] for x in res["por_punto"] if x["nivel_inicial"] == 3}
        assert set(res["nuevos_n3"]) == {x["nodo_id"] for x in res["por_punto"]} - antes_n3
        assert res["red_despues"]["validado_campo"] >= 15
        assert res["porcentaje_n3_despues"] > res["porcentaje_n3_antes"] or antes_n3
        assert res["mae_mca"] is not None
        assert all(x["nivel_final"] == 3 for x in res["por_punto"])
        # Cerrar revoca el enlace y el plan ya no acepta cambios ni lecturas
        assert client.post("/api/v1/visitas/enlace", json={"token": token}).status_code == 404
        assert (
            client.post(f"/api/v1/visitas/planes/{d['id']}/puntos", headers=ing, json={"nodo_id": "x"}).status_code
            == 409
        )
        assert client.post(f"/api/v1/visitas/planes/{d['id']}/cerrar", headers=ing, json={}).status_code == 409
        r = client.post(
            "/api/v1/campo/mediciones/puntual",
            headers=op,
            json={
                "red_id": red_id,
                "nodo_id": p["nodo_id"],
                "presion": 16.0,
                "unidad": "mca",
                "fecha_hora": datetime.now(UTC).isoformat(),
                "instrumento_codigo": "MAN-F12",
                "plan_visita_id": d["id"],
            },
        )
        assert r.status_code == 409
        assert {"plan_visita_creado", "plan_visita_cerrado"} <= set(_acciones(d["id"]))


# =============================================================================
# Guion de demostración y frontend
# =============================================================================


class TestGuionYFrontend:
    def test_guion_tiene_el_paso_antes_de_la_lectura_en_campo(self):
        guion = (RAIZ / "docs" / "piloto" / "GUION_DEMO_MINVIVIENDA.md").read_text(encoding="utf-8")
        paso3 = guion[guion.index("## Paso 3") : guion.index("## Paso 4")]
        i_plan = paso3.find("Preparar la visita en `/visitas`")
        i_lectura = paso3.find("Registrar la lectura en `/campo`")
        assert -1 < i_plan < i_lectura
        assert "Sin simulación para esa hora" in paso3 and "Imprimir hoja (PDF)" in paso3
        assert "Cerrar plan" in paso3
        # La numeración que citan otras fases no cambia: el paso 4 sigue siendo la calibración
        assert "/calibracion" in guion[guion.index("## Paso 4") : guion.index("## Paso 5")]

    def test_pantallas_y_enlace(self):
        fe = RAIZ / "frontend" / "aquality-web" / "src"
        assert (fe / "app" / "(platform)" / "visitas" / "page.tsx").exists()
        publica = fe / "app" / "(publico)" / "visita" / "page.tsx"
        assert publica.exists()
        # La página pública no usa la sesión ni el cliente de la API
        codigo = "".join(
            p.read_text(encoding="utf-8") for p in (fe / "features" / "visitas").glob("VisitaPublica*.tsx")
        )
        assert codigo and "apiClient" not in codigo and "AuthGuard" not in codigo
        assert 'credentials: "omit"' in codigo
        # F24b: el enlace está en el catálogo del lanzador de módulos, que usa la barra superior
        capa = fe / "components" / "layout"
        tb = (capa / "TopBar.tsx").read_text(encoding="utf-8")
        assert "groupsForRole" in tb and "<ModuleLauncher" in tb
        assert '{ path: "/visitas", name: "Visitas",' in (capa / "modules.ts").read_text(encoding="utf-8")


# =============================================================================
# F27b: puntos superpuestos y "Por qué se mide" sin evidencia anulada
# =============================================================================


class TestSugerenciasF27b:
    def test_cercanos_se_agrupan_en_el_de_mas_evidencia(self):
        lista = [
            {"nodo_id": "A", "puntaje": 5.0, "lat": 8.88, "lon": -75.79},
            {"nodo_id": "B", "puntaje": 4.0, "lat": 8.88 + 9e-5, "lon": -75.79},  # ≈ 10 m al norte
            {"nodo_id": "C", "puntaje": 3.0, "lat": 8.881, "lon": -75.79},  # ≈ 111 m
            {"nodo_id": "D", "puntaje": 2.0, "lat": None, "lon": None},  # sin coordenadas: no se agrupa
        ]
        elegidas, agrupados = svc.agrupar_cercanos(lista)
        assert [e["nodo_id"] for e in elegidas] == ["A", "C", "D"]
        assert agrupados == 1
        assert elegidas[0]["cercanos"][0]["nodo_id"] == "B"
        assert 9.0 < elegidas[0]["cercanos"][0]["distancia_m"] < 11.0
        assert svc.distancia_m(8.88, -75.79, 8.88, -75.79) == 0.0

    def _proyecto_con_hallazgo(self, db, red_id, nodo, version=None):
        pid = db.execute(
            text("""
            INSERT INTO audit_projects (name, type, target_network_id, file_name, file_sha256,
                                        file_path, source_crs, detected_crs, diagnosis, network_geojson)
            VALUES ('Ampliación F27b', 'ampliacion', :r, 'x.inp', :h, '/tmp/x.inp', 'EPSG:4326', TRUE, '{}', '{}')
            RETURNING id
        """),
            {"r": red_id, "h": "0" * 64},
        ).scalar()
        run = db.execute(
            text("""
            INSERT INTO audit_runs (project_id, status, completed_at, model_version_id)
            VALUES (:p, 'completado', NOW(), :v) RETURNING id
        """),
            {"p": pid, "v": version},
        ).scalar()
        db.execute(
            text("""
            INSERT INTO audit_findings (run_id, project_id, scenario, severity, element_type, element_id, message)
            VALUES (:run, :p, 'empalme', 'incumple', 'red_existente', :n, 'Queda bajo la presión mínima')
        """),
            {"run": run, "p": pid, "n": nodo},
        )
        return run

    def _nodo(self, db, red_id):
        return db.execute(
            text("SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' AND is_active ORDER BY id LIMIT 1"),
            {"r": red_id},
        ).scalar()

    def test_corrida_vigente_se_cita_con_su_id_visible(self, red_id):
        with SessionLocal() as db:
            try:
                nodo = self._nodo(db, red_id)
                run = self._proyecto_con_hallazgo(db, red_id, nodo)
                visible = db.execute(
                    text("SELECT public_id AS id_visible FROM audit_runs WHERE id = :i"), {"i": run}
                ).scalar()
                cand: dict = {}
                svc._motivos_auditoria(db, red_id, cand)
                assert any(visible in m["texto"] for m in cand[nodo]["motivos"])
            finally:
                db.rollback()

    def test_dictamen_anulado_no_es_motivo(self, red_id):
        with SessionLocal() as db:
            try:
                nodo = self._nodo(db, red_id)
                run = self._proyecto_con_hallazgo(db, red_id, nodo)
                usuario = db.execute(text("SELECT id FROM users ORDER BY id LIMIT 1")).scalar()
                perfil = db.execute(text("SELECT id FROM professional_profiles ORDER BY id LIMIT 1")).scalar()
                if perfil is None:
                    pytest.skip("Se necesita un perfil profesional en la base de prueba")
                db.execute(
                    text("""
                    INSERT INTO signed_documents (type, reference_id, title, status, content_hash, render_data,
                        base_pdf_path, base_pdf_sha256, signer_id, profile_id, signer, statement, signature_type,
                        signature_hash, signed_pdf_path, signed_pdf_sha256, signed_at, voided_by, voided_at,
                        void_reason)
                    VALUES ('dictamen_auditoria', :run, 'Dictamen F27b', 'anulado', :h, '{}', 'x', :h, :u, :p, '{}',
                        'd', 'electronica', :hf, 'y', :h, NOW(), :u, NOW(), 'Prueba: dictamen anulado')
                """),
                    {"run": run, "h": "a" * 64, "hf": uuid.uuid4().hex * 2, "u": usuario, "p": perfil},
                )
                cand: dict = {}
                svc._motivos_auditoria(db, red_id, cand)
                assert nodo not in cand or all(m["tipo"] != "auditoria" for m in cand[nodo]["motivos"])
            finally:
                db.rollback()

    def test_corrida_sobre_otra_version_del_modelo_no_es_motivo(self, red_id):
        with SessionLocal() as db:
            try:
                activa = db.execute(
                    text("SELECT model_version_id AS modelo_version_id FROM networks WHERE id = :r"), {"r": red_id}
                ).scalar()
                otra = db.execute(
                    text("SELECT id FROM model_versions WHERE id IS DISTINCT FROM :a ORDER BY id LIMIT 1"),
                    {"a": activa},
                ).scalar()
                if activa is None or otra is None:
                    pytest.skip("Se necesitan dos versiones de modelo en la base de prueba")
                nodo = self._nodo(db, red_id)
                self._proyecto_con_hallazgo(db, red_id, nodo, version=otra)
                cand: dict = {}
                svc._motivos_auditoria(db, red_id, cand)
                assert nodo not in cand or all(m["tipo"] != "auditoria" for m in cand[nodo]["motivos"])
            finally:
                db.rollback()
