# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F11: repositorio de modelos (``ModelStore``) y almacén de objetos local.

- La promoción es atómica: dos promociones concurrentes desde la misma base no
  ganan las dos (la segunda espera el bloqueo de la fila de la red y falla con
  ``ConflictoPromocion``); el puntero cambia o no cambia.
- El historial de versiones no se modifica (disparador).
- El modelo activo de cada red, adoptado de su ``red_activa.inp``, tiene el
  mismo SHA-256 que el archivo (la migración no cambia el hash).
- ``AlmacenLocal``: un objeto inmutable no se reemplaza ni se borra.
- La migración de datos adopta los modelos de una instalación de F27 y sube
  los volúmenes; los PDF firmados quedan bloqueados en el almacén.
- Identificadores visibles no secuenciales (``AUD-…``, ``REP-…``).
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
from api.tasks.modelo_activo import ruta_activa

RAIZ = Path(__file__).resolve().parents[1]
RED = "cerete"


def _sha(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _variante(base: bytes, marca: str) -> bytes:
    """Contenido distinto con el mismo modelo (un comentario EPANET al final)."""
    return base + f"\n; prueba F11 {marca}\n".encode()


class TestPromocionAtomica:
    def test_dos_promociones_concurrentes_desde_la_misma_base_solo_gana_una(self, almacen_aislado):
        with SessionLocal() as s:
            base = ModelStore(s).active_version(RED)
            assert base is not None
            contenido = ModelStore(s).read(base.sha256)

        resultados: dict[str, object] = {}
        primera_bloqueando = threading.Event()
        soltar_primera = threading.Event()

        def primera() -> None:
            with SessionLocal() as s:
                v = ModelStore(s).promote(
                    RED, _variante(contenido, "A"), source="reemplazo", expected_parent=base.sha256
                )
                primera_bloqueando.set()
                soltar_primera.wait(10)
                s.commit()
                resultados["A"] = v

        def segunda() -> None:
            with SessionLocal() as s:
                try:
                    resultados["B"] = ModelStore(s).promote(
                        RED, _variante(contenido, "B"), source="reemplazo", expected_parent=base.sha256
                    )
                    s.commit()
                except PromotionConflict as exc:
                    s.rollback()
                    resultados["B"] = exc

        ha = threading.Thread(target=primera)
        ha.start()
        assert primera_bloqueando.wait(10)
        hb = threading.Thread(target=segunda)
        hb.start()
        time.sleep(0.7)
        # La segunda espera el bloqueo de la fila de la red: no ha terminado
        assert hb.is_alive() and "B" not in resultados
        soltar_primera.set()
        ha.join(15)
        hb.join(15)

        assert isinstance(resultados["B"], PromotionConflict)
        assert resultados["B"].status == 409
        ganadora = resultados["A"]
        with SessionLocal() as s:
            activo = ModelStore(s).active_version(RED)
            assert activo is not None and activo.id == ganadora.id
            assert activo.parent_id == base.id
            assert activo.sha256 == _sha(_variante(contenido, "A"))
            # La perdedora no dejó versión
            assert all(v.sha256 != _sha(_variante(contenido, "B")) for v in ModelStore(s).versions(RED))

    def test_padre_esperado_distinto_no_mueve_el_puntero(self, almacen_aislado):
        with SessionLocal() as s:
            store = ModelStore(s)
            antes = store.active_version(RED)
            assert antes is not None
            with pytest.raises(PromotionConflict):
                store.promote(RED, b"[JUNCTIONS]\n", source="reemplazo", expected_parent="0" * 64)
            s.rollback()
            with pytest.raises(PromotionConflict):
                store.promote(RED, b"[JUNCTIONS]\n", source="importacion", expected_parent=None)
            s.rollback()
            assert store.active_version(RED).id == antes.id  # type: ignore[union-attr]

    def test_sin_confirmar_no_cambia_nada(self, almacen_aislado):
        with SessionLocal() as s:
            antes = ModelStore(s).active_version(RED)
            contenido = ModelStore(s).read(antes.sha256)  # type: ignore[union-attr]
            ModelStore(s).promote(RED, _variante(contenido, "rollback"), source="reemplazo")
            s.rollback()
        with SessionLocal() as s:
            assert ModelStore(s).active_version(RED).id == antes.id  # type: ignore[union-attr]

    def test_contenido_direccionado_e_historial(self, almacen_aislado):
        with SessionLocal() as s:
            store = ModelStore(s)
            base = store.active_version(RED)
            contenido = _variante(store.read(base.sha256), "historial")  # type: ignore[union-attr]
            v1 = store.promote(RED, contenido, source="reemplazo", metrics={"rmse": 0.5})
            v2 = store.promote(RED, contenido, source="reemplazo")
            s.commit()
            # F13: el objeto va bajo el prefijo de la organización de la red
            assert v1.object_key == v2.object_key == model_key(_sha(contenido), rls.initial_organization())
            assert v2.parent_id == v1.id and v1.parent_id == base.id  # type: ignore[union-attr]
            # El número de versión cuenta dentro de la red; el id es global
            assert (v1.number, v2.number) == (base.number + 1, base.number + 2)  # type: ignore[union-attr]
            assert [v.id for v in store.versions(RED)][:2] == [v2.id, v1.id]
            assert store.version(v1.id).metrics == {"rmse": 0.5}  # type: ignore[union-attr]
            # El objeto del modelo es inmutable en el almacén
            assert storage().is_immutable(v1.object_key)
            with pytest.raises(ImmutableObject):
                storage().save(v1.object_key, b"otro")
            # El archivo local para WNTR tiene el contenido de la versión activa
            assert ruta_activa(RED).read_bytes() == contenido

    def test_historial_no_se_modifica(self, db):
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


class TestHashSinCambios:
    def test_version_activa_tiene_el_mismo_sha_que_red_activa_inp(self, db):
        """La adopción no cambia el modelo: mismo contenido, mismo SHA-256."""
        redes = [p.parent.name for p in (RAIZ / "epanet" / "modelos").glob("*/red_activa.inp")]
        assert redes
        comprobadas = 0
        for codigo in redes:
            existe = db.execute(text("SELECT 1 FROM networks WHERE code = :c"), {"c": codigo}).first()
            if not existe:
                continue
            ruta = ruta_activa(codigo)
            version = ModelStore(db).active_version(codigo)
            assert version is not None, codigo
            legado = legacy_path(codigo).read_bytes()
            if version.source in ("migracion", "calibracion") and version.parent_id is None:
                assert version.sha256 == _sha(legado), codigo
                assert version.number == 1, codigo
            assert _sha(ruta.read_bytes()) == version.sha256
            comprobadas += 1
        assert comprobadas > 0


class TestAlmacenLocal:
    def test_inmutable_no_se_reemplaza_ni_se_borra(self, tmp_path):
        a = LocalStorage(tmp_path / "obj")
        a.save("auditoria/firmados/x.pdf", b"%PDF-1", immutable=True)
        assert a.is_immutable("auditoria/firmados/x.pdf")
        a.save("auditoria/firmados/x.pdf", b"%PDF-1", immutable=True)  # mismo contenido: idempotente
        with pytest.raises(ImmutableObject):
            a.save("auditoria/firmados/x.pdf", b"%PDF-2")
        with pytest.raises(ImmutableObject):
            a.delete("auditoria/firmados/x.pdf")
        assert a.read("auditoria/firmados/x.pdf") == b"%PDF-1"

    def test_mutable_listar_y_borrar(self, tmp_path):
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

    @pytest.mark.parametrize("clave", ["", "/abs", "a/../b", "a//b", "..\\x", "./x"])
    def test_claves_invalidas(self, clave):
        with pytest.raises(StorageError):
            validate_key(clave)


class TestReferencias:
    def test_ruta_anterior_a_f11_se_traduce_a_su_clave(self, monkeypatch, tmp_path):
        monkeypatch.setenv("AUDIT_DIR", str(tmp_path / "aud"))
        assert documents.key_for(str(tmp_path / "aud" / "firmados" / "x.pdf")) == "auditoria/firmados/x.pdf"
        assert documents.key_for("/app/reportes/r.pdf") == "reportes/r.pdf"
        assert documents.key_for("/app/epanet/calibrados/cerete/c.inp") == "calibrados/cerete/c.inp"
        assert documents.key_for("obj:modelos/abc.inp") == "modelos/abc.inp"
        assert documents.key_for("/otra/parte/x.pdf") is None


@pytest.fixture
def instalacion_f27(tmp_path, monkeypatch, almacen_aislado):
    """Volúmenes de una instalación F27 en tmp_path y una red sin versión con su red_activa.inp."""
    vol = {
        "AUDIT_DIR": tmp_path / "f27" / "auditoria",
        "REPORTES_DIR": tmp_path / "f27" / "reportes",
        "INP_BACKUP_DIR": tmp_path / "f27" / "calibrados",
        "INP_DIR": tmp_path / "f27" / "modelos",
    }
    for var, ruta in vol.items():
        ruta.mkdir(parents=True)
        monkeypatch.setenv(var, str(ruta))
    codigo = "prueba_f11_mig"
    modelo = (RAIZ / "epanet" / "modelos" / RED / "red_activa.inp").read_bytes()
    (vol["INP_DIR"] / codigo).mkdir()
    (vol["INP_DIR"] / codigo / "red_activa.inp").write_bytes(modelo)
    # Ningún modelo del repositorio debe adoptarse fuera de esta prueba: solo la red nueva queda sin versión
    with SessionLocal() as s:
        s.execute(text("DELETE FROM networks WHERE code = :c"), {"c": codigo})
        red_id = s.execute(
            text("INSERT INTO networks (code, name, is_active) VALUES (:c, 'Prueba F11', TRUE) RETURNING id"),
            {"c": codigo},
        ).scalar_one()
        s.commit()
    try:
        yield {"vol": vol, "codigo": codigo, "red_id": red_id, "modelo": modelo}
    finally:
        with SessionLocal() as s:
            s.execute(text("UPDATE networks SET model_version_id = NULL WHERE id = :r"), {"r": red_id})
            s.execute(text("DELETE FROM model_versions WHERE network_id = :r"), {"r": red_id})
            s.execute(text("DELETE FROM networks WHERE id = :r"), {"r": red_id})
            s.commit()


class TestMigracionDeDatos:
    def test_instalacion_f27_con_datos(self, instalacion_f27, monkeypatch):
        vol = instalacion_f27["vol"]
        firmado = vol["AUDIT_DIR"] / "firmados" / "dictamen_1_firmado.pdf"
        firmado.parent.mkdir()
        firmado.write_bytes(b"%PDF-1.7 firmado")
        reporte = vol["REPORTES_DIR"] / "reporte_cerete_1.pdf"
        reporte.write_bytes(b"%PDF-1.7 reporte")
        (vol["AUDIT_DIR"] / ".oculto").mkdir()
        (vol["AUDIT_DIR"] / ".oculto" / "x").write_bytes(b"no")
        sha_firmado = _sha(firmado.read_bytes())
        monkeypatch.setattr(storage_migration, "signed_keys", lambda _c: {"auditoria/firmados/dictamen_1_firmado.pdf"})

        r = storage_migration.migrate(engine)

        assert instalacion_f27["codigo"] in r["modelos_adoptados"]
        with SessionLocal() as s:
            v = ModelStore(s).active_version(instalacion_f27["codigo"])
            assert v is not None and v.source == "migracion" and v.parent_id is None
            assert v.number == 1  # los .inp actuales pasan a versión 1
            assert v.sha256 == _sha(instalacion_f27["modelo"])  # mismo hash que el archivo
        # La ruta anterior (la que guarda la fila firmada) se sigue leyendo y verificando
        assert documents.sha256(str(firmado)) == sha_firmado
        assert documents.is_immutable(str(firmado))
        assert not documents.is_immutable(str(reporte))
        assert documents.read(str(reporte)) == b"%PDF-1.7 reporte"
        assert not storage().exists("auditoria/.oculto/x")
        # Los archivos del volumen no se tocan
        assert (vol["INP_DIR"] / instalacion_f27["codigo"] / "red_activa.inp").read_bytes() == instalacion_f27["modelo"]

        # Idempotente: una segunda pasada no adopta ni sube nada; F27b: sin cambios en los
        # volúmenes ni siquiera los vuelve a leer (marca con la huella del listado)
        r2 = storage_migration.migrate(engine)
        assert r2["modelos_adoptados"] == []
        assert "omitido" in r2["archivos"]
        # Un archivo nuevo cambia la huella: se vuelve a recorrer y solo se sube ese
        (vol["REPORTES_DIR"] / "reporte_cerete_2.pdf").write_bytes(b"%PDF-1.7 otro")
        r3 = storage_migration.migrate(engine)
        assert r3["archivos"]["subidos"] == 1 and r3["archivos"]["conflictos"] == 0
        assert documents.read(str(vol["REPORTES_DIR"] / "reporte_cerete_2.pdf")) == b"%PDF-1.7 otro"
        assert "omitido" in storage_migration.migrate(engine)["archivos"]
        # Sin la marca (almacén vaciado o restaurado sin ella) o forzado, vuelve a correr
        monkeypatch.setenv("INIT_FORZAR_MIGRACION", "1")
        r4 = storage_migration.migrate(engine)
        assert r4["archivos"]["subidos"] == 0 and r4["archivos"]["ya_estaban"] >= 3
        monkeypatch.delenv("INIT_FORZAR_MIGRACION")
        storage().delete(storage_migration.MARKER_KEY)
        assert "subidos" in storage_migration.migrate(engine)["archivos"]

    def test_instalacion_nueva_sin_volumenes(self, tmp_path, monkeypatch, almacen_aislado):
        for var in ("AUDIT_DIR", "REPORTES_DIR", "INP_BACKUP_DIR"):
            monkeypatch.setenv(var, str(tmp_path / "vacio" / var))
        r = storage_migration.migrate(engine)
        assert r["archivos"]["conflictos"] == 0


class TestIdentificadoresVisibles:
    def test_formato_no_secuencial_y_unico(self, db):
        for tabla, prefijo in (("audit_runs", "AUD"), ("generated_reports", "REP")):
            filas = [r[0] for r in db.execute(text(f"SELECT public_id FROM {tabla}"))]  # noqa: S608
            assert all(re.fullmatch(rf"{prefijo}-[0-9A-F]{{12}}", f) for f in filas), tabla
            assert len(filas) == len(set(filas))
            restr = db.execute(
                text("SELECT 1 FROM pg_constraint WHERE conname = :n"), {"n": f"uq_{tabla}_public_id"}
            ).first()
            assert restr is not None


# ── Revisión 0012 sobre una base de F27 con datos ─────────────────────────
DATOS_F27 = """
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
def base_temporal():
    from tests.test_f09_alembic import base_temporal as fabrica

    gen = fabrica.__wrapped__()
    yield next(gen)
    with contextlib.suppress(StopIteration):
        next(gen)


class TestRevision0012:
    def test_base_f27_con_datos_llega_a_head_y_migra(self, base_temporal, tmp_path, monkeypatch, almacen_aislado):
        from alembic import command
        from api.core.connection import build_engine
        from scripts import migraciones as mig

        url = base_temporal()
        command.upgrade(mig.configuracion(url), "0011_aval_reglas")
        modelos = tmp_path / "f27_modelos"
        for codigo in ("f11_con_cal", "f11_sin_cal"):
            (modelos / codigo).mkdir(parents=True)
            (modelos / codigo / "red_activa.inp").write_bytes(
                (RAIZ / "epanet" / "modelos" / RED / "red_activa.inp").read_bytes() + codigo.encode()
            )
        sha_cal = _sha((modelos / "f11_con_cal" / "red_activa.inp").read_bytes())
        eng = build_engine(url)
        with eng.begin() as conn:
            for s in [x.strip() for x in DATOS_F27.split(";\n") if x.strip()]:
                conn.execute(text(s), {"sha": sha_cal} if ":sha" in s else {})

        command.upgrade(mig.configuracion(url), "head")
        with eng.connect() as conn:
            runs = conn.execute(
                text(
                    "SELECT id, public_id AS id_visible, model_version_id AS modelo_version_id FROM audit_runs ORDER BY id"
                )
            ).all()
            assert [r[0] for r in runs] == [9201, 9202]  # los ids no cambian
            assert all(re.fullmatch(r"AUD-[0-9A-F]{12}", r[1]) and r[2] is None for r in runs)
            assert runs[0][1] != runs[1][1]
            rep = conn.execute(text("SELECT public_id AS id_visible FROM generated_reports WHERE id = 9301")).scalar()
            assert re.fullmatch(r"REP-[0-9A-F]{12}", rep)
            assert (
                conn.execute(text("SELECT file_path AS archivo_ruta FROM audit_projects")).scalar()
                == "/app/epanet/auditoria/9101/p.inp"
            )

        # Migración de datos (la del init): adopta cada red con el mismo hash
        monkeypatch.setenv("INP_DIR", str(modelos))
        for var in ("AUDIT_DIR", "REPORTES_DIR", "INP_BACKUP_DIR"):
            monkeypatch.setenv(var, str(tmp_path / "vacio" / var))
        r = storage_migration.migrate(eng)
        assert sorted(r["modelos_adoptados"]) == ["f11_con_cal", "f11_sin_cal"]
        with eng.connect() as conn:
            con = ModelStore(conn).active_version("f11_con_cal")
            sin = ModelStore(conn).active_version("f11_sin_cal")
            assert con is not None and sin is not None
            assert con.sha256 == sha_cal and con.source == "calibracion" and con.calibration_id == 7001
            assert sin.source == "migracion" and sin.calibration_id is None
            assert (
                conn.execute(
                    text("SELECT model_version_id AS modelo_version_id FROM calibrations WHERE id = 7001")
                ).scalar()
                == con.id
            )
            assert (
                conn.execute(text("SELECT model_version_id AS modelo_version_id FROM field_measurements")).scalar()
                == con.id
            )
        assert storage_migration.migrate(eng)["modelos_adoptados"] == []
        eng.dispose()


class TestConfianzaPorVersion:
    """N2 y N3 solo cuentan para la versión activa: reemplazar el modelo los invalida."""

    def test_reemplazo_invalida_n2_y_n3(self, almacen_aislado, db):
        from api.services.confidence import recompute_levels

        mid = db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": RED}).scalar()
        nodo = (
            db.execute(text("SELECT id FROM nodes WHERE network_id = :m AND is_active ORDER BY id LIMIT 2"), {"m": mid})
            .scalars()
            .all()
        )
        activo = ModelStore(db).active_version(RED)
        assert activo is not None and len(nodo) == 2
        cal = db.execute(
            text("""
            INSERT INTO calibrations (network_id, period_month, period_year, status, approved_at, model_version_id)
            VALUES (:m, 2, 2026, 'aprobado', NOW(), :v) RETURNING id
        """),
            {"m": mid, "v": activo.id},
        ).scalar()
        db.execute(
            text("INSERT INTO adjusted_nodes (calibration_id, node_id, applied_factor) VALUES (:c, :n, 1.1)"),
            {"c": cal, "n": nodo[0]},
        )
        med = db.execute(
            text("""
            INSERT INTO field_measurements (network_id, node_id, measured_at, pressure_mwc, capture_type,
                                          instrument_code, simulated_pressure_mwc, delta_mwc, model_version_id)
            VALUES (:m, :n, NOW() - interval '1 hour', 20, 'manometro_puntual', 'MAN-F11', 19, 1, :v) RETURNING id
        """),
            {"m": mid, "n": nodo[1], "v": activo.id},
        ).scalar()
        db.commit()
        try:
            recompute_levels(db, mid)
            niveles = dict(
                db.execute(
                    text(
                        "SELECT node_id AS nodo_id, level AS nivel FROM node_confidence WHERE network_id = :m AND node_id = ANY(:n)"
                    ),
                    {"m": mid, "n": nodo},
                ).all()
            )
            assert niveles == {nodo[0]: 2, nodo[1]: 3}
            assert (
                db.execute(
                    text(
                        "SELECT model_version_id AS modelo_version_id FROM node_confidence WHERE network_id = :m AND node_id = :n"
                    ),
                    {"m": mid, "n": nodo[0]},
                ).scalar()
                == activo.id
            )
            # Se reemplaza el modelo: la calibración y la medición eran de otra versión
            ModelStore(db).promote(RED, _variante(ModelStore(db).read(activo.sha256), "conf"), source="reemplazo")
            db.commit()
            recompute_levels(db, mid)
            niveles = dict(
                db.execute(
                    text(
                        "SELECT node_id AS nodo_id, level AS nivel FROM node_confidence WHERE network_id = :m AND node_id = ANY(:n)"
                    ),
                    {"m": mid, "n": nodo},
                ).all()
            )
            assert all(n < 2 for n in niveles.values()), niveles
        finally:
            db.rollback()
            db.execute(text("DELETE FROM field_measurements WHERE id = :i"), {"i": med})
            db.execute(text("DELETE FROM calibrations WHERE id = :c"), {"c": cal})
            db.commit()
