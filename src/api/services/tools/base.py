# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Base contract, provenance, anti-PII guards and registry for Aquality tools (E2a, HER).

Implements ``G-HER-01``..``G-HER-10``:

- Strict Pydantic v2 models (``extra="forbid"``) with semantic versioning and 64 KB output ceiling.
- Mandatory ``Provenance`` on every output (classification, model version/SHA-256, rules version,
  engine version, data timestamp, demo/seeded flags).
- Three-layer anti-personal-data protection covering subscribers, staff and signers:
  1. Schema check (``forbidden_fields_in_schema``) blocking personal-data and coordinate field names
     in both English and Spanish.
  2. Runtime value scan (``suspicious_values``) blocking emails, Colombian mobile numbers, IDs,
     professional license numbers and labeled personal names.
  3. Integration tests with real database rows (``tests/test_e2_no_personal_data.py``).
- Fail-closed recording into ``agent_ledger`` on every invocation (success, error, scope denial
  and invalid arguments).
"""

from __future__ import annotations

import logging
import re
import threading
import time
import uuid
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from api.core import rls
from api.services import agent_ledger

logger = logging.getLogger(__name__)

# "sin_datos": the query worked but there was nothing to report; never labelled as measured
Classification = Literal["medido", "importado", "simulado", "estimado", "sin_datos"]
AutonomyLevel = Literal["A0", "A1", "A2", "A3"]
ToolScope = Literal["herramientas:leer", "herramientas:calcular"]
ExecutionMode = Literal["sincrona", "tarea"]

PG_INT4_MAX = 2_147_483_647
MAX_OUTPUT_BYTES_DEFAULT = 64_000
MAX_OUTPUT_BYTES_HARD = 65_536

NS_TOOL_TASKS = uuid.uuid5(uuid.NAMESPACE_URL, "https://aquality.co/tool-tasks/v1")

_TOOL_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{2,63}$")
_SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_RULES_VERSION_RE = re.compile(r"^R-[0-9a-f]{12}$")

# Layer 1: forbidden field name tokens (Spanish and English) covering subscribers, staff, signers
# and coordinates. Matched as underscore-delimited tokens or exact field names.
_FORBIDDEN_EXACT_FIELDS = frozenset(
    {
        "name",
        "nombre",
        "file_name",
        "filename",
        "archivo_nombre",
        "nombre_archivo",
        "signer",
        "firmante",
        "first_name",
        "last_name",
        "full_name",
        "person_name",
        "signer_name",
        "subscriber_name",
        "customer_name",
        "client_name",
        "username",
        "user_name",
        "field_worker",
        "field_operator",
        "operator_name",
        "license_number",
        "professional_license",
        "matricula",
        "id_number",
        "national_id",
        "tax_id",
        "connection_id",
        "conexion_id",
        "consumption_m3",
        "consumo_m3",
        "billing_account",
        "coords",
        "coordinates",
        "coordenadas",
    }
)

_FORBIDDEN_TOKENS = frozenset(
    {
        # Spanish personal / subscriber / staff / signer / coordinate tokens
        "nombre",
        "apellido",
        "apellidos",
        "cedula",
        "documento",
        "nit",
        "direccion",
        "telefono",
        "celular",
        "correo",
        "email",
        "suscriptor",
        "cliente",
        "cuenta",
        "matricula",
        "latitud",
        "longitud",
        "lat",
        "lon",
        "lng",
        "supervisor",
        "cuadrilla",
        "contratista",
        # English equivalents
        "surname",
        "address",
        "phone",
        "mobile",
        "cellphone",
        "subscriber",
        "customer",
        "client",
        "account",
        "latitude",
        "longitude",
        "coordinate",
        "coordinates",
        "contractor",
    }
)

# Explicit safe field names that share a benign token (never personal data)
_ALLOWED_FIELD_EXCEPTIONS = frozenset(
    {
        "tool_name",
        "signer_profession",
        "billed_subscribers",
        "account_id",
    }
)

# Layer 2: runtime value scanners
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_CO_MOBILE_RE = re.compile(r"(?<!\d)(?:\+?57[\s.-]?)?3\d{2}[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")
# With or without thousands separators: "CC 1.020.304.050", "cédula No. 1020304050", "NIT 900.123.456-7"
_CO_ID_RE = re.compile(
    r"(?i)\b(?:c\.?\s*c\.?|c[eé]dula(?:\s+de\s+ciudadan[ií]a)?|nit)\s*(?:n(?:o|[uú]m(?:ero)?)?\s*[.°º]?)?\s*[:#.]?\s*"
    r"(?:\d{6,12}|\d{1,3}(?:[.,\s]\d{3}){2,3})(?:\s*-\s*\d)?(?!\d)"
)
# Hashes and task ids: ten digits in a row inside them are not a phone number
_HASH_OR_UUID_RE = re.compile(
    r"(?<![0-9A-Za-z])(?:[0-9a-f]{64}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?![0-9A-Za-z])"
)
_CO_LICENSE_RE = re.compile(
    r"(?i)(?:\b(?:matr[ií]cula|copnia|c\.?p\.?n\.?a\.?a\.?|t\.?\s*p\.?)\s*[:#.]?\s*[A-Z0-9]{2,8}[-/]\d{4,10}\b"
    r"|\b\d{5}-\d{5,6}\s*(?:COR|ANT|CUN|ATL|BOL|VAL|SAN|BOY|CAL|CAU|CES|CHO|HUI|MAG|MET|NAR|NDS|QUI|RIS|SUC|TOL|CND)\b)"
)
_LABELED_PERSON_RE = re.compile(
    r"(?i)\b(?:suscriptor|cliente|firmante|titular|propietario|ingeniero\s+responsable|operador)\s*[:#]\s*"
    r"[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)+"
)


class ToolError(RuntimeError):
    """Structured tool error translated to ``isError`` by MCP or callers."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def public_error(message: str) -> str:
    """Error text that can be shown: without database internals nor possible personal data."""
    if "psycopg" in message or "[SQL:" in message or "sqlalche.me" in message:
        return "Error interno de base de datos"
    if suspicious_values(message):
        return "Error interno (detalle omitido: podría contener datos personales)"
    return message[:500]


class ToolInput(BaseModel):
    """Base input model for all tools (rejects unknown arguments)."""

    model_config = ConfigDict(extra="forbid")


class Provenance(BaseModel):
    """Mandatory data lineage attached to every tool output (``G-HER-04``)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tool_name: str
    tool_version: str
    model_version_id: int | None = None
    model_sha256: str | None = None
    engine_version: str
    rules_version: str | None = None
    data_until: datetime | None = None
    computed_at: datetime
    classification: Classification
    is_demo_network: bool | None = None
    contains_seeded_telemetry: bool | None = None
    note: str | None = None

    @model_validator(mode="after")
    def _validate_formats(self) -> Provenance:
        if not _SEMVER_RE.match(self.tool_version):
            raise ValueError(f"Versión de herramienta no válida: {self.tool_version!r}")
        if self.model_sha256 is not None and not _SHA256_RE.match(self.model_sha256):
            raise ValueError("model_sha256 debe ser un SHA-256 hexadecimal de 64 caracteres")
        if self.rules_version is not None and not _RULES_VERSION_RE.match(self.rules_version):
            raise ValueError(f"rules_version debe cumplir R-<12 hex>: {self.rules_version!r}")
        return self


class ToolOutput(BaseModel):
    """Base output model for all tools (always includes ``provenance``)."""

    model_config = ConfigDict(extra="forbid")

    provenance: Provenance


class LaunchedTaskOutput(ToolOutput):
    """Standard output for long-running tools (``mode='tarea'``, ``G-HER-09``)."""

    task_id: str
    status: str
    poll_with: Literal["task_status"] = "task_status"
    reused: bool = False


def idempotency_key(
    tool_name: str,
    tool_version: str,
    organization_id: int,
    normalized_input: Mapping[str, Any],
) -> str:
    """Deterministic SHA-256 idempotency key per tool, version, organization and input (``G-HER-06``)."""
    return agent_ledger.sha256_canonical(
        {
            "h": tool_name,
            "v": tool_version,
            "o": int(organization_id),
            "e": dict(normalized_input),
        }
    )


def deterministic_task_id(idem_key: str, attempt: int = 0) -> str:
    """UUIDv5 Celery task id derived from the idempotency key and retry attempt (``G-HER-06``)."""
    return str(uuid.uuid5(NS_TOOL_TASKS, f"{idem_key}:{attempt}"))


def _is_forbidden_field(field_name: str) -> bool:
    lower = field_name.lower()
    if lower in _ALLOWED_FIELD_EXCEPTIONS:
        return False
    if lower in _FORBIDDEN_EXACT_FIELDS:
        return True
    tokens = set(lower.split("_"))
    return bool(tokens & _FORBIDDEN_TOKENS)


def forbidden_fields_in_schema(json_schema: Mapping[str, Any], prefix: str = "") -> list[str]:
    """Recursively inspects a JSON Schema and returns all paths with forbidden field names."""
    hits: list[str] = []

    def _walk(node: Any, path: str) -> None:
        if not isinstance(node, Mapping):
            return
        props = node.get("properties")
        if isinstance(props, Mapping):
            for key, sub in props.items():
                full = f"{path}.{key}" if path else str(key)
                if _is_forbidden_field(str(key)):
                    hits.append(full)
                _walk(sub, full)
        items = node.get("items")
        if isinstance(items, Mapping):
            _walk(items, f"{path}[]")
        elif isinstance(items, list):
            for idx, sub in enumerate(items):
                _walk(sub, f"{path}[{idx}]")
        for branch_key in ("anyOf", "oneOf", "allOf"):
            branches = node.get(branch_key)
            if isinstance(branches, list):
                for sub in branches:
                    _walk(sub, path)
        for defs_key in ("$defs", "definitions"):
            defs = node.get(defs_key)
            if isinstance(defs, Mapping):
                for def_name, sub in defs.items():
                    _walk(sub, f"{defs_key}.{def_name}")

    _walk(json_schema, prefix)
    return sorted(set(hits))


def suspicious_values(payload: Any, prefix: str = "") -> list[str]:
    """Scans all text values inside a tool output for potential personal data (Layer 2)."""
    findings: list[str] = []

    def _scan_text(text_val: str, path: str) -> None:
        text_val = _HASH_OR_UUID_RE.sub(" ", text_val)
        if _EMAIL_RE.search(text_val):
            findings.append(f"{path}: correo electrónico")
        if _CO_MOBILE_RE.search(text_val):
            findings.append(f"{path}: número celular")
        if _CO_ID_RE.search(text_val):
            findings.append(f"{path}: documento o NIT")
        if _CO_LICENSE_RE.search(text_val):
            findings.append(f"{path}: matrícula profesional")
        if _LABELED_PERSON_RE.search(text_val):
            findings.append(f"{path}: nombre personal etiquetado")

    def _walk(val: Any, path: str) -> None:
        if isinstance(val, BaseModel):
            _walk(val.model_dump(mode="json"), path)
        elif isinstance(val, Mapping):
            for k, v in val.items():
                next_path = f"{path}.{k}" if path else str(k)
                _walk(v, next_path)
        elif isinstance(val, (list, tuple)):
            for idx, item in enumerate(val):
                _walk(item, f"{path}[{idx}]")
        elif isinstance(val, str):
            _scan_text(val, path or "$")

    _walk(payload, prefix)
    return findings


class ToolDefinition(BaseModel):
    """Contract descriptor for a registered Aquality tool (``G-HER-03``)."""

    model_config = ConfigDict(arbitrary_types_allowed=True, extra="forbid")

    name: str
    title: str
    description: str
    version: str
    input_model: type[ToolInput]
    output_model: type[ToolOutput]
    scope: ToolScope
    level: AutonomyLevel
    mode: ExecutionMode
    read_only: bool
    requires_approval: bool
    celery_task: str | None = None
    execute: Callable[[Any, int], ToolOutput]
    max_output_bytes: int = Field(default=MAX_OUTPUT_BYTES_DEFAULT, ge=1024, le=MAX_OUTPUT_BYTES_HARD)

    @model_validator(mode="after")
    def _check_coherence(self) -> ToolDefinition:
        if not _TOOL_NAME_RE.match(self.name):
            raise ValueError(f"Nombre de herramienta inválido: {self.name!r}")
        if not _SEMVER_RE.match(self.version):
            raise ValueError(f"Versión semver inválida: {self.version!r}")
        if self.input_model.model_config.get("extra") != "forbid":
            raise ValueError(f"{self.name}: el esquema de entrada debe declarar extra='forbid'")
        if not issubclass(self.output_model, ToolOutput):
            raise ValueError(f"{self.name}: el esquema de salida debe heredar de ToolOutput")
        if "provenance" not in self.output_model.model_fields:
            raise ValueError(f"{self.name}: el esquema de salida debe incluir el campo 'provenance'")
        bad_fields = forbidden_fields_in_schema(self.output_model.model_json_schema())
        if bad_fields:
            raise ValueError(f"{self.name}: campos prohibidos en el esquema de salida: {', '.join(bad_fields)}")
        if self.mode == "tarea":
            if not self.celery_task:
                raise ValueError(f"{self.name}: mode='tarea' exige celery_task")
            if not issubclass(self.output_model, LaunchedTaskOutput):
                raise ValueError(f"{self.name}: mode='tarea' exige salida LaunchedTaskOutput")
        else:
            if self.celery_task is not None:
                raise ValueError(f"{self.name}: mode='sincrona' no debe declarar celery_task")
        if self.level == "A2" and not self.requires_approval:
            raise ValueError(f"{self.name}: nivel A2 exige requires_approval=True")
        if not self.read_only and not self.requires_approval:
            raise ValueError(f"{self.name}: una herramienta que escribe exige requires_approval=True")
        if self.scope == "herramientas:leer" and self.level not in ("A0", "A1"):
            raise ValueError(f"{self.name}: el alcance herramientas:leer solo admite niveles A0 o A1")
        return self

    def catalog_entry(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "version": self.version,
            "scope": self.scope,
            "level": self.level,
            "mode": self.mode,
            "read_only": self.read_only,
            "requires_approval": self.requires_approval,
            "celery_task": self.celery_task,
            "max_output_bytes": self.max_output_bytes,
        }

    def schemas_snapshot(self) -> dict[str, Any]:
        """Deterministic snapshot of contract metadata + JSON Schemas for golden contract tests."""
        return {
            "name": self.name,
            "version": self.version,
            "scope": self.scope,
            "level": self.level,
            "mode": self.mode,
            "read_only": self.read_only,
            "requires_approval": self.requires_approval,
            "celery_task": self.celery_task,
            "max_output_bytes": self.max_output_bytes,
            "input_schema": self.input_model.model_json_schema(),
            "output_schema": self.output_model.model_json_schema(),
        }


class ToolRegistry:
    """Single registry of Aquality tools (``G-HER-07``) with fail-closed ledger invocation."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, definition: ToolDefinition) -> ToolDefinition:
        if definition.name in self._tools:
            raise ValueError(f"La herramienta '{definition.name}' ya está registrada")
        self._tools[definition.name] = definition
        return definition

    def all(self) -> list[ToolDefinition]:
        return [self._tools[k] for k in sorted(self._tools)]

    def get(self, name: str) -> ToolDefinition:
        if name not in self._tools:
            raise KeyError(f"Herramienta no registrada: {name}")
        return self._tools[name]

    def catalog(self) -> list[dict[str, Any]]:
        return [tool.catalog_entry() for tool in self.all()]

    def invoke(
        self,
        name: str,
        raw_input: Mapping[str, Any],
        *,
        organization_id: int,
        granted_scopes: Iterable[str],
        execution_id: uuid.UUID | str | None = None,
        user_id: int | None = None,
        service_account_id: int | None = None,
        aborted: threading.Event | None = None,
    ) -> ToolOutput:
        """Validates scope + input, executes inside organization RLS, enforces anti-PII & size,
        and records the event in ``agent_ledger`` fail-closed (no ledger write => no output).
        """
        t0 = time.perf_counter()
        exec_id = str(uuid.UUID(str(execution_id))) if execution_id is not None else str(uuid.uuid4())
        definition = self.get(name)
        scopes = set(granted_scopes)

        raw_in_sha = agent_ledger.sha256_canonical(dict(raw_input)) if isinstance(raw_input, Mapping) else None
        event_type = agent_ledger.EVENT_TOOL_CALL
        is_error = False
        error_code: str | None = None
        idem_key: str | None = None
        in_sha: str | None = raw_in_sha
        out_sha: str | None = None
        rules_ver: str | None = None
        model_ver_id: int | None = None
        result: ToolOutput | None = None
        raised: BaseException | None = None

        try:
            if definition.scope not in scopes:
                event_type = agent_ledger.EVENT_ERROR
                is_error = True
                error_code = "insufficient_scope"
                raise ToolError(
                    "insufficient_scope",
                    f"Alcance insuficiente para '{definition.name}': se requiere '{definition.scope}'",
                )

            try:
                validated = definition.input_model.model_validate(dict(raw_input))
            except ValidationError as exc:
                event_type = agent_ledger.EVENT_ERROR
                is_error = True
                error_code = "invalid_arguments"
                raise ToolError(
                    "invalid_arguments",
                    f"Argumentos no válidos para '{definition.name}': {exc.errors()[0]['msg']}",
                ) from exc

            normalized = validated.model_dump(mode="json")
            in_sha = agent_ledger.sha256_canonical(normalized)
            idem_key = idempotency_key(definition.name, definition.version, organization_id, normalized)

            ctx = rls.for_organization(organization_id, user_id=user_id, service_account_id=service_account_id)
            with rls.context(ctx):
                candidate = definition.execute(validated, organization_id)

            if not isinstance(candidate, definition.output_model):
                event_type = agent_ledger.EVENT_ERROR
                is_error = True
                error_code = "invalid_output_type"
                raise ToolError(
                    "invalid_output_type",
                    f"La herramienta '{definition.name}' devolvió un tipo de salida inesperado",
                )

            dumped = candidate.model_dump(mode="json")
            serialized = agent_ledger.canonical_json(dumped)
            encoded_bytes = serialized.encode("utf-8")
            if len(encoded_bytes) > definition.max_output_bytes:
                event_type = agent_ledger.EVENT_ERROR
                is_error = True
                error_code = "output_too_large"
                raise ToolError(
                    "output_too_large",
                    f"Salida de '{definition.name}' excede el tope de {definition.max_output_bytes} bytes "
                    f"({len(encoded_bytes)} bytes)",
                )

            pii_hits = suspicious_values(dumped)
            if pii_hits:
                event_type = agent_ledger.EVENT_ERROR
                is_error = True
                error_code = "personal_data_blocked"
                raise ToolError(
                    "personal_data_blocked",
                    f"Salida bloqueada: posibles datos personales en {', '.join(pii_hits[:3])}",
                )

            out_sha = agent_ledger.sha256_text(serialized)
            rules_ver = candidate.provenance.rules_version
            model_ver_id = candidate.provenance.model_version_id
            result = candidate
        except ToolError as exc:
            is_error = True
            error_code = error_code or exc.code
            if event_type == agent_ledger.EVENT_TOOL_CALL and error_code in ("insufficient_scope", "invalid_arguments"):
                event_type = agent_ledger.EVENT_ERROR
            raised = exc
        except Exception as exc:  # noqa: BLE001 - whatever it is, it is recorded; its text never reaches the caller
            is_error = True
            error_code = "execution_error"
            logger.error(
                "Error al ejecutar la herramienta %s (ejecución %s): %s",
                definition.name,
                exec_id,
                public_error(str(exc)),
            )
            raised = ToolError(
                "execution_error", f"No se pudo ejecutar '{definition.name}' por un error interno (ejecución {exec_id})"
            )
        finally:
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            detail: dict[str, Any] = {"duration_ms": duration_ms}
            if aborted is not None and aborted.is_set():
                # The caller already received a timeout error; never record a misleading "success"
                event_type = agent_ledger.EVENT_ERROR
                is_error = True
                detail["completed_after_timeout"] = True
                if error_code is None:
                    error_code = "timeout_late_completion"
            if error_code is not None:
                detail["error_code"] = error_code
            # Fail-closed: if recording raises AgentLedgerWriteError, it overrides any result
            agent_ledger.record_event(
                organization_id=organization_id,
                execution_id=exec_id,
                event_type=event_type,
                user_id=user_id,
                service_account_id=service_account_id,
                tool_name=definition.name,
                tool_version=definition.version,
                idempotency_key=idem_key,
                input_sha256=in_sha,
                output_sha256=out_sha,
                is_error=is_error,
                rules_version=rules_ver,
                model_version_id=model_ver_id,
                detail=detail,
            )

        if raised is not None:
            raise raised
        assert result is not None
        return result
