# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F11: model repository (``ModelStore``) and local object storage.

- The promotion is atomic: two concurrent promotions from the same base do not both win (the second one
  waits for the lock of the network row and fails with ``PromotionConflict``); the pointer changes or it
  does not.
- The version history is not modified (trigger).
- The active model of each network, adopted from its ``red_activa.inp``, has the same SHA-256 as the file
  (the migration does not change the hash).
- ``LocalStorage``: an immutable object is neither replaced nor deleted.
- The data migration adopts the models of an F27 installation and uploads the volumes; the signed PDFs
  end up locked in the storage.
- Non-sequential visible identifiers (``AUD-…``, ``REP-…``).
"""

from __future__ import annotations

import contextlib
import hashlib
import re
import threading
import time
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.core import rls
from api.core.database import SessionLocal, engine
from api.services import documents, storage_migration
from api.services.model_versions import ModelStore, PromotionConflict, legacy_path, model_key
from api.services.storage import ImmutableObject, ObjectNotFound, StorageError, storage, validate_key
from api.services.storage.local import LocalStorage
from api.tasks.active_model import active_path

ROOT = Path(__file__).resolve().parents[1]
NETWORK = "cerete"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _variant(base: bytes, mark: str) -> bytes:
    """Different content with the same model (an EPANET comment at the end)."""
    return base + f"\n; prueba F11 {mark}\n".encode()


class TestAtomicPromotion:
    def test_two_concurrent_promotions_from_the_same_base_only_one_wins(self, isolated_storage):
        with SessionLocal() as s:
            base = ModelStore(s).active_version(NETWORK)
            assert base is not None
            content = ModelStore(s).read(base.sha256)

        results: dict[str, object] = {}
        first_locking = threading.Event()
        release_first = threading.Event()

        def first() -> None:
            with SessionLocal() as s:
                v = ModelStore(s).promote(
                    NETWORK, _variant(content, "A"), source="reemplazo", expected_parent=base.sha256
                )
                first_locking.set()
                release_first.wait(10)
                s.commit()
                results["A"] = v

        def second() -> None:
            with SessionLocal() as s:
                try:
                    results["B"] = ModelStore(s).promote(
                        NETWORK, _variant(content, "B"), source="reemplazo", expected_parent=base.sha256
                    )
                    s.commit()
                except PromotionConflict as exc:
                    s.rollback()
                    results["B"] = exc

        ha = threading.Thread(target=first)
        ha.start()
        assert first_locking.wait(10)
        hb = threading.Thread(target=second)
        hb.start()
        time.sleep(0.7)
        # The second one waits for the lock of the network row: it has not finished
        assert hb.is_alive() and "B" not in results
        release_first.set()
        ha.join(15)
        hb.join(15)

        assert isinstance(results["B"], PromotionConflict)
        assert results["B"].status == 409
        winner = results["A"]
        with SessionLocal() as s:
            is_active = ModelStore(s).active_version(NETWORK)
            assert is_active is not None and is_active.id == winner.id
            assert is_active.parent_id == base.id
            assert is_active.sha256 == _sha(_variant(content, "A"))
            # The loser left no version
            assert all(v.sha256 != _sha(_variant(content, "B")) for v in ModelStore(s).versions(NETWORK))

    def test_different_expected_parent_does_not_move_the_pointer(self, isolated_storage):
        with SessionLocal() as s:
            store = ModelStore(s)
            before = store.active_version(NETWORK)
            assert before is not None
            with pytest.raises(PromotionConflict):
                store.promote(NETWORK, b"[JUNCTIONS]\n", source="reemplazo", expected_parent="0" * 64)
            s.rollback()
            with pytest.raises(PromotionConflict):
                store.promote(NETWORK, b"[JUNCTIONS]\n", source="importacion", expected_parent=None)
            s.rollback()
            assert store.active_version(NETWORK).id == before.id  # type: ignore[union-attr]

    def test_unconfirmed_changes_nothing(self, isolated_storage):
        with SessionLocal() as s:
            before = ModelStore(s).active_version(NETWORK)
            content = ModelStore(s).read(before.sha256)  # type: ignore[union-attr]
            ModelStore(s).promote(NETWORK, _variant(content, "rollback"), source="reemplazo")
            s.rollback()
        with SessionLocal() as s:
            assert ModelStore(s).active_version(NETWORK).id == before.id  # type: ignore[union-attr]

    def test_content_addressed_and_history(self, isolated_storage):
        with SessionLocal() as s:
            store = ModelStore(s)
            base = store.active_version(NETWORK)
            content = _variant(store.read(base.sha256), "historial")  # type: ignore[union-attr]
            v1 = store.promote(NETWORK, content, source="reemplazo", metrics={"rmse": 0.5})
            v2 = store.promote(NETWORK, content, source="reemplazo")
            s.commit()
            # F13: the object goes under the prefix of the network's organization
            assert v1.object_key == v2.object_key == model_key(_sha(content), rls.initial_organization())
            assert v2.parent_id == v1.id and v1.parent_id == base.id  # type: ignore[union-attr]
            # The version number counts inside the network; the id is global
            assert (v1.number, v2.number) == (base.number + 1, base.number + 2)  # type: ignore[union-attr]
            assert [v.id for v in store.versions(NETWORK)][:2] == [v2.id, v1.id]
            assert store.version(v1.id).metrics == {"rmse": 0.5}  # type: ignore[union-attr]
            # The model object is immutable in the storage
            assert storage().is_immutable(v1.object_key)
            with pytest.raises(ImmutableObject):
                storage().save(v1.object_key, b"otro")
            # The local file for WNTR has the content of the active version
            assert active_path(NETWORK).read_bytes() == content

    def test_history_is_not_modified(self, db):
        vid = db.execute(text("SELECT id FROM model_versions ORDER BY id LIMIT 1")).scalar()
        assert vid is not None
        with pytest.raises(DBAPIError, match="modelo_version_inmutable"):
            db.execute(text("UPDATE model_versions SET sha256 = repeat('0', 64) WHERE id = :i"), {"i": vid})
        db.rollback()
        with pytest.raises(DBAPIError, match="modelo_version_inmutable"):
            db.execute(text("UPDATE model_versions SET origin = 'reemplazo' WHERE id = :i"), {"i": vid})
        db.rollback()
        with pytest.raises(DBAPIError, match="modelo_version_inmutable"):
            db.execute(text("UPDATE model_versions SET number = number + 100 WHERE id = :i"), {"i": vid})
        db.rollback()


class TestUnchangedHash:
    def test_active_version_has_the_same_sha_as_red_activa_inp(self, db):
        """The adoption does not change the model: same content, same SHA-256."""
        networks = [p.parent.name for p in (ROOT / "epanet" / "modelos").glob("*/red_activa.inp")]
        assert networks
        checked = 0
        for code in networks:
            exists = db.execute(text("SELECT 1 FROM networks WHERE code = :c"), {"c": code}).first()
            if not exists:
                continue
            path = active_path(code)
            version = ModelStore(db).active_version(code)
            assert version is not None, code
            legacy = legacy_path(code).read_bytes()
            if version.source in ("migracion", "calibracion") and version.parent_id is None:
                assert version.sha256 == _sha(legacy), code
                assert version.number == 1, code
            assert _sha(path.read_bytes()) == version.sha256
            checked += 1
        assert checked > 0


class TestLocalStorage:
    def test_immutable_is_neither_replaced_nor_deleted(self, tmp_path):
        a = LocalStorage(tmp_path / "obj")
        a.save("auditoria/firmados/x.pdf", b"%PDF-1", immutable=True)
        assert a.is_immutable("auditoria/firmados/x.pdf")
        a.save("auditoria/firmados/x.pdf", b"%PDF-1", immutable=True)  # mismo contenido: idempotente
        with pytest.raises(ImmutableObject):
            a.save("auditoria/firmados/x.pdf", b"%PDF-2")
        with pytest.raises(ImmutableObject):
            a.delete("auditoria/firmados/x.pdf")
        assert a.read("auditoria/firmados/x.pdf") == b"%PDF-1"

    def test_mutable_list_and_delete(self, tmp_path):
        a = LocalStorage(tmp_path / "obj")
        a.save("reportes/a.pdf", b"1")
        a.save("reportes/a.pdf", b"2")
        a.save("reportes/sub/b.pdf", b"3")
        assert a.read("reportes/a.pdf") == b"2"
        assert list(a.list_items("reportes/")) == ["reportes/a.pdf", "reportes/sub/b.pdf"]
        a.delete("reportes/a.pdf")
        assert not a.exists("reportes/a.pdf")
        with pytest.raises(ObjectNotFound):
            a.read("reportes/a.pdf")

    @pytest.mark.parametrize("key", ["", "/abs", "a/../b", "a//b", "..\\x", "./x"])
    def test_invalid_keys(self, key):
        with pytest.raises(StorageError):
            validate_key(key)


class TestReferences:
    def test_path_before_f11_is_translated_to_its_key(self, monkeypatch, tmp_path):
        monkeypatch.setenv("AUDIT_DIR", str(tmp_path / "aud"))
        assert documents.key_for(str(tmp_path / "aud" / "firmados" / "x.pdf")) == "auditoria/firmados/x.pdf"
        assert documents.key_for("/app/reportes/r.pdf") == "reportes/r.pdf"
        assert documents.key_for("/app/epanet/calibrados/cerete/c.inp") == "calibrados/cerete/c.inp"
        assert documents.key_for("obj:modelos/abc.inp") == "modelos/abc.inp"
        assert documents.key_for("/otra/parte/x.pdf") is None


@pytest.fixture
def f27_install(tmp_path, monkeypatch, isolated_storage):
    """Volumes of an F27 installation in tmp_path and a network without a version, with its red_activa.inp."""
    vol = {
        "AUDIT_DIR": tmp_path / "f27" / "auditoria",
        "REPORTES_DIR": tmp_path / "f27" / "reportes",
        "INP_BACKUP_DIR": tmp_path / "f27" / "calibrados",
        "INP_DIR": tmp_path / "f27" / "modelos",
    }
    for var, path in vol.items():
        path.mkdir(parents=True)
        monkeypatch.setenv(var, str(path))
    code = "prueba_f11_mig"
    model = (ROOT / "epanet" / "modelos" / NETWORK / "red_activa.inp").read_bytes()
    (vol["INP_DIR"] / code).mkdir()
    (vol["INP_DIR"] / code / "red_activa.inp").write_bytes(model)
    # No model of the repository must be adopted outside this test: only the new network has no version
    with SessionLocal() as s:
        s.execute(text("DELETE FROM networks WHERE code = :c"), {"c": code})
        network_id = s.execute(
            text("INSERT INTO networks (code, name, is_active) VALUES (:c, 'Prueba F11', TRUE) RETURNING id"),
            {"c": code},
        ).scalar_one()
        s.commit()
    try:
        yield {"vol": vol, "codigo": code, "red_id": network_id, "modelo": model}
    finally:
        with SessionLocal() as s:
            s.execute(text("UPDATE networks SET model_version_id = NULL WHERE id = :r"), {"r": network_id})
            s.execute(text("DELETE FROM model_versions WHERE network_id = :r"), {"r": network_id})
            s.execute(text("DELETE FROM networks WHERE id = :r"), {"r": network_id})
            s.commit()


class TestDataMigration:
    def test_f27_install_with_data(self, f27_install, monkeypatch):
        vol = f27_install["vol"]
        signed = vol["AUDIT_DIR"] / "firmados" / "dictamen_1_firmado.pdf"
        signed.parent.mkdir()
        signed.write_bytes(b"%PDF-1.7 firmado")
        report = vol["REPORTES_DIR"] / "reporte_cerete_1.pdf"
        report.write_bytes(b"%PDF-1.7 reporte")
        (vol["AUDIT_DIR"] / ".oculto").mkdir()
        (vol["AUDIT_DIR"] / ".oculto" / "x").write_bytes(b"no")
        signed_sha = _sha(signed.read_bytes())
        monkeypatch.setattr(storage_migration, "signed_keys", lambda _c: {"auditoria/firmados/dictamen_1_firmado.pdf"})

        r = storage_migration.migrate(engine)

        assert f27_install["codigo"] in r["modelos_adoptados"]
        with SessionLocal() as s:
            v = ModelStore(s).active_version(f27_install["codigo"])
            assert v is not None and v.source == "migracion" and v.parent_id is None
            assert v.number == 1  # the current .inp files become version 1
            assert v.sha256 == _sha(f27_install["modelo"])  # same hash as the file
        # The earlier path (the one stored in the signed row) is still read and checked
        assert documents.sha256(str(signed)) == signed_sha
        assert documents.is_immutable(str(signed))
        assert not documents.is_immutable(str(report))
        assert documents.read(str(report)) == b"%PDF-1.7 reporte"
        assert not storage().exists("auditoria/.oculto/x")
        # The files of the volume are not touched
        assert (vol["INP_DIR"] / f27_install["codigo"] / "red_activa.inp").read_bytes() == f27_install["modelo"]

        # Idempotent: a second pass adopts and uploads nothing; F27b: without changes in the volumes it does not even
        # read them again (mark with the hash of the listing)
        r2 = storage_migration.migrate(engine)
        assert r2["modelos_adoptados"] == []
        assert "omitido" in r2["archivos"]
        # A new file changes the hash: it is walked again and only that one is uploaded
        (vol["REPORTES_DIR"] / "reporte_cerete_2.pdf").write_bytes(b"%PDF-1.7 otro")
        r3 = storage_migration.migrate(engine)
        assert r3["archivos"]["subidos"] == 1 and r3["archivos"]["conflictos"] == 0
        assert documents.read(str(vol["REPORTES_DIR"] / "reporte_cerete_2.pdf")) == b"%PDF-1.7 otro"
        assert "omitido" in storage_migration.migrate(engine)["archivos"]
        # Without the mark (storage emptied or restored without it) or forced, it runs again
        monkeypatch.setenv("INIT_FORZAR_MIGRACION", "1")
        r4 = storage_migration.migrate(engine)
        assert r4["archivos"]["subidos"] == 0 and r4["archivos"]["ya_estaban"] >= 3
        monkeypatch.delenv("INIT_FORZAR_MIGRACION")
        storage().delete(storage_migration.MARKER_KEY)
        assert "subidos" in storage_migration.migrate(engine)["archivos"]

    def test_new_install_without_volumes(self, tmp_path, monkeypatch, isolated_storage):
        for var in ("AUDIT_DIR", "REPORTES_DIR", "INP_BACKUP_DIR"):
            monkeypatch.setenv(var, str(tmp_path / "vacio" / var))
        r = storage_migration.migrate(engine)
        assert r["archivos"]["conflictos"] == 0


class TestVisibleIdentifiers:
    def test_format_is_non_sequential_and_unique(self, db):
        for table, prefix in (("audit_runs", "AUD"), ("generated_reports", "REP")):
            rows = [r[0] for r in db.execute(text(f"SELECT public_id FROM {table}"))]  # noqa: S608
            assert all(re.fullmatch(rf"{prefix}-[0-9A-F]{{12}}", f) for f in rows), table
            assert len(rows) == len(set(rows))
            restr = db.execute(
                text("SELECT 1 FROM pg_constraint WHERE conname = :n"), {"n": f"uq_{table}_public_id"}
            ).first()
            assert restr is not None


# ── Revision 0012 on an F27 database with data ────────────────────────────
F27_DATA = """
INSERT INTO municipios (id, codigo, nombre, activo) VALUES (801, 'f11_con_cal', 'F11 calibrada', TRUE),
    (802, 'f11_sin_cal', 'F11 sin calibrar', TRUE);
INSERT INTO nodos (id, municipio_id, tipo) VALUES ('N1', 801, 'junction');
INSERT INTO calibraciones (id, municipio_id, periodo_mes, periodo_ano, estado, modelo_aprobado_sha256, aprobado_en)
    VALUES (7001, 801, 1, 2026, 'aprobado', :sha, NOW());
INSERT INTO mediciones_campo (municipio_id, nodo_id, fecha_hora, presion_mca, tipo_captura, instrumento_codigo)
    VALUES (801, 'N1', '2026-06-01 10:00+00', 21.5, 'manometro_puntual', 'MAN-1');
INSERT INTO audit_projects (id, nombre, tipo, archivo_nombre, archivo_sha256, archivo_ruta, crs_origen, crs_detectado,
    diagnostico, geojson_red) VALUES (9101, 'P', 'diseno_nuevo', 'p.inp', repeat('0', 64), '/app/epanet/auditoria/9101/p.inp',
    'EPSG:9377', TRUE, '{}', '{}');
INSERT INTO audit_runs (id, project_id, estado) VALUES (9201, 9101, 'completado'), (9202, 9101, 'completado');
INSERT INTO reportes_generados (id, periodo_inicio, periodo_fin) VALUES (9301, '2026-01-01', '2026-01-07')
"""


@pytest.fixture
def temporary_database():
    from tests.test_f09_alembic import temporary_database as factory

    gen = factory.__wrapped__()
    yield next(gen)
    with contextlib.suppress(StopIteration):
        next(gen)


class TestRevision0012:
    def test_f27_database_with_data_reaches_head_and_migrates(
        self, temporary_database, tmp_path, monkeypatch, isolated_storage
    ):
        from alembic import command
        from api.core.connection import build_engine
        from scripts import migrations as mig

        url = temporary_database()
        command.upgrade(mig.configuration(url), "0011_aval_reglas")
        models = tmp_path / "f27_modelos"
        for code in ("f11_con_cal", "f11_sin_cal"):
            (models / code).mkdir(parents=True)
            (models / code / "red_activa.inp").write_bytes(
                (ROOT / "epanet" / "modelos" / NETWORK / "red_activa.inp").read_bytes() + code.encode()
            )
        sha_cal = _sha((models / "f11_con_cal" / "red_activa.inp").read_bytes())
        eng = build_engine(url)
        with eng.begin() as conn:
            for s in [x.strip() for x in F27_DATA.split(";\n") if x.strip()]:
                conn.execute(text(s), {"sha": sha_cal} if ":sha" in s else {})

        command.upgrade(mig.configuration(url), "head")
        with eng.connect() as conn:
            runs = conn.execute(
                text(
                    "SELECT id, public_id AS id_visible, model_version_id AS modelo_version_id FROM audit_runs ORDER BY id"
                )
            ).all()
            assert [r[0] for r in runs] == [9201, 9202]  # the ids do not change
            assert all(re.fullmatch(r"AUD-[0-9A-F]{12}", r[1]) and r[2] is None for r in runs)
            assert runs[0][1] != runs[1][1]
            rep = conn.execute(text("SELECT public_id AS id_visible FROM generated_reports WHERE id = 9301")).scalar()
            assert re.fullmatch(r"REP-[0-9A-F]{12}", rep)
            assert (
                conn.execute(text("SELECT file_path AS archivo_ruta FROM audit_projects")).scalar()
                == "/app/epanet/auditoria/9101/p.inp"
            )

        # Data migration (the init's one): it adopts each network with the same hash
        monkeypatch.setenv("INP_DIR", str(models))
        for var in ("AUDIT_DIR", "REPORTES_DIR", "INP_BACKUP_DIR"):
            monkeypatch.setenv(var, str(tmp_path / "vacio" / var))
        r = storage_migration.migrate(eng)
        assert sorted(r["modelos_adoptados"]) == ["f11_con_cal", "f11_sin_cal"]
        with eng.connect() as conn:
            with_calibration = ModelStore(conn).active_version("f11_con_cal")
            without_calibration = ModelStore(conn).active_version("f11_sin_cal")
            assert with_calibration is not None and without_calibration is not None
            assert (
                with_calibration.sha256 == sha_cal
                and with_calibration.source == "calibracion"
                and with_calibration.calibration_id == 7001
            )
            assert without_calibration.source == "migracion" and without_calibration.calibration_id is None
            assert (
                conn.execute(
                    text("SELECT model_version_id AS modelo_version_id FROM calibrations WHERE id = 7001")
                ).scalar()
                == with_calibration.id
            )
            assert (
                conn.execute(text("SELECT model_version_id AS modelo_version_id FROM field_measurements")).scalar()
                == with_calibration.id
            )
        assert storage_migration.migrate(eng)["modelos_adoptados"] == []
        eng.dispose()


class TestConfidenceByVersion:
    """N2 and N3 only count for the active version: replacing the model invalidates them."""

    def test_replacement_invalidates_n2_and_n3(self, isolated_storage, db):
        from api.services.confidence import recompute_levels

        mid = db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": NETWORK}).scalar()
        node = (
            db.execute(text("SELECT id FROM nodes WHERE network_id = :m AND is_active ORDER BY id LIMIT 2"), {"m": mid})
            .scalars()
            .all()
        )
        is_active = ModelStore(db).active_version(NETWORK)
        assert is_active is not None and len(node) == 2
        cal = db.execute(
            text("""
            INSERT INTO calibrations (network_id, period_month, period_year, status, approved_at, model_version_id)
            VALUES (:m, 2, 2026, 'aprobado', NOW(), :v) RETURNING id
        """),
            {"m": mid, "v": is_active.id},
        ).scalar()
        db.execute(
            text("INSERT INTO adjusted_nodes (calibration_id, node_id, applied_factor) VALUES (:c, :n, 1.1)"),
            {"c": cal, "n": node[0]},
        )
        med = db.execute(
            text("""
            INSERT INTO field_measurements (network_id, node_id, measured_at, pressure_mwc, capture_type,
                                          instrument_code, simulated_pressure_mwc, delta_mwc, model_version_id)
            VALUES (:m, :n, NOW() - interval '1 hour', 20, 'manometro_puntual', 'MAN-F11', 19, 1, :v) RETURNING id
        """),
            {"m": mid, "n": node[1], "v": is_active.id},
        ).scalar()
        db.commit()
        try:
            recompute_levels(db, mid)
            levels = dict(
                db.execute(
                    text(
                        "SELECT node_id AS nodo_id, level AS nivel FROM node_confidence WHERE network_id = :m AND node_id = ANY(:n)"
                    ),
                    {"m": mid, "n": node},
                ).all()
            )
            assert levels == {node[0]: 2, node[1]: 3}
            assert (
                db.execute(
                    text(
                        "SELECT model_version_id AS modelo_version_id FROM node_confidence WHERE network_id = :m AND node_id = :n"
                    ),
                    {"m": mid, "n": node[0]},
                ).scalar()
                == is_active.id
            )
            # The model is replaced: the calibration and the measurement were from another version
            ModelStore(db).promote(NETWORK, _variant(ModelStore(db).read(is_active.sha256), "conf"), source="reemplazo")
            db.commit()
            recompute_levels(db, mid)
            levels = dict(
                db.execute(
                    text(
                        "SELECT node_id AS nodo_id, level AS nivel FROM node_confidence WHERE network_id = :m AND node_id = ANY(:n)"
                    ),
                    {"m": mid, "n": node},
                ).all()
            )
            assert all(n < 2 for n in levels.values()), levels
        finally:
            db.rollback()
            db.execute(text("DELETE FROM field_measurements WHERE id = :i"), {"i": med})
            db.execute(text("DELETE FROM calibrations WHERE id = :c"), {"c": cal})
            db.commit()
