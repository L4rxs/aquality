# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F11: almacenes de objetos S3 (SeaweedFS, ADR 0015) y Azure Blob (Azurite).

Necesitan los servidores; sin configuración se omiten, salvo con
``PRUEBA_ALMACENES_OBLIGATORIO=1`` (el CI), donde faltar es un fallo:

- S3: ``PRUEBA_S3_ENDPOINT``, ``PRUEBA_S3_ACCESS_KEY``, ``PRUEBA_S3_SECRET_KEY``
  (el CI levanta ``chrislusf/seaweedfs`` fijada por digest).
- Azure: ``PRUEBA_AZURE_CONEXION`` (cadena de conexión de Azurite).

**Bloqueo de objetos:** con SeaweedFS se prueba de verdad (S3 Object Lock en
modo COMPLIANCE): el servidor rechaza borrar la versión bloqueada y acortar
su retención. Azurite **no implementa** las políticas de inmutabilidad de
Azure: con él se prueba el resto con ``ALMACEN_BLOQUEO=desactivado`` y que,
con el bloqueo obligatorio, el almacén **falla cerrado** (no deja un documento
firmado sin bloqueo). La inmutabilidad real en Azure queda sin verificar aquí.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from api.services import storage as almacen_mod
from api.services.storage import ImmutableObject, ObjectNotFound, StorageError

OBLIGATORIO = os.getenv("PRUEBA_ALMACENES_OBLIGATORIO") == "1"


def _requiere(*variables: str) -> None:
    faltan = [v for v in variables if not os.getenv(v)]
    if faltan:
        if OBLIGATORIO:
            pytest.fail(f"Faltan {', '.join(faltan)} (PRUEBA_ALMACENES_OBLIGATORIO=1)")
        pytest.skip(f"Sin servidor de prueba: defina {', '.join(faltan)}")


# ── S3 (SeaweedFS) ─────────────────────────────────────────────────────────
@pytest.fixture
def s3(monkeypatch):
    _requiere("PRUEBA_S3_ENDPOINT", "PRUEBA_S3_ACCESS_KEY", "PRUEBA_S3_SECRET_KEY")
    from api.services.storage.s3 import S3Storage

    bucket = f"aq-prueba-{uuid.uuid4().hex[:10]}"
    monkeypatch.setenv("ALMACEN_TIPO", "s3")
    monkeypatch.setenv("ALMACEN_S3_ENDPOINT", os.environ["PRUEBA_S3_ENDPOINT"])
    monkeypatch.setenv("ALMACEN_S3_ACCESS_KEY", os.environ["PRUEBA_S3_ACCESS_KEY"])
    monkeypatch.setenv("ALMACEN_S3_SECRET_KEY", os.environ["PRUEBA_S3_SECRET_KEY"])
    monkeypatch.setenv("ALMACEN_S3_BUCKET", bucket)
    monkeypatch.setenv("ALMACEN_S3_PREFIJO", "aquality")
    monkeypatch.setenv("ALMACEN_BLOQUEO", "obligatorio")
    monkeypatch.setenv("ALMACEN_RETENCION_DIAS", "1")  # el servidor de prueba es efímero
    almacen_mod.reset()
    a = almacen_mod.storage()
    assert isinstance(a, S3Storage)
    a.prepare()
    yield a
    almacen_mod.reset()


class TestS3:
    def test_ciclo_de_vida_mutable(self, s3):
        s3.save("reportes/a.pdf", b"uno", content_type="application/pdf")
        assert s3.exists("reportes/a.pdf") and s3.read("reportes/a.pdf") == b"uno"
        s3.save("reportes/a.pdf", b"dos")
        s3.save("reportes/sub/b.pdf", b"tres")
        assert s3.read("reportes/a.pdf") == b"dos"
        assert list(s3.list_items("reportes/")) == ["reportes/a.pdf", "reportes/sub/b.pdf"]
        assert not s3.is_immutable("reportes/a.pdf")
        s3.delete("reportes/a.pdf")
        assert not s3.exists("reportes/a.pdf")
        with pytest.raises(ObjectNotFound):
            s3.read("reportes/a.pdf")
        # El prefijo de la instalación aísla las claves dentro del bucket
        crudo = s3._s3.list_objects_v2(Bucket=s3.bucket)["Contents"]
        assert {o["Key"] for o in crudo} == {"aquality/reportes/sub/b.pdf"}

    def test_firmado_queda_bloqueado_en_el_servidor(self, s3):
        clave = "auditoria/firmados/dictamen_AUD-PRUEBA_firmado.pdf"
        s3.save(clave, b"%PDF firmado", immutable=True)
        assert s3.is_immutable(clave)
        s3.save(clave, b"%PDF firmado", immutable=True)  # mismo contenido: idempotente
        with pytest.raises(ImmutableObject):
            s3.save(clave, b"%PDF alterado")
        with pytest.raises(ImmutableObject):
            s3.delete(clave)
        # El propio servidor lo impide aunque se salte el almacén de la plataforma
        from botocore.exceptions import ClientError

        k = s3._k(clave)
        r = s3._s3.get_object_retention(Bucket=s3.bucket, Key=k)["Retention"]
        assert r["Mode"] == "COMPLIANCE"
        vid = s3._s3.head_object(Bucket=s3.bucket, Key=k)["VersionId"]
        with pytest.raises(ClientError):
            s3._s3.delete_object(Bucket=s3.bucket, Key=k, VersionId=vid)
        with pytest.raises(ClientError):
            s3._s3.put_object_retention(
                Bucket=s3.bucket,
                Key=k,
                VersionId=vid,
                Retention={"Mode": "COMPLIANCE", "RetainUntilDate": datetime.now(UTC) + timedelta(hours=1)},
            )
        assert s3.read(clave) == b"%PDF firmado"

    def test_bloquear_despues_un_objeto_ya_subido(self, s3):
        s3.save("auditoria/firmados/x.pdf", b"%PDF")
        assert not s3.is_immutable("auditoria/firmados/x.pdf")
        s3.save("auditoria/firmados/x.pdf", b"%PDF", immutable=True)
        assert s3.is_immutable("auditoria/firmados/x.pdf")

    def test_bucket_sin_object_lock_falla_cerrado(self, s3, monkeypatch):
        sin_lock = f"aq-sinlock-{uuid.uuid4().hex[:8]}"
        s3._s3.create_bucket(Bucket=sin_lock)
        monkeypatch.setenv("ALMACEN_S3_BUCKET", sin_lock)
        almacen_mod.reset()
        with pytest.raises(StorageError, match="Object Lock"):
            almacen_mod.storage().prepare()

    def test_modelo_activo_sin_volumen_compartido(self, s3, tmp_path, monkeypatch):
        """Dos procesos con cachés distintas leen el mismo modelo desde S3, verificado por SHA-256."""
        from api.services import documents
        from api.services.model_versions import ModelStore, model_key

        contenido = b"[TITLE]\nprueba F11\n[JUNCTIONS]\n[END]\n"
        sha = ModelStore.upload(contenido)
        assert s3.is_immutable(model_key(sha))
        rutas = []
        for worker in ("w1", "w2"):
            monkeypatch.setenv("ALMACEN_CACHE_DIR", str(tmp_path / worker))
            rutas.append(documents.local_path(documents.ref(model_key(sha)), sha, ".inp"))
        assert rutas[0] != rutas[1]
        assert all(r.read_bytes() == contenido for r in rutas)
        # Una copia en caché alterada se descarta y se vuelve a bajar
        rutas[0].write_bytes(b"alterado")
        monkeypatch.setenv("ALMACEN_CACHE_DIR", str(tmp_path / "w1"))
        assert documents.local_path(documents.ref(model_key(sha)), sha, ".inp").read_bytes() == contenido


# ── Azure Blob (Azurite) ──────────────────────────────────────────────────
@pytest.fixture
def azure(monkeypatch):
    _requiere("PRUEBA_AZURE_CONEXION")
    from api.services.storage.azure import AzureStorage

    monkeypatch.setenv("ALMACEN_TIPO", "azure")
    monkeypatch.setenv("ALMACEN_AZURE_CONEXION", os.environ["PRUEBA_AZURE_CONEXION"])
    monkeypatch.setenv("ALMACEN_AZURE_CONTENEDOR", f"aq-prueba-{uuid.uuid4().hex[:10]}")
    # Azurite no implementa la inmutabilidad: el resto se prueba sin bloqueo
    monkeypatch.setenv("ALMACEN_BLOQUEO", "desactivado")
    almacen_mod.reset()
    a = almacen_mod.storage()
    assert isinstance(a, AzureStorage)
    a.prepare()
    yield a
    try:
        a._c.delete_container()
    finally:
        almacen_mod.reset()


class TestAzure:
    def test_ciclo_de_vida(self, azure):
        azure.save("reportes/a.pdf", b"uno", content_type="application/pdf")
        assert azure.exists("reportes/a.pdf") and azure.read("reportes/a.pdf") == b"uno"
        azure.save("reportes/a.pdf", b"dos")
        azure.save("reportes/sub/b.pdf", b"tres")
        azure.save("auditoria/c.pdf", b"cuatro")
        assert azure.read("reportes/a.pdf") == b"dos"
        assert list(azure.list_items("reportes/")) == ["reportes/a.pdf", "reportes/sub/b.pdf"]
        azure.delete("reportes/a.pdf")
        assert not azure.exists("reportes/a.pdf")
        with pytest.raises(ObjectNotFound):
            azure.read("reportes/a.pdf")
        azure.delete("reportes/a.pdf")  # borrar lo que no existe no falla

    def test_con_bloqueo_obligatorio_falla_cerrado(self, azure, monkeypatch):
        """Sin inmutabilidad por versión (Azurite) no se acepta un documento firmado sin bloqueo."""
        monkeypatch.setenv("ALMACEN_BLOQUEO", "obligatorio")
        almacen_mod.reset()
        a = almacen_mod.storage()
        with pytest.raises(StorageError, match="inmutabilidad"):
            a.prepare()
        with pytest.raises(StorageError):
            a.save("auditoria/firmados/x.pdf", b"%PDF", immutable=True)

    def test_mismo_flujo_que_s3_para_un_modelo(self, azure, tmp_path, monkeypatch):
        from api.services import documents
        from api.services.model_versions import ModelStore, model_key

        monkeypatch.setenv("ALMACEN_CACHE_DIR", str(tmp_path / "cache"))
        contenido = b"[TITLE]\nprueba F11 azure\n[END]\n"
        sha = ModelStore.upload(contenido)
        assert ModelStore(None).read(sha) == contenido  # type: ignore[arg-type]
        ruta = documents.local_path(documents.ref(model_key(sha)), sha, ".inp")
        assert ruta.read_bytes() == contenido
