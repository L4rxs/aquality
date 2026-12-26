# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F11: S3 (SeaweedFS, ADR 0015) and Azure Blob (Azurite) object storages.

They need the servers; without configuration they are skipped, except with
``PRUEBA_ALMACENES_OBLIGATORIO=1`` (the CI), where missing them is a failure:

- S3: ``PRUEBA_S3_ENDPOINT``, ``PRUEBA_S3_ACCESS_KEY``, ``PRUEBA_S3_SECRET_KEY``
  (the CI starts ``chrislusf/seaweedfs`` pinned by digest).
- Azure: ``PRUEBA_AZURE_CONEXION`` (Azurite connection string).

**Object lock:** with SeaweedFS it is really tested (S3 Object Lock in COMPLIANCE mode): the server
refuses to delete the locked version and to shorten its retention. Azurite does **not implement**
Azure's immutability policies: with it the rest is tested with ``ALMACEN_BLOQUEO=desactivado`` and
that, with the mandatory lock, the storage **fails closed** (it does not leave a signed document
unlocked). Real immutability in Azure stays unverified here.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from api.services import storage as storage_mod
from api.services.storage import ImmutableObject, ObjectNotFound, StorageError

REQUIRED = os.getenv("PRUEBA_ALMACENES_OBLIGATORIO") == "1"


def _requires(*variables: str) -> None:
    missing = [v for v in variables if not os.getenv(v)]
    if missing:
        if REQUIRED:
            pytest.fail(f"Faltan {', '.join(missing)} (PRUEBA_ALMACENES_OBLIGATORIO=1)")
        pytest.skip(f"Sin servidor de prueba: defina {', '.join(missing)}")


# ── S3 (SeaweedFS) ─────────────────────────────────────────────────────────
@pytest.fixture
def s3(monkeypatch):
    _requires("PRUEBA_S3_ENDPOINT", "PRUEBA_S3_ACCESS_KEY", "PRUEBA_S3_SECRET_KEY")
    from api.services.storage.s3 import S3Storage

    bucket = f"aq-prueba-{uuid.uuid4().hex[:10]}"
    monkeypatch.setenv("ALMACEN_TIPO", "s3")
    monkeypatch.setenv("ALMACEN_S3_ENDPOINT", os.environ["PRUEBA_S3_ENDPOINT"])
    monkeypatch.setenv("ALMACEN_S3_ACCESS_KEY", os.environ["PRUEBA_S3_ACCESS_KEY"])
    monkeypatch.setenv("ALMACEN_S3_SECRET_KEY", os.environ["PRUEBA_S3_SECRET_KEY"])
    monkeypatch.setenv("ALMACEN_S3_BUCKET", bucket)
    monkeypatch.setenv("ALMACEN_S3_PREFIJO", "aquality")
    monkeypatch.setenv("ALMACEN_BLOQUEO", "obligatorio")
    monkeypatch.setenv("ALMACEN_RETENCION_DIAS", "1")  # the test server is short-lived
    storage_mod.reset()
    a = storage_mod.storage()
    assert isinstance(a, S3Storage)
    a.prepare()
    yield a
    storage_mod.reset()


class TestS3:
    def test_mutable_life_cycle(self, s3):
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
        # The prefix of the installation isolates the keys inside the bucket
        raw = s3._s3.list_objects_v2(Bucket=s3.bucket)["Contents"]
        assert {o["Key"] for o in raw} == {"aquality/reportes/sub/b.pdf"}

    def test_signed_document_is_locked_on_the_server(self, s3):
        key = "auditoria/firmados/dictamen_AUD-PRUEBA_firmado.pdf"
        s3.save(key, b"%PDF firmado", immutable=True)
        assert s3.is_immutable(key)
        s3.save(key, b"%PDF firmado", immutable=True)  # mismo contenido: idempotente
        with pytest.raises(ImmutableObject):
            s3.save(key, b"%PDF alterado")
        with pytest.raises(ImmutableObject):
            s3.delete(key)
        # The server itself prevents it even when the platform's storage is bypassed
        from botocore.exceptions import ClientError

        k = s3._k(key)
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
        assert s3.read(key) == b"%PDF firmado"

    def test_lock_an_already_uploaded_object_later(self, s3):
        s3.save("auditoria/firmados/x.pdf", b"%PDF")
        assert not s3.is_immutable("auditoria/firmados/x.pdf")
        s3.save("auditoria/firmados/x.pdf", b"%PDF", immutable=True)
        assert s3.is_immutable("auditoria/firmados/x.pdf")

    def test_bucket_without_object_lock_fails_closed(self, s3, monkeypatch):
        without_lock = f"aq-sinlock-{uuid.uuid4().hex[:8]}"
        s3._s3.create_bucket(Bucket=without_lock)
        monkeypatch.setenv("ALMACEN_S3_BUCKET", without_lock)
        storage_mod.reset()
        with pytest.raises(StorageError, match="Object Lock"):
            storage_mod.storage().prepare()

    def test_active_model_without_a_shared_volume(self, s3, tmp_path, monkeypatch):
        """Two processes with different caches read the same model from S3, checked by SHA-256."""
        from api.services import documents
        from api.services.model_versions import ModelStore, model_key

        content = b"[TITLE]\nprueba F11\n[JUNCTIONS]\n[END]\n"
        sha = ModelStore.upload(content)
        assert s3.is_immutable(model_key(sha))
        routes = []
        for worker in ("w1", "w2"):
            monkeypatch.setenv("ALMACEN_CACHE_DIR", str(tmp_path / worker))
            routes.append(documents.local_path(documents.ref(model_key(sha)), sha, ".inp"))
        assert routes[0] != routes[1]
        assert all(r.read_bytes() == content for r in routes)
        # An altered cached copy is discarded and downloaded again
        routes[0].write_bytes(b"alterado")
        monkeypatch.setenv("ALMACEN_CACHE_DIR", str(tmp_path / "w1"))
        assert documents.local_path(documents.ref(model_key(sha)), sha, ".inp").read_bytes() == content


# ── Azure Blob (Azurite) ──────────────────────────────────────────────────
@pytest.fixture
def azure(monkeypatch):
    _requires("PRUEBA_AZURE_CONEXION")
    from api.services.storage.azure import AzureStorage

    monkeypatch.setenv("ALMACEN_TIPO", "azure")
    monkeypatch.setenv("ALMACEN_AZURE_CONEXION", os.environ["PRUEBA_AZURE_CONEXION"])
    monkeypatch.setenv("ALMACEN_AZURE_CONTENEDOR", f"aq-prueba-{uuid.uuid4().hex[:10]}")
    # Azurite does not implement immutability: the rest is tested without the lock
    monkeypatch.setenv("ALMACEN_BLOQUEO", "desactivado")
    storage_mod.reset()
    a = storage_mod.storage()
    assert isinstance(a, AzureStorage)
    a.prepare()
    yield a
    try:
        a._c.delete_container()
    finally:
        storage_mod.reset()


class TestAzure:
    def test_life_cycle(self, azure):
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
        azure.delete("reportes/a.pdf")  # deleting what does not exist does not fail

    def test_with_mandatory_lock_it_fails_closed(self, azure, monkeypatch):
        """Without version-level immutability (Azurite) a signed document is not accepted unlocked."""
        monkeypatch.setenv("ALMACEN_BLOQUEO", "obligatorio")
        storage_mod.reset()
        a = storage_mod.storage()
        with pytest.raises(StorageError, match="inmutabilidad"):
            a.prepare()
        with pytest.raises(StorageError):
            a.save("auditoria/firmados/x.pdf", b"%PDF", immutable=True)

    def test_same_flow_as_s3_for_a_model(self, azure, tmp_path, monkeypatch):
        from api.services import documents
        from api.services.model_versions import ModelStore, model_key

        monkeypatch.setenv("ALMACEN_CACHE_DIR", str(tmp_path / "cache"))
        content = b"[TITLE]\nprueba F11 azure\n[END]\n"
        sha = ModelStore.upload(content)
        assert ModelStore(None).read(sha) == content  # type: ignore[arg-type]
        path = documents.local_path(documents.ref(model_key(sha)), sha, ".inp")
        assert path.read_bytes() == content
