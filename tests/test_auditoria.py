"""
Semana 3 — Auditoría e interventoría de proyectos nuevos y ampliaciones.

Cubre: saneamiento topológico, CRS (EPSG:9377 → 4326 y ambigüedad 3115/3116),
preservación de vértices, escenarios normativos con WNTR (estático, QMH,
72 h, incendio, empalme), reglas pendientes vs confirmadas, dictamen PDF con
SHA-256 y verificación, y aislamiento total respecto de red_activa.inp
(además del guard de sesión de conftest.py).
"""

import hashlib
import json
import sys
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace

import pytest
from pyproj import Transformer
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent))
from fixtures.auditoria_redes import X0, Y0, red_9377  # noqa: E402

from api.services.audit import ingestion, rules_engine  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


def _hash_modelos():
    return {
        p.name + str(p.parent.name): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (RAIZ / "epanet" / "modelos").glob("*/red_activa.inp")
    }


@pytest.fixture
def auditoria_aislada(tmp_path, monkeypatch, db):
    """
    AUDIT_DIR en tmp_path, la auditoría se ejecuta en este proceso (no en el
    worker) y al final se restauran las reglas y se borran los proyectos.
    """
    from api.tasks.auditoria_tasks import ejecutar_auditoria_task
    from core.celery_app import celery_app

    monkeypatch.setenv("AUDIT_DIR", str(tmp_path / "auditoria"))
    # F11: los proyectos y dictámenes van al almacén de objetos (temporal, con los modelos)
    from tests.conftest import almacen_temporal

    pila = ExitStack()
    pila.enter_context(almacen_temporal(tmp_path, monkeypatch))
    reglas_orig = [
        dict(r)
        for r in db.execute(
            text(
                "SELECT code AS codigo, min_value AS valor_min, max_value AS valor_max, confirmation_status AS estado_confirmacion, is_active AS activo, review_notice AS aviso_revision FROM audit_rules"
            )
        ).mappings()
    ]
    antes = {r[0] for r in db.execute(text("SELECT id FROM audit_projects")).fetchall()}

    def send_task_local(name, args=None, kwargs=None, **_):
        if name == "api.tasks.auditoria_tasks.ejecutar_auditoria_task":
            ejecutar_auditoria_task(*(args or []), **(kwargs or {}))
        return SimpleNamespace(id="local-audit")

    monkeypatch.setattr(celery_app, "send_task", send_task_local)
    yield tmp_path / "auditoria"
    db.rollback()
    for r in reglas_orig:
        db.execute(
            text("""
            UPDATE audit_rules SET min_value=:valor_min, max_value=:valor_max,
                   confirmation_status=:estado_confirmacion, is_active=:activo,
                   review_notice=:aviso_revision WHERE code=:codigo
        """),
            r,
        )
    nuevos = {r[0] for r in db.execute(text("SELECT id FROM audit_projects")).fetchall()} - antes
    if nuevos:
        db.execute(text("DELETE FROM audit_projects WHERE id = ANY(:i)"), {"i": list(nuevos)})
    db.commit()
    pila.close()


def _crear(client, token, contenido, **form):
    data = {"nombre": "Urbanización de prueba", "tipo": "diseno_nuevo", "poblacion_diseno": "20000", **form}
    return client.post(
        "/api/v1/auditoria/proyectos",
        headers=_auth(token),
        data=data,
        files={"file": ("proyecto.inp", contenido, "text/plain")},
    )


def _auditar(client, token, pid):
    r = client.post(f"/api/v1/auditoria/proyectos/{pid}/ejecutar", headers=_auth(token))
    assert r.status_code == 202, r.text
    run_id = r.json()["run_id"]
    res = client.get(f"/api/v1/auditoria/proyectos/{pid}/auditorias/{run_id}", headers=_auth(token))
    assert res.status_code == 200
    return res.json()


def _regla(client, token, codigo, **body):
    # F24c: cambiar un requisito normativo exige la justificación del cambio (solo el admin)
    body.setdefault("justificacion_cambio", "Prueba automática con datos ficticios")
    r = client.put(f"/api/v1/auditoria/reglas/{codigo}", headers=_auth(token), json=body)
    assert r.status_code == 200, r.text


# ───────────────────────────── CRS y geometría ─────────────────────────────


class TestCRSyVertices:
    def test_detecta_9377_y_reproyecta_a_4326(self):
        wn = ingestion.load_model(red_9377())
        crs, detectado, cands = ingestion.resolve_crs(wn, None)
        assert (crs, detectado, cands) == ("EPSG:9377", True, ["EPSG:9377"])
        geo = ingestion.build_geojson(wn, crs)
        r1 = next(f for f in geo["features"] if f["properties"]["id"] == "R1")
        esperado = Transformer.from_crs(9377, 4326, always_xy=True).transform(X0, Y0)
        assert r1["geometry"]["coordinates"] == pytest.approx(list(esperado), abs=1e-9)
        assert r1["geometry"]["coordinates"] == pytest.approx([-75.81, 8.886], abs=1e-3)

    def test_conserva_vertices_y_longitud_real(self):
        wn = ingestion.load_model(red_9377())
        geo = ingestion.build_geojson(wn, "EPSG:9377")
        t3 = next(f for f in geo["features"] if f["properties"]["id"] == "T3")
        assert len(t3["geometry"]["coordinates"]) == 4, "Inicio + 2 vértices + fin (no una recta)"
        assert t3["properties"]["n_vertices"] == 2
        # Longitud geodésica de la polilínea ≈ longitud declarada (tramo curvo)
        assert t3["properties"]["longitud_geometrica_m"] == pytest.approx(t3["properties"]["longitud_m"], rel=0.01)

    def test_3116_es_ambiguo_y_exige_eleccion(self):
        # Mismas coordenadas en metros pero con falso este/norte de 1.000.000 (zonas Bogotá/Oeste)
        x, y = Transformer.from_crs(4326, 3116, always_xy=True).transform(-74.08, 4.61)
        wn = ingestion.load_model(red_9377(origen=(x, y)))
        with pytest.raises(ingestion.IngestionError) as e:
            ingestion.resolve_crs(wn, None)
        assert e.value.extra["requiere_crs"] is True
        assert {"EPSG:3116", "EPSG:3115"} <= set(e.value.extra["crs_candidatos"])
        assert ingestion.resolve_crs(wn, "EPSG:3116")[0] == "EPSG:3116"

    def test_crs_incoherente_o_desconocido_422(self):
        wn = ingestion.load_model(red_9377())
        with pytest.raises(ingestion.IngestionError):
            ingestion.resolve_crs(wn, "EPSG:4326")  # metros leídos como grados
        wn2 = ingestion.load_model(red_9377(origen=(10.0, 10.0)))
        with pytest.raises(ingestion.IngestionError) as e:
            ingestion.resolve_crs(wn2, None)
        assert e.value.extra["crs_candidatos"] == []


# ───────────────────────────── Saneamiento topológico ──────────────────────


class TestTopologia:
    def _diag(self, contenido, tipo="diseno_nuevo", empalmes=()):
        wn = ingestion.load_model(contenido)
        geo = ingestion.build_geojson(wn, "EPSG:9377")
        return ingestion.diagnose(wn, geo, tipo, list(empalmes))

    def test_red_valida_sin_problemas(self):
        d = self._diag(red_9377())
        assert d["apto_para_auditoria"] and d["problemas"] == []
        assert d["resumen"]["tramos_con_vertices"] == 1

    def test_detecta_huerfano_componente_aislado_y_longitud_cero(self):
        contenido = red_9377(problemas=True).decode().replace(" T9 J3 J4 180 0 130 0 Open", "").encode()
        d = self._diag(contenido)
        codigos = {(p["codigo"], p["elemento_id"]) for p in d["problemas"]}
        assert ("NODO_HUERFANO", "J9") in codigos
        assert any(c == "COMPONENTE_SIN_FUENTE" and "J7" in e for c, e in codigos)
        assert ("LONGITUD_NO_POSITIVA", "T8") in codigos
        assert d["bloqueantes"] == 3 and not d["apto_para_auditoria"]

    def test_diametro_cero_se_reporta_aunque_epanet_rechace_el_archivo(self):
        with pytest.raises(ingestion.IngestionError) as e:
            ingestion.load_model(red_9377(problemas=True))
        probs = {(p["codigo"], p["elemento_id"]) for p in e.value.extra["diagnostico"]["problemas"]}
        assert ("DIAMETRO_NO_POSITIVO", "T9") in probs

    def test_cota_cero_es_advertencia(self):
        contenido = red_9377().decode().replace(" J4 15 0.4 P1", " J4 0 0.4 P1").encode()
        d = self._diag(contenido)
        assert d["apto_para_auditoria"]
        assert [(p["codigo"], p["severidad"]) for p in d["problemas"]] == [("COTA_CERO", "advertencia")]

    def test_cota_cero_en_todos_los_nudos_se_dice_una_vez_y_primero(self):
        """F27b: un modelo sin elevaciones se señala con claridad, no como N avisos sueltos."""
        texto = red_9377().decode()
        for j, z in (("J1", 14), ("J2", 13), ("J3", 12), ("J4", 15)):
            texto = texto.replace(f" {j} {z} ", f" {j} 0 ")
        d = self._diag(texto.encode())
        assert d["apto_para_auditoria"]
        assert d["problemas"][0]["codigo"] == "COTA_CERO_EN_TODOS"
        assert "4 nudos tienen cota 0 m" in d["problemas"][0]["mensaje"]
        assert sum(p["codigo"] == "COTA_CERO_EN_TODOS" for p in d["problemas"]) == 1

    def test_ampliacion_sin_fuente_es_valida_solo_con_empalme(self):
        contenido = red_9377(sin_embalse=True)
        sin = self._diag(contenido, "ampliacion")
        assert {p["codigo"] for p in sin["problemas"]} >= {"COMPONENTE_SIN_FUENTE", "SIN_EMPALMES"}
        con = self._diag(
            contenido,
            "ampliacion",
            [{"nodo_proyecto": "J0", "nodo_existente": "X", "distancia_m": 1.0, "confirmado": False}],
        )
        assert con["apto_para_auditoria"]


# ───────────────────────────── API e ingesta ───────────────────────────────


class TestApiIngesta:
    def test_diagnostico_no_persiste_nada(self, client, admin_token, db, auditoria_aislada):
        n = db.execute(text("SELECT COUNT(*) FROM audit_projects")).scalar()
        r = client.post(
            "/api/v1/auditoria/diagnostico",
            headers=_auth(admin_token),
            data={"tipo": "diseno_nuevo"},
            files={"file": ("p.inp", red_9377(), "text/plain")},
        )
        assert r.status_code == 200
        assert r.json()["crs"]["origen"] == "EPSG:9377"
        assert db.execute(text("SELECT COUNT(*) FROM audit_projects")).scalar() == n
        assert not auditoria_aislada.exists()

    def test_bloqueantes_impiden_crear_y_no_persisten(self, client, admin_token, db, auditoria_aislada):
        n = db.execute(text("SELECT COUNT(*) FROM audit_projects")).scalar()
        contenido = red_9377(problemas=True).decode().replace(" T9 J3 J4 180 0 130 0 Open", "").encode()
        r = _crear(client, admin_token, contenido)
        assert r.status_code == 422
        assert r.json()["diagnostico"]["bloqueantes"] == 3
        assert db.execute(text("SELECT COUNT(*) FROM audit_projects")).scalar() == n

    def test_crs_ambiguo_responde_candidatos(self, client, admin_token, auditoria_aislada):
        x, y = Transformer.from_crs(4326, 3116, always_xy=True).transform(-74.08, 4.61)
        r = _crear(client, admin_token, red_9377(origen=(x, y)))
        assert r.status_code == 422 and r.json()["requiere_crs"] is True
        ok = _crear(client, admin_token, red_9377(origen=(x, y)), crs="EPSG:3116")
        assert ok.status_code == 201

    def test_proyecto_se_guarda_aislado(self, client, admin_token, db, auditoria_aislada):
        antes = _hash_modelos()
        r = _crear(client, admin_token, red_9377())
        assert r.status_code == 201, r.text
        pid = r.json()["id"]
        ruta = db.execute(text("SELECT file_path AS archivo_ruta FROM audit_projects WHERE id=:i"), {"i": pid}).scalar()
        # F13: bajo el prefijo de la organización del usuario (la inicial)
        assert ruta == f"obj:org/1/auditoria/{pid}/proyecto.inp"
        assert (auditoria_aislada.parent / "almacen" / "org" / "1" / "auditoria" / str(pid) / "proyecto.inp").is_file()
        assert _hash_modelos() == antes
        det = client.get(f"/api/v1/auditoria/proyectos/{pid}", headers=_auth(admin_token)).json()
        assert "archivo_ruta" not in det
        assert det["crs_origen"] == "EPSG:9377" and det["crs_detectado"] is True
        lineas = [f for f in det["geojson_red"]["features"] if f["geometry"]["type"] == "LineString"]
        assert max(len(f["geometry"]["coordinates"]) for f in lineas) == 4

    def test_poblacion_obligatoria(self, client, admin_token, auditoria_aislada):
        r = client.post(
            "/api/v1/auditoria/proyectos",
            headers=_auth(admin_token),
            data={"nombre": "Sin población", "tipo": "diseno_nuevo"},
            files={"file": ("p.inp", red_9377(), "text/plain")},
        )
        assert r.status_code == 422


# ───────────────────────────── Motor normativo ─────────────────────────────


class TestMotorNormativo:
    def test_sobrepresion_estatica_rechaza(self, client, admin_token, auditoria_aislada):
        pid = _crear(client, admin_token, red_9377(carga_embalse=80)).json()["id"]
        res = _auditar(client, admin_token, pid)
        assert res["estado"] == "completado" and res["veredicto"] == "RECHAZADO"
        est = [h for h in res["hallazgos"] if h["regla_codigo"] == "P_MAX_EST"]
        assert {h["elemento_id"] for h in est} == {"J1", "J2", "J3", "J4"}
        assert all(
            h["severidad"] == "incumple" and h["articulo"].startswith("Art. 62") and h["limite"] == 50 for h in est
        )
        assert all(h["tipo_fuente"] == "normativa" and "fuera de la tolerancia" in h["mensaje"] for h in est)
        assert all(h["lon"] is not None for h in est), "Los hallazgos llevan coordenadas para el mapa"
        assert res["escenarios"]["estatico"]["presion_max_mca"] > 50

    def test_presion_minima_segun_poblacion(self, client, admin_token, auditoria_aislada):
        # Demanda alta en J3 con tramo final de 50 mm → déficit en QMH
        red = red_9377(carga_embalse=40, demanda_extra_lps=6.0, diam_final_mm=50)
        pid = _crear(client, admin_token, red, poblacion_diseno="20000").json()["id"]
        res = _auditar(client, admin_token, pid)
        p = [h for h in res["hallazgos"] if h["regla_codigo"] == "P_MIN_DIN_MAS_12500"]
        assert p and all(h["limite"] == 15 and h["valor"] < 15 and h["escenario"] == "qmh" for h in p)
        assert res["escenarios"]["qmh"]["hora_qmh"] == 6  # pico del patrón (1,6)
        assert res["veredicto"] == "RECHAZADO"

    def test_velocidad_es_criterio_y_nunca_rechaza(self, client, admin_token, auditoria_aislada):
        """F27: la norma no fija velocidades de diseño; ni confirmada la regla puede rechazar."""
        # Estado de partida explícito (la migración 022 confirma las velocidades)
        _regla(client, admin_token, "V_MIN", valor_min=None, estado_confirmacion="pendiente_revision_ingeniero")
        _regla(client, admin_token, "V_MAX", valor_max=None, estado_confirmacion="pendiente_revision_ingeniero")
        pid = _crear(client, admin_token, red_9377()).json()["id"]
        res = _auditar(client, admin_token, pid)
        assert "V_MAX" in res["resumen"]["reglas_no_evaluadas"]
        assert res["veredicto"] == "APROBADO_CON_OBSERVACIONES"

        _regla(client, admin_token, "V_MAX", valor_max=0.1, estado_confirmacion="pendiente_revision_ingeniero")
        res = _auditar(client, admin_token, pid)
        v = [h for h in res["hallazgos"] if h["regla_codigo"] == "V_MAX"]
        assert v and all(h["severidad"] == "advertencia" for h in v)
        assert res["veredicto"] == "APROBADO_CON_OBSERVACIONES", "Un parámetro sin confirmar no rechaza"

        _regla(client, admin_token, "V_MAX", valor_max=0.1, estado_confirmacion="confirmado")
        res = _auditar(client, admin_token, pid)
        v = [h for h in res["hallazgos"] if h["regla_codigo"] == "V_MAX"]
        assert v and all(h["severidad"] == "advertencia" and h["tipo_fuente"] == "criterio_tecnico" for h in v)
        assert res["veredicto"] == "APROBADO_CON_OBSERVACIONES", "Un criterio técnico no rechaza"

    def test_eps72_vacia_tanque_y_edad_del_agua(self, client, admin_token, auditoria_aislada):
        pid = _crear(client, admin_token, red_9377(con_tanque=True)).json()["id"]
        _regla(client, admin_token, "EDAD_AGUA_MAX", valor_max=0.5, estado_confirmacion="pendiente_revision_ingeniero")
        res = _auditar(client, admin_token, pid)
        e = res["escenarios"]["eps72"]
        assert e["estado"] == "ejecutado" and e["horas"] == 72 and e["edad_max_h"] > 0.5
        assert any(h["regla_codigo"] == "EDAD_AGUA_MAX" and h["severidad"] == "advertencia" for h in res["hallazgos"])

    def test_incendio_omitido_sin_parametros_y_ejecutado_con_ellos(self, client, admin_token, auditoria_aislada):
        _regla(
            client, admin_token, "INCENDIO_CAUDAL", valor_min=None, estado_confirmacion="pendiente_revision_ingeniero"
        )
        # 5.000 hab.: aplica INCENDIO_CAUDAL (hasta 12.500 hab., art. 70)
        pid = _crear(client, admin_token, red_9377(), poblacion_diseno="5000").json()["id"]
        res = _auditar(client, admin_token, pid)
        assert res["escenarios"]["incendio"]["estado"] == "omitido"
        _regla(client, admin_token, "INCENDIO_CAUDAL", valor_min=5, estado_confirmacion="confirmado")
        _regla(client, admin_token, "INCENDIO_P_RESIDUAL", valor_min=10, estado_confirmacion="confirmado")
        res = _auditar(client, admin_token, pid)
        inc = res["escenarios"]["incendio"]
        assert inc["estado"] == "ejecutado" and inc["caudal_incendio_lps"] == 5
        assert inc["nodo_critico"] in {"J1", "J2", "J3", "J4"}
        assert inc["presion_residual_min_mca"] < res["escenarios"]["qmh"]["presion_min_mca"]

    def test_veredicto_aprobado_solo_con_todo_confirmado(self):
        reglas = {"A": {"codigo": "A", "estado_confirmacion": "confirmado", "activo": True}}
        esc = {"x": {"estado": "ejecutado"}}
        assert rules_engine.verdict([], reglas, {}, esc) == "APROBADO"
        reglas["B"] = {"codigo": "B", "estado_confirmacion": "pendiente_revision_ingeniero", "activo": True}
        assert rules_engine.verdict([], reglas, {}, esc) == "APROBADO_CON_OBSERVACIONES"
        assert rules_engine.verdict([{"severidad": "incumple"}], reglas, {}, esc) == "RECHAZADO"


# ───────────────────────────── Ampliación y empalme ────────────────────────


class TestAmpliacion:
    def test_empalme_con_red_existente_sin_tocar_red_activa(self, client, admin_token, db, auditoria_aislada):
        cer, (lon, lat) = db.execute(
            text("""
            SELECT m.id, ARRAY[ST_X(n.geom), ST_Y(n.geom)] FROM nodes n JOIN networks m ON m.id=n.network_id
            WHERE m.code='cerete' AND n.id='BQ_BELLA_VISTA'
        """)
        ).fetchone()
        x, y = Transformer.from_crs(4326, 9377, always_xy=True).transform(lon, lat)
        antes = _hash_modelos()
        red = red_9377(sin_embalse=True, origen=(x + 1.0, y))  # J0 a ~1 m del nodo existente
        r = _crear(client, admin_token, red, tipo="ampliacion", red_objetivo_id=str(cer), poblacion_diseno="3000")
        assert r.status_code == 201, r.text
        pid = r.json()["id"]
        emp = r.json()["empalmes"]
        assert emp and emp[0]["nodo_proyecto"] == "J0" and emp[0]["nodo_existente"] == "BQ_BELLA_VISTA"
        assert emp[0]["distancia_m"] == pytest.approx(1.0, abs=0.2)
        # F24c (D-M2-5): sin población de diseño del sistema existente, el informe previo la pide.
        pob = db.execute(text("SELECT population AS poblacion FROM networks WHERE id=:m"), {"m": cer}).scalar()
        codigos = {p["codigo"] for p in r.json()["diagnostico"]["problemas"]}
        assert ("POBLACION_SISTEMA_POR_CONFIRMAR" in codigos) == (pob is None)

        sin = client.post(f"/api/v1/auditoria/proyectos/{pid}/ejecutar", headers=_auth(admin_token))
        assert sin.status_code == 422, "Sin empalmes confirmados no se audita una ampliación"
        ok = client.put(
            f"/api/v1/auditoria/proyectos/{pid}/empalmes", headers=_auth(admin_token), json={"confirmados": ["J0"]}
        )
        assert ok.status_code == 200

        res = _auditar(client, admin_token, pid)
        assert res["estado"] == "completado", res.get("error")
        e = res["escenarios"]["empalme"]
        assert e["estado"] == "ejecutado" and e["usuarios_existentes"] > 0
        assert e["caida_max_mca"] > 0, "Conectar consumo nuevo debe bajar presión en la red existente"
        assert any("Empalme J0" in s for s in res["resumen"]["supuestos"])
        assert _hash_modelos() == antes, "La ampliación no debe modificar red_activa.inp"

    def test_empalme_desconocido_422(self, client, admin_token, auditoria_aislada):
        pid = _crear(client, admin_token, red_9377(), tipo="diseno_nuevo").json()["id"]
        r = client.put(
            f"/api/v1/auditoria/proyectos/{pid}/empalmes",
            headers=_auth(admin_token),
            json={"confirmados": ["NO_EXISTE"]},
        )
        assert r.status_code == 422


# ───────────────────────────── Dictamen y verificación ─────────────────────


class TestDictamen:
    def test_pdf_hash_y_verificacion_publica(self, client, admin_token, auditoria_aislada):
        pid = _crear(client, admin_token, red_9377(carga_embalse=80)).json()["id"]
        res = _auditar(client, admin_token, pid)
        pdf = client.get(f"/api/v1/auditoria/proyectos/{pid}/dictamen.pdf", headers=_auth(admin_token))
        assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
        assert pdf.content[:5] == b"%PDF-"
        sha = hashlib.sha256(pdf.content).hexdigest()
        assert pdf.headers["x-content-sha256"] == sha == res["pdf_sha256"]
        assert pdf.headers["x-huella-sha256"] == res["huella_sha256"]

        client.cookies.clear()
        v = client.get(f"/api/v1/auditoria/verificar/{res['huella_sha256']}")  # sin sesión
        assert v.status_code == 200
        body = v.json()
        assert body["valido"] and body["veredicto"] == "RECHAZADO" and body["pdf_sha256"] == sha
        assert client.get("/api/v1/auditoria/verificar/" + "0" * 64).status_code == 404
        assert client.get("/api/v1/auditoria/verificar/no-hex").status_code == 400

    def test_huella_es_determinista_sobre_el_contenido(self):
        a = {"b": 1, "a": [1, 2], "c": {"z": "á"}}
        b = json.loads(json.dumps(a))
        assert rules_engine.fingerprint(a) == rules_engine.fingerprint(b)
        assert rules_engine.fingerprint(a) != rules_engine.fingerprint({**a, "b": 2})

    def test_pdf_sin_dictamen_404(self, client, admin_token, auditoria_aislada):
        pid = _crear(client, admin_token, red_9377()).json()["id"]
        r = client.get(f"/api/v1/auditoria/proyectos/{pid}/dictamen.pdf", headers=_auth(admin_token))
        assert r.status_code == 404


# ───────────────────────────── Reglas ──────────────────────────────────────


class TestReglas:
    def test_semilla_021_no_inventa_valores(self):
        # La 021 deja SIN VALOR y pendientes los parámetros no verificados;
        # solo la 022 (aprobación de ingeniería) les da valor.
        sql = (RAIZ / "sql" / "legacy" / "021_auditoria_proyectos.sql").read_text(encoding="utf-8")
        for c in (
            "V_MIN",
            "V_MAX",
            "D_MIN",
            "INCENDIO_CAUDAL",
            "INCENDIO_P_RESIDUAL",
            "EDAD_AGUA_MAX",
            "EMPALME_DELTA_MAX",
        ):
            fila = sql[sql.index(f"('{c}'") :].split("\n  (")[0]
            assert "NULL, NULL" in fila and "pendiente_revision_ingeniero" in fila, c

    def test_reglas_confirmadas_por_022(self, client, admin_token):
        reglas = {
            r["codigo"]: r for r in client.get("/api/v1/auditoria/reglas", headers=_auth(admin_token)).json()["reglas"]
        }
        assert (
            reglas["P_MIN_DIN_MAS_12500"]["valor_min"] == 15 and reglas["P_MIN_DIN_MAS_12500"]["articulo"] == "Art. 61"
        )
        assert reglas["P_MIN_DIN_HASTA_12500"]["valor_min"] == 10
        assert reglas["P_MAX_EST"]["valor_max"] == 50 and reglas["P_MAX_EST"]["articulo"].startswith("Art. 62")
        esperado = {
            "V_MIN": ("valor_min", 0.5),
            "V_MAX": ("valor_max", 3.0),
            "D_MIN": ("valor_min", 75),
            "INCENDIO_CAUDAL": ("valor_min", 5),
            "INCENDIO_P_RESIDUAL": ("valor_min", 10),
            "EDAD_AGUA_MAX": ("valor_max", 72),
            "EMPALME_DELTA_MAX": ("valor_max", 2),
        }
        for c, (campo, v) in esperado.items():
            assert reglas[c][campo] == v and reglas[c]["estado_confirmacion"] == "confirmado", c
            assert "022" in (reglas[c]["nota"] or ""), "La procedencia del valor queda registrada"
        # Las reglas de la auditoría están confirmadas. Las operativas de F5
        # (escenario 'operacion': caídas de escenarios y telecontrol) quedan
        # pendientes a propósito, con el valor que antes estaba fijo en el código.
        # F27: HIDRANTE_DIST_MAX queda confirmada (300 m en zona residencial, art. 71);
        # las comprobaciones de valores declarados (dotación, K1, K2, pérdidas)
        # se confirman en la revisión 0008, al cotejarlas con el texto literal.
        declaradas = {c for c, r in reglas.items() if r["escenario"] == "declarado"}
        assert declaradas == {
            "DOTACION_MAX_BAJA",
            "DOTACION_MAX_MEDIA",
            "DOTACION_MAX_ALTA",
            "K1_MAX_HASTA_12500",
            "K1_MAX_MAS_12500",
            "K2_MAX_HASTA_12500",
            "K2_MAX_MAS_12500",
            "PERDIDAS_MAX",
        }
        assert all(
            r["estado_confirmacion"] == "confirmado"
            for r in reglas.values()
            if r["activo"] and r["escenario"] != "operacion"
        )
        assert all(reglas[c]["texto_literal_cotejado"] for c in declaradas)
        assert reglas["HIDRANTE_DIST_MAX"]["estado_confirmacion"] == "confirmado"

    def test_no_se_confirma_sin_valor_ni_con_negativos(self, client, admin_token, auditoria_aislada):
        r = client.put(
            "/api/v1/auditoria/reglas/V_MIN", headers=_auth(admin_token), json={"estado_confirmacion": "confirmado"}
        )
        assert r.status_code == 422
        r = client.put(
            "/api/v1/auditoria/reglas/V_MIN",
            headers=_auth(admin_token),
            json={"valor_min": -1, "estado_confirmacion": "pendiente_revision_ingeniero"},
        )
        assert r.status_code == 422

    def test_version_sube_al_editar(self, client, admin_token, db, auditoria_aislada):
        v0 = db.execute(text("SELECT version FROM audit_rules WHERE code='D_MIN'")).scalar()
        _regla(client, admin_token, "D_MIN", valor_min=50, estado_confirmacion="pendiente_revision_ingeniero")
        assert db.execute(text("SELECT version FROM audit_rules WHERE code='D_MIN'")).scalar() == v0 + 1

    def test_gerencia_no_edita_reglas(self, client, db):
        from api.core.security import hash_password
        from tests.auth_util import token_para

        rol = db.execute(text("SELECT id FROM roles WHERE name='gerencia'")).scalar()
        db.execute(
            text("""
            INSERT INTO users (role_id, username, email, hashed_password, is_active)
            VALUES (:r, 'gerente_audit', 'ga@test.local', :h, TRUE)
            ON CONFLICT (username) DO UPDATE SET role_id = EXCLUDED.role_id
        """),
            {"r": rol, "h": hash_password("x-123456")},
        )
        db.commit()
        tok = token_para("gerente_audit")
        assert client.get("/api/v1/auditoria/reglas", headers=_auth(tok)).status_code == 200
        r = client.put(
            "/api/v1/auditoria/reglas/V_MIN",
            headers=_auth(tok),
            json={"valor_min": 0.3, "estado_confirmacion": "pendiente_revision_ingeniero"},
        )
        assert r.status_code == 403


# ───────────────────────────── Semana 4: ejemplos de la demostración ───────

EJEMPLOS = RAIZ / "epanet" / "ejemplos"


class TestEjemplosDemo:
    """Los .inp de epanet/ejemplos/ dan el veredicto anunciado en el guion."""

    def test_ejemplos_versionados_coinciden_con_el_generador(self):
        from fixtures.ejemplos_demo import red_demo

        assert (EJEMPLOS / "proyecto_nuevo_epsg9377.inp").read_bytes() == red_demo()
        assert (EJEMPLOS / "proyecto_rechazado_epsg9377.inp").read_bytes() == red_demo(
            50, "Urbanizacion El Prado - etapa 1 (falla controlada T4 50 mm)"
        )

    def test_proyecto_limpio_aprobado_con_cinco_escenarios(self, client, admin_token, auditoria_aislada, db):
        from fixtures.ejemplos_demo import DATOS_DEMO, POBLACION_DEMO

        # F27: con las cifras cotejadas con el texto literal (revisión 0008), el
        # ejemplo limpio (con hidrantes, zona urbana residencial) sale APROBADO.
        antes = _hash_modelos()
        r = _crear(
            client,
            admin_token,
            (EJEMPLOS / "proyecto_nuevo_epsg9377.inp").read_bytes(),
            poblacion_diseno=str(POBLACION_DEMO),
            **DATOS_DEMO,
        )
        assert r.status_code == 201, r.text
        assert r.json()["diagnostico"]["advertencias"] == 0
        res = _auditar(client, admin_token, r.json()["id"])
        assert res["veredicto"] == "APROBADO", res["hallazgos"]
        assert res["hallazgos"] == [] and res["resumen"]["reglas_no_evaluadas"] == {}
        assert res["resumen"]["reglas_pendientes"] == []
        esc = res["escenarios"]
        assert set(esc) == {"estatico", "qmh", "eps72", "incendio", "empalme", "diseno_declarado", "lavado"}
        assert esc["lavado"]["estado"] == "ejecutado" and esc["lavado"]["sin_capacidad"] == []
        assert all(esc[k]["estado"] == "ejecutado" for k in ("estatico", "qmh", "eps72", "incendio"))
        assert esc["empalme"]["estado"] == "no_aplica"
        assert esc["incendio"]["caudal_incendio_lps"] == 5 and esc["incendio"]["presion_residual_min_mca"] >= 10
        assert {
            "V_MIN",
            "V_MAX",
            "D_MIN",
            "INCENDIO_P_RESIDUAL",
            "EDAD_AGUA_MAX",
            "P_MAX_EST",
            "P_MIN_DIN_HASTA_12500",
            "HIDRANTE_DIST_MAX",
            "HIDRANTE_DIAMETRO",
            "DOTACION_MAX_BAJA",
            "K1_MAX_HASTA_12500",
            "K2_MAX_HASTA_12500",
            "PERDIDAS_MAX",
        } <= set(res["resumen"]["reglas_evaluadas"])
        assert _hash_modelos() == antes

    def test_proyecto_con_falla_controlada_rechazado(self, client, admin_token, auditoria_aislada):
        from fixtures.ejemplos_demo import DATOS_DEMO, POBLACION_DEMO

        r = _crear(
            client,
            admin_token,
            (EJEMPLOS / "proyecto_rechazado_epsg9377.inp").read_bytes(),
            poblacion_diseno=str(POBLACION_DEMO),
            **DATOS_DEMO,
        )
        res = _auditar(client, admin_token, r.json()["id"])
        assert res["veredicto"] == "RECHAZADO"
        inc = {(h["regla_codigo"], h["elemento_id"]) for h in res["hallazgos"] if h["severidad"] == "incumple"}
        assert ("D_MIN", "T4") in inc
        # F27: la presión residual en incendio es un criterio técnico (la norma no la fija): observación
        obs = {(h["regla_codigo"], h["elemento_id"]) for h in res["hallazgos"] if h["severidad"] == "advertencia"}
        assert ("INCENDIO_P_RESIDUAL", "J4") in obs
        assert all(h["tipo_fuente"] == "normativa" for h in res["hallazgos"] if h["severidad"] == "incumple")
        pdf = client.get(f"/api/v1/auditoria/proyectos/{r.json()['id']}/dictamen.pdf", headers=_auth(admin_token))
        assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-"
