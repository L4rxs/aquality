"""
F10b — Capa de datos única (SQLAlchemy 2 + psycopg 3).

- Un solo acceso a datos: el *engine* usa psycopg 3; no queda psycopg2 en
  `src/` ni en las dependencias; `SessionLocal()` solo se abre en
  `api.core.database` (routers con `Depends(get_db)`, servicios con la sesión
  como parámetro, tareas con `sesion_de_tarea`).
- `sesion_de_tarea` confirma al salir bien y revierte ante una excepción.
- `COPY` binario (`api.core.copia`) dentro de la transacción de la sesión.
- Simulador: resultados con COPY + upsert; el registro, los resultados y las
  alertas se confirman juntos.
- Importador: lectura (`ModeloRed`, punto de conexión de F25) separada de la
  persistencia; mismos datos que antes.
- `/auth/refresh` con un refresh inválido borra las cookies en el 401.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from api.core import conexion
from api.core.database import SessionLocal, engine, sesion_de_tarea

RAIZ = Path(__file__).resolve().parent.parent
SRC = RAIZ / "src"


def _fuentes(carpeta: Path) -> list[Path]:
    return [p for p in carpeta.rglob("*.py") if "__pycache__" not in p.parts]


# ── 1. Un solo acceso a datos ───────────────────────────────────────────────


class TestUnSoloAcceso:
    def test_engine_usa_psycopg3(self):
        assert engine.dialect.driver == "psycopg"
        assert engine.url.drivername == "postgresql+psycopg"

    @pytest.mark.parametrize(
        "url",
        [
            "postgresql://u:c@h:5432/b",
            "postgres://u:c@h:5432/b",
            "postgresql+psycopg" + "2://u:c@h:5432/b",
            "postgresql+psycopg://u:c@h:5432/b",
        ],
    )
    def test_url_se_traduce_al_driver_psycopg(self, url):
        u = conexion.url_sqlalchemy(url)
        assert u.drivername == "postgresql+psycopg"
        assert (u.username, u.password, u.host, u.port, u.database) == ("u", "c", "h", 5432, "b")
        # Para pg_dump/psql vuelve al formato de libpq
        assert conexion.url_libpq(u) == "postgresql://u:c@h:5432/b"

    def test_url_de_otro_motor_se_rechaza(self):
        with pytest.raises(ValueError, match="PostgreSQL"):
            conexion.url_sqlalchemy("mysql://u:c@h/b")

    def test_no_queda_psycopg2_en_src_ni_en_dependencias(self):
        """Criterio "Hecho cuando" de F10b: `grep -r psycopg2 src/` no devuelve nada."""
        # __pycache__ no se versiona (lo genera Python al importar)
        en_src = [
            str(p)
            for p in SRC.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and b"psycopg2" in p.read_bytes()
        ]
        assert en_src == []
        for req in RAIZ.glob("requirements*.txt"):
            assert "psycopg2" not in req.read_text(encoding="utf-8"), req.name
        assert "psycopg[binary]" in (RAIZ / "requirements-core.txt").read_text(encoding="utf-8")

    def test_src_db_eliminado(self):
        assert not (SRC / "db").exists()

    def test_sessionlocal_solo_en_el_modulo_de_base_de_datos(self):
        abiertas = [
            str(p.relative_to(RAIZ))
            for p in _fuentes(SRC)
            if p != SRC / "api" / "core" / "database.py" and "SessionLocal" in p.read_text(encoding="utf-8")
        ]
        assert abiertas == []

    def test_routers_solo_usan_depends_get_db(self):
        for p in _fuentes(SRC / "api" / "routers"):
            fuente = p.read_text(encoding="utf-8")
            assert "sesion_de_tarea" not in fuente, p.name
            assert "engine" not in re.findall(r"from api\.core\.database import (.+)", fuente), p.name

    def test_servicios_reciben_la_sesion(self):
        for p in _fuentes(SRC / "api" / "services"):
            fuente = p.read_text(encoding="utf-8")
            assert "api.core.database" not in fuente, f"{p.name} abre su propia sesión"

    def test_get_db_es_uno_solo(self):
        from api import deps
        from api.core import database

        assert deps.get_db is database.get_db


# ── 2. sesion_de_tarea ──────────────────────────────────────────────────────


@pytest.fixture
def tabla_prueba():
    nombre = f"f10b_prueba_{uuid.uuid4().hex[:8]}"
    with engine.begin() as conn:
        conn.execute(text(f"CREATE TABLE {nombre} (id integer PRIMARY KEY, valor text)"))
    try:
        yield nombre
    finally:
        with engine.begin() as conn:
            conn.execute(text(f"DROP TABLE IF EXISTS {nombre}"))


def _filas(tabla: str) -> list[tuple]:
    with engine.connect() as conn:
        return [tuple(r) for r in conn.execute(text(f"SELECT id, valor FROM {tabla} ORDER BY id"))]


class TestSesionDeTarea:
    def test_confirma_al_salir_sin_error(self, tabla_prueba):
        with sesion_de_tarea() as db:
            db.execute(text(f"INSERT INTO {tabla_prueba} VALUES (1, 'a')"))
        assert _filas(tabla_prueba) == [(1, "a")]

    def test_revierte_ante_una_excepcion_y_la_propaga(self, tabla_prueba):
        with pytest.raises(RuntimeError, match="falla"), sesion_de_tarea() as db:
            db.execute(text(f"INSERT INTO {tabla_prueba} VALUES (1, 'a')"))
            raise RuntimeError("falla")
        assert _filas(tabla_prueba) == []

    def test_conserva_lo_confirmado_antes_del_error(self, tabla_prueba):
        """Patrón de las tareas: registran el estado `error`, confirman y relanzan."""
        with pytest.raises(RuntimeError), sesion_de_tarea() as db:
            db.execute(text(f"INSERT INTO {tabla_prueba} VALUES (1, 'error registrado')"))
            db.commit()
            db.execute(text(f"INSERT INTO {tabla_prueba} VALUES (2, 'sin confirmar')"))
            raise RuntimeError("falla")
        assert _filas(tabla_prueba) == [(1, "error registrado")]


# ── 3. COPY binario ─────────────────────────────────────────────────────────


class TestCopia:
    COLS = (("id", "integer"), ("valor", "text"))

    def test_copia_en_la_transaccion_de_la_sesion(self, tabla_prueba):
        from api.core.copia import copiar_filas

        with sesion_de_tarea() as db:
            assert copiar_filas(db, tabla_prueba, self.COLS, [(1, "á"), (2, None)]) == 2
        assert _filas(tabla_prueba) == [(1, "á"), (2, None)]

    def test_el_rollback_deshace_la_copia(self, tabla_prueba):
        from api.core.copia import copiar_filas

        with SessionLocal() as db:
            copiar_filas(db, tabla_prueba, self.COLS, [(1, "a")])
            db.rollback()
        assert _filas(tabla_prueba) == []

    def test_error_de_datos_se_propaga(self, tabla_prueba):
        from api.core.copia import copiar_filas

        with pytest.raises(IntegrityError), sesion_de_tarea() as db:
            copiar_filas(db, tabla_prueba, self.COLS, [(1, "a"), (1, "b")])
            db.flush()
            db.execute(text("SELECT 1"))
        assert _filas(tabla_prueba) == []

    def test_tipo_no_admitido_y_temporal_se_borra_al_confirmar(self):
        from api.core.copia import crear_tabla_temporal

        with SessionLocal() as db:
            with pytest.raises(ValueError, match="no admitido"):
                crear_tabla_temporal(db, "_t", [("a", "text; DROP TABLE nodos")])
            crear_tabla_temporal(db, "_t_f10b", [("a", "text")])
            db.commit()
            assert db.execute(text("SELECT to_regclass('pg_temp._t_f10b')")).scalar() is None


# ── 4. Simulador ────────────────────────────────────────────────────────────


@pytest.fixture
def red_temporal(db):
    """Red de prueba con dos nodos, dentro de una transacción que se revierte."""
    mid = db.execute(
        text("INSERT INTO networks (code, name, is_active) VALUES (:c, 'F10b', FALSE) RETURNING id"),
        {"c": f"f10b_{uuid.uuid4().hex[:6]}"},
    ).scalar_one()
    for n in ("N1", "N2"):
        db.execute(
            text(
                "INSERT INTO nodes (id, network_id, type, geom) VALUES (:n, :m, 'junction', ST_SetSRID(ST_MakePoint(0,0),4326))"
            ),
            {"n": n, "m": mid},
        )
    try:
        yield mid
    finally:
        db.rollback()


class TestSimulador:
    def test_guardar_resultados_copia_y_actualiza_en_conflicto(self, db, red_temporal):
        from epanet.simulator import create_simulation_record, guardar_resultados

        ts = datetime(2020, 1, 1, tzinfo=UTC)
        sid1 = create_simulation_record(db, red_temporal, ts, 2, "x.inp", 2)
        horas = [
            (
                ts + timedelta(hours=h),
                [
                    {"nodo_id": n, "presion": 10.0 + h, "demanda": 1.5, "calidad": None, "edad_agua": None}
                    for n in ("N1", "N2")
                ],
            )
            for h in range(2)
        ]
        assert guardar_resultados(db, red_temporal, sid1, horas) == 4
        # La misma ventana otra vez: la simulación más reciente prevalece
        sid2 = create_simulation_record(db, red_temporal, ts, 2, "x.inp", 2)
        horas[0][1][0]["presion"] = 99.5
        assert guardar_resultados(db, red_temporal, sid2, horas) == 4
        filas = db.execute(
            text(
                "SELECT node_id AS nodo_id, timestamp, simulation_id AS simulacion_id, pressure AS presion, demand AS demanda FROM simulation_results "
                "WHERE network_id = :m ORDER BY timestamp, node_id"
            ),
            {"m": red_temporal},
        ).all()
        assert len(filas) == 4
        assert {f.simulacion_id for f in filas} == {sid2}
        assert float(filas[0].presion) == 99.5 and float(filas[0].demanda) == 1.5
        assert filas[0].timestamp == ts

    def test_simulacion_con_sesion_no_confirma(self):
        """Con `db`, simulate_red escribe en la transacción de quien llama."""
        from epanet.simulator import simulate_red

        with SessionLocal() as db:
            antes = db.execute(text("SELECT COUNT(*) FROM simulations")).scalar()
            # Ventana completa: otra prueba pudo simular ya esta hora (F8 solo escribe horas nuevas)
            r = simulate_red("san_carlos", db=db, incremental=False)
            assert r["registros"] > 0
            assert db.execute(text("SELECT COUNT(*) FROM simulations")).scalar() == antes + 1
            db.rollback()
        with SessionLocal() as db:
            assert db.execute(text("SELECT COUNT(*) FROM simulations")).scalar() == antes

    def test_simulacion_sin_sesion_confirma_registro_y_resultados(self):
        from epanet.simulator import simulate_red

        r = simulate_red("san_carlos", incremental=False)
        with SessionLocal() as db:
            n = db.execute(
                text("SELECT COUNT(*) FROM simulation_results WHERE simulation_id = :s"), {"s": r["simulacion_id"]}
            ).scalar()
        assert n == r["registros"] and n > 0


# ── 5. Importador ───────────────────────────────────────────────────────────


class TestImportador:
    def test_lectura_separada_de_la_base(self):
        import wntr

        from epanet.importer import get_default_inp_path, leer_modelo

        ruta = get_default_inp_path("cerete")
        modelo = leer_modelo(ruta)
        wn = wntr.network.WaterNetworkModel(str(ruta))
        assert modelo.srid == 4326
        assert len(modelo.nodos) == wn.num_nodes
        assert len(modelo.enlaces) == wn.num_links
        assert modelo.omitidos == {"nodos": 0, "enlaces": 0, "patrones": 0}
        tubo = next(e for e in modelo.enlaces if e.tipo == "pipe")
        assert tubo.diametro_mm == pytest.approx(wn.get_link(tubo.id).diameter * 1000)

    def test_persistir_modelo_igual_a_la_red_importada(self, db, red_temporal):
        """La red importada en la base (init) y la persistida ahora tienen los mismos datos."""
        from epanet.importer import get_default_inp_path, leer_modelo, persistir_modelo

        cerete = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar_one()
        conteo = persistir_modelo(db, red_temporal, leer_modelo(get_default_inp_path("cerete")), recreate=True)
        assert conteo["nodos"] > 0 and conteo["tuberias"] > 0

        def nodos(m):
            return db.execute(
                text(
                    "SELECT id, type AS tipo, elevation AS elevacion, base_demand AS demanda_base, demand_pattern AS demanda_patron, initial_quality AS calidad_entrada, ST_AsText(geom) "
                    "FROM nodes WHERE network_id = :m ORDER BY id"
                ),
                {"m": m},
            ).all()

        def tuberias(m):
            return db.execute(
                text(
                    "SELECT id, start_node AS nodo_inicio, end_node AS nodo_fin, length_m AS longitud_m, diameter_mm AS diametro_mm, diameter_in AS diametro_pulgadas, roughness AS rugosidad, type AS tipo, "
                    "ST_AsText(geom) FROM pipes WHERE network_id = :m ORDER BY id"
                ),
                {"m": m},
            ).all()

        def patrones(m):
            return db.execute(
                text(
                    "SELECT name AS nombre, multipliers::text FROM demand_patterns WHERE network_id = :m ORDER BY name"
                ),
                {"m": m},
            ).all()

        assert nodos(red_temporal) == nodos(cerete)
        assert tuberias(red_temporal) == tuberias(cerete)
        # La base de cerete puede tener patrones sembrados que no vienen del .inp
        assert set(patrones(red_temporal)) <= set(patrones(cerete)) and patrones(red_temporal)

    def test_reimportar_es_idempotente(self, db, red_temporal):
        from epanet.importer import get_default_inp_path, leer_modelo, persistir_modelo

        modelo = leer_modelo(get_default_inp_path("cerete"))
        persistir_modelo(db, red_temporal, modelo, recreate=True)
        persistir_modelo(db, red_temporal, modelo)
        n = db.execute(text("SELECT COUNT(*) FROM nodes WHERE network_id = :m"), {"m": red_temporal}).scalar()
        assert n == len(modelo.nodos)

    def test_srid_preparado_para_f25(self, db, red_temporal):
        """F25 solo informará el SRID: la persistencia ya reproyecta a 4326."""
        from epanet.importer import ModeloRed, NodoModelo, persistir_modelo

        # Punto en MAGNA-SIRGAS / Colombia Bogotá (EPSG:3116) cerca de Cereté
        modelo = ModeloRed(nodos=[NodoModelo("P1", "junction", 0.0, 0.0, None, 1.0, 811_000.0, 1_474_000.0)], srid=3116)
        persistir_modelo(db, red_temporal, modelo)
        lon, lat = db.execute(
            text("SELECT ST_X(geom), ST_Y(geom) FROM nodes WHERE network_id = :m AND id = 'P1'"),
            {"m": red_temporal},
        ).one()
        assert -77 < lon < -74 and 7 < lat < 10

    def test_importar_con_sesion_no_confirma(self):
        from epanet.importer import get_default_inp_path, importar

        with SessionLocal() as db:
            mid = db.execute(
                text("INSERT INTO networks (code, name, is_active) VALUES ('f10b_imp', 'F10b', FALSE) RETURNING id")
            ).scalar_one()
            r = importar(str(get_default_inp_path("cerete")), "f10b_imp", db=db)
            assert r["red_id"] == mid and r["nodos"] > 0
            db.rollback()
        with SessionLocal() as db:
            assert db.execute(text("SELECT 1 FROM networks WHERE code = 'f10b_imp'")).first() is None

    def test_red_inexistente(self):
        from epanet.importer import get_default_inp_path, importar

        with pytest.raises(ValueError, match="no encontrado"):
            importar(str(get_default_inp_path("cerete")), "no_existe_f10b")


# ── 6. /auth/refresh inválido borra las cookies ─────────────────────────────


class TestRefreshBorraCookies:
    USUARIO = "f10b_refresh"
    CLAVE = "ClaveRefreshF10b!2026"

    @staticmethod
    def _cookies_borradas(r) -> None:
        assert r.status_code == 401
        assert r.headers["content-type"].startswith("application/problem+json")
        cookies = r.headers.get_list("set-cookie")
        acceso = next(c for c in cookies if c.startswith("access_token="))
        refresh = next(c for c in cookies if c.startswith("refresh_token="))
        for c in (acceso, refresh):
            assert "Max-Age=0" in c and "HttpOnly" in c and "SameSite=lax" in c
        assert re.search(r"Path=/(;|$)", acceso)
        assert "Path=/api/v1/auth" in refresh

    def test_sin_cookie_tambien_responde_con_el_borrado(self, client):
        client.cookies.clear()
        self._cookies_borradas(client.post("/api/v1/auth/refresh"))

    def test_sesion_revocada_borra_las_cookies_del_cliente(self, client):
        from tests.test_f02_seguridad_acceso import _crear_usuario, _login

        _crear_usuario(self.USUARIO, self.CLAVE, "ingeniero")
        client.cookies.clear()
        acceso = _login(client, self.USUARIO, self.CLAVE).json()["access_token"]
        assert client.cookies.get("refresh_token")
        # La sesión se revoca en el servidor (otro dispositivo, cambio de clave…)
        jar = client.cookies
        client.cookies = {}
        assert client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {acceso}"}).status_code == 204
        client.cookies = jar
        r = client.post("/api/v1/auth/refresh")
        self._cookies_borradas(r)
        # El cliente ya no guarda ninguna de las dos: no reenvía el refresh inválido
        assert client.cookies.get("refresh_token") is None
        assert client.cookies.get("access_token") is None
        client.cookies.clear()


# ── 7. Tareas de BI ─────────────────────────────────────────────────────────


def test_vacuum_bi_corre_fuera_de_transaccion():
    from api.tasks.bi_maintenance_tasks import VISTAS_BI, vacuum_analyze_bi

    with engine.connect() as conn:
        existentes = conn.execute(
            text("SELECT COUNT(*) FROM pg_matviews WHERE matviewname = ANY(:v)"), {"v": list(VISTAS_BI)}
        ).scalar()
    assert vacuum_analyze_bi() == f"VACUUM ANALYZE completado para {existentes} de {len(VISTAS_BI)} vistas"


def test_parametros_enlazados_en_el_cliente():
    """Un mismo parámetro en contextos de tipos distintos funciona como con psycopg2."""
    with engine.connect() as conn:
        assert conn.execute(
            text("SELECT CAST(:u AS varchar(20)), :u || '@x', :n IS NULL"), {"u": "a", "n": None}
        ).one() == (
            "a",
            "a@x",
            True,
        )
