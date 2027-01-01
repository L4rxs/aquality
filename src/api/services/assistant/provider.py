# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Which model answers, by configuration (E3a, ADR 0021).

Only ``local`` exists: a server with an OpenAI-compatible API in the operator's own network. There is no cloud provider,
and no test model either: the scripted one lives in ``tests/`` and cannot be turned on with a variable. Without a
complete configuration the assistant says that it is not available; it never falls back to another place.
"""

from __future__ import annotations

import ipaddress
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from core.config import settings

if TYPE_CHECKING:
    from pydantic_ai.models import Model

LOCAL = "local"
_INTERNAL_SUFFIXES = (".local", ".lan", ".internal", ".interno")


class ModelUnavailable(RuntimeError):
    """There is no model configured, or its configuration is not valid."""


def _is_internal(url: str) -> bool:
    """The address is of a private network: a container name, an internal domain or a private IP."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not host:
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return "." not in host or host.endswith(_INTERNAL_SUFFIXES)
    return address.is_private and not address.is_unspecified


def configured() -> bool:
    return (
        settings.assistant_provider == LOCAL
        and bool(settings.assistant_model_name)
        and _is_internal(settings.assistant_model_url)
    )


def build_model() -> Model:
    """Model of the configuration. The library is imported here: only the ``agents`` worker needs it."""
    if not configured():
        raise ModelUnavailable("El asistente no tiene un modelo configurado")
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    provider = OpenAIProvider(
        base_url=settings.assistant_model_url,
        api_key=settings.assistant_model_key.get_secret_value() or "sin-clave",
    )
    return OpenAIChatModel(settings.assistant_model_name, provider=provider)
