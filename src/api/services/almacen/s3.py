# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Almacén de objetos con la API de S3 (``ALMACEN_TIPO=s3``).

El mismo código sirve para SeaweedFS en servidores propios (ADR 0015) y para
Amazon S3: solo cambian ``ALMACEN_S3_ENDPOINT`` (vacío en AWS) y las
credenciales. El bucket se crea con **bloqueo de objetos** (S3 Object Lock,
que obliga a tener versiones): un objeto inmutable se guarda en modo
COMPLIANCE con fecha de retención, y ni el dueño de la cuenta puede borrar esa
versión ni acortar la retención antes de tiempo.

S3 permite escribir una versión nueva encima de un objeto bloqueado (la
bloqueada se conserva). Este almacén se niega a hacerlo: un objeto
inmutable solo acepta el mismo contenido.
"""

from __future__ import annotations

import contextlib
import logging
import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from api.services.almacen import (
    AlmacenError,
    ObjetoInmutable,
    ObjetoNoEncontrado,
    bloqueo_obligatorio,
    retencion_dias,
    validar_clave,
)

logger = logging.getLogger(__name__)

_ERRORES = (ClientError, BotoCoreError)


def _codigo(exc: Exception) -> str:
    respuesta = getattr(exc, "response", None) or {}
    return str(respuesta.get("Error", {}).get("Code", ""))


class AlmacenS3:
    """Objetos en un bucket S3 (o compatible)."""

    tipo = "s3"

    def __init__(
        self,
        bucket: str,
        *,
        endpoint: str | None = None,
        region: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        prefijo: str = "",
    ) -> None:
        import boto3
        from botocore.config import Config

        if not bucket:
            raise AlmacenError("Falta ALMACEN_S3_BUCKET")
        self.bucket = bucket
        self.endpoint = endpoint or None
        self.region = region or "us-east-1"
        self.prefijo = prefijo.strip("/")
        estilo = "path" if self.endpoint else "auto"
        self._s3: Any = boto3.client(
            "s3",
            endpoint_url=self.endpoint,
            region_name=self.region,
            aws_access_key_id=access_key or None,
            aws_secret_access_key=secret_key or None,
            config=Config(
                s3={"addressing_style": estilo},
                retries={"max_attempts": 5, "mode": "standard"},
                connect_timeout=10,
                read_timeout=60,
            ),
        )

    @classmethod
    def desde_entorno(cls) -> AlmacenS3:
        """Configuración desde ``ALMACEN_S3_*`` y las credenciales estándar de AWS."""
        return cls(
            os.getenv("ALMACEN_S3_BUCKET", ""),
            endpoint=os.getenv("ALMACEN_S3_ENDPOINT") or None,
            region=os.getenv("ALMACEN_S3_REGION") or os.getenv("AWS_DEFAULT_REGION") or None,
            access_key=os.getenv("ALMACEN_S3_ACCESS_KEY") or None,
            secret_key=os.getenv("ALMACEN_S3_SECRET_KEY") or None,
            prefijo=os.getenv("ALMACEN_S3_PREFIJO", ""),
        )

    def _k(self, clave: str) -> str:
        c = validar_clave(clave)
        return f"{self.prefijo}/{c}" if self.prefijo else c

    def guardar(self, clave: str, datos: bytes, *, inmutable: bool = False, tipo_contenido: str | None = None) -> None:
        """Sube el objeto; con ``inmutable`` lo bloquea en modo COMPLIANCE."""
        if self.existe(clave):
            if self.leer(clave) == datos:
                if inmutable and not self.es_inmutable(clave):
                    self._bloquear(clave)
                return
            if self.es_inmutable(clave):
                raise ObjetoInmutable(f"El objeto {clave} es inmutable y no se puede reemplazar")
        extra: dict[str, Any] = {}
        if tipo_contenido:
            extra["ContentType"] = tipo_contenido
        if inmutable and bloqueo_obligatorio():
            extra["ObjectLockMode"] = "COMPLIANCE"
            extra["ObjectLockRetainUntilDate"] = datetime.now(UTC) + timedelta(days=retencion_dias())
        try:
            self._s3.put_object(Bucket=self.bucket, Key=self._k(clave), Body=datos, **extra)
        except _ERRORES as exc:
            raise AlmacenError(f"No se pudo guardar {clave} en S3 ({_codigo(exc) or type(exc).__name__})") from exc
        if inmutable and bloqueo_obligatorio() and not self.es_inmutable(clave):
            # Falla cerrado: no queda un objeto "inmutable" sin bloqueo
            with contextlib.suppress(*_ERRORES):
                self._s3.delete_object(Bucket=self.bucket, Key=self._k(clave))
            raise AlmacenError(f"El proveedor S3 no aplicó el bloqueo de objeto a {clave}")

    def _bloquear(self, clave: str) -> None:
        if not bloqueo_obligatorio():
            return
        hasta = datetime.now(UTC) + timedelta(days=retencion_dias())
        try:
            self._s3.put_object_retention(
                Bucket=self.bucket, Key=self._k(clave), Retention={"Mode": "COMPLIANCE", "RetainUntilDate": hasta}
            )
        except _ERRORES as exc:
            raise AlmacenError(f"No se pudo bloquear {clave} ({_codigo(exc) or type(exc).__name__})") from exc

    def leer(self, clave: str) -> bytes:
        """Contenido de la versión vigente."""
        try:
            r = self._s3.get_object(Bucket=self.bucket, Key=self._k(clave))
            return bytes(r["Body"].read())
        except _ERRORES as exc:
            if _codigo(exc) in ("NoSuchKey", "404", "NotFound"):
                raise ObjetoNoEncontrado(f"No existe el objeto {clave}") from exc
            raise AlmacenError(f"No se pudo leer {clave} de S3 ({_codigo(exc) or type(exc).__name__})") from exc

    def existe(self, clave: str) -> bool:
        """``HEAD`` del objeto."""
        try:
            self._s3.head_object(Bucket=self.bucket, Key=self._k(clave))
            return True
        except _ERRORES as exc:
            if _codigo(exc) in ("NoSuchKey", "404", "NotFound"):
                return False
            raise AlmacenError(f"No se pudo consultar {clave} en S3 ({_codigo(exc) or type(exc).__name__})") from exc

    def borrar(self, clave: str) -> None:
        """Borra el objeto si no tiene bloqueo vigente."""
        if not self.existe(clave):
            return
        if self.es_inmutable(clave):
            raise ObjetoInmutable(f"El objeto {clave} es inmutable y no se puede borrar")
        self._s3.delete_object(Bucket=self.bucket, Key=self._k(clave))

    def listar(self, prefijo: str = "") -> Iterator[str]:
        """Claves con ``prefijo`` (paginadas)."""
        base = f"{self.prefijo}/" if self.prefijo else ""
        paginas = self._s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=base + prefijo)
        claves: list[str] = []
        for p in paginas:
            claves.extend(o["Key"][len(base) :] for o in p.get("Contents", []))
        yield from sorted(claves)

    def es_inmutable(self, clave: str) -> bool:
        """True si la versión vigente tiene retención futura o retención legal."""
        try:
            r = self._s3.get_object_retention(Bucket=self.bucket, Key=self._k(clave))
            hasta = r.get("Retention", {}).get("RetainUntilDate")
            if hasta is not None and hasta > datetime.now(UTC):
                return True
        except _ERRORES as exc:
            if _codigo(exc) not in (
                "NoSuchObjectLockConfiguration",
                "ObjectLockConfigurationNotFoundError",
                "InvalidRequest",
                "NoSuchKey",
                "404",
            ):
                raise AlmacenError(f"No se pudo leer la retención de {clave} ({_codigo(exc)})") from exc
        try:
            lh = self._s3.get_object_legal_hold(Bucket=self.bucket, Key=self._k(clave))
            return bool(lh.get("LegalHold", {}).get("Status") == "ON")
        except ClientError:
            return False

    def preparar(self) -> None:
        """Crea el bucket con bloqueo de objetos si no existe; comprueba el bloqueo si es obligatorio."""
        try:
            self._s3.head_bucket(Bucket=self.bucket)
        except _ERRORES as exc:
            if _codigo(exc) not in ("404", "NoSuchBucket", "NotFound"):
                raise AlmacenError(f"No se pudo consultar el bucket {self.bucket} ({_codigo(exc)})") from exc
            args: dict[str, Any] = {"Bucket": self.bucket, "ObjectLockEnabledForBucket": True}
            if self.region != "us-east-1" and not self.endpoint:
                args["CreateBucketConfiguration"] = {"LocationConstraint": self.region}
            self._s3.create_bucket(**args)
            logger.info("Bucket %s creado con bloqueo de objetos", self.bucket)
        if bloqueo_obligatorio():
            try:
                cfg = self._s3.get_object_lock_configuration(Bucket=self.bucket)
                activo = cfg.get("ObjectLockConfiguration", {}).get("ObjectLockEnabled") == "Enabled"
            except ClientError:
                activo = False
            if not activo:
                raise AlmacenError(
                    f"El bucket {self.bucket} no tiene bloqueo de objetos (Object Lock): los documentos firmados "
                    "no quedarían inmutables. Cree el bucket con Object Lock o use ALMACEN_BLOQUEO=desactivado "
                    "solo en pruebas"
                )

    def descripcion(self) -> str:
        """``s3:<endpoint>/<bucket>`` sin credenciales."""
        return f"s3:{self.endpoint or 'aws'}/{self.bucket}"
