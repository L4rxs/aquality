# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F26: versions of the platform. It checks, without starting containers, that the images, the CI and the
dependency locks use the decided versions (ADR 0012) and that no image is left unpinned.
"""

import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
COMPOSES = ("docker-compose.prod.yml", "docker-compose.yml")
LOCKS = ("requirements-api.lock", "requirements-worker-ml.lock", "requirements-dev.lock")


def _compose(name: str) -> dict:
    return yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))


def _images(name: str) -> dict[str, str]:
    services = _compose(name)["services"]
    return {s: c["image"] for s, c in services.items() if "image" in c}


def _lock(name: str) -> dict[str, str]:
    """Package → exact version of the lock file."""
    text_value = (ROOT / name).read_text(encoding="utf-8")
    return {m[0].lower(): m[1] for m in re.findall(r"^([A-Za-z0-9_.\-]+)==([^\s;\\]+)", text_value, re.M)}


class TestLockouts:
    @pytest.mark.parametrize("name", LOCKS)
    def test_each_package_has_a_hash(self, name):
        text_value = (ROOT / name).read_text(encoding="utf-8")
        packages = re.split(r"^(?=[A-Za-z0-9_.\-]+==)", text_value, flags=re.M)[1:]
        assert len(packages) > 20
        for block in packages:
            assert "--hash=sha256:" in block, block.splitlines()[0]

    def test_key_versions(self):
        api = _lock("requirements-api.lock")
        assert api["wntr"] == "1.5.0"
        assert api["pandas"].startswith("2.3.")
        for package in ("numpy", "psycopg", "pyproj", "pydantic", "sqlalchemy", "celery", "fastapi", "alembic"):
            assert package in api, package

    def test_ml_worker_shares_versions_with_the_api(self):
        api, ml = _lock("requirements-api.lock"), _lock("requirements-worker-ml.lock")
        distinct_items = {p: (v, ml[p]) for p, v in api.items() if p in ml and ml[p] != v}
        assert not distinct_items
        assert "torch" in ml and "torch" not in api

    def test_requirements_are_sources_and_not_exact(self):
        # The exact versions only live in the .lock files; the only exception is the hydraulic engine (WNTR), pinned on
        # purpose: changing it requires repeating the simulation comparison.
        for name in ("requirements-core.txt", "requirements-sim.txt", "requirements-ml.txt"):
            lines = [
                ln.split("#")[0].strip()
                for ln in (ROOT / name).read_text(encoding="utf-8").splitlines()
                if ln.split("#")[0].strip() and not ln.startswith("-")
            ]
            exact = [ln for ln in lines if "==" in ln and not ln.startswith("wntr==")]
            assert lines and not exact, (name, exact)


class TestPythonImages:
    @pytest.mark.parametrize("dockerfile", ["Dockerfile", "Dockerfile.prod"])
    def test_python_314_on_trixie_and_install_with_hashes(self, dockerfile):
        text_value = (ROOT / dockerfile).read_text(encoding="utf-8")
        argument = re.search(r"^ARG PYTHON_IMAGE=(\S+)", text_value, re.M)
        databases = [
            argument.group(1) if b == "${PYTHON_IMAGE}" and argument else b
            for b in re.findall(r"^FROM\s+(\S+)", text_value, re.M)
        ]
        external_items = [b for b in databases if ":" in b]  # the others are internal stages (FROM api)
        assert external_items and all(b.startswith("python:3.14-slim-trixie") for b in external_items), databases
        assert "--require-hashes" in text_value
        assert ".lock" in text_value

    def test_pyproject_targets_314(self):
        text_value = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        assert 'target-version = "py314"' in text_value
        assert 'python_version = "3.14"' in text_value


class TestServiceImages:
    @pytest.mark.parametrize("name", COMPOSES)
    def test_no_image_latest_or_untagged(self, name):
        for service, image in _images(name).items():
            ref = image.split("@")[0]
            assert ":" in ref.rsplit("/", 1)[-1], f"{service}: {image}"
            assert not ref.endswith(":latest"), f"{service}: {image}"

    @pytest.mark.parametrize("name", COMPOSES)
    def test_postgres_18_postgis_36_with_a_new_volume(self, name):
        c = _compose(name)
        pg = c["services"]["postgres"]
        assert pg["image"].startswith("postgis/postgis:18-3.6@sha256:")
        # Image 18 requires mounting /var/lib/postgresql (not .../data)
        assert "postgres18_data:/var/lib/postgresql" in pg["volumes"]
        assert "postgres18_data" in c["volumes"]
        assert "postgres_data" not in c["volumes"]

    @pytest.mark.parametrize("name", COMPOSES)
    def test_valkey_broker_compatible_with_redis(self, name):
        r = _compose(name)["services"]["redis"]
        assert r["image"].startswith("valkey/valkey:9.0.8-alpine@sha256:")
        # redis-cli exists in the Valkey and Redis images
        assert r["healthcheck"]["test"] == ["CMD", "redis-cli", "ping"]

    def test_production_services_pinned_by_digest(self):
        images = _images("docker-compose.prod.yml")
        expected_items = {
            "postgres": "postgis/postgis:18-3.6@",
            "redis": "valkey/valkey:9.0.8-alpine@",
            "martin": "${MARTIN_IMAGE:-ghcr.io/maplibre/martin:1.16.1@",
            "caddy": "caddy:2.11.9-alpine@",
            "grafana": "grafana/grafana:12.4.16@",
            "uptime-kuma": "louislam/uptime-kuma:2.5.13@",
        }
        for service, prefix in expected_items.items():
            assert images[service].startswith(prefix), (service, images[service])
            assert "@sha256:" in images[service]

    def test_development_uses_the_same_versions_as_production(self):
        prod, dev = _images("docker-compose.prod.yml"), _images("docker-compose.yml")
        for service in ("postgres", "redis", "grafana"):
            assert dev[service] == prod[service], service
        assert prod["martin"] == "${MARTIN_IMAGE:-" + dev["martin"] + "}"


class TestCi:
    def test_valkey_and_redis_matrix(self):
        ci = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
        backend = ci["jobs"]["backend-tests"]
        brokers = {b["nombre"]: b["imagen"] for b in backend["strategy"]["matrix"]["broker"]}
        assert brokers["valkey"].startswith("valkey/valkey:9.0")
        assert brokers["redis"].startswith("redis:7.4")
        assert backend["services"]["postgres"]["image"].startswith("postgis/postgis:18-3.6")

    def test_python_314_and_node_24(self):
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        assert "python-version: '3.14'" in ci and "python-version: '3.11'" not in ci
        assert "node-version: '24'" in ci and "node-version: '22'" not in ci


class TestNode:
    def test_frontend_on_node_24(self):
        web = ROOT / "frontend/aquality-web"
        package = json.loads((web / "package.json").read_text(encoding="utf-8"))
        assert package["engines"]["node"] == ">=24 <25"
        for name in ("Dockerfile", "Dockerfile.dev"):
            databases = re.findall(r"^FROM\s+(\S+)", (web / name).read_text(encoding="utf-8"), re.M)
            assert databases and all(b.startswith("node:24") for b in databases), (name, databases)
