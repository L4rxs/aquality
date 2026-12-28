"""
Step 0 of F4: fixes of the F0.5 findings (check on the user's PC). It checks the
configuration without starting containers; the real in-place restore runs in CI (production job)
and was checked by hand with Docker (see the F4 record in the plan).
"""

import os
import re
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def _compose(name: str) -> dict:
    return yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))


def _bash(cmd: str, env: dict | None = None) -> subprocess.CompletedProcess:
    environment = {k: v for k, v in os.environ.items() if not k.startswith(("RESPALDO_", "COMPOSE_"))}
    environment.update(env or {})
    return subprocess.run(["bash", "-c", cmd], cwd=ROOT, env=environment, capture_output=True, text=True, timeout=120)


class TestStartFromScratch:
    @pytest.mark.parametrize("file", ["docker-compose.prod.yml", "docker-compose.yml"])
    def test_postgres_healthcheck_over_tcp(self, file):
        trial = " ".join(_compose(file)["services"]["postgres"]["healthcheck"]["test"])
        assert "pg_isready" in trial and "-h 127.0.0.1" in trial

    def test_init_retries_the_connection_with_a_limit(self, monkeypatch):
        from scripts import initialize_platform as init

        attempts = []

        class Failing:
            def __enter__(self):
                attempts.append(1)
                raise ConnectionRefusedError("Connection refused")

            def __exit__(self, *a):
                return False

        monkeypatch.setattr(init, "build_engine", lambda url: SimpleNamespace(connect=Failing, dispose=lambda: None))
        monkeypatch.setattr(init.time, "sleep", lambda s: None)
        with pytest.raises(RuntimeError, match="3 intentos"):
            init.wait_for_database(attempts=3, pause_s=0)
        assert len(attempts) == 3

    def test_init_waits_for_the_database_before_the_schema(self):
        source = (ROOT / "src" / "scripts" / "initialize_platform.py").read_text(encoding="utf-8")
        main = source[source.index("def main()") :]
        assert main.index("wait_for_database()") < main.index("apply_schema()")

    def test_init_connects_to_the_actual_database(self):
        from scripts import initialize_platform as init

        init.wait_for_database(attempts=1, pause_s=0)


class TestPorts:
    EXPECTED = {
        "redis": ("PUERTO_REDIS", "6379"),
        "api": ("PUERTO_API", "8000"),
        "flower": ("PUERTO_FLOWER", "5555"),
        "frontend-hub": ("PUERTO_FRONTEND", "3002"),
        "grafana": ("PUERTO_GRAFANA", "3000"),
        "uptime-kuma": ("PUERTO_UPTIME_KUMA", "3001"),
    }

    def test_postgres_is_not_published(self):
        assert not _compose("docker-compose.prod.yml")["services"]["postgres"].get("ports")
        extra = _compose("scripts/compose.postgres-host.yml")["services"]["postgres"]["ports"]
        assert extra == ["127.0.0.1:${PUERTO_POSTGRES:-5432}:5432"]

    def test_every_published_port_is_configurable_and_local(self):
        services = _compose("docker-compose.prod.yml")["services"]
        for name, d in services.items():
            for p in d.get("ports", []):
                if name == "caddy":
                    assert re.fullmatch(r"\$\{CADDY_HTTPS?_PORT:-\d+\}:\d+", p), p
                    continue
                var, default = self.EXPECTED[name]
                assert p.startswith("127.0.0.1:${" + var + ":-" + default + "}:"), (name, p)

    def test_env_example_documents_the_ports_without_duplicates(self):
        text_value = (ROOT / ".env.example").read_text(encoding="utf-8")
        for var, _ in self.EXPECTED.values():
            assert var in text_value
        assert "PUERTO_POSTGRES" in text_value
        keys = re.findall(r"^([A-Z_][A-Z0-9_]*)=", text_value, flags=re.M)
        repeated_items = {c for c in keys if keys.count(c) > 1}
        assert not repeated_items, repeated_items
        pg_section = text_value[text_value.index("# ── BASE DE DATOS") : text_value.index("POSTGRES_PASSWORD=")]
        assert "openssl rand -hex 32" in pg_section
        assert "openssl rand -base64" not in pg_section


class TestScriptsCompose:
    def test_the_scripts_do_not_call_docker_compose_directly(self):
        for name in ("respaldo.sh", "restore.sh", "prueba_restauracion.sh"):
            for i, line in enumerate((ROOT / "scripts" / name).read_text(encoding="utf-8").splitlines(), 1):
                code = line.split("#", 1)[0]
                if "docker compose" in code and "info " not in code and "falla " not in code:
                    pytest.fail(f"{name}:{i} llama `docker compose` sin -f/-p explícitos: {line.strip()}")

    def test_dc_uses_production_by_default_and_honors_the_environment(self):
        r = _bash('. scripts/lib_respaldo.sh; docker() { echo "$@"; }; dc ps')
        assert r.stdout.strip() == "compose -f docker-compose.prod.yml ps"
        r = _bash(
            '. scripts/lib_respaldo.sh; docker() { echo "$@"; }; '
            "COMPOSE_FILE=a.yml:b.yml COMPOSE_PROJECT_NAME=otro dc ps"
        )
        assert r.stdout.strip() == "compose -f a.yml -f b.yml -p otro ps"

    @pytest.mark.skipif(shutil.which("docker") is None, reason="requiere el comando docker")
    def test_rejects_the_development_compose(self):
        r = _bash(". scripts/lib_respaldo.sh; validar_compose", {"COMPOSE_FILE": "docker-compose.yml"})
        assert r.returncode != 0
        assert "no tiene el servicio 'api'" in r.stderr

    def test_guide_and_cron_use_production(self):
        guide = (ROOT / "docs" / "operacion" / "GUIA_BACKUP_RESTORE.md").read_text(encoding="utf-8")
        assert "COMPOSE_FILE=docker-compose.prod.yml scripts/respaldo.sh" in guide
        section = guide[guide.index("### 5.1") : guide.index("### 5.2")]
        assert "export COMPOSE_FILE=docker-compose.prod.yml" in section
        assert "scripts/humo_produccion.sh" in section

    def test_ci_restores_in_place_without_compose_file(self):
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        step = ci[ci.index("Restauración en sitio") : ci.index("Logs si falla")]
        assert "unset COMPOSE_FILE" in step and "scripts/restore.sh --si" in step
        assert "scripts/humo_produccion.sh" in step and "401" in step


class TestDeactivations:
    def test_uptime_kuma_healthcheck_uses_the_image_binary(self):
        trial = _compose("docker-compose.prod.yml")["services"]["uptime-kuma"]["healthcheck"]["test"]
        assert trial == ["CMD", "/app/extra/healthcheck"]

    def test_ml_worker_honors_the_api_versions(self):
        df = (ROOT / "Dockerfile.prod").read_text(encoding="utf-8")
        stage = df[df.index("FROM api AS worker-ml") : df.index("FROM api AS predeterminada")]
        # F26: the worker-ml lock is resolved with requirements-api.lock as a constraint
        # (scripts/bloquear_dependencias.sh) and installed with hashes
        assert "--require-hashes" in stage and "-r requirements-worker-ml.lock" in stage
        script = (ROOT / "scripts" / "bloquear_dependencias.sh").read_text(encoding="utf-8")
        ml_line = script[script.index("compilar requirements-worker-ml.lock") :].split("\n\n")[0]
        assert "-c requirements-api.lock" in ml_line
        api = _versions(ROOT / "requirements-api.lock")
        ml = _versions(ROOT / "requirements-worker-ml.lock")
        common = set(api) & set(ml)
        assert {"pandas", "numpy", "scipy", "sqlalchemy", "wntr"} <= common
        assert all(api[p] == ml[p] for p in common), {p: (api[p], ml[p]) for p in common if api[p] != ml[p]}

    def test_confidence_panel_only_on_the_map(self):
        source = (
            ROOT / "frontend" / "aquality-web" / "src" / "features" / "confidence" / "ConfidenceLegend.tsx"
        ).read_text(encoding="utf-8")
        assert "usePathname" in source and '"/map"' in source


def _versions(lock):
    """Package → exact version of a lock file (F26)."""
    out = {}
    for line in lock.read_text(encoding="utf-8").splitlines():
        if "==" in line and not line.startswith((" ", "#")):
            name, version = line.split(" ")[0].split("==")
            out[name.split("[")[0].lower()] = version
    return out
