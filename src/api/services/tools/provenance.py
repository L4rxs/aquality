# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Helpers to build real ``Provenance`` records for Aquality tools (``G-HER-04``)."""

from __future__ import annotations

from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as pkg_version
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.services import documents, model_versions, rule_endorsements
from api.services.tools.base import Classification, Provenance, ToolError

SQL_ENGINE_VERSION = "Aquality SQL / PostgreSQL 18"


def hydraulic_engine_version() -> str:
    """Returns the installed WNTR/EPANET engine version without importing WNTR eagerly."""
    try:
        wntr_ver = pkg_version("wntr")
    except PackageNotFoundError:
        wntr_ver = "desconocida"
    return f"WNTR {wntr_ver} / EPANET 2.2"


def current_rules_version(db: Session) -> str | None:
    """Current ``R-<12 hex>`` rules version, or None if no rules exist."""
    try:
        ver = rule_endorsements.current_version(db)
        return ver or None
    except SQLAlchemyError, ValueError, LookupError:
        return None


def network_provenance_info(db: Session, network_id: int, *, require_model: bool = False) -> dict[str, Any]:
    """Reads real network metadata (code, is_demo, active model_version_id and SHA-256) under RLS.

    Raises ``ToolError`` if the network is not visible in the current organization or if
    ``require_model=True`` and the network has no active model.
    """
    row = (
        db.execute(
            text("""
            SELECT n.id, n.code, n.is_demo, n.model_version_id, mv.sha256 AS model_sha256
              FROM networks n
              LEFT JOIN model_versions mv ON mv.id = n.model_version_id
             WHERE n.id = :rid
        """),
            {"rid": int(network_id)},
        )
        .mappings()
        .first()
    )
    if row is None:
        raise ToolError("not_found", f"La red {network_id} no existe o no pertenece a su organización")

    model_version_id = int(row["model_version_id"]) if row["model_version_id"] is not None else None
    model_sha256 = str(row["model_sha256"]) if row["model_sha256"] is not None else None

    if model_sha256 is None and require_model:
        path = model_versions.active_path_in(db, str(row["code"]))
        if path.is_file():
            model_sha256 = documents.sha256_bytes(path.read_bytes())

    if require_model and model_sha256 is None:
        raise ToolError("no_active_model", f"La red {network_id} no tiene un modelo hidráulico activo")

    return {
        "network_id": int(row["id"]),
        "code": str(row["code"]),
        "is_demo": bool(row["is_demo"]),
        "model_version_id": model_version_id,
        "model_sha256": model_sha256,
    }


def model_version_of(db: Session, network_id: int, model_sha256: str) -> int | None:
    """Version of the network whose file has that SHA-256 (the most recent one, if it was restored)."""
    found = db.execute(
        text("SELECT max(id) FROM model_versions WHERE network_id = :r AND sha256 = :s"),
        {"r": int(network_id), "s": model_sha256},
    ).scalar()
    return int(found) if found is not None else None


def build_provenance(
    *,
    tool_name: str,
    tool_version: str,
    classification: Classification,
    engine_version: str,
    model_version_id: int | None = None,
    model_sha256: str | None = None,
    rules_version: str | None = None,
    data_until: datetime | None = None,
    is_demo_network: bool | None = None,
    contains_seeded_telemetry: bool | None = None,
    note: str | None = None,
) -> Provenance:
    """Constructs an immutable ``Provenance`` stamped with current UTC server time."""
    return Provenance(
        tool_name=tool_name,
        tool_version=tool_version,
        model_version_id=model_version_id,
        model_sha256=model_sha256,
        engine_version=engine_version,
        rules_version=rules_version,
        data_until=data_until,
        computed_at=datetime.now(UTC),
        classification=classification,
        is_demo_network=is_demo_network,
        contains_seeded_telemetry=contains_seeded_telemetry,
        note=note,
    )
