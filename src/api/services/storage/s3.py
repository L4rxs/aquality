# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Object storage with the S3 API (``ALMACEN_TIPO=s3``).

The same code serves SeaweedFS on your own servers (ADR 0015) and Amazon S3: only
``ALMACEN_S3_ENDPOINT`` (empty on AWS) and the credentials change. The bucket is created with
**object lock** (S3 Object Lock, which requires versioning): an immutable object is saved in
COMPLIANCE mode with a retention date, and not even the account owner can delete that version
or shorten the retention early.

S3 allows writing a new version on top of a locked object (the locked one is kept). This
storage refuses to do it: an immutable object only accepts the same content.
"""

from __future__ import annotations

import contextlib
import logging
import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from api.services.storage import (
    ImmutableObject,
    ObjectNotFound,
    StorageError,
    mandatory_block,
    retention_days,
    validate_key,
)

logger = logging.getLogger(__name__)

_ERRORS = (ClientError, BotoCoreError)


def _code(exc: Exception) -> str:
    response = getattr(exc, "response", None) or {}
    return str(response.get("Error", {}).get("Code", ""))


class S3Storage:
    """Objects in an S3 (or compatible) bucket."""

    kind = "s3"

    def __init__(
        self,
        bucket: str,
        *,
        endpoint: str | None = None,
        region: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        prefix: str = "",
    ) -> None:
        import boto3
        from botocore.config import Config

        if not bucket:
            raise StorageError("Falta ALMACEN_S3_BUCKET")
        self.bucket = bucket
        self.endpoint = endpoint or None
        self.region = region or "us-east-1"
        self.prefix = prefix.strip("/")
        style = "path" if self.endpoint else "auto"
        self._s3: Any = boto3.client(
            "s3",
            endpoint_url=self.endpoint,
            region_name=self.region,
            aws_access_key_id=access_key or None,
            aws_secret_access_key=secret_key or None,
            config=Config(
                s3={"addressing_style": style},
                retries={"max_attempts": 5, "mode": "standard"},
                connect_timeout=10,
                read_timeout=60,
            ),
        )

    @classmethod
    def from_env(cls) -> S3Storage:
        """Configuration from ``ALMACEN_S3_*`` and the standard AWS credentials."""
        return cls(
            os.getenv("ALMACEN_S3_BUCKET", ""),
            endpoint=os.getenv("ALMACEN_S3_ENDPOINT") or None,
            region=os.getenv("ALMACEN_S3_REGION") or os.getenv("AWS_DEFAULT_REGION") or None,
            access_key=os.getenv("ALMACEN_S3_ACCESS_KEY") or None,
            secret_key=os.getenv("ALMACEN_S3_SECRET_KEY") or None,
            prefix=os.getenv("ALMACEN_S3_PREFIJO", ""),
        )

    def _k(self, key: str) -> str:
        c = validate_key(key)
        return f"{self.prefix}/{c}" if self.prefix else c

    def save(self, key: str, data: bytes, *, immutable: bool = False, content_type: str | None = None) -> None:
        """Uploads the object; with ``immutable`` it locks it in COMPLIANCE mode."""
        if self.exists(key):
            if self.read(key) == data:
                if immutable and not self.is_immutable(key):
                    self._lock(key)
                return
            if self.is_immutable(key):
                raise ImmutableObject(f"El objeto {key} es inmutable y no se puede reemplazar")
        extra: dict[str, Any] = {}
        if content_type:
            extra["ContentType"] = content_type
        if immutable and mandatory_block():
            extra["ObjectLockMode"] = "COMPLIANCE"
            extra["ObjectLockRetainUntilDate"] = datetime.now(UTC) + timedelta(days=retention_days())
        try:
            self._s3.put_object(Bucket=self.bucket, Key=self._k(key), Body=data, **extra)
        except _ERRORS as exc:
            raise StorageError(f"No se pudo guardar {key} en S3 ({_code(exc) or type(exc).__name__})") from exc
        if immutable and mandatory_block() and not self.is_immutable(key):
            # Fails closed: no "immutable" object is left without a lock
            with contextlib.suppress(*_ERRORS):
                self._s3.delete_object(Bucket=self.bucket, Key=self._k(key))
            raise StorageError(f"El proveedor S3 no aplicó el bloqueo de objeto a {key}")

    def _lock(self, key: str) -> None:
        if not mandatory_block():
            return
        until = datetime.now(UTC) + timedelta(days=retention_days())
        try:
            self._s3.put_object_retention(
                Bucket=self.bucket, Key=self._k(key), Retention={"Mode": "COMPLIANCE", "RetainUntilDate": until}
            )
        except _ERRORS as exc:
            raise StorageError(f"No se pudo bloquear {key} ({_code(exc) or type(exc).__name__})") from exc

    def read(self, key: str) -> bytes:
        """Content of the current version."""
        try:
            r = self._s3.get_object(Bucket=self.bucket, Key=self._k(key))
            return bytes(r["Body"].read())
        except _ERRORS as exc:
            if _code(exc) in ("NoSuchKey", "404", "NotFound"):
                raise ObjectNotFound(f"No existe el objeto {key}") from exc
            raise StorageError(f"No se pudo leer {key} de S3 ({_code(exc) or type(exc).__name__})") from exc

    def exists(self, key: str) -> bool:
        """``HEAD`` of the object."""
        try:
            self._s3.head_object(Bucket=self.bucket, Key=self._k(key))
            return True
        except _ERRORS as exc:
            if _code(exc) in ("NoSuchKey", "404", "NotFound"):
                return False
            raise StorageError(f"No se pudo consultar {key} en S3 ({_code(exc) or type(exc).__name__})") from exc

    def delete(self, key: str) -> None:
        """Deletes the object if it has no current lock."""
        if not self.exists(key):
            return
        if self.is_immutable(key):
            raise ImmutableObject(f"El objeto {key} es inmutable y no se puede borrar")
        self._s3.delete_object(Bucket=self.bucket, Key=self._k(key))

    def list_items(self, prefix: str = "") -> Iterator[str]:
        """Keys with ``prefix`` (paginated)."""
        base = f"{self.prefix}/" if self.prefix else ""
        pages = self._s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=base + prefix)
        keys: list[str] = []
        for p in pages:
            keys.extend(o["Key"][len(base) :] for o in p.get("Contents", []))
        yield from sorted(keys)

    def is_immutable(self, key: str) -> bool:
        """True if the current version has a future retention or a legal hold."""
        try:
            r = self._s3.get_object_retention(Bucket=self.bucket, Key=self._k(key))
            until = r.get("Retention", {}).get("RetainUntilDate")
            if until is not None and until > datetime.now(UTC):
                return True
        except _ERRORS as exc:
            if _code(exc) not in (
                "NoSuchObjectLockConfiguration",
                "ObjectLockConfigurationNotFoundError",
                "InvalidRequest",
                "NoSuchKey",
                "404",
            ):
                raise StorageError(f"No se pudo leer la retención de {key} ({_code(exc)})") from exc
        try:
            lh = self._s3.get_object_legal_hold(Bucket=self.bucket, Key=self._k(key))
            return bool(lh.get("LegalHold", {}).get("Status") == "ON")
        except ClientError:
            return False

    def prepare(self) -> None:
        """Creates the bucket with object lock if it does not exist; checks the lock if it is mandatory."""
        try:
            self._s3.head_bucket(Bucket=self.bucket)
        except _ERRORS as exc:
            if _code(exc) not in ("404", "NoSuchBucket", "NotFound"):
                raise StorageError(f"No se pudo consultar el bucket {self.bucket} ({_code(exc)})") from exc
            args: dict[str, Any] = {"Bucket": self.bucket, "ObjectLockEnabledForBucket": True}
            if self.region != "us-east-1" and not self.endpoint:
                args["CreateBucketConfiguration"] = {"LocationConstraint": self.region}
            self._s3.create_bucket(**args)
            logger.info("Bucket %s creado con bloqueo de objetos", self.bucket)
        if mandatory_block():
            try:
                cfg = self._s3.get_object_lock_configuration(Bucket=self.bucket)
                is_active = cfg.get("ObjectLockConfiguration", {}).get("ObjectLockEnabled") == "Enabled"
            except ClientError:
                is_active = False
            if not is_active:
                raise StorageError(
                    f"El bucket {self.bucket} no tiene bloqueo de objetos (Object Lock): los documentos firmados "
                    "no quedarían inmutables. Cree el bucket con Object Lock o use ALMACEN_BLOQUEO=desactivado "
                    "solo en pruebas"
                )

    def description(self) -> str:
        """``s3:<endpoint>/<bucket>`` without credentials."""
        return f"s3:{self.endpoint or 'aws'}/{self.bucket}"
