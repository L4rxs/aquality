# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
E0b: hardening of the deployment, read from its files.

Valkey with a password, the client IP only from Caddy, and Martin out. What needs the deployment alive
(refusal without a password, forged IP in ``access_logs``) is checked by ``scripts/humo_produccion.sh``
and the "Producción" job of the CI.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
BACKEND = (
    "init",
    "api",
    "worker-general",
    "worker-sim",
    "worker-sim-interactivo",
    "worker-auditoria",
    "worker-agents",
    "worker-ml",
)


def _prod() -> dict[str, Any]:
    return yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))


class TestValkeyPassword:
    def test_every_backend_service_uses_it(self):
        services = _prod()["services"]
        for name in (*BACKEND, "beat", "flower"):
            url = services[name]["environment"]["REDIS_URL"]
            assert re.fullmatch(r"redis://:\$\{REDIS_PASSWORD:\?[^}]+\}@redis:6379/0", url), name

    def test_the_error_says_what_to_add_to_the_env(self):
        message = _prod()["services"]["api"]["environment"]["REDIS_URL"]
        assert "openssl rand -hex 32" in message and "GUIA_ACTUALIZACION.md" in message

    def test_the_password_is_not_in_the_process_arguments(self):
        redis = _prod()["services"]["redis"]
        script = redis["command"][-1]
        server = next(line for line in script.splitlines() if "redis-server" in line)
        assert "PASSWORD" not in server and "requirepass" not in server and server.endswith("- <<EOF")
        assert "requirepass $$REDIS_PASSWORD" in script

    def test_the_health_check_requires_the_answer(self):
        # redis-cli ends with 0 also after a NOAUTH
        assert _prod()["services"]["redis"]["healthcheck"]["test"] == ["CMD-SHELL", "redis-cli ping | grep -q PONG"]

    def test_the_queue_volume_is_the_same(self):
        """Updating keeps the waiting tasks: same volume and same persistence as before."""
        redis = _prod()["services"]["redis"]
        assert redis["volumes"] == ["valkey_data:/data"]
        assert "--appendonly yes" in redis["command"][-1]

    @pytest.mark.skipif(shutil.which("sh") is None, reason="sin sh")
    @pytest.mark.parametrize("password", ["", "GENERAR_CON_OPENSSL_RAND_HEX_32", "con@arroba", "con espacio", "a/b"])
    def test_a_useless_password_does_not_start(self, password):
        script = _prod()["services"]["redis"]["command"][-1].replace("$$", "$")
        r = subprocess.run(
            ["sh", "-ec", script],
            env={"PATH": os.environ["PATH"], "REDIS_PASSWORD": password},
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert r.returncode == 1 and "openssl rand -hex 32" in r.stderr
        assert not password or password not in r.stderr

    def test_example_and_scripts(self):
        example = (ROOT / ".env.example").read_text(encoding="utf-8")
        assert re.search(r"^REDIS_PASSWORD=GENERAR_CON", example, re.M)
        assert "REDIS_PASSWORD" in (ROOT / "scripts" / "rotate-secrets.sh").read_text(encoding="utf-8")
        assert "NOAUTH" in (ROOT / "scripts" / "humo_produccion.sh").read_text(encoding="utf-8")


class TestClientIp:
    def test_the_image_does_not_trust_everyone(self):
        dockerfile = (ROOT / "Dockerfile.prod").read_text(encoding="utf-8")
        command = next(line for line in dockerfile.splitlines() if line.startswith('CMD ["uvicorn"'))
        assert "--proxy-headers" in command and "--forwarded-allow-ips" not in command

    def test_the_api_only_trusts_the_fixed_address_of_caddy(self):
        c = _prod()
        prefix = "${EDGE_NETWORK_PREFIX:-10.213.77}"
        assert c["services"]["api"]["environment"]["FORWARDED_ALLOW_IPS"] == f"${{FORWARDED_ALLOW_IPS:-{prefix}.10}}"
        assert c["services"]["caddy"]["networks"] == {"edge": {"ipv4_address": f"{prefix}.10"}}
        # Docker hands out the other addresses from .128: nobody can receive Caddy's
        assert c["networks"]["edge"]["ipam"]["config"] == [{"subnet": f"{prefix}.0/24", "ip_range": f"{prefix}.128/25"}]

    def test_caddy_only_reaches_what_it_publishes(self):
        services = _prod()["services"]
        on_edge = {name for name, s in services.items() if "edge" in (s.get("networks") or {})}
        assert on_edge == {"caddy", "api", "frontend-hub", "grafana", "uptime-kuma"}

    def test_uvicorn_ignores_a_forged_header(self):
        from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

        async def client_seen(peer: str, trusted: str) -> str:
            seen: list[str] = []

            async def app(scope, _receive, _send):
                seen.append(scope["client"][0])

            headers = [(b"x-forwarded-for", b"203.0.113.66")]
            scope: Any = {"type": "http", "client": (peer, 1), "headers": headers, "scheme": "http"}
            await ProxyHeadersMiddleware(app, trusted_hosts=trusted)(scope, None, None)  # type: ignore[arg-type]
            return seen[0]

        import asyncio

        assert asyncio.run(client_seen("10.213.77.1", "10.213.77.10")) == "10.213.77.1"
        assert asyncio.run(client_seen("10.213.77.10", "10.213.77.10")) == "203.0.113.66"

    def test_the_restoration_drill_uses_another_network(self):
        drill = (ROOT / "scripts" / "prueba_restauracion.sh").read_text(encoding="utf-8")
        assert re.search(r"EDGE_NETWORK_PREFIX=.*10\.213\.78", drill)

    def test_the_restoration_drill_does_not_use_the_domain_of_the_real_install(self):
        """E0e: with a DOMAIN in the .env, Caddy had no certificate for localhost and the drill always failed."""
        drill = (ROOT / "scripts" / "prueba_restauracion.sh").read_text(encoding="utf-8")
        before_restoring = drill.split('scripts/restore.sh" --si')[0]
        assert "export DOMAIN=localhost" in before_restoring
        assert 'export PUBLIC_URL="$BASE_PRUEBA"' in before_restoring
        restore = (ROOT / "scripts" / "restore.sh").read_text(encoding="utf-8")
        assert 'ORIGEN="${ORIGEN#local:}"' in restore.split('PAQUETE="${ORIGEN##*/}"')[0]


class TestWithoutMartin:
    def test_no_service_port_or_variable_is_left(self):
        for name in (
            "docker-compose.prod.yml",
            "docker-compose.yml",
            "scripts/compose.prueba-restauracion.yml",
            "Caddyfile",
            ".env.example",
            ".github/workflows/ci.yml",
            "THIRD_PARTY_NOTICES.md",
        ):
            left = re.sub(r"AQUALITY_MARTIN_URL", "", (ROOT / name).read_text(encoding="utf-8"))
            assert "martin" not in left.lower(), name
        assert not (ROOT / "martin").exists()

    def test_the_browser_address_does_not_change(self):
        assert _prod()["services"]["frontend-hub"]["environment"]["AQUALITY_MARTIN_URL"] == "/tiles"


def test_only_the_api_has_the_statement_limit():
    for name, s in _prod()["services"].items():
        assert ("DB_STATEMENT_TIMEOUT_MS" in (s.get("environment") or {})) == (name == "api"), name
