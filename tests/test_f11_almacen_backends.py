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

from api.services import almacen as almacen_mod
from api.services.almacen import AlmacenError, ObjetoInmutable, ObjetoNoEncontrado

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
    from api.services.almacen.s3 import AlmacenS3

    bucket = f"aq-prueba-{uuid.uuid4().hex[:10]}"
    monkeypatch.setenv("ALMACEN_TIPO", "s3")
    monkeypatch.setenv("ALMACEN_S3_ENDPOINT", os.environ["PRUEBA_S3_ENDPOINT"])
    monkeypatch.setenv("ALMACEN_S3_ACCESS_KEY", os.environ["PRUEBA_S3_ACCESS_KEY"])
    monkeypatch.setenv("ALMACEN_S3_SECRET_KEY", os.environ["PRUEBA_S3_SECRET_KEY"])
    monkeypatch.setenv("ALMACEN_S3_BUCKET", bucket)
    monkeypatch.setenv("ALMACEN_S3_PREFIJO", "aquality")
    monkeypatch.setenv("ALMACEN_BLOQUEO", "obligatorio")
    monkeypatch.setenv("ALMACEN_RETENCION_DIAS", "1")  # el servidor de prueba es efímero
    almacen_mod.reiniciar()
    a = almacen_mod.almacen()
    assert isinstance(a, AlmacenS3)
    a.preparar()
    yield a
    almacen_mod.reiniciar()


class TestS3:
    def test_ciclo_de_vida_mutable(self, s3):
        s3.guardar("reportes/a.pdf", b"uno", tipo_contenido="application/pdf")
        assert s3.existe("reportes/a.pdf") and s3.leer("reportes/a.pdf") == b"uno"
        s3.guardar("reportes/a.pdf", b"dos")
        s3.guardar("reportes/sub/b.pdf", b"tres")
        assert s3.leer("reportes/a.pdf") == b"dos"
        assert list(s3.listar("reportes/")) == ["reportes/a.pdf", "reportes/sub/b.pdf"]
        assert not s3.es_inmutable("reportes/a.pdf")
        s3.borrar("reportes/a.pdf")
        assert not s3.existe("reportes/a.pdf")
        with pytest.raises(ObjetoNoEncontrado):
            s3.leer("reportes/a.pdf")
        # El prefijo de la instalación aísla las claves dentro del bucket
        crudo = s3._s3.list_objects_v2(Bucket=s3.bucket)["Contents"]
        assert {o["Key"] for o in crudo} == {"aquality/reportes/sub/b.pdf"}

    def test_firmado_queda_bloqueado_en_el_servidor(self, s3):
        clave = "auditoria/firmados/dictamen_AUD-PRUEBA_firmado.pdf"
        s3.guardar(clave, b"%PDF firmado", inmutable=True)
        assert s3.es_inmutable(clave)
        s3.guardar(clave, b"%PDF firmado", inmutable=True)  # mismo contenido: idempotente
        with pytest.raises(ObjetoInmutable):
            s3.guardar(clave, b"%PDF alterado")
        with pytest.raises(ObjetoInmutable):
            s3.borrar(clave)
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
        assert s3.leer(clave) == b"%PDF firmado"

    def test_bloquear_despues_un_objeto_ya_subido(self, s3):
        s3.guardar("auditoria/firmados/x.pdf", b"%PDF")
        assert not s3.es_inmutable("auditoria/firmados/x.pdf")
        s3.guardar("auditoria/firmados/x.pdf", b"%PDF", inmutable=True)
        assert s3.es_inmutable("auditoria/firmados/x.pdf")

    def test_bucket_sin_object_lock_falla_cerrado(self, s3, monkeypatch):
        sin_lock = f"aq-sinlock-{uuid.uuid4().hex[:8]}"
        s3._s3.create_bucket(Bucket=sin_lock)
        monkeypatch.setenv("ALMACEN_S3_BUCKET", sin_lock)
        almacen_mod.reiniciar()
        with pytest.raises(AlmacenError, match="Object Lock"):
            almacen_mod.almacen().preparar()

    def test_modelo_activo_sin_volumen_compartido(self, s3, tmp_path, monkeypatch):
        """Dos procesos con cachés distintas leen el mismo modelo desde S3, verificado por SHA-256."""
        from api.services import documentos
        from api.services.modelos import ModelStore, clave_modelo

        contenido = b"[TITLE]\nprueba F11\n[JUNCTIONS]\n[END]\n"
        sha = ModelStore.subir(contenido)
        assert s3.es_inmutable(clave_modelo(sha))
        rutas = []
        for worker in ("w1", "w2"):
            monkeypatch.setenv("ALMACEN_CACHE_DIR", str(tmp_path / worker))
            rutas.append(documentos.ruta_local(documentos.ref(clave_modelo(sha)), sha, ".inp"))
        assert rutas[0] != rutas[1]
        assert all(r.read_bytes() == contenido for r in rutas)
        # Una copia en caché alterada se descarta y se vuelve a bajar
        rutas[0].write_bytes(b"alterado")
        monkeypatch.setenv("ALMACEN_CACHE_DIR", str(tmp_path / "w1"))
        assert documentos.ruta_local(documentos.ref(clave_modelo(sha)), sha, ".inp").read_bytes() == contenido


# ── Azure Blob (Azurite) ──────────────────────────────────────────────────
@pytest.fixture
def azure(monkeypatch):
    _requiere("PRUEBA_AZURE_CONEXION")
    from api.services.almacen.azure import AlmacenAzure

    monkeypatch.setenv("ALMACEN_TIPO", "azure")
    monkeypatch.setenv("ALMACEN_AZURE_CONEXION", os.environ["PRUEBA_AZURE_CONEXION"])
    monkeypatch.setenv("ALMACEN_AZURE_CONTENEDOR", f"aq-prueba-{uuid.uuid4().hex[:10]}")
    # Azurite no implementa la inmutabilidad: el resto se prueba sin bloqueo
    monkeypatch.setenv("ALMACEN_BLOQUEO", "desactivado")
    almacen_mod.reiniciar()
    a = almacen_mod.almacen()
    assert isinstance(a, AlmacenAzure)
    a.preparar()
    yield a
    try:
        a._c.delete_container()
    finally:
        almacen_mod.reiniciar()


class TestAzure:
    def test_ciclo_de_vida(self, azure):
        azure.guardar("reportes/a.pdf", b"uno", tipo_contenido="application/pdf")
        assert azure.existe("reportes/a.pdf") and azure.leer("reportes/a.pdf") == b"uno"
        azure.guardar("reportes/a.pdf", b"dos")
        azure.guardar("reportes/sub/b.pdf", b"tres")
        azure.guardar("auditoria/c.pdf", b"cuatro")
        assert azure.leer("reportes/a.pdf") == b"dos"
        assert list(azure.listar("reportes/")) == ["reportes/a.pdf", "reportes/sub/b.pdf"]
        azure.borrar("reportes/a.pdf")
        assert not azure.existe("reportes/a.pdf")
        with pytest.raises(ObjetoNoEncontrado):
            azure.leer("reportes/a.pdf")
        azure.borrar("reportes/a.pdf")  # borrar lo que no existe no falla

    def test_con_bloqueo_obligatorio_falla_cerrado(self, azure, monkeypatch):
        """Sin inmutabilidad por versión (Azurite) no se acepta un documento firmado sin bloqueo."""
        monkeypatch.setenv("ALMACEN_BLOQUEO", "obligatorio")
        almacen_mod.reiniciar()
        a = almacen_mod.almacen()
        with pytest.raises(AlmacenError, match="inmutabilidad"):
            a.preparar()
        with pytest.raises(AlmacenError):
            a.guardar("auditoria/firmados/x.pdf", b"%PDF", inmutable=True)

    def test_mismo_flujo_que_s3_para_un_modelo(self, azure, tmp_path, monkeypatch):
        from api.services import documentos
        from api.services.modelos import ModelStore, clave_modelo

        monkeypatch.setenv("ALMACEN_CACHE_DIR", str(tmp_path / "cache"))
        contenido = b"[TITLE]\nprueba F11 azure\n[END]\n"
        sha = ModelStore.subir(contenido)
        assert ModelStore(None).leer(sha) == contenido  # type: ignore[arg-type]
        ruta = documentos.ruta_local(documentos.ref(clave_modelo(sha)), sha, ".inp")
        assert ruta.read_bytes() == contenido
