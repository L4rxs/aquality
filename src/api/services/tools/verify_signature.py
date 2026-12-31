# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tool ``verify_signature``: verifies a signed document by SHA-256 without personal data."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from api.core.tool_session import organization_session
from api.services import signature
from api.services.tools.base import ToolDefinition, ToolInput, ToolOutput
from api.services.tools.provenance import SQL_ENGINE_VERSION, build_provenance

TOOL_NAME = "verify_signature"
TOOL_VERSION = "1.0.0"


class VerifySignatureInput(ToolInput):
    """Input parameters for ``verify_signature``."""

    fingerprint: str = Field(
        ...,
        pattern="^[0-9a-f]{64}$",
        description="Huella SHA-256 hexadecimal (64 caracteres en minúscula) de la firma del documento",
    )


class VerifySignatureOutput(ToolOutput):
    """Verification result omitting signer name and professional license number."""

    found: bool
    is_valid: bool
    document_type: str | None = None
    title: str | None = None
    status: str | None = None
    signed_at: datetime | None = None
    signer_profession: str | None = None
    rules_version: str | None = None
    endorsed_rules: bool | None = None
    voided_at: datetime | None = None
    replaced: bool = False


def _parse_iso(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        return datetime.fromisoformat(val)
    except ValueError:
        return None


def _execute(inp: VerifySignatureInput, organization_id: int) -> VerifySignatureOutput:
    with organization_session(organization_id) as db:
        data = signature.verify(db, inp.fingerprint)
        if data is None:
            prov = build_provenance(
                tool_name=TOOL_NAME,
                tool_version=TOOL_VERSION,
                classification="importado",
                engine_version=SQL_ENGINE_VERSION,
                note="No se encontró ningún documento firmado con esa huella dentro de la organización.",
            )
            return VerifySignatureOutput(
                found=False,
                is_valid=False,
                provenance=prov,
            )

        raw_signer = data.get("signer")
        signer = raw_signer if isinstance(raw_signer, dict) else {}
        profession = signer.get("profession") or signer.get("profesion")
        signed_at = _parse_iso(data.get("signed_at"))
        voided_at = _parse_iso(data.get("voided_at"))
        rules_ver = str(data["rules_version"]) if data.get("rules_version") else None

        prov = build_provenance(
            tool_name=TOOL_NAME,
            tool_version=TOOL_VERSION,
            classification="importado",
            engine_version=SQL_ENGINE_VERSION,
            rules_version=rules_ver,
            data_until=signed_at,
        )
        return VerifySignatureOutput(
            found=True,
            is_valid=bool(data["is_valid"]),
            document_type=str(data["document"]) if data.get("document") is not None else None,
            title=str(data["title"]) if data.get("title") is not None else None,
            status=str(data["status"]) if data.get("status") is not None else None,
            signed_at=signed_at,
            signer_profession=str(profession) if profession is not None else None,
            rules_version=rules_ver,
            endorsed_rules=bool(data["endorsed_rules"]) if data.get("endorsed_rules") is not None else None,
            voided_at=voided_at,
            replaced=data.get("replaced_by") is not None,
            provenance=prov,
        )


DEFINITION = ToolDefinition(
    name=TOOL_NAME,
    title="Verificar firma electrónica de documento",
    description=(
        "Verifica la validez, estado, fechas, versión de reglas y profesión del firmante de un documento "
        "firmado dentro de la organización actual. Nunca devuelve el nombre ni la matrícula profesional del firmante."
    ),
    version=TOOL_VERSION,
    input_model=VerifySignatureInput,
    output_model=VerifySignatureOutput,
    scope="herramientas:leer",
    level="A0",
    mode="sincrona",
    read_only=True,
    requires_approval=False,
    execute=_execute,
)
