"""
F9 — Alembic: migraciones versionadas del esquema.

- La revisión base `0001_esquema_base` es idéntica a la cadena legada
  (sql/legacy/, de schema.sql a la 027): esquema, vistas, funciones, triggers,
  índices y datos semilla (comparación de esquemas sobre bases temporales).
- El `init` decide solo: base vacía → upgrade head; base anterior a F9 sin
  Alembic → (completar la cadena si faltaba algo) stamp + upgrade head; base
  versionada → upgrade head. Una base irreconocible no se toca.
- Respaldos: el manifiesto lleva `alembic_version`; un respaldo anterior a F9
  es compatible y se estampa al restaurar.
- Retiros: sin montajes de docker-entrypoint-initdb.d, sin orden manual en
  run-migrations.sh, sql/ en sql/legacy/ con README; la regla nueva en el plan.

Las bases de prueba se crean y borran en el mismo servidor de DATABASE_URL
(el usuario de pruebas puede crear bases, como en CI).
"""

import json
import os
import subprocess
import uuid
from pathlib import Path

import pytest
import yaml
from sqlalchemy import text
from sqlalchemy.engine import make_url

from api.core.conexion import crear_engine
from scripts import comparar_esquemas as cmp
from scripts import esquema_legado
from scripts import migraciones as mig

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def base_temporal():
    """Crea bases vacías en el servidor de pruebas y las borra al terminar."""
    url_admin = make_url(os.environ["DATABASE_URL"]).set(database="postgres").render_as_string(hide_password=False)
    creadas = []

    def crear() -> str:
        nombre = f"aq_f09_{uuid.uuid4().hex[:10]}"
        url = cmp._crear_base(url_admin, nombre)
        creadas.append(nombre)
        return url

    yield crear
    for nombre in creadas:
        cmp._borrar_base(url_admin, nombre)


def _foto(url: str) -> dict:
    engine = crear_engine(url)
    with engine.connect() as conn:
        foto = cmp.instantanea(conn)
    engine.dispose()
    return foto


def _cadena(url: str, hasta: int = len(esquema_legado.ORDEN_SQL), con_registro: bool = False) -> None:
    """Aplica la cadena legada (hasta el archivo N) y, si se pide, el registro del init anterior a F9."""
    engine = crear_engine(url)
    for nombre in esquema_legado.ORDEN_SQL[:hasta]:
        with engine.begin() as conn:
            esquema_legado._ejecutar_archivo(conn, (esquema_legado.DIR_LEGADO / nombre).read_text(encoding="utf-8"))
    if con_registro:
        with engine.begin() as conn:
            conn.execute(
                text("""
                CREATE TABLE migraciones_sql (archivo VARCHAR(120) PRIMARY KEY, sha256 CHAR(64) NOT NULL,
                    modo VARCHAR(20) NOT NULL, aplicada_en TIMESTAMPTZ NOT NULL DEFAULT NOW())
            """)
            )
            for nombre in esquema_legado.ORDEN_SQL[:hasta]:
                conn.execute(
                    text("INSERT INTO migraciones_sql VALUES (:a, :h, 'ejecutada')"), {"a": nombre, "h": "0" * 64}
                )
    engine.dispose()


# ─────────────────────────── Revisión base ──────────────────────────────────


class TestRevisionBase:
    def test_una_sola_cabeza_y_base_sin_padre(self):
        from alembic.script import ScriptDirectory

        script = ScriptDirectory.from_config(mig.configuracion("postgresql://x@localhost/x"))
        assert len(script.get_heads()) == 1
        base = script.get_revision(mig.REVISION_BASE)
        assert base.down_revision is None

    def test_head_identico_a_la_cadena_legada(self, base_temporal):
        """El criterio de F9: una base nueva con upgrade head es idéntica a la cadena."""
        legado, alembic = base_temporal(), base_temporal()
        _cadena(legado)
        # F10a: con revisiones después de la base, el camino legado es el del
        # init (estampar en la base y upgrade head)
        mig.estampar(legado)
        mig.actualizar(legado)
        mig.actualizar(alembic)
        a, b = _foto(legado), _foto(alembic)
        assert cmp.diferencias(a, b) == []
        # La comparación sí mira lo que importa (no compara dos vacíos)
        nombres = {r[1] for r in a["relaciones"]}
        assert {"redes", "nodos", "planes_visita_enlaces", "auditoria_reglas", "mvt_nodos"} <= nombres
        assert any(f[1] == "trg_prevent_mod_bloqueado" for f in a["funciones"])
        assert any(t[2] == "trigger_reportes_inmutables" for t in a["triggers"])
        for semilla in ("public.roles", "public.auditoria_reglas", "public.plantillas_reportes"):
            assert a["datos"][semilla]["filas"], semilla
        assert len(a["datos"]["public.roles"]["filas"]) == 4

    def test_la_comparacion_detecta_diferencias(self, base_temporal):
        legado, alembic = base_temporal(), base_temporal()
        _cadena(legado)
        mig.estampar(legado)
        mig.actualizar(legado)
        mig.actualizar(alembic)
        engine = crear_engine(alembic)
        with engine.begin() as conn:
            conn.execute(text("UPDATE auditoria_reglas SET nota = 'cambiada' WHERE codigo = 'P_MAX_EST'"))
            conn.execute(text("CREATE INDEX idx_prueba_f09 ON nodos (tipo)"))
        engine.dispose()
        dif = cmp.diferencias(_foto(legado), _foto(alembic))
        assert any("auditoria_reglas" in d for d in dif)
        assert any("idx_prueba_f09" in d for d in dif)

    def test_sql_base_sin_metacomandos_ni_version_del_volcado(self):
        sql = (RAIZ / "alembic" / "sql" / "0001_esquema_base.sql").read_text(encoding="utf-8")
        assert not any(ln.startswith("\\") for ln in sql.splitlines())
        assert "Dumped by pg_dump version" not in sql
        assert sql.rstrip().endswith("RESET ALL;")
        assert "OWNER TO" not in sql and "GRANT SELECT ON public.mvt_nodos TO bmuser" in sql


# ─────────────────────────── init: los tres caminos ─────────────────────────


class TestInitDetecta:
    def test_base_vacia_upgrade_head(self, base_temporal):
        url = base_temporal()
        assert mig.migrar_esquema(url) == "nueva"
        assert mig.version_actual(crear_engine(url)) == mig.revision_head()

    def test_base_legada_completa_se_estampa(self, base_temporal):
        url, ref = base_temporal(), base_temporal()
        _cadena(url)
        engine = crear_engine(url)
        with engine.connect() as conn:
            assert esquema_legado.es_base_legada(conn)
        assert mig.migrar_esquema(url) == "estampada"
        assert mig.version_actual(engine) == mig.revision_head()
        engine.dispose()
        mig.actualizar(ref)
        assert cmp.diferencias(_foto(ref), _foto(url)) == []

    def test_base_legada_incompleta_con_registro_se_completa_y_estampa(self, base_temporal):
        """Instalación con el init anterior que no llegó a la 026 y la 027."""
        url, ref = base_temporal(), base_temporal()
        _cadena(url, hasta=len(esquema_legado.ORDEN_SQL) - 2, con_registro=True)
        assert mig.migrar_esquema(url) == "estampada"
        engine = crear_engine(url)
        with engine.connect() as conn:
            registrados = set(esquema_legado.archivos_registrados(conn))
        engine.dispose()
        assert set(esquema_legado.ORDEN_SQL) <= registrados
        mig.actualizar(ref)
        # Igual que una base nueva (migraciones_sql queda como registro histórico, fuera de la comparación)
        assert cmp.diferencias(_foto(ref), _foto(url)) == []

    def test_base_con_las_extensiones_de_la_imagen_postgis(self, base_temporal):
        """La imagen postgis/postgis crea en su initdb postgis, postgis_topology (y su
        esquema), fuzzystrmatch y el geocodificador TIGER en la base del compose: la
        revisión base no debe fallar por eso (verificación con volúmenes nuevos)."""
        legado, alembic = base_temporal(), base_temporal()
        for url in (legado, alembic):
            engine = crear_engine(url)
            with engine.begin() as conn:
                for ext in ("postgis", "postgis_topology", "fuzzystrmatch", "postgis_tiger_geocoder"):
                    disponible = conn.execute(
                        text("SELECT 1 FROM pg_available_extensions WHERE name = :n"), {"n": ext}
                    ).scalar()
                    if disponible:
                        conn.execute(text(f'CREATE EXTENSION IF NOT EXISTS "{ext}"'))
            engine.dispose()
        _cadena(legado)
        mig.estampar(legado)  # F10a: camino del init para la base legada
        mig.actualizar(legado)
        assert mig.migrar_esquema(alembic) == "nueva"
        assert cmp.diferencias(_foto(legado), _foto(alembic)) == []

    def test_base_versionada_upgrade_head(self, base_temporal):
        url = base_temporal()
        mig.actualizar(url)
        assert mig.migrar_esquema(url) == "versionada"

    def test_base_irreconocible_no_se_toca(self, base_temporal):
        url = base_temporal()
        _cadena(url, hasta=5)  # esquema a medias y sin registro
        with pytest.raises(mig.BaseNoReconocida, match="alembic stamp 0001_esquema_base"):
            mig.migrar_esquema(url)
        assert mig.version_actual(crear_engine(url)) is None

    def test_init_usa_alembic(self):
        fuente = (RAIZ / "src" / "scripts" / "inicializar_plataforma.py").read_text(encoding="utf-8")
        assert "migrar_esquema" in fuente and "ORDEN_SQL" not in fuente and "migraciones_sql (" not in fuente


# ─────────────────────────── Respaldos (F7) ─────────────────────────────────


class TestRespaldos:
    def _compat(self, tmp_path, manifiesto: dict):
        ruta = tmp_path / "manifiesto.json"
        ruta.write_text(json.dumps(manifiesto), encoding="utf-8")
        r = subprocess.run(
            ["python3", str(RAIZ / "src" / "scripts" / "compat_respaldo.py"), str(ruta), str(RAIZ)],
            capture_output=True,
            text=True,
            check=True,
        )
        faltan, tipo = r.stdout.split("\n")[:2]
        return faltan.split(), tipo

    def test_respaldo_anterior_a_f9_es_compatible(self, tmp_path):
        assert self._compat(tmp_path, {"migraciones": esquema_legado.ORDEN_SQL}) == ([], "legado")

    def test_respaldo_con_alembic_conocido_y_desconocido(self, tmp_path):
        assert self._compat(tmp_path, {"alembic_version": mig.REVISION_BASE, "migraciones": []}) == ([], "alembic")
        faltan, _ = self._compat(tmp_path, {"alembic_version": "9999_futura", "migraciones": ["999_x.sql"]})
        assert faltan == ["alembic:9999_futura", "999_x.sql"]

    def test_restore_usa_la_comprobacion(self):
        restore = (RAIZ / "scripts" / "restore.sh").read_text(encoding="utf-8")
        assert "compat_respaldo.py" in restore and "estampará la base restaurada" in restore
        assert '"$RAIZ_REPO/sql"' not in restore

    def test_restaurar_base_anterior_a_f9_queda_en_head(self, base_temporal):
        """pg_dump de una base de antes de F9 → base nueva → init: estampa y llega a head."""
        if subprocess.run(["which", "pg_dump"], capture_output=True).returncode != 0:
            pytest.skip("sin pg_dump/pg_restore en el entorno de pruebas")
        origen, destino = base_temporal(), base_temporal()
        _cadena(origen, con_registro=True)
        volcado = subprocess.run(
            ["pg_dump", "-Fc", "--no-owner", "--no-privileges", "-d", origen], capture_output=True, check=True
        ).stdout
        subprocess.run(
            ["pg_restore", "--no-owner", "--no-privileges", "--single-transaction", "-d", destino],
            input=volcado,
            capture_output=True,
            check=True,
        )
        assert mig.migrar_esquema(destino) == "estampada"
        assert mig.version_actual(crear_engine(destino)) == mig.revision_head()


# ─────────────────────────── Retiros y reglas ───────────────────────────────


class TestRetirosYReglas:
    def test_sin_initdb_en_los_compose(self):
        for archivo in ("docker-compose.yml", "docker-compose.prod.yml"):
            datos = yaml.safe_load((RAIZ / archivo).read_text(encoding="utf-8"))
            for vol in datos["services"]["postgres"].get("volumes", []):
                assert "docker-entrypoint-initdb.d" not in str(vol), (archivo, vol)

    def test_compose_de_desarrollo_migra_antes_de_la_api(self):
        datos = yaml.safe_load((RAIZ / "docker-compose.yml").read_text(encoding="utf-8"))
        assert datos["services"]["migraciones"]["command"] == ["python", "-m", "scripts.migraciones", "migrar"]
        assert datos["services"]["app"]["depends_on"]["migraciones"]["condition"] == "service_completed_successfully"

    def test_run_migrations_sin_orden_manual(self):
        guion = (RAIZ / "scripts" / "run-migrations.sh").read_text(encoding="utf-8")
        assert ".sql" not in guion.split("set -euo pipefail", 1)[1]
        assert "scripts.inicializar_plataforma --solo-esquema" in guion

    def test_sql_en_legacy_con_readme_y_nada_suelto(self):
        assert not list((RAIZ / "sql").glob("*.sql"))
        assert (RAIZ / "sql" / "legacy" / "README.md").exists()
        legados = {p.name for p in (RAIZ / "sql" / "legacy").glob("*.sql")}
        fuera = {"006_fix_nodos_scope_por_municipio.sql", "010_bi_materialized_views.sql", "011_bi_readonly_user.sql"}
        # Congelada: ningún archivo nuevo (las migraciones nuevas van en alembic/versions)
        assert legados == set(esquema_legado.ORDEN_SQL) | fuera

    def test_imagenes_llevan_alembic(self):
        for archivo in ("Dockerfile", "Dockerfile.prod"):
            df = (RAIZ / archivo).read_text(encoding="utf-8")
            assert "COPY alembic.ini ./" in df and "COPY alembic/ ./alembic/" in df, archivo
        # F26: rango en el archivo de origen y versión exacta con huella en el bloqueo de la imagen
        assert any(ln.startswith("alembic") for ln in (RAIZ / "requirements-core.txt").read_text().splitlines())
        assert any(ln.startswith("alembic==") for ln in (RAIZ / "requirements-api.lock").read_text().splitlines())

    def test_ci_compara_esquemas(self):
        ci = (RAIZ / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        assert "python -m scripts.comparar_esquemas" in ci

    def test_regla_en_el_plan(self):
        plan = (RAIZ / "docs" / "proximos-pasos" / "PLAN_MAESTRO.md").read_text(encoding="utf-8")
        assert "Toda migración del esquema se hace con Alembic" in plan
        assert "python -m scripts.migraciones" in plan
