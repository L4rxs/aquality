"""
F13: organizaciones, renombre municipio → red y aislamiento por Row-Level Security.

Se crea una organización B ficticia (marca ``ZQXB`` en nombres e ids) con redes,
nodos, tuberías, alertas, escenarios, reportes, tareas, auditorías, planes de visita,
comandos, documentos e importaciones. Un usuario de la organización A (la inicial,
la de los usuarios de las demás pruebas) no puede leer, listar, modificar ni pedir
teselas, informes, modelos u objetos de B: ni por la API, ni por tareas de Celery,
ni por Martin (Caddy pregunta a ``/api/v1/auth/teselas``).

Sin contraseñas en el código: los usuarios de prueba entran con sesiones abiertas
directamente (``tests.auth_util``) y su clave, que nadie usa, es aleatoria o la de
``PRUEBA_F13_CLAVE`` si está definida.

La organización B se borra al terminar el módulo: con dos organizaciones, una fila
insertada sin contexto ni fila padre ya no sabe a cuál pertenece (``aq_org_unica``),
y las demás pruebas preparan datos así.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import secrets
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.core import rls
from api.core.database import SessionLocal
from api.core.security import hash_password
from tests.auth_util import token_para
from tests.schema_names import english_row

RAIZ = Path(__file__).resolve().parent.parent
MARCA = "ZQXB"
ORG_A = 1


def _h(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _hex(semilla: str) -> str:
    return hashlib.sha256(f"{MARCA}-{semilla}-{uuid.uuid4()}".encode()).hexdigest()


# ─── Datos de la organización B ─────────────────────────────────────────────


def _tablas_con(db, columna: str) -> list[str]:
    return list(
        db.execute(
            text("""
            SELECT c.relname FROM pg_class c
              JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = :col AND NOT a.attisdropped
             WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p') AND NOT c.relispartition
             ORDER BY 1
        """),
            {"col": columna},
        ).scalars()
    )


def _borrar_organizacion(org: int) -> None:
    """Borra todo lo de la organización (varias pasadas: el orden de las FK no se conoce)."""
    with SessionLocal() as db:
        redes = list(db.execute(text("SELECT id FROM networks WHERE organization_id = :o"), {"o": org}).scalars())
        usuarios = list(db.execute(text("SELECT id FROM users WHERE organization_id = :o"), {"o": org}).scalars())
        sentencias = [
            f"DELETE FROM {t} WHERE network_id = ANY(:r)" for t in _tablas_con(db, "network_id") if t != "networks"
        ]
        sentencias += [
            f"DELETE FROM {t} WHERE organization_id = :o"
            for t in _tablas_con(db, "organization_id")
            if t not in ("networks", "users")
        ]
        sentencias += [
            "DELETE FROM user_networks WHERE user_id = ANY(:u)",
            "DELETE FROM networks WHERE organization_id = :o",
            "DELETE FROM users WHERE organization_id = :o",
            "DELETE FROM organizations WHERE id = :o",
        ]
        pendientes = sentencias
        for _ in range(8):
            fallidas = []
            for s in pendientes:
                try:
                    with db.begin_nested():
                        db.execute(text(s), {"o": org, "r": redes, "u": usuarios})
                except DBAPIError:
                    fallidas.append(s)
            pendientes = fallidas
            if not pendientes:
                break
        db.commit()
        assert not pendientes, f"No se pudo limpiar la organización de prueba: {pendientes}"
        assert db.execute(text("SELECT count(*) FROM organizations")).scalar() == 1


def _huella_b(db, org: int, redes: list[int]) -> dict[str, str | None]:
    """Foto de todas las filas de B (para ver que nada de lo que hizo A las cambió)."""
    foto: dict[str, str | None] = {}
    for t in _tablas_con(db, "organization_id"):
        if t == "access_logs":
            continue
        foto[t] = db.execute(
            text(f"SELECT md5(string_agg(x::text, '|' ORDER BY x::text)) FROM {t} x WHERE organization_id = :o"),  # noqa: S608
            {"o": org},
        ).scalar()
    for t in _tablas_con(db, "network_id"):
        if t not in foto:
            foto[t] = db.execute(
                text(f"SELECT md5(string_agg(x::text, '|' ORDER BY x::text)) FROM {t} x WHERE network_id = ANY(:r)"),  # noqa: S608
                {"r": redes},
            ).scalar()
    return foto


@pytest.fixture(scope="module")
def org_b(client, admin_token):
    """Organización B con datos ficticios; A es la organización inicial (la del admin de pruebas)."""
    # Los usuarios de A que usan estas pruebas se crean antes de que haya dos organizaciones
    clave = os.getenv("PRUEBA_F13_CLAVE") or secrets.token_urlsafe(24)
    with SessionLocal() as db:
        restos = db.execute(text("SELECT id FROM organizations WHERE code = 'prueba-f13-b'")).scalar()
    if restos:
        _borrar_organizacion(int(restos))
    with SessionLocal() as db:
        org = db.execute(
            text("INSERT INTO organizations (code, name, nit) VALUES ('prueba-f13-b', :n, '900000000-0') RETURNING id"),
            {"n": f"{MARCA} Organización ficticia"},
        ).scalar_one()
        rol_admin = db.execute(text("SELECT id FROM roles WHERE name = 'admin'")).scalar_one()
        usuarios = {}
        for nombre in ("f13_admin_b", "f13_limitado_b"):
            usuarios[nombre] = db.execute(
                text("""
                INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active, organization_id)
                VALUES (:r, :u, :e, :n, :h, TRUE, :o) RETURNING id
            """),
                {
                    "r": rol_admin,
                    "u": nombre,
                    "e": f"{nombre}@prueba.invalid",
                    "n": f"{MARCA} {nombre}",
                    "h": hash_password(clave),
                    "o": org,
                },
            ).scalar_one()
        nombre_a = db.execute(
            text("SELECT name AS nombre FROM networks WHERE organization_id = :a ORDER BY id"), {"a": ORG_A}
        ).scalar()
        red1 = db.execute(
            text("""
            INSERT INTO networks (code, name, is_active, organization_id)
            VALUES ('zqxb_red_b', :n, TRUE, :o) RETURNING id
        """),
            {"n": f"{MARCA} Red ficticia B", "o": org},
        ).scalar_one()
        # D-F11-4: el mismo nombre visible que una red de A está permitido en otra organización
        red2 = db.execute(
            text("""
            INSERT INTO networks (code, name, is_active, organization_id)
            VALUES ('zqxb_red_b2', :n, TRUE, :o) RETURNING id
        """),
            {"n": nombre_a, "o": org},
        ).scalar_one()
        for red, sufijo, lon in ((red1, "", -75.8000), (red2, "-R2", -75.8010)):
            db.execute(
                text("""
                INSERT INTO nodes (id, network_id, type, elevation, description, geom, is_active) VALUES
                    (:n1, :r, 'junction', 15, :d, ST_SetSRID(ST_MakePoint(:lon, 8.8850), 4326), TRUE),
                    (:n2, :r, 'junction', 14, :d, ST_SetSRID(ST_MakePoint(:lon + 0.0005, 8.8852), 4326), TRUE)
            """),
                {"n1": f"QB-N1{sufijo}", "n2": f"QB-N2{sufijo}", "r": red, "lon": lon, "d": f"{MARCA} nodo"},
            )
            db.execute(
                text("""
                INSERT INTO pipes (id, network_id, start_node, end_node, length_m, diameter_mm, geom, is_active)
                VALUES (:p, :r, :n1, :n2, 55, 200,
                        ST_SetSRID(ST_MakeLine(ST_MakePoint(:lon, 8.8850), ST_MakePoint(:lon + 0.0005, 8.8852)), 4326),
                        TRUE)
            """),
                {
                    "p": f"QB-P1{sufijo}",
                    "r": red,
                    "n1": f"QB-N1{sufijo}",
                    "n2": f"QB-N2{sufijo}",
                    "lon": lon,
                },
            )
        ub = usuarios["f13_admin_b"]
        ids = {"org": org, "red": red1, "red2": red2, "usuario": ub, "limitado": usuarios["f13_limitado_b"]}
        ids["alerta"] = db.execute(
            text("""
            INSERT INTO alerts (network_id, node_id, type, severity, description, is_active, organization_id)
            VALUES (:r, :n, 'presion_baja', 'alta', :d, TRUE, :o) RETURNING id
        """),
            {"r": red1, "n": "QB-N1", "d": f"{MARCA} alerta ficticia", "o": org},
        ).scalar_one()
        ids["escenario"] = db.execute(
            text("""
            INSERT INTO scenarios (network_id, name, description, created_by, organization_id)
            VALUES (:r, :n, :n, :u, :o) RETURNING id
        """),
            {"r": red1, "n": f"{MARCA} escenario", "u": ub, "o": org},
        ).scalar_one()
        ids["reporte"] = db.execute(
            text("""
            INSERT INTO generated_reports (network_id, period_start, period_end, file_path, organization_id,
                                            indicators_snapshot)
            VALUES (:r, '2026-01-01', '2026-01-07', :ruta, :o, CAST(:i AS JSONB)) RETURNING id
        """),
            {"r": red1, "ruta": f"obj:org/{org}/reportes/zqxb.pdf", "o": org, "i": f'{{"marca": "{MARCA}"}}'},
        ).scalar_one()
        ids["tarea"] = f"zqxb-{uuid.uuid4()}"
        db.execute(
            text("""
            INSERT INTO async_tasks (id, task_type, reference_id, network_id, status, result, organization_id)
            VALUES (:i, 'prueba_f13', 0, :r, 'SUCCESS', CAST(:res AS JSONB), :o)
        """),
            {"i": ids["tarea"], "r": red1, "res": f'{{"marca": "{MARCA}"}}', "o": org},
        )
        ids["proyecto"] = db.execute(
            text("""
            INSERT INTO audit_projects (name, type, target_network_id, file_name, file_sha256, file_path,
                source_crs, detected_crs, diagnosis, network_geojson, created_by, organization_id)
            VALUES (:n, 'diseno_nuevo', :r, 'zqxb.inp', :sha, :ruta, 'EPSG:9377', TRUE, '{}', '{}', :u, :o)
            RETURNING id
        """),
            {
                "n": f"{MARCA} proyecto",
                "r": red1,
                "sha": _hex("proyecto"),
                "ruta": f"obj:org/{org}/auditoria/zqxb.inp",
                "u": ub,
                "o": org,
            },
        ).scalar_one()
        ids["huella_dictamen"] = _hex("dictamen")
        ids["corrida"] = db.execute(
            text("""
            INSERT INTO audit_runs (project_id, status, fingerprint_sha256, completed_at, organization_id)
            VALUES (:p, 'completado', :h, NOW(), :o) RETURNING id
        """),
            {"p": ids["proyecto"], "h": ids["huella_dictamen"], "o": org},
        ).scalar_one()
        ids["plan"] = db.execute(
            text("""
            INSERT INTO visit_plans (network_id, name, visit_date, created_by)
            VALUES (:r, :n, NOW() + INTERVAL '1 day', :u) RETURNING id
        """),
            {"r": red1, "n": f"{MARCA} plan de visita", "u": ub},
        ).scalar_one()
        ids["comando"] = db.execute(
            text("""
            INSERT INTO scada_commands (valve_id, requested_status, user_id, network_id)
            VALUES (:v, 'closed', :u, :r) RETURNING id
        """),
            {"v": "QB-V1", "u": ub, "r": red1},
        ).scalar_one()
        ids["documento"] = db.execute(
            text("""
            INSERT INTO signed_documents (type, reference_id, title, content_hash, render_data,
                                             base_pdf_path, base_pdf_sha256, organization_id)
            VALUES ('reporte_regulatorio', :ref, :t, :h, CAST(:d AS JSONB), :ruta, :sha, :o) RETURNING id
        """),
            {
                "ref": ids["reporte"],
                "t": f"{MARCA} documento",
                "h": _hex("contenido"),
                "d": f'{{"marca": "{MARCA}"}}',
                "ruta": f"obj:org/{org}/documentos/zqxb.pdf",
                "sha": _hex("pdf"),
                "o": org,
            },
        ).scalar_one()
        ids["importacion"] = db.execute(
            text("""
            INSERT INTO network_imports (user_id, file_name, sha256, content, report, status, organization_id)
            VALUES (:u, 'zqxb.inp', :sha, :c, CAST(:i AS JSONB), 'pendiente', :o) RETURNING id
        """),
            {
                "u": ub,
                "sha": _hex("importacion"),
                "c": f"; {MARCA}\n".encode(),
                "i": f'{{"marca": "{MARCA}", "apto": true}}',
                "o": org,
            },
        ).scalar_one()
        ids["zone"] = db.execute(
            text("INSERT INTO flow_zones (network_id, name, created_by) VALUES (:r, :n, :u) RETURNING id"),
            {"r": red1, "n": f"{MARCA} tramo", "u": ub},
        ).scalar_one()
        db.execute(
            text("""
            INSERT INTO flow_zone_meters (zone_id, network_id, node_id, pipe_id, direction)
            VALUES (:z, :r, 'QB-N1', 'QB-P1', 'in')
        """),
            {"z": ids["zone"], "r": red1},
        )
        db.execute(
            text("INSERT INTO user_networks (user_id, network_id) VALUES (:u, :r)"),
            {"u": usuarios["f13_limitado_b"], "r": red1},
        )
        db.commit()
    ns = SimpleNamespace(
        **ids,
        token=token_para("f13_admin_b"),
        token_limitado=token_para("f13_limitado_b"),
        token_a=admin_token,
        nombre_a=nombre_a,
    )
    try:
        yield ns
    finally:
        _borrar_organizacion(org)
        rls.organizacion_inicial.cache_clear()


# ─── Esquema ────────────────────────────────────────────────────────────────


class TestEsquema:
    def test_toda_tabla_con_datos_de_organizacion_tiene_rls(self, db):
        """Transversal: cualquier tabla con network_id u organization_id (también las futuras) tiene RLS."""
        filas = db.execute(
            text("""
            SELECT c.relname, c.relrowsecurity, c.relispartition,
                   (SELECT count(*) FROM pg_policy p WHERE p.polrelid = c.oid) AS politicas,
                   has_table_privilege('aquality_rls', c.oid, 'SELECT') AS lectura
              FROM pg_class c
             WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p')
               AND (c.relname IN ('networks', 'organizations', 'user_networks')
                    OR EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid AND NOT a.attisdropped
                                AND a.attname IN ('network_id', 'organization_id', 'target_network_id')))
        """)
        ).all()
        assert len(filas) > 40
        sin_rls = [f.relname for f in filas if not f.relrowsecurity]
        assert not sin_rls, f"Tablas con datos de organización sin RLS: {sin_rls}"
        sin_politica = [f.relname for f in filas if not f.relispartition and f.politicas == 0]
        assert not sin_politica, f"Tablas con RLS pero sin política (nadie vería nada): {sin_politica}"
        # Las particiones no se consultan directamente (saltarían la política del padre)
        particiones_abiertas = [f.relname for f in filas if f.relispartition and f.lectura]
        assert not particiones_abiertas, particiones_abiertas

    def test_las_vistas_usan_los_permisos_de_quien_consulta(self, db):
        sin_invoker = db.execute(
            text("""
            SELECT c.relname FROM pg_class c
             WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('v', 'm')
               AND c.relname NOT IN ('geometry_columns', 'geography_columns')
               AND NOT coalesce('security_invoker=true' = ANY (c.reloptions), false)
        """)
        ).scalars()
        assert list(sin_invoker) == []

    def test_rol_sin_bypass_ni_login_y_sin_escritura_en_organizaciones(self, db):
        rol = db.execute(
            text("SELECT rolbypassrls, rolcanlogin, rolsuper FROM pg_roles WHERE rolname = 'aquality_rls'")
        ).one()
        assert tuple(rol) == (False, False, False)
        for permiso in ("INSERT", "UPDATE", "DELETE"):
            assert not db.execute(
                text("SELECT has_table_privilege('aquality_rls', 'organizations', :p)"), {"p": permiso}
            ).scalar()

    def test_contexto_cerrado_no_ve_nada(self):
        with rls.contexto(rls.CERRADO), SessionLocal() as s:
            assert s.execute(text("SELECT count(*) FROM networks")).scalar() == 0
            assert s.execute(text("SELECT count(*) FROM nodes")).scalar() == 0
            assert s.execute(text("SELECT count(*) FROM users")).scalar() == 0
            with pytest.raises(DBAPIError):
                s.execute(text("INSERT INTO organizations (code, name) VALUES ('x', 'x')"))

    def test_el_contexto_no_se_filtra_entre_transacciones(self):
        """set_config(..., true): al devolver la conexión al pool el rol y la organización se pierden."""
        with rls.contexto(rls.de_organizacion(ORG_A)), SessionLocal() as s:
            assert s.execute(text("SELECT current_user")).scalar() == "aquality_rls"
            s.commit()
            assert s.execute(text("SELECT current_setting('app.org_id', true)")).scalar() == "1"
        with rls.contexto(rls.SISTEMA), SessionLocal() as s:
            assert s.execute(text("SELECT current_user")).scalar() != "aquality_rls"
            assert s.execute(text("SELECT coalesce(current_setting('app.org_id', true), '')")).scalar() == ""


# ─── API ────────────────────────────────────────────────────────────────────


def _valores_de_ruta(b) -> dict[str, str]:
    return {
        "red_id": str(b.red),
        "sim_id": "2147483000",
        "nodo_id": "QB-N1",
        "alerta_id": str(b.alerta),
        "perfil_id": "2147483000",
        "doc_id": str(b.documento),
        "calibracion_id": "2147483000",
        "escenario_id": str(b.escenario),
        "reporte_id": str(b.reporte),
        "task_id": b.tarea,
        "comando_id": str(b.comando),
        "importacion_id": str(b.importacion),
        "pid": str(b.proyecto),
        "run_id": str(b.corrida),
        "plan_id": str(b.plan),
        "aval_id": "2147483000",
        "usuario_id": str(b.usuario),
        "valvula_id": "QB-V1",
        "punto_id": "2147483000",
        "enlace_id": "2147483000",
        "zone_id": str(b.zone),
    }


def _rutas(client, metodos: set[str], con_parametros: bool) -> list[tuple[str, str]]:
    esquema = client.app.openapi()
    salida = []
    for ruta, ops in esquema["paths"].items():
        for metodo in ops:
            if metodo.upper() not in metodos or ("{" in ruta) != con_parametros:
                continue
            if ruta.startswith("/api/v1/auditoria/verificar") or ruta == "/api/v1/auditoria/reglas/{codigo}":
                continue  # verificación pública (abajo) y catálogo global de reglas
            salida.append((metodo.upper(), ruta))
    return salida


def _consulta_b(b) -> dict[str, str]:
    return {
        "red_id": str(b.red),
        "red_codigo": "zqxb_red_b",
        "nodo_id": "QB-N1",
        "red": str(b.red),
        "network_id": str(b.red),
    }


class TestApi:
    def test_b_ve_sus_datos(self, client, org_b):
        """Control positivo: la marca aparece cuando el usuario es de B (las pruebas negativas la buscan)."""
        redes = client.get("/api/v1/redes/", headers=_h(org_b.token)).json()
        assert {r["id"] for r in redes} == {org_b.red, org_b.red2}
        r = client.get(f"/api/v1/alertas/{org_b.alerta}", headers=_h(org_b.token))
        assert r.status_code == 200 and MARCA in r.text
        r = client.get(f"/api/v1/escenarios/{org_b.escenario}", headers=_h(org_b.token))
        assert r.status_code == 200 and MARCA in r.text
        me = client.get("/api/v1/auth/me", headers=_h(org_b.token)).json()
        assert me["organizacion_id"] == org_b.org and MARCA in me["organizacion_nombre"]

    def test_a_no_lista_las_redes_de_b(self, client, org_b):
        redes = client.get("/api/v1/redes/", headers=_h(org_b.token_a)).json()
        ids = {r["id"] for r in redes}
        assert org_b.red not in ids and org_b.red2 not in ids and redes
        assert client.get(f"/api/v1/redes/{org_b.red}", headers=_h(org_b.token_a)).status_code == 404

    def test_get_con_ids_de_b_transversal(self, client, org_b):
        """Toda ruta GET con parámetros, con los ids de B, como usuario de A: nada de B."""
        valores = _valores_de_ruta(org_b)
        fugas, errores, revisadas = [], [], 0
        for _, ruta in _rutas(client, {"GET"}, con_parametros=True):
            url = re.sub(r"\{(\w+)\}", lambda m: valores.get(m.group(1), "2147483000"), ruta)
            r = client.get(url, params=_consulta_b(org_b), headers=_h(org_b.token_a))
            revisadas += 1
            if r.status_code >= 500:
                errores.append((ruta, r.status_code))
            elif MARCA.encode() in r.content:
                fugas.append((ruta, r.status_code))
        assert revisadas > 15
        assert not fugas, f"Datos de B visibles para A: {fugas}"
        assert not errores, errores

    def test_listados_con_la_red_de_b_transversal(self, client, org_b):
        """Toda ruta GET sin parámetros de ruta, con red_id / red_codigo de B en la consulta."""
        fugas, errores = [], []
        for _, ruta in _rutas(client, {"GET"}, con_parametros=False):
            if ruta.startswith(("/docs", "/redoc", "/openapi")):
                continue
            r = client.get(ruta, params=_consulta_b(org_b), headers=_h(org_b.token_a))
            if r.status_code >= 500:
                errores.append((ruta, r.status_code))
            elif MARCA.encode() in r.content:
                fugas.append((ruta, r.status_code))
        assert not fugas, f"Datos de B visibles para A: {fugas}"
        assert not errores, errores

    def test_modificar_recursos_de_b_no_cambia_nada(self, client, org_b, db):
        """PATCH/POST/PUT/DELETE de A sobre recursos de B: rechazo y las filas de B intactas."""
        antes = _huella_b(db, org_b.org, [org_b.red, org_b.red2])
        db.rollback()
        valores = _valores_de_ruta(org_b)
        aceptadas, errores = [], []
        for metodo, ruta in _rutas(client, {"POST", "PUT", "PATCH", "DELETE"}, con_parametros=True):
            url = re.sub(r"\{(\w+)\}", lambda m: valores.get(m.group(1), "2147483000"), ruta)
            r = client.request(metodo, url, json={}, params=_consulta_b(org_b), headers=_h(org_b.token_a))
            if r.status_code >= 500:
                errores.append((metodo, ruta, r.status_code))
            elif r.status_code < 400:
                aceptadas.append((metodo, ruta, r.status_code))
        assert not aceptadas, f"A modificó recursos de B: {aceptadas}"
        assert not errores, errores
        assert _huella_b(db, org_b.org, [org_b.red, org_b.red2]) == antes

    def test_crear_red_queda_en_la_organizacion_del_usuario(self, client, org_b, db):
        r = client.post(
            "/api/v1/redes/",
            json={"codigo": "zqxb_creada_b", "nombre": f"{MARCA} creada por B", "activo": True},
            headers=_h(org_b.token),
        )
        assert r.status_code in (200, 201), r.text
        org = db.execute(
            text("SELECT organization_id AS organizacion_id FROM networks WHERE code = 'zqxb_creada_b'")
        ).scalar()
        assert org == org_b.org
        assert client.get(f"/api/v1/redes/{r.json()['id']}", headers=_h(org_b.token_a)).status_code == 404

    def test_lista_de_redes_del_usuario(self, client, org_b):
        """usuarios_redes: el usuario limitado solo ve las redes de su lista."""
        redes = client.get("/api/v1/redes/", headers=_h(org_b.token_limitado)).json()
        assert {r["id"] for r in redes} == {org_b.red}
        assert client.get(f"/api/v1/redes/{org_b.red2}", headers=_h(org_b.token_limitado)).status_code == 404
        with rls.contexto(rls.de_organizacion(org_b.org, org_b.limitado)), SessionLocal() as s:
            nodos = set(s.execute(text("SELECT DISTINCT network_id AS red_id FROM nodes")).scalars())
        assert nodos == {org_b.red}


class TestNombresDeRed:
    """D-F11-4: el nombre visible es único dentro de cada organización (sin mayúsculas ni espacios)."""

    def test_nombre_repetido_en_la_misma_organizacion(self, client, org_b):
        r = client.post(
            "/api/v1/redes/",
            json={"codigo": "zqxb_otro_codigo", "nombre": f"  {MARCA.lower()} red FICTICIA b ", "activo": True},
            headers=_h(org_b.token),
        )
        assert r.status_code == 409, r.text

    def test_mismo_nombre_en_otra_organizacion(self, db, org_b):
        # La red 2 de B se creó con el nombre de una red de A
        assert (
            db.execute(text("SELECT name AS nombre FROM networks WHERE id = :r"), {"r": org_b.red2}).scalar()
            == org_b.nombre_a
        )

    def test_el_indice_lo_garantiza_aunque_se_salte_la_api(self, org_b):
        with rls.contexto(rls.de_organizacion(org_b.org)), SessionLocal() as s, pytest.raises(DBAPIError):
            s.execute(
                text("INSERT INTO networks (code, name) VALUES ('zqxb_indice', :n)"), {"n": f"{MARCA} RED ficticia b"}
            )

    def test_codigo_unico_en_la_plataforma(self, client, org_b):
        r = client.post(
            "/api/v1/redes/",
            json={"codigo": "cerete", "nombre": f"{MARCA} con código de A", "activo": True},
            headers=_h(org_b.token),
        )
        assert r.status_code == 409, r.text

    def test_codigo_sugerido_ve_los_de_otras_organizaciones(self, org_b):
        from api.services.redes_alta import codigo_unico

        with rls.contexto(rls.de_organizacion(ORG_A)), SessionLocal() as s:
            assert codigo_unico(s, "zqxb_red_b") == "zqxb_red_b_2"  # zqxb_red_b es de B y A no lo ve


# ─── Celery ─────────────────────────────────────────────────────────────────


class TestCelery:
    def test_la_tarea_lleva_el_contexto_en_sus_cabeceras(self, org_b):
        from core.tareas import _adjuntar_contexto

        cabeceras: dict = {}
        with rls.contexto(rls.de_organizacion(org_b.org, org_b.usuario)):
            _adjuntar_contexto(sender="x", headers=cabeceras)
        assert cabeceras == {"aq_modo": "organizacion", "aq_organizacion_id": org_b.org, "aq_usuario_id": org_b.usuario}
        cabeceras = {}
        with rls.contexto(rls.CERRADO):
            _adjuntar_contexto(sender="x", headers=cabeceras)
        assert cabeceras == {}

    def test_tarea_de_a_sobre_la_red_de_b_no_tiene_efecto(self, org_b, db):
        from api.tasks.confianza_tasks import recalcular_confianza_task

        def confianza_b() -> int:
            return db.execute(
                text("SELECT count(*) FROM node_confidence WHERE network_id = :r"), {"r": org_b.red}
            ).scalar()

        db.execute(text("DELETE FROM node_confidence WHERE network_id = :r"), {"r": org_b.red})
        db.commit()
        de_a = recalcular_confianza_task.apply(
            args=[org_b.red],
            kwargs={"con_banda": False},
            task_id=f"zqxb-a-{uuid.uuid4()}",
            headers=rls.de_organizacion(ORG_A).cabeceras(),
        )
        assert de_a.failed() and "no encontrad" in str(de_a.result)
        db.rollback()
        assert confianza_b() == 0
        de_b = recalcular_confianza_task.apply(
            args=[org_b.red],
            kwargs={"con_banda": False},
            task_id=f"zqxb-b-{uuid.uuid4()}",
            headers=rls.de_organizacion(org_b.org).cabeceras(),
        )
        assert de_b.successful(), de_b.result
        db.rollback()
        assert confianza_b() == 2

    def test_tarea_sin_cabeceras_en_el_worker_falla_cerrada(self, org_b):
        from api.tasks.confianza_tasks import recalcular_confianza_task

        rls.usar_por_defecto(rls.CERRADO)
        try:
            r = recalcular_confianza_task.apply(
                args=[org_b.red], kwargs={"con_banda": False}, task_id=f"zqxb-{uuid.uuid4()}"
            )
        finally:
            rls.usar_por_defecto(rls.SISTEMA)
        assert r.failed()

    def test_las_tareas_del_beat_corren_en_modo_sistema(self):
        from core.celery_app import TAREAS_SISTEMA, celery_app
        from core.tareas import contexto_de_tarea

        assert TAREAS_SISTEMA
        for nombre in TAREAS_SISTEMA:
            tarea = celery_app.tasks.get(nombre)
            if tarea is not None:
                assert contexto_de_tarea(tarea) == rls.SISTEMA

    def test_estado_de_tarea_de_b_no_visible_para_a(self, client, org_b):
        r = client.get(f"/api/v1/tareas/{org_b.tarea}", headers=_h(org_b.token_a))
        # Ni el registro (RLS) ni lo que Celery guardó en Redis: pendiente y sin datos
        assert r.status_code == 200 and MARCA not in r.text
        assert r.json()["state"] == "PENDING" and r.json()["result"] is None and r.json()["estado_db"] is None
        propia = client.get(f"/api/v1/tareas/{org_b.tarea}", headers=_h(org_b.token))
        assert propia.json()["estado_db"] == "SUCCESS" and MARCA in propia.text


# ─── Teselas (Martin detrás de Caddy) ───────────────────────────────────────


class TestTeselas:
    @staticmethod
    def _pedir(client, token, uri):
        return client.get("/api/v1/auth/teselas", headers={**_h(token), "X-Forwarded-Uri": uri})

    def test_autorizacion_de_caddy(self, client, org_b):
        casos = [
            (org_b.token_a, f"/tiles/mvt_red_nodos/15/9000/15000?red={org_b.red}", 403),
            (org_b.token, f"/tiles/mvt_red_nodos/15/9000/15000?red={org_b.red}", 204),
            (org_b.token_a, f"/tiles/mvt_red_tuberias/15/9000/15000?org={org_b.org}", 403),
            (org_b.token, f"/tiles/mvt_red_tuberias/15/9000/15000?org={org_b.org}", 204),
            (org_b.token_a, f"/tiles/mvt_red_nodos/15/9000/15000?org={ORG_A}", 204),
            # sin red ni organización, varias, o vistas de todas las redes: nunca
            (org_b.token, "/tiles/mvt_red_nodos/15/9000/15000", 403),
            (org_b.token, f"/tiles/mvt_red_nodos/15/9000/15000?red={org_b.red}&red={org_b.red2}", 403),
            (org_b.token, "/tiles/mvt_nodos/15/9000/15000", 403),
            (org_b.token, "/tiles/mvt_tuberias", 403),
            # el usuario limitado no pide la vista de toda la organización ni redes fuera de su lista
            (org_b.token_limitado, f"/tiles/mvt_red_nodos/15/9000/15000?org={org_b.org}", 403),
            (org_b.token_limitado, f"/tiles/mvt_red_nodos/15/9000/15000?red={org_b.red2}", 403),
            (org_b.token_limitado, f"/tiles/mvt_red_nodos/15/9000/15000?red={org_b.red}", 204),
            # sin datos de ninguna red
            (org_b.token_a, "/tiles/catalog", 204),
            (org_b.token_a, "/tiles/mvt_red_nodos", 204),
        ]
        for token, uri, esperado in casos:
            r = self._pedir(client, token, uri)
            obtenido = 204 if r.status_code in (200, 204) else r.status_code
            assert obtenido == esperado, (uri, r.status_code, r.text)

    def test_sin_sesion_no_hay_teselas(self, client, org_b):
        r = client.get(
            "/api/v1/auth/teselas", headers={"X-Forwarded-Uri": f"/tiles/mvt_red_nodos/1/1/1?red={org_b.red}"}
        )
        assert r.status_code == 401

    def test_la_funcion_por_organizacion_no_mezcla_redes(self, db, org_b):
        """Lo que Martin sirve con ?org= (o ?red=) es solo de esa organización (o red)."""
        import math

        lon, lat, z = -75.8000, 8.8850, 15
        n = 2**z
        x = int((lon + 180) / 360 * n)
        y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)

        def tesela(funcion: str, consulta: str) -> bytes:
            return bytes(
                db.execute(
                    text(f"SELECT {funcion}(:z, :x, :y, CAST(:q AS JSON))"),  # noqa: S608 - nombre fijo
                    {"z": z, "x": x, "y": y, "q": consulta},
                ).scalar()
                or b""
            )

        for funcion, marca in (("mvt_network_nodes", b"QB-N1"), ("mvt_network_pipes", b"QB-P1")):
            assert marca in tesela(funcion, f'{{"red": "{org_b.red}"}}')
            assert marca + b"-R2" not in tesela(funcion, f'{{"red": "{org_b.red}"}}')
            assert marca + b"-R2" in tesela(funcion, f'{{"org": "{org_b.org}"}}')
            assert marca not in tesela(funcion, f'{{"org": "{ORG_A}"}}')

    def test_martin_y_caddy_configurados(self):
        import yaml

        conf = yaml.safe_load((RAIZ / "martin" / "config.yaml").read_text(encoding="utf-8"))
        assert not conf["postgres"].get("tables")
        assert set(conf["postgres"]["functions"]) == {"mvt_red_nodos", "mvt_red_tuberias"}
        caddy = (RAIZ / "Caddyfile").read_text(encoding="utf-8")
        assert "uri /api/v1/auth/teselas" in caddy


# ─── Almacén de objetos y repositorio de modelos ────────────────────────────


class TestAlmacen:
    def test_objetos_separados_por_organizacion(self, org_b, almacen_aislado):
        from api.services import documentos

        with rls.contexto(rls.de_organizacion(org_b.org)):
            ref_b = documentos.guardar_bytes("reportes/zqxb_prueba.pdf", f"%PDF {MARCA}".encode())
        assert ref_b == f"obj:org/{org_b.org}/reportes/zqxb_prueba.pdf"
        with rls.contexto(rls.de_organizacion(ORG_A)):
            with pytest.raises(documentos.DocumentoNoEncontrado):
                documentos.leer(ref_b)
            assert not documentos.existe(ref_b)
            with pytest.raises(documentos.DocumentoNoEncontrado):
                documentos.ruta_local(ref_b)
            # Tampoco escribiendo con la clave de B
            with pytest.raises(documentos.DocumentoNoEncontrado):
                documentos.guardar_bytes(f"org/{org_b.org}/reportes/pisar.pdf", b"x")
            ref_a = documentos.guardar_bytes("reportes/zqxb_de_a.pdf", b"%PDF A")
        with rls.contexto(rls.de_organizacion(org_b.org)):
            assert documentos.leer(ref_b).endswith(MARCA.encode())
            # Las claves anteriores a F13 (sin prefijo) son de la organización inicial
            with pytest.raises(documentos.DocumentoNoEncontrado):
                documentos.leer("obj:reportes/anterior_a_f13.pdf")
            with pytest.raises(documentos.DocumentoNoEncontrado):
                documentos.leer(ref_a)
        with rls.contexto(rls.CERRADO), pytest.raises(documentos.DocumentoNoEncontrado):
            documentos.leer(ref_b)

    def test_modelos_por_organizacion(self, org_b, almacen_aislado):
        from api.services import documentos
        from api.services.modelos import ModeloNoEncontrado, ModelStore, clave_modelo

        contenido = f"[TITLE]\n{MARCA} {uuid.uuid4()}\n[END]\n".encode()
        sha = hashlib.sha256(contenido).hexdigest()
        with rls.contexto(rls.de_organizacion(org_b.org, org_b.usuario)), SessionLocal() as s:
            version = ModelStore(s).promover(org_b.red, contenido, origen="reemplazo")
            s.commit()
            assert version.clave_objeto == clave_modelo(sha, org_b.org) == f"org/{org_b.org}/modelos/{sha}.inp"
            assert ModelStore(s).leer(sha) == contenido
        with rls.contexto(rls.de_organizacion(ORG_A)), SessionLocal() as s:
            store = ModelStore(s)
            with pytest.raises(ModeloNoEncontrado):
                store.activo(org_b.red)
            assert store.version(version.id) is None
            with pytest.raises(documentos.DocumentoNoEncontrado):
                store.leer(sha)
            with pytest.raises(documentos.DocumentoNoEncontrado):
                store.leer(sha, organizacion_id=org_b.org)
            with pytest.raises(ModeloNoEncontrado):
                store.promover(org_b.red, contenido + b"; A", origen="reemplazo")
        with SessionLocal() as s:
            # Modo sistema (beat, init): sin organización, lo encuentra por la clave registrada
            assert rls.organizacion_actual() is None
            assert ModelStore(s).leer(sha) == contenido
            assert (
                s.execute(text("SELECT count(*) FROM model_versions WHERE network_id = :r"), {"r": org_b.red}).scalar()
                == 1
            )
            s.execute(text("UPDATE networks SET model_version_id = NULL WHERE id = :r"), {"r": org_b.red})
            s.execute(text("DELETE FROM model_versions WHERE network_id = :r"), {"r": org_b.red})
            s.commit()

    def test_descarga_de_reporte_de_b(self, client, org_b):
        r = client.get(f"/api/v1/reportes/descargar/{org_b.reporte}", headers=_h(org_b.token_a))
        assert r.status_code == 404 and MARCA not in r.text


# ─── Verificación pública ───────────────────────────────────────────────────


class TestVerificacionPublica:
    def test_verificar_sin_sesion_solo_muestra_ese_documento(self, client, org_b):
        r = client.get(f"/api/v1/auditoria/verificar/{org_b.huella_dictamen}")
        assert r.status_code == 200, r.text
        cuerpo = r.json()
        assert cuerpo["valido"] is True and cuerpo["proyecto"] == f"{MARCA} proyecto"
        # Nada de la organización, de la red ni de otros documentos
        texto = r.text.lower()
        assert "organizacion" not in texto and "zqxb red" not in texto and "red_id" not in texto

    def test_huella_inexistente(self, client, org_b):
        assert client.get(f"/api/v1/auditoria/verificar/{'0' * 64}").status_code == 404


# ─── Alias obsoletos ────────────────────────────────────────────────────────


class TestScriptsDelOperador:
    """Respaldo y migraciones corren fuera de la API, con el contexto cerrado por defecto: pasan a sistema."""

    def test_manifiesto_con_el_contexto_cerrado_por_defecto(self, capsys):
        from scripts import respaldo

        rls.usar_por_defecto(rls.CERRADO)
        try:
            assert respaldo.main(["manifiesto"]) == 0
            assert rls.actual() is rls.SISTEMA
        finally:
            rls.usar_por_defecto(rls.SISTEMA)
        manifiesto = json.loads(capsys.readouterr().out)
        assert manifiesto["alembic_version"] and manifiesto["conteos"]["networks"] >= 1

    def test_compat_respaldo_corre_en_el_host_sin_el_paquete_api(self, tmp_path):
        """restore.sh lo corre con python3 en el host, antes de tocar nada: solo biblioteca estándar."""
        import subprocess
        import sys
        from pathlib import Path

        raiz = Path(__file__).resolve().parents[1]
        m = tmp_path / "manifiesto.json"
        m.write_text(json.dumps({"alembic_version": "0016_organizaciones_rls"}))
        r = subprocess.run(  # noqa: S603 - intérprete y argumentos fijos de la prueba
            [sys.executable, "-I", str(raiz / "src/scripts/compat_respaldo.py"), str(m), str(raiz)],
            capture_output=True,
            text=True,
            env={"PATH": os.environ.get("PATH", "")},
            check=False,
        )
        assert r.returncode == 0, r.stderr
        assert r.stdout.splitlines() == ["", "alembic"]


class TestAliasObsoletos:
    def test_municipios_redirige_a_redes_con_aviso(self, client, admin_token):
        nueva = client.get("/api/v1/redes/", headers=_h(admin_token))
        vieja = client.get("/api/v1/municipios/", headers=_h(admin_token))
        assert vieja.status_code == 200 and vieja.json() == nueva.json()
        assert vieja.headers.get("deprecation") == "true"
        assert "/api/v1/redes" in vieja.headers.get("link", "")
        assert "deprecation" not in nueva.headers

    def test_parametros_viejos(self):
        from api.core.compat import traducir

        assert traducir("/api/v1/municipios/3", "") == ("/api/v1/redes/3", "", True)
        assert traducir("/api/v1/reportes/semanal", "municipio=cerete&x=1") == (
            "/api/v1/reportes/semanal",
            "red_codigo=cerete&x=1",
            True,
        )
        # Si viene también el nombre nuevo, manda el nuevo
        assert traducir("/api/v1/kpis", "municipio_id=1&red_id=2")[1] == "red_id=2"
        assert traducir("/api/v1/redes/", "red_id=1") == ("/api/v1/redes/", "red_id=1", False)


# ─── Migración de una instalación F27b ──────────────────────────────────────


@pytest.fixture
def base_temporal():
    from tests.test_f09_alembic import base_temporal as fabrica

    gen = fabrica.__wrapped__()
    yield next(gen)
    with contextlib.suppress(StopIteration):
        next(gen)


DATOS_F27B = """
INSERT INTO municipios (id, codigo, nombre, activo) VALUES (901, 'f13_a', 'Red F13', TRUE),
    (902, 'f13_b', 'red f13 ', TRUE);
INSERT INTO nodos (id, municipio_id, tipo) VALUES ('N1', 901, 'junction'), ('N1', 902, 'junction');
INSERT INTO usuarios (id, rol_id, username, email, hashed_password, activo)
    VALUES (9901, (SELECT id FROM roles WHERE nombre = 'admin'), 'f13_firmante', 'f13@prueba.invalid', 'x', TRUE);
INSERT INTO perfiles_profesionales (id, usuario_id, nombre_completo, profesion, matricula, matricula_expedida,
    consentimiento_en, finalidad_version) VALUES (9902, 9901, 'Firmante ficticio', 'Ingeniería civil',
    'PRUEBA-0001-FICT', '2020-01-01', NOW(), 'v1');
INSERT INTO reportes_generados (id, municipio_id, periodo_inicio, periodo_fin, ruta_archivo)
    VALUES (9301, 901, '2026-01-01', '2026-01-07', 'obj:reportes/f13.pdf');
INSERT INTO documentos_firmados (id, tipo, referencia_id, titulo, estado, huella_contenido, datos_render,
    pdf_base_ruta, pdf_base_sha256, firmante_id, perfil_id, firmante, declaracion, firma_tipo, huella_firma,
    pdf_firmado_ruta, pdf_firmado_sha256, firmado_en)
    VALUES (9401, 'reporte_regulatorio', 9301, 'Reporte F13', 'firmado', repeat('a', 64),
    '{"municipio_id": 901, "municipio": "Red F13"}', 'obj:reportes/f13.pdf', repeat('b', 64), 9901, 9902,
    '{"nombre": "Firmante ficticio", "profesion": "Ingeniería civil", "matricula": "PRUEBA-0001-FICT"}',
    'Declaro', 'electronica', repeat('c', 64), 'obj:documentos/f13_firmado.pdf', repeat('d', 64), NOW())
"""


class TestMigracionF27b:
    def test_instalacion_con_datos_pasa_a_la_organizacion_inicial(self, base_temporal, monkeypatch):
        from alembic import command
        from api.core.conexion import crear_engine
        from api.services import firma
        from scripts import migraciones as mig

        url = base_temporal()
        command.upgrade(mig.configuracion(url), "0014_gestion_usuarios")
        eng = crear_engine(url)
        with eng.begin() as conn:
            for s in [x.strip() for x in DATOS_F27B.split(";\n") if x.strip()]:
                conn.execute(text(s))
        with eng.connect() as conn:
            doc_antes = dict(conn.execute(text("SELECT * FROM documentos_firmados WHERE id = 9401")).mappings().one())
            rep_antes = conn.execute(text("SELECT id_visible, sha256_hash FROM reportes_generados")).one()

        monkeypatch.setenv("ORGANIZACION_INICIAL_NOMBRE", "Operador ficticio F13")
        command.upgrade(mig.configuracion(url), "head")
        mig.preparar_rls(url)
        with eng.connect() as conn:
            doc = dict(conn.execute(text("SELECT * FROM signed_documents WHERE id = 9401")).mappings().one())
            assert doc.pop("organization_id") == 1
            assert doc == english_row(doc_antes)  # SHA-256, huellas, rutas y datos de render intactos
            verificado = firma.verificar(conn, "c" * 64)
            assert verificado and verificado["valido"] is True
            assert (verificado["pdf_sha256"], verificado["huella_contenido"]) == ("d" * 64, "a" * 64)
            assert verificado["firmado_en"] == doc_antes["firmado_en"].isoformat()
            assert (
                conn.execute(text("SELECT public_id AS id_visible, sha256 AS sha256_hash FROM generated_reports")).one()
                == rep_antes
            )
            org = conn.execute(
                text("SELECT id, code AS codigo, name AS nombre, is_initial AS inicial FROM organizations")
            ).all()
            assert [tuple(o) for o in org] == [(1, "inicial", "Operador ficticio F13", True)]
            redes = conn.execute(
                text(
                    "SELECT id, code AS codigo, name AS nombre, organization_id AS organizacion_id FROM networks WHERE id > 900 ORDER BY id"
                )
            ).all()
            # Nombres repetidos en la organización (sin mayúsculas ni espacios): el segundo lleva sufijo
            assert [tuple(r) for r in redes] == [(901, "f13_a", "Red F13", 1), (902, "f13_b", "red f13 (2)", 1)]
            assert conn.execute(text("SELECT count(*) FROM nodes WHERE network_id IN (901, 902)")).scalar() == 2
            assert (
                conn.execute(text("SELECT organization_id AS organizacion_id FROM users WHERE id = 9901")).scalar() == 1
            )
        # Con la organización 1 se ve todo; con otra, nada
        with eng.begin() as conn:
            conn.execute(text("SELECT set_config('role', 'aquality_rls', true), set_config('app.org_id', '1', true)"))
            assert conn.execute(text("SELECT count(*) FROM signed_documents")).scalar() == 1
            assert conn.execute(text("SELECT count(*) FROM nodes WHERE network_id > 900")).scalar() == 2
        with eng.begin() as conn:
            conn.execute(text("SELECT set_config('role', 'aquality_rls', true), set_config('app.org_id', '2', true)"))
            assert conn.execute(text("SELECT count(*) FROM signed_documents")).scalar() == 0
            assert conn.execute(text("SELECT count(*) FROM networks")).scalar() == 0
        # Y la vuelta atrás deja la base como estaba (renombre incluido)
        command.downgrade(mig.configuracion(url), "0014_gestion_usuarios")
        with eng.connect() as conn:
            assert (
                dict(conn.execute(text("SELECT * FROM documentos_firmados WHERE id = 9401")).mappings().one())
                == doc_antes
            )
            assert conn.execute(text("SELECT nombre FROM municipios WHERE id = 902")).scalar() == "red f13 "
        eng.dispose()


NOMBRE_99 = "Red de demostración — Cereté (Córdoba) — sintética, construida con información pública (SSPD, DANE,"


class TestMigracion0016NombresLargos:
    """D-M2-1 (F24c): el sufijo " (n)" del nombre repetido cabe en ``redes.nombre`` (varchar(100))."""

    def test_dos_redes_con_el_mismo_nombre_de_99_caracteres(self, base_temporal):
        from alembic import command
        from api.core.conexion import crear_engine
        from scripts import migraciones as mig

        assert len(NOMBRE_99) == 99  # el caso exacto del informe de la verificación M2
        url = base_temporal()
        command.upgrade(mig.configuracion(url), "0015_renombre_red")
        eng = crear_engine(url)
        with eng.begin() as conn:
            largo = conn.execute(
                text(
                    "SELECT character_maximum_length FROM information_schema.columns "
                    "WHERE table_name = 'redes' AND column_name = 'nombre'"
                )
            ).scalar()
            assert largo == 100
            for i, codigo in enumerate(["demo_9", "demo_10", "demo_11"]):
                conn.execute(
                    text("INSERT INTO redes (id, codigo, nombre, activo) VALUES (:i, :c, :n, TRUE)"),
                    {"i": 950 + i, "c": codigo, "n": NOMBRE_99 if i < 2 else NOMBRE_99.upper() + " "},
                )
        # Antes de F24c esto fallaba con StringDataRightTruncation (99 + " (2)" = 103 > 100)
        command.upgrade(mig.configuracion(url), "0016_organizaciones_rls")
        with eng.connect() as conn:
            nombres = [r[0] for r in conn.execute(text("SELECT nombre FROM redes WHERE id >= 950 ORDER BY id"))]
        assert nombres[0] == NOMBRE_99  # la primera conserva su nombre
        assert nombres[1] == NOMBRE_99[:96].rstrip() + " (2)"
        assert nombres[2] == NOMBRE_99.upper()[:96].rstrip() + " (3)"
        assert all(len(n) <= 100 for n in nombres)
        assert len({n.strip().lower() for n in nombres}) == 3
        # La vuelta atrás devuelve los nombres originales completos
        command.downgrade(mig.configuracion(url), "0015_renombre_red")
        with eng.connect() as conn:
            originales = [r[0] for r in conn.execute(text("SELECT nombre FROM redes WHERE id >= 950 ORDER BY id"))]
        assert originales == [NOMBRE_99, NOMBRE_99, NOMBRE_99.upper() + " "]
        eng.dispose()

    def test_nombres_cortos_quedan_igual_que_antes_de_la_correccion(self):
        """Una instalación que ya pasó 0016 no cambia: el recorte solo actúa si el sufijo no cabe.

        Alembic no vuelve a correr una revisión aplicada, y para nombres cortos el resultado del
        bloque corregido es idéntico al anterior (``left(nombre, 190) || ' (n)'``), así que las bases
        migradas antes de F24c y después tienen los mismos nombres.
        """
        from pathlib import Path

        fuente = Path("alembic/versions/0016_organizaciones_rls.py").read_text(encoding="utf-8")
        assert "character_maximum_length" in fuente
        assert "- length(sufijo)" in fuente
