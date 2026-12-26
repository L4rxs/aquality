"""
F7 — Backups and restore.

Covers what can be tested without Docker:
- the host scripts (syntax, no users written by hand, validation of the configuration,
  retention by name, safe reading of the .env);
- `scripts.backup` on the test database: the manifest carries the hash and the SHA-256 of each
  audit opinion; the check detects an altered PDF, a missing audit opinion and a public
  verification that does not match, and tolerates the problems that already existed at the
  source; the post-restore closes with an explicit error the open tasks (decision on Redis)
  without touching other rows.

The full restore in a disposable compose (the "Hecho cuando") is done by
scripts/prueba_restauracion.sh, in CI and in the record of the phase.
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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from api.services.storage_migration import MARKER_KEY  # noqa: E402
from scripts import backup  # noqa: E402

SCRIPTS = ["respaldo.sh", "restore.sh", "prueba_restauracion.sh", "lib_respaldo.sh"]


def _bash(code: str, env=None):
    return subprocess.run(
        ["bash", "-c", code], cwd=ROOT, capture_output=True, text=True, env={**os.environ, **(env or {})}, timeout=60
    )


# ───────────────────────────── Host scripts ─────────────────────────────────


class TestScripts:
    @pytest.mark.parametrize("name", SCRIPTS)
    def test_bash_syntax(self, name):
        r = subprocess.run(["bash", "-n", str(ROOT / "scripts" / name)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr

    @pytest.mark.parametrize("name", ["respaldo.sh", "restore.sh", "prueba_restauracion.sh"])
    def test_executable(self, name):
        assert os.access(ROOT / "scripts" / name, os.X_OK)

    def test_no_hardcoded_user_or_container(self):
        for name in SCRIPTS:
            s = (ROOT / "scripts" / name).read_text(encoding="utf-8")
            assert "bmuser" not in s and "bm_postgres" not in s, name
            assert "municipio" not in s.lower(), name

    def test_the_old_script_no_longer_exists(self):
        assert not (ROOT / "scripts" / "backup-to-s3.sh").exists()

    def test_same_folders_in_bash_and_python(self):
        s = (ROOT / "scripts" / "lib_respaldo.sh").read_text(encoding="utf-8")
        line = next(x for x in s.splitlines() if x.startswith("CARPETAS=("))
        assert tuple(line[len("CARPETAS=(") : -1].split()) == backup.BACKED_UP_FOLDERS

    def test_backed_up_folders_are_the_compose_volumes(self):
        compose = yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))
        mounts = {v.split(":")[1]: v.split(":")[0] for v in compose["services"]["api"]["volumes"]}
        assert {mounts[f"/app/{c}"] for c in backup.BACKED_UP_FOLDERS} == {
            "epanet_modelos",
            "epanet_calibrados",
            "epanet_auditoria",
            "reportes_pdf",
        }

    def test_drill_override_removes_the_ports(self):
        class Loader(yaml.SafeLoader):
            pass

        Loader.add_constructor("!reset", lambda loader, node: "RESET")
        override = yaml.load(
            (ROOT / "scripts" / "compose.prueba-restauracion.yml").read_text(encoding="utf-8"), Loader=Loader
        )
        prod = yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))
        with_ports = {s for s, d in prod["services"].items() if d.get("ports") and s != "caddy"}
        assert with_ports <= set(override["services"])
        assert all(d["ports"] == "RESET" for d in override["services"].values())

    def test_ci_backs_up_and_restores_in_a_clean_environment(self):
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        assert "scripts/respaldo.sh" in ci and "scripts/prueba_restauracion.sh" in ci


@pytest.mark.skipif(shutil.which("docker") is None, reason="requiere el comando docker")
class TestBackupConfiguration:
    def test_invalid_destination(self):
        r = _bash("scripts/respaldo.sh", {"RESPALDO_DESTINO": "ftp://x", "RESPALDO_SIN_CIFRAR": "1"})
        assert r.returncode != 0 and "RESPALDO_DESTINO" in r.stderr

    @pytest.mark.skipif(shutil.which("age") is None, reason="requiere age")
    def test_requires_encryption_unless_disabled_on_purpose(self):
        r = _bash(
            "scripts/respaldo.sh",
            {"RESPALDO_AGE_DESTINATARIOS": "", "RESPALDO_SIN_CIFRAR": "0", "RESPALDO_AGE_DESTINATARIOS_ARCHIVO": ""},
        )
        assert r.returncode != 0 and "RESPALDO_AGE_DESTINATARIOS" in r.stderr

    def test_restore_rejects_a_name_that_is_not_a_backup(self, tmp_path):
        f = tmp_path / "cualquier.tar"
        f.write_bytes(b"x")
        r = _bash(f"scripts/restore.sh --si {f}")
        assert r.returncode != 0 and "nombre de respaldo inesperado" in r.stderr


class TestLibrary:
    def test_date_from_the_name(self):
        r = _bash(
            ". scripts/lib_respaldo.sh; epoch_de_nombre /x/aquality_20261123T020304Z.tar.age; "
            "epoch_de_nombre otra_cosa.tar || echo no"
        )
        assert r.stdout.split() == ["1795399384", "no"]

    def test_env_only_backup_variables_and_the_environment_wins(self, tmp_path):
        env_file = tmp_path / ".env"
        mark = tmp_path / "ejecutado"
        env_file.write_text(
            f"POSTGRES_PASSWORD=secreta\nRESPALDO_DESTINO=local:/desde/env\n"
            f"RESPALDO_RETENCION_DIAS='9'\nRESPALDO_X=$(touch {mark})\nAWS_DEFAULT_REGION=eu-west-1\n"
        )
        r = _bash(
            f". scripts/lib_respaldo.sh; cargar_config {env_file}; "
            'echo "$RESPALDO_DESTINO|$RESPALDO_RETENCION_DIAS|${POSTGRES_PASSWORD:-}|$AWS_DEFAULT_REGION"',
            {"RESPALDO_DESTINO": "local:/desde/entorno", "POSTGRES_PASSWORD": ""},
        )
        assert r.stdout.strip() == "local:/desde/entorno|9||eu-west-1"
        assert not mark.exists()  # the .env is not executed as code


# ───────────────────────────── scripts.backup on the database ───────────────────────────


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


@pytest.fixture
def opinion(db, tmp_path):
    """A completed audit opinion with its PDF on disk, as the audit leaves it."""
    pdf = tmp_path / "dictamen_run.pdf"
    pdf.write_bytes(b"%PDF-1.4 dictamen F7 " + uuid.uuid4().bytes)
    fingerprint = _sha(uuid.uuid4().bytes)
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
        {"p": pid, "h": fingerprint, "r": str(pdf), "s": _sha(pdf.read_bytes())},
    ).scalar()
    db.commit()
    yield {"run_id": run_id, "fingerprint": fingerprint, "pdf": pdf, "pdf_sha256": _sha(pdf.read_bytes())}
    db.rollback()
    db.execute(text("DELETE FROM audit_projects WHERE id = :p"), {"p": pid})
    db.commit()


class TestManifestAndVerification:
    def test_manifest_carries_fingerprint_and_pdf_sha(self, opinion):
        m = backup.build_manifest()
        d = next(x for x in m["dictamenes"] if x["run_id"] == opinion["run_id"])
        assert (d["huella_sha256"], d["pdf_sha256"]) == (opinion["fingerprint"], opinion["pdf_sha256"])
        assert m["conteos"]["audit_runs"] >= 1
        # F9: the Alembic revision; `migraciones` only in databases from before F9
        from scripts.migrations import revision_head

        assert m["alembic_version"] == revision_head()
        assert isinstance(m["migraciones"], list)
        json.dumps(m, default=str)  # serializable

    def test_faithful_restore_verifies(self, opinion, tmp_path):
        m = backup.build_manifest()
        (tmp_path / "app" / "reportes").mkdir(parents=True)
        (tmp_path / "app" / "reportes" / "r.pdf").write_bytes(b"reporte")
        m["archivos"] = {"reportes/r.pdf": _sha(b"reporte")}
        v = backup.verify(m, app_root=str(tmp_path / "app"))
        assert v["ok"], v["fallos"]
        assert v["revisados"]["archivos"] == 1 and v["revisados"]["dictamenes"] >= 1

    def test_the_working_mark_of_init_is_not_a_failure_but_other_objects_are(self):
        """`init` rewrites its mark after a document is signed: every such backup was reported as a failed restore."""
        m = backup.build_manifest()
        a = backup.storage()
        a.save(MARKER_KEY, b"{}", content_type="application/json")
        a.save("reportes/e0i4.txt", b"new", content_type="text/plain")
        m["objetos"] = {
            MARKER_KEY: {"sha256": _sha(b"previous mark"), "inmutable": False},
            "reportes/e0i4.txt": {"sha256": _sha(b"old"), "inmutable": False},
        }
        assert [f for f in backup.verify(m)["fallos"] if f.startswith("objeto")] == [
            "objeto reportes/e0i4.txt: SHA-256 distinto"
        ]
        a.delete(MARKER_KEY)
        a.delete("reportes/e0i4.txt")

    def test_detects_an_altered_pdf(self, opinion):
        m = backup.build_manifest()
        opinion["pdf"].write_bytes(b"%PDF alterado")
        v = backup.verify(m)
        assert not v["ok"]
        assert any(f"run {opinion['run_id']}: SHA-256 distinto" in f for f in v["fallos"])

    def test_detects_an_opinion_missing_from_the_database(self, opinion, db):
        m = backup.build_manifest()
        db.execute(text("DELETE FROM audit_runs WHERE id = :r"), {"r": opinion["run_id"]})
        db.commit()
        v = backup.verify(m)
        assert any(f"run {opinion['run_id']}: no está en la base restaurada" in f for f in v["fallos"])
        assert any(f.startswith("tabla audit_runs") for f in v["fallos"])

    def test_detects_a_missing_file(self, tmp_path):
        m = backup.build_manifest()
        m["archivos"] = {"epanet/modelos/x/red_activa.inp": _sha(b"x")}
        v = backup.verify(m, app_root=str(tmp_path))
        assert "archivo epanet/modelos/x/red_activa.inp: falta" in v["fallos"]

    def test_problem_already_in_the_source_is_not_a_failure(self, opinion):
        opinion["pdf"].unlink()
        m = backup.build_manifest()
        assert any(f"run {opinion['run_id']}: falta" in p for p in m["problemas_origen"])
        assert backup.verify(m)["ok"]

    def test_public_verification(self, opinion, client, monkeypatch):
        def public(url_api, fingerprint):
            r = client.get(f"/api/v1/audits/verify/{fingerprint}")
            return {"status": r.status_code, **(r.json() if r.status_code == 200 else {})}

        monkeypatch.setattr(backup, "_verify_public", public)
        m = backup.build_manifest()
        m["dictamenes"] = [d for d in m["dictamenes"] if d["run_id"] == opinion["run_id"]]
        assert backup.verify(m, url_api="http://api")["revisados"]["verificacion_publica"] == 1
        assert backup.verify(m, url_api="http://api")["ok"]

        m["dictamenes"][0]["pdf_sha256"] = "0" * 64
        v = backup.verify(m, url_api="http://api")
        assert any("verificación pública" in f for f in v["fallos"])


class TestAfterRestore:
    """Redis is not backed up: what the backup left queued is closed with an explicit error."""

    def test_closes_the_open_tasks_with_a_reason_and_leaves_others_alone(self, db):
        from core import tracked_task

        my_row, foreign_row = f"f07-{uuid.uuid4()}", f"f07-ajena-{uuid.uuid4()}"
        mid = db.execute(text("SELECT id FROM networks WHERE code='cerete'")).scalar()
        cal = db.execute(
            text("""
            INSERT INTO calibrations (network_id, period_month, period_year, status, task_id)
            VALUES (:m, 3, 2026, 'ejecutando', :t) RETURNING id
        """),
            {"m": mid, "t": my_row},
        ).scalar()
        tracked_task.register(db, my_row, "api.tasks.calibration.run_calibration_pipeline", "calibracion", cal, mid)
        tracked_task.register(db, foreign_row, "api.tasks.calibration.run_calibration_pipeline", "calibracion", 0, mid)
        db.commit()
        try:
            count_value = backup.after_restore("aquality_20261123T020000Z", ids=[my_row])
            assert count_value["tareas_async"] == 1
            db.rollback()
            row = db.execute(text("SELECT status, error FROM async_tasks WHERE id=:t"), {"t": my_row}).fetchone()
            assert row[0] == "FAILED"
            assert "aquality_20261123T020000Z" in row[1] and "vuelva a lanzarla" in row[1]
            assert db.execute(text("SELECT status FROM calibrations WHERE id=:c"), {"c": cal}).scalar() == "error"
            assert (
                db.execute(text("SELECT status FROM async_tasks WHERE id=:t"), {"t": foreign_row}).scalar()
                == "PENDIENTE"
            )
            reg = db.execute(
                text("""
                SELECT detail FROM access_logs
                 WHERE action = 'restauracion_respaldo' AND resource = 'aquality_20261123T020000Z'
                 ORDER BY id DESC LIMIT 1
            """)
            ).scalar()
            assert reg["cerradas"]["tareas_async"] == 1
        finally:
            db.rollback()
            db.execute(text("DELETE FROM async_tasks WHERE id IN (:a, :b)"), {"a": my_row, "b": foreign_row})
            db.execute(text("DELETE FROM calibrations WHERE id = :c"), {"c": cal})
            db.execute(
                text(
                    "DELETE FROM access_logs WHERE action = 'restauracion_respaldo' "
                    "AND resource = 'aquality_20261123T020000Z'"
                )
            )
            db.commit()


# ─── F11: object storage and sequences ───────────────────────────────────────


class TestStorageInTheBackup:
    def _with_storage(self, monkeypatch, root):
        monkeypatch.setenv("ALMACEN_TIPO", "local")
        monkeypatch.setenv("ALMACEN_DIR", str(root))

    def test_export_and_import_keep_sha_and_lock(self, monkeypatch, tmp_path):
        import io

        from api.services.storage import storage

        self._with_storage(monkeypatch, tmp_path / "origen")
        a = storage()
        a.save("auditoria/firmados/d.pdf", b"%PDF firmado", immutable=True)
        a.save("reportes/r.pdf", b"%PDF reporte")
        buf = io.BytesIO()
        index = backup.export_storage(buf)
        assert index["auditoria/firmados/d.pdf"]["inmutable"] is True
        assert index["reportes/r.pdf"] == {"sha256": _sha(b"%PDF reporte"), "inmutable": False, "tamano": 12}

        self._with_storage(monkeypatch, tmp_path / "destino")
        buf.seek(0)
        assert backup.import_storage(buf) == {"subidos": 2, "iguales": 0, "conflictos": 0}
        b = storage()
        assert b.read("auditoria/firmados/d.pdf") == b"%PDF firmado" and b.is_immutable("auditoria/firmados/d.pdf")
        assert not b.is_immutable("reportes/r.pdf")
        # Repeating the import changes nothing (an equal locked object is not touched)
        buf.seek(0)
        assert backup.import_storage(buf)["iguales"] == 2

        m = {"objetos": index}
        assert backup.verify(m)["revisados"]["objetos"] == 2
        b.delete("reportes/r.pdf")
        failures = backup.verify(m)["fallos"]
        assert "objeto reportes/r.pdf: falta" in failures

    def test_locked_object_with_other_content_is_a_conflict(self, monkeypatch, tmp_path):
        import io

        from api.services.storage import storage

        self._with_storage(monkeypatch, tmp_path / "origen")
        storage().save("auditoria/firmados/d.pdf", b"v1", immutable=True)
        buf = io.BytesIO()
        backup.export_storage(buf)
        self._with_storage(monkeypatch, tmp_path / "destino")
        storage().save("auditoria/firmados/d.pdf", b"v2", immutable=True)
        buf.seek(0)
        assert backup.import_storage(buf)["conflictos"] == 1
        assert storage().read("auditoria/firmados/d.pdf") == b"v2"


class TestRestoredFrom:
    def test_sequences_advance_past_the_replaced_database(self, db):
        db.execute(text("CREATE SEQUENCE IF NOT EXISTS public.f11_prueba_seq"))
        db.execute(text("SELECT setval('public.f11_prueba_seq', 10)"))
        db.commit()
        try:
            before = backup.sequences()
            assert before["secuencias"]["public.f11_prueba_seq"] == 10
            assert "audit_runs" in before["ultimo_id"]
            # The restore takes the sequence back to an earlier value…
            db.execute(text("SELECT setval('public.f11_prueba_seq', 3)"))
            db.commit()
            from api.core.database import engine

            with engine.begin() as conn:
                advanced_items = backup.advance_sequences(conn, before)
            # …and it is moved forward: the next number repeats none already delivered
            assert advanced_items.get("public.f11_prueba_seq") == 10
            assert db.execute(text("SELECT nextval('public.f11_prueba_seq')")).scalar() == 11
            db.commit()
        finally:
            db.rollback()
            db.execute(text("DROP SEQUENCE IF EXISTS public.f11_prueba_seq"))
            db.commit()

    def test_after_restore_records_restored_from(self, db):
        name = "aquality_20261201T030000Z"
        try:
            count_value = backup.after_restore(
                name,
                ids=[],
                before={"secuencias": {}, "ultimo_id": {"auditoria_corridas": 77, "reportes_generados": 12}},
            )
            assert count_value["secuencias_avanzadas"] == 0
            db.rollback()
            det = db.execute(
                text("""
                SELECT detail FROM access_logs WHERE action = 'restaurado_desde' AND resource = :r
                 ORDER BY id DESC LIMIT 1
            """),
                {"r": name},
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
                {"r": name},
            )
            db.commit()


class TestReviewStorageF27b:
    """F27b: `revisar-almacen` says what is in the storage and what the database promises, changing nothing."""

    def test_counts_by_prefix_and_checks_the_models(self, isolated_storage, tmp_path, monkeypatch):
        from api.core import rls
        from api.core.database import engine
        from api.services import storage as storage_mod

        with engine.connect() as conn:
            v = conn.execute(text("SELECT object_key FROM model_versions ORDER BY id LIMIT 1")).first()
        if v is None:
            pytest.skip("La base de prueba no tiene versiones de modelo")
        storage_mod.storage().save("reportes/x.pdf", b"%PDF reporte")
        r = backup.review_storage()
        assert r["por_prefijo"]["reportes"] == {"objetos": 1, "bytes": 12, "bloqueados": 0}
        # From before F13 under modelos/; since F13 under org/<id>/modelos/
        pre_models = str(v.object_key).rsplit("/", 1)[0]
        assert pre_models in ("modelos", f"org/{rls.initial_organization()}/modelos")
        assert r["por_prefijo"][pre_models]["bloqueados"] == r["por_prefijo"][pre_models]["objetos"] >= 1
        assert not any(v.object_key in p for p in r["problemas"])  # the versions are there and with their SHA-256

        # An empty storage (another bucket, an incomplete restore): the models are missing and it says so
        monkeypatch.setenv("ALMACEN_DIR", str(tmp_path / "vacio"))
        storage_mod.reset()
        is_empty = backup.review_storage()
        assert is_empty["objetos"] == 0 and not is_empty["ok"]
        assert any(f"falta {v.object_key}" in p for p in is_empty["problemas"])
        assert backup.main(["revisar-almacen"]) == 1
