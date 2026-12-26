"""
F7 — Respaldos y restauración.

Cubre lo que se puede probar sin Docker:
- los scripts de host (sintaxis, sin usuarios escritos a mano, validación de
  la configuración, retención por nombre, lectura segura del .env);
- `scripts.respaldo` sobre la base de pruebas: el manifiesto lleva la huella
  y el SHA-256 de cada dictamen; la verificación detecta un PDF alterado, un
  dictamen que falta y una verificación pública que no coincide, y tolera los
  problemas que ya existían en el origen; la post-restauración cierra con
  error explícito las tareas abiertas (decisión sobre Redis) sin tocar filas
  ajenas.

La restauración completa en un compose desechable (el "Hecho cuando") la
hace scripts/prueba_restauracion.sh, en CI y en el registro de la fase.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
import yaml
from sqlalchemy import text

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from scripts import respaldo  # noqa: E402

SCRIPTS = ["respaldo.sh", "restore.sh", "prueba_restauracion.sh", "lib_respaldo.sh"]


def _bash(codigo: str, env=None):
    return subprocess.run(
        ["bash", "-c", codigo], cwd=RAIZ, capture_output=True, text=True, env={**os.environ, **(env or {})}, timeout=60
    )


# ───────────────────────────── Scripts del host ─────────────────────────────


class TestScripts:
    @pytest.mark.parametrize("nombre", SCRIPTS)
    def test_sintaxis_bash(self, nombre):
        r = subprocess.run(["bash", "-n", str(RAIZ / "scripts" / nombre)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr

    @pytest.mark.parametrize("nombre", ["respaldo.sh", "restore.sh", "prueba_restauracion.sh"])
    def test_ejecutable(self, nombre):
        assert os.access(RAIZ / "scripts" / nombre, os.X_OK)

    def test_sin_usuario_ni_contenedor_escritos_a_mano(self):
        for nombre in SCRIPTS:
            s = (RAIZ / "scripts" / nombre).read_text(encoding="utf-8")
            assert "bmuser" not in s and "bm_postgres" not in s, nombre
            assert "municipio" not in s.lower(), nombre

    def test_el_script_viejo_ya_no_existe(self):
        assert not (RAIZ / "scripts" / "backup-to-s3.sh").exists()

    def test_carpetas_iguales_en_bash_y_python(self):
        s = (RAIZ / "scripts" / "lib_respaldo.sh").read_text(encoding="utf-8")
        linea = next(x for x in s.splitlines() if x.startswith("CARPETAS=("))
        assert tuple(linea[len("CARPETAS=(") : -1].split()) == respaldo.CARPETAS_RESPALDADAS

    def test_carpetas_respaldadas_son_los_volumenes_del_compose(self):
        compose = yaml.safe_load((RAIZ / "docker-compose.prod.yml").read_text(encoding="utf-8"))
        montajes = {v.split(":")[1]: v.split(":")[0] for v in compose["services"]["api"]["volumes"]}
        assert {montajes[f"/app/{c}"] for c in respaldo.CARPETAS_RESPALDADAS} == {
            "epanet_modelos",
            "epanet_calibrados",
            "epanet_auditoria",
            "reportes_pdf",
        }

    def test_override_del_simulacro_quita_los_puertos(self):
        class Cargador(yaml.SafeLoader):
            pass

        Cargador.add_constructor("!reset", lambda loader, nodo: "RESET")
        override = yaml.load(
            (RAIZ / "scripts" / "compose.prueba-restauracion.yml").read_text(encoding="utf-8"), Loader=Cargador
        )
        prod = yaml.safe_load((RAIZ / "docker-compose.prod.yml").read_text(encoding="utf-8"))
        con_puertos = {s for s, d in prod["services"].items() if d.get("ports") and s != "caddy"}
        assert con_puertos <= set(override["services"])
        assert all(d["ports"] == "RESET" for d in override["services"].values())

    def test_ci_respalda_y_restaura_en_un_entorno_limpio(self):
        ci = (RAIZ / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        assert "scripts/respaldo.sh" in ci and "scripts/prueba_restauracion.sh" in ci


@pytest.mark.skipif(shutil.which("docker") is None, reason="requiere el comando docker")
class TestConfiguracionRespaldo:
    def test_destino_invalido(self):
        r = _bash("scripts/respaldo.sh", {"RESPALDO_DESTINO": "ftp://x", "RESPALDO_SIN_CIFRAR": "1"})
        assert r.returncode != 0 and "RESPALDO_DESTINO" in r.stderr

    @pytest.mark.skipif(shutil.which("age") is None, reason="requiere age")
    def test_exige_cifrado_salvo_que_se_desactive_a_proposito(self):
        r = _bash(
            "scripts/respaldo.sh",
            {"RESPALDO_AGE_DESTINATARIOS": "", "RESPALDO_SIN_CIFRAR": "0", "RESPALDO_AGE_DESTINATARIOS_ARCHIVO": ""},
        )
        assert r.returncode != 0 and "RESPALDO_AGE_DESTINATARIOS" in r.stderr

    def test_restore_rechaza_un_nombre_que_no_es_un_respaldo(self, tmp_path):
        f = tmp_path / "cualquier.tar"
        f.write_bytes(b"x")
        r = _bash(f"scripts/restore.sh --si {f}")
        assert r.returncode != 0 and "nombre de respaldo inesperado" in r.stderr


class TestLibreria:
    def test_fecha_del_nombre(self):
        r = _bash(
            ". scripts/lib_respaldo.sh; epoch_de_nombre /x/aquality_20261123T020304Z.tar.age; "
            "epoch_de_nombre otra_cosa.tar || echo no"
        )
        assert r.stdout.split() == ["1795399384", "no"]

    def test_env_solo_variables_de_respaldo_y_el_entorno_manda(self, tmp_path):
        env_file = tmp_path / ".env"
        marca = tmp_path / "ejecutado"
        env_file.write_text(
            f"POSTGRES_PASSWORD=secreta\nRESPALDO_DESTINO=local:/desde/env\n"
            f"RESPALDO_RETENCION_DIAS='9'\nRESPALDO_X=$(touch {marca})\nAWS_DEFAULT_REGION=eu-west-1\n"
        )
        r = _bash(
            f". scripts/lib_respaldo.sh; cargar_config {env_file}; "
            'echo "$RESPALDO_DESTINO|$RESPALDO_RETENCION_DIAS|${POSTGRES_PASSWORD:-}|$AWS_DEFAULT_REGION"',
            {"RESPALDO_DESTINO": "local:/desde/entorno", "POSTGRES_PASSWORD": ""},
        )
        assert r.stdout.strip() == "local:/desde/entorno|9||eu-west-1"
        assert not marca.exists()  # el .env no se ejecuta como código


# ───────────────────────────── scripts.respaldo sobre la base ─────────────────────────────


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


@pytest.fixture
def dictamen(db, tmp_path):
    """Un dictamen completado con su PDF en disco, como lo deja la auditoría."""
    pdf = tmp_path / "dictamen_run.pdf"
    pdf.write_bytes(b"%PDF-1.4 dictamen F7 " + uuid.uuid4().bytes)
    huella = _sha(uuid.uuid4().bytes)
    pid = db.execute(
        text("""
        INSERT INTO audit_projects (name, type, design_population, file_name, file_sha256,
                                    file_path, source_crs, detected_crs, diagnosis, network_geojson, status)
        VALUES ('F7 respaldo', 'diseno_nuevo', 1000, 'p.inp', repeat('0', 64), '', 'EPSG:9377', TRUE,
                CAST('{}' AS jsonb), CAST('{}' AS jsonb), 'auditado')
        RETURNING id
    """)
    ).scalar()
    run_id = db.execute(
        text("""
        INSERT INTO audit_runs (project_id, status, verdict, fingerprint_sha256, pdf_path, pdf_sha256, completed_at)
        VALUES (:p, 'completado', 'APROBADO', :h, :r, :s, NOW()) RETURNING id
    """),
        {"p": pid, "h": huella, "r": str(pdf), "s": _sha(pdf.read_bytes())},
    ).scalar()
    db.commit()
    yield {"run_id": run_id, "huella": huella, "pdf": pdf, "pdf_sha256": _sha(pdf.read_bytes())}
    db.rollback()
    db.execute(text("DELETE FROM audit_projects WHERE id = :p"), {"p": pid})
    db.commit()


class TestManifiestoYVerificacion:
    def test_manifiesto_lleva_huella_y_sha_del_pdf(self, dictamen):
        m = respaldo.manifiesto()
        d = next(x for x in m["dictamenes"] if x["run_id"] == dictamen["run_id"])
        assert (d["huella_sha256"], d["pdf_sha256"]) == (dictamen["huella"], dictamen["pdf_sha256"])
        assert m["conteos"]["audit_runs"] >= 1
        # F9: la revisión de Alembic; `migraciones` solo en bases de antes de F9
        from scripts.migraciones import revision_head

        assert m["alembic_version"] == revision_head()
        assert isinstance(m["migraciones"], list)
        json.dumps(m, default=str)  # serializable

    def test_restauracion_fiel_verifica(self, dictamen, tmp_path):
        m = respaldo.manifiesto()
        (tmp_path / "app" / "reportes").mkdir(parents=True)
        (tmp_path / "app" / "reportes" / "r.pdf").write_bytes(b"reporte")
        m["archivos"] = {"reportes/r.pdf": _sha(b"reporte")}
        v = respaldo.verificar(m, raiz_app=str(tmp_path / "app"))
        assert v["ok"], v["fallos"]
        assert v["revisados"]["archivos"] == 1 and v["revisados"]["dictamenes"] >= 1

    def test_detecta_pdf_alterado(self, dictamen):
        m = respaldo.manifiesto()
        dictamen["pdf"].write_bytes(b"%PDF alterado")
        v = respaldo.verificar(m)
        assert not v["ok"]
        assert any(f"run {dictamen['run_id']}: SHA-256 distinto" in f for f in v["fallos"])

    def test_detecta_dictamen_que_falta_en_la_base(self, dictamen, db):
        m = respaldo.manifiesto()
        db.execute(text("DELETE FROM audit_runs WHERE id = :r"), {"r": dictamen["run_id"]})
        db.commit()
        v = respaldo.verificar(m)
        assert any(f"run {dictamen['run_id']}: no está en la base restaurada" in f for f in v["fallos"])
        assert any(f.startswith("tabla audit_runs") for f in v["fallos"])

    def test_detecta_archivo_que_falta(self, tmp_path):
        m = respaldo.manifiesto()
        m["archivos"] = {"epanet/modelos/x/red_activa.inp": _sha(b"x")}
        v = respaldo.verificar(m, raiz_app=str(tmp_path))
        assert "archivo epanet/modelos/x/red_activa.inp: falta" in v["fallos"]

    def test_problema_que_ya_estaba_en_el_origen_no_es_un_fallo(self, dictamen):
        dictamen["pdf"].unlink()
        m = respaldo.manifiesto()
        assert any(f"run {dictamen['run_id']}: falta" in p for p in m["problemas_origen"])
        assert respaldo.verificar(m)["ok"]

    def test_verificacion_publica(self, dictamen, client, monkeypatch):
        def publica(url_api, huella):
            r = client.get(f"/api/v1/auditoria/verificar/{huella}")
            return {"status": r.status_code, **(r.json() if r.status_code == 200 else {})}

        monkeypatch.setattr(respaldo, "_verificar_publica", publica)
        m = respaldo.manifiesto()
        m["dictamenes"] = [d for d in m["dictamenes"] if d["run_id"] == dictamen["run_id"]]
        assert respaldo.verificar(m, url_api="http://api")["revisados"]["verificacion_publica"] == 1
        assert respaldo.verificar(m, url_api="http://api")["ok"]

        m["dictamenes"][0]["pdf_sha256"] = "0" * 64
        v = respaldo.verificar(m, url_api="http://api")
        assert any("verificación pública" in f for f in v["fallos"])


class TestPostRestauracion:
    """Redis no se respalda: lo que el respaldo dejó en cola se cierra con error explícito."""

    def test_cierra_las_tareas_abiertas_con_motivo_y_no_toca_ajenas(self, db):
        from core import tracked_task

        mia, ajena = f"f07-{uuid.uuid4()}", f"f07-ajena-{uuid.uuid4()}"
        mid = db.execute(text("SELECT id FROM networks WHERE code='cerete'")).scalar()
        cal = db.execute(
            text("""
            INSERT INTO calibrations (network_id, period_month, period_year, status, task_id)
            VALUES (:m, 3, 2026, 'ejecutando', :t) RETURNING id
        """),
            {"m": mid, "t": mia},
        ).scalar()
        tracked_task.register(db, mia, "api.tasks.calibration.run_calibration_pipeline", "calibracion", cal, mid)
        tracked_task.register(db, ajena, "api.tasks.calibration.run_calibration_pipeline", "calibracion", 0, mid)
        db.commit()
        try:
            conteo = respaldo.post_restauracion("aquality_20261123T020000Z", ids=[mia])
            assert conteo["tareas_async"] == 1
            db.rollback()
            fila = db.execute(
                text("SELECT status AS estado, error FROM async_tasks WHERE id=:t"), {"t": mia}
            ).fetchone()
            assert fila[0] == "FAILED"
            assert "aquality_20261123T020000Z" in fila[1] and "vuelva a lanzarla" in fila[1]
            assert (
                db.execute(text("SELECT status AS estado FROM calibrations WHERE id=:c"), {"c": cal}).scalar()
                == "error"
            )
            assert (
                db.execute(text("SELECT status AS estado FROM async_tasks WHERE id=:t"), {"t": ajena}).scalar()
                == "PENDIENTE"
            )
            reg = db.execute(
                text("""
                SELECT detail AS detalle FROM access_logs
                 WHERE action = 'restauracion_respaldo' AND resource = 'aquality_20261123T020000Z'
                 ORDER BY id DESC LIMIT 1
            """)
            ).scalar()
            assert reg["cerradas"]["tareas_async"] == 1
        finally:
            db.rollback()
            db.execute(text("DELETE FROM async_tasks WHERE id IN (:a, :b)"), {"a": mia, "b": ajena})
            db.execute(text("DELETE FROM calibrations WHERE id = :c"), {"c": cal})
            db.execute(
                text(
                    "DELETE FROM access_logs WHERE action = 'restauracion_respaldo' "
                    "AND resource = 'aquality_20261123T020000Z'"
                )
            )
            db.commit()


# ─── F11: almacén de objetos y secuencias ────────────────────────────────────


class TestAlmacenEnElRespaldo:
    def _con_almacen(self, monkeypatch, raiz):
        monkeypatch.setenv("ALMACEN_TIPO", "local")
        monkeypatch.setenv("ALMACEN_DIR", str(raiz))

    def test_exportar_e_importar_conserva_sha_y_bloqueo(self, monkeypatch, tmp_path):
        import io

        from api.services.almacen import almacen

        self._con_almacen(monkeypatch, tmp_path / "origen")
        a = almacen()
        a.guardar("auditoria/firmados/d.pdf", b"%PDF firmado", inmutable=True)
        a.guardar("reportes/r.pdf", b"%PDF reporte")
        buf = io.BytesIO()
        indice = respaldo.exportar_almacen(buf)
        assert indice["auditoria/firmados/d.pdf"]["inmutable"] is True
        assert indice["reportes/r.pdf"] == {"sha256": _sha(b"%PDF reporte"), "inmutable": False, "tamano": 12}

        self._con_almacen(monkeypatch, tmp_path / "destino")
        buf.seek(0)
        assert respaldo.importar_almacen(buf) == {"subidos": 2, "iguales": 0, "conflictos": 0}
        b = almacen()
        assert b.leer("auditoria/firmados/d.pdf") == b"%PDF firmado" and b.es_inmutable("auditoria/firmados/d.pdf")
        assert not b.es_inmutable("reportes/r.pdf")
        # Repetir la importación no cambia nada (un objeto bloqueado igual no se toca)
        buf.seek(0)
        assert respaldo.importar_almacen(buf)["iguales"] == 2

        m = {"objetos": indice}
        assert respaldo.verificar(m)["revisados"]["objetos"] == 2
        b.borrar("reportes/r.pdf")
        fallos = respaldo.verificar(m)["fallos"]
        assert "objeto reportes/r.pdf: falta" in fallos

    def test_objeto_bloqueado_con_otro_contenido_es_conflicto(self, monkeypatch, tmp_path):
        import io

        from api.services.almacen import almacen

        self._con_almacen(monkeypatch, tmp_path / "origen")
        almacen().guardar("auditoria/firmados/d.pdf", b"v1", inmutable=True)
        buf = io.BytesIO()
        respaldo.exportar_almacen(buf)
        self._con_almacen(monkeypatch, tmp_path / "destino")
        almacen().guardar("auditoria/firmados/d.pdf", b"v2", inmutable=True)
        buf.seek(0)
        assert respaldo.importar_almacen(buf)["conflictos"] == 1
        assert almacen().leer("auditoria/firmados/d.pdf") == b"v2"


class TestRestauradoDesde:
    def test_secuencias_avanzan_por_encima_de_la_base_reemplazada(self, db):
        db.execute(text("CREATE SEQUENCE IF NOT EXISTS public.f11_prueba_seq"))
        db.execute(text("SELECT setval('public.f11_prueba_seq', 10)"))
        db.commit()
        try:
            antes = respaldo.secuencias()
            assert antes["secuencias"]["public.f11_prueba_seq"] == 10
            assert "audit_runs" in antes["ultimo_id"]
            # La restauración devuelve la secuencia a un valor anterior…
            db.execute(text("SELECT setval('public.f11_prueba_seq', 3)"))
            db.commit()
            from api.core.database import engine

            with engine.begin() as conn:
                avanzadas = respaldo.avanzar_secuencias(conn, antes)
            # …y se avanza: el próximo número no repite ninguno ya entregado
            assert avanzadas.get("public.f11_prueba_seq") == 10
            assert db.execute(text("SELECT nextval('public.f11_prueba_seq')")).scalar() == 11
            db.commit()
        finally:
            db.rollback()
            db.execute(text("DROP SEQUENCE IF EXISTS public.f11_prueba_seq"))
            db.commit()

    def test_post_restauracion_registra_restaurado_desde(self, db):
        nombre = "aquality_20261201T030000Z"
        try:
            conteo = respaldo.post_restauracion(
                nombre,
                ids=[],
                antes={"secuencias": {}, "ultimo_id": {"auditoria_corridas": 77, "reportes_generados": 12}},
            )
            assert conteo["secuencias_avanzadas"] == 0
            db.rollback()
            det = db.execute(
                text("""
                SELECT detail AS detalle FROM access_logs WHERE action = 'restaurado_desde' AND resource = :r
                 ORDER BY id DESC LIMIT 1
            """),
                {"r": nombre},
            ).scalar()
            assert det["ultimo_id_antes"] == {"auditoria_corridas": 77, "reportes_generados": 12}
            assert det["fecha_respaldo"].startswith("2026-12-01T03:00:00")
        finally:
            db.rollback()
            db.execute(
                text(
                    "DELETE FROM access_logs WHERE resource = :r "
                    "AND action IN ('restaurado_desde', 'restauracion_respaldo')"
                ),
                {"r": nombre},
            )
            db.commit()


class TestRevisarAlmacenF27b:
    """F27b: `revisar-almacen` dice qué hay en el almacén y qué promete la base, sin cambiar nada."""

    def test_cuenta_por_prefijo_y_comprueba_los_modelos(self, almacen_aislado, tmp_path, monkeypatch):
        from api.core import rls
        from api.core.database import engine
        from api.services import almacen as almacen_mod

        with engine.connect() as conn:
            v = conn.execute(text("SELECT object_key AS clave_objeto FROM model_versions ORDER BY id LIMIT 1")).first()
        if v is None:
            pytest.skip("La base de prueba no tiene versiones de modelo")
        almacen_mod.almacen().guardar("reportes/x.pdf", b"%PDF reporte")
        r = respaldo.revisar_almacen()
        assert r["por_prefijo"]["reportes"] == {"objetos": 1, "bytes": 12, "bloqueados": 0}
        # Anteriores a F13 bajo modelos/; desde F13 bajo org/<id>/modelos/
        pre_modelos = str(v.clave_objeto).rsplit("/", 1)[0]
        assert pre_modelos in ("modelos", f"org/{rls.initial_organization()}/modelos")
        assert r["por_prefijo"][pre_modelos]["bloqueados"] == r["por_prefijo"][pre_modelos]["objetos"] >= 1
        assert not any(v.clave_objeto in p for p in r["problemas"])  # las versiones están y con su SHA-256

        # Un almacén vacío (otro bucket, una restauración incompleta): faltan los modelos y lo dice
        monkeypatch.setenv("ALMACEN_DIR", str(tmp_path / "vacio"))
        almacen_mod.reiniciar()
        vacio = respaldo.revisar_almacen()
        assert vacio["objetos"] == 0 and not vacio["ok"]
        assert any(f"falta {v.clave_objeto}" in p for p in vacio["problemas"])
        assert respaldo.main(["revisar-almacen"]) == 1
