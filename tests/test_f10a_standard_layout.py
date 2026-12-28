# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F10a — Repository layout and code standard.

It checks the tidy root, the structure of ``src/``, the single Aquality brand (with its
documented compatibility paths), the proprietary licence and the third-party notices.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]

# Paths where the earlier names (Blue360, BlueMetrics, bmuser) are allowed: history, frozen SQL chain, the plan that
# documents the renaming and the compatibility paths with installations and browsers from before F10a.
COMPATIBILITY_PATHS = (
    "docs/archive/",
    "sql/legacy/",
    "alembic/sql/0001_esquema_base.sql",
    "docs/proximos-pasos/PLAN_MAESTRO.md",
    "docs/operacion/GUIA_BACKUP_RESTORE.md",
    "src/scripts/generate_alembic_base.py",
    "scripts/compat_nombres.sh",
    "frontend/aquality-web/src/lib/legacyKeys.ts",
    "tests/test_f10a_standard_layout.py",
    "tests/test_f07_backups.py",
    "tests/test_f09_alembic.py",
    # F27: Grafana deletes by name the data sources left by an earlier installation
    "grafana/provisioning/datasources/datasources.yaml",
    "tests/test_f27_step0.py",
)
OLD_BRAND = re.compile(r"blue\s?360|blue\s?metrics|bmuser", re.IGNORECASE)


def _versioned_files() -> list[str]:
    output = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [a for a in output.splitlines() if a and (ROOT / a).is_file()]


class TestTidyRoot:
    def test_without_history_artifacts_or_foreign_configs(self) -> None:
        for name in (
            "archive",
            "lightning_logs",
            "output",
            "celery",
            "ia",
            ".codex",
            ".cursor",
            ".cursorrules",
            ".superpowers",
            "opencode.json",
            "skills-lock.json",
            "install.ps1",
            ".github/skills",
            ".github/hooks",
            "frontend/aquality-web/playwright-report",
            "frontend/aquality-web/test-results",
            "frontend/aquality-web/videos",
            "frontend/blue360platform",
            "frontend/bluemetrics-landing",
        ):
            assert not (ROOT / name).exists() or not any(a.startswith(name) for a in _versioned_files()), name

    def test_gitignore_keeps_them_from_coming_back(self) -> None:
        gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
        for pattern in (
            "lightning_logs/",
            "playwright-report/",
            "test-results/",
            "dump.rdb",
            "*.dump",
            ".cursor/",
            "opencode.json",
        ):
            assert pattern in gi, pattern

    def test_agents_only_current_skills_and_rules(self) -> None:
        versioned = [a for a in _versioned_files() if a.startswith(".agents/")]
        assert {a.split("/")[1] for a in versioned} == {"skills", "rules"}
        assert [a for a in versioned if a.startswith(".agents/rules/")] == [".agents/rules/aquality.md"]
        assert (ROOT / "docs/archive/agents/personas").is_dir()

    def test_docs_by_topic(self) -> None:
        loose = [p.name for p in (ROOT / "docs").iterdir() if p.is_file() and p.name != "README.md"]
        assert loose == [], loose
        for folder in ("arquitectura", "adr", "operacion", "piloto", "proximos-pasos", "archive"):
            assert (ROOT / "docs" / folder).is_dir(), folder


class TestSrcStructure:
    def test_one_tasks_folder_and_no_dead_code(self) -> None:
        for path in (
            "src/tasks",
            "src/db_helpers",
            "src/schemas",
            "src/orchestrator",
            "src/cli.py",
            "src/core/database.py",
        ):
            assert not (ROOT / path).exists(), path
        assert (ROOT / "src/api/tasks/simulation_tasks.py").exists()

    def test_simulation_task_names(self) -> None:
        from core.celery_app import celery_app

        celery_app.loader.import_default_modules()
        for name in (
            "tasks.simulation_tasks.simulate_network_task",
            "tasks.simulation_tasks.simulate_network_interactive",
            "tasks.simulation_tasks.simulate_all_networks_task",
        ):
            assert name in celery_app.tasks, name
        assert celery_app.main == "aquality"


class TestSingleBrand:
    def test_no_old_names_outside_compatibility(self) -> None:
        findings = []
        for a in _versioned_files():
            if a.startswith(COMPATIBILITY_PATHS):
                continue
            try:
                text_value = (ROOT / a).read_text(encoding="utf-8")
            except UnicodeDecodeError, OSError:
                continue
            for n, line in enumerate(text_value.splitlines(), 1):
                if OLD_BRAND.search(line):
                    findings.append(f"{a}:{n}: {line.strip()[:100]}")
        assert findings == [], "\n".join(findings[:30])

    def test_frontend_folders_and_packages(self) -> None:
        import json

        for folder in ("aquality-web", "aquality-landing"):
            package = json.loads((ROOT / "frontend" / folder / "package.json").read_text())
            assert package["name"] == folder
            assert package["private"] is True

    def test_new_defaults_and_old_ones_by_variable(self) -> None:
        prod = (ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")
        assert "${POSTGRES_DB:-aquality}" in prod
        assert "${POSTGRES_USER:-aquality_app}" in prod
        assert "\nname: aquality\n" in prod  # aquality_* volumes unchanged
        dev = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        assert "container_name: bm" not in dev
        example = (ROOT / ".env.example").read_text(encoding="utf-8")
        assert "POSTGRES_DB=aquality" in example and "POSTGRES_USER=aquality_app" in example

    def test_grafana_reads_credentials_from_the_environment(self) -> None:
        # E0c: every source uses the read-only role with its own password, never the owner of the database
        for path in (ROOT / "grafana/provisioning/datasources").iterdir():
            ds = path.read_text(encoding="utf-8")
            assert "user: grafana_bi" in ds and "${POSTGRES_DB}" in ds, path.name
            assert "password: ${GRAFANA_BI_PASSWORD}" in ds, path.name
            assert "${POSTGRES_USER}" not in ds and "${POSTGRES_PASSWORD}" not in ds, path.name

    def test_a_grafana_source_keeps_its_uid_and_names_the_database(self) -> None:
        # E0c: Grafana does not start on an existing volume when the uid of a source changes ("data source not
        # found"). A source without uid gets one from its name, so these are the ones already installed.
        installed = {
            "PostgreSQL Aquality": "PBFA97CFB590B2093",
            "Aquality PostgreSQL": None,
            "Aquality BI (Read-Only)": "PDFA5061322C50911",
        }
        found = {}
        for path in (ROOT / "grafana/provisioning/datasources").iterdir():
            for ds in yaml.safe_load(path.read_text(encoding="utf-8"))["datasources"]:
                found[ds["name"]] = ds.get("uid")
                # Without it here, Grafana 12 shows an error in every panel although its API answers
                assert ds["jsonData"]["database"] == "${POSTGRES_DB}", ds["name"]
        assert found == installed

    def test_compatibility_script(self) -> None:
        script = ROOT / "scripts/compat_nombres.sh"
        assert os.access(script, os.X_OK)
        r = subprocess.run(["bash", "-n", str(script)], capture_output=True)
        assert r.returncode == 0, r.stderr
        guide = (ROOT / "docs/operacion/GUIA_BACKUP_RESTORE.md").read_text(encoding="utf-8")
        assert "5.5 Instalaciones y respaldos con los nombres antiguos" in guide

    def test_old_browser_keys_are_migrated(self) -> None:
        compat = (ROOT / "frontend/aquality-web/src/lib/legacyKeys.ts").read_text(encoding="utf-8")
        for key in ("theme", "alarm-acks", "map-store", "scenario-store"):
            assert f'"aq-{key}": "blue360-{key}"' in compat, key


class TestLicense:
    def test_proprietary_license_in_spanish(self) -> None:
        # The fields are aligned in columns: they are compared without counting the spaces
        lic = re.sub(r"\s+", " ", (ROOT / "LICENSE").read_text(encoding="utf-8"))
        for text_value in (
            "Aquality S.A.S. (en constitución)",
            "NIT: [COMPLETAR AL CONSTITUIR]",
            "Razón social definitiva: [COMPLETAR AL CONSTITUIR]",
            "Todos los derechos reservados",
            "Ley 23 de 1982",
            "Decisión Andina 351 de 1993",
            "ingeniería inversa",
            "CONFIDENCIALIDAD",
            "ceder",
            "República de Colombia",
        ):
            assert text_value in lic, text_value
        # A NIT is never invented and no contact is published
        assert not re.search(r"\b\d{3}\.?\d{3}\.?\d{3}-\d\b", lic)
        assert "@" not in lic

    def test_third_party_notices_without_linked_strong_copyleft(self) -> None:
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        assert "Ninguna dependencia obliga a abrir el código" in notices
        for package in ("wntr", "reportlab", "maplibre-gl", "next", "echarts"):
            assert f"| {package} |" in notices, package
        assert (ROOT / "scripts/generate_third_party_notices.py").exists()

    @pytest.mark.parametrize(
        "file", ["src/api/main.py", "src/core/celery_app.py", "frontend/aquality-web/src/lib/api/client.ts"]
    )
    def test_ownership_header(self, file: str) -> None:
        head = (ROOT / file).read_text(encoding="utf-8")[:300]
        assert "Aquality S.A.S. (en constitución). Todos los derechos reservados." in head


class TestQualityTools:
    def test_pyproject_configures_ruff_and_mypy(self) -> None:
        import tomllib

        conf = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        rules = set(conf["tool"]["ruff"]["lint"]["select"])
        assert {"E", "F", "I", "B", "UP", "T20", "BLE", "S110", "E722"} <= rules
        assert conf["tool"]["mypy"]["files"] == ["src", "alembic"]
        strict_ones = [o for o in conf["tool"]["mypy"]["overrides"] if o.get("disallow_untyped_defs")]
        assert strict_ones and "api.services.visit_pdf" in strict_ones[0]["module"]

    def test_pre_commit_with_ruff_mypy_gitleaks_and_line_endings(self) -> None:
        import yaml

        conf = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
        hooks = {h["id"] for r in conf["repos"] for h in r["hooks"]}
        assert {"ruff-check", "ruff-format", "mypy", "gitleaks", "end-of-file-fixer", "mixed-line-ending"} <= hooks
        assert "epanet/" in conf["exclude"]  # no hook ever touches red_activa.inp

    def test_ci_requires_ruff_mypy_and_pre_commit(self) -> None:
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        for step in ("ruff check .", "ruff format --check .", "run: mypy", "pre-commit run --all-files"):
            assert step in ci, step
        assert "flake8" not in ci
        block = ci.split("ruff (lint y formato)")[1].split("- name: Run pytest")[0]
        assert "continue-on-error" not in block

    def test_ruff_is_green(self) -> None:
        import shutil

        ruff = shutil.which("ruff")
        if not ruff:
            pytest.skip("ruff no está instalado en este entorno (CI lo corre)")
        r = subprocess.run([ruff, "check", "."], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout[-2000:]


class TestRfc9457Errors:
    """A single error format (RFC 9457) with messages in Spanish and the same codes."""

    def _is_problem(self, r, status: int) -> dict:
        assert r.status_code == status
        assert r.headers["content-type"].startswith("application/problem+json")
        body = r.json()
        assert body["type"] == "about:blank" and body["status"] == status
        assert isinstance(body["title"], str) and isinstance(body["detail"], str) and body["detail"]
        return body

    def test_401_without_session(self, client) -> None:
        c = self._is_problem(client.get("/api/v1/auth/me"), 401)
        assert c["title"] == "No autenticado" and c["instance"] == "/api/v1/auth/me"

    def test_404_for_unknown_route(self, client) -> None:
        c = self._is_problem(client.get("/api/v1/no-existe"), 404)
        assert c["title"] == "No encontrado"

    def test_422_with_fields_in_spanish(self, client, admin_token) -> None:
        r = client.post("/api/v1/scenarios/", headers={"Authorization": f"Bearer {admin_token}"}, json={})
        c = self._is_problem(r, 422)
        assert c["detail"].startswith("La solicitud tiene datos no válidos")
        assert any(e["message"] == "Campo obligatorio" for e in c["errors"])

    def test_dictionary_detail_becomes_extensions(self, client, admin_token) -> None:
        r = client.get("/api/v1/scenarios/999999999", headers={"Authorization": f"Bearer {admin_token}"})
        c = self._is_problem(r, 404)
        assert c["error_code"] == "SCENARIO_NOT_FOUND"

    def test_keeps_headers(self) -> None:
        import asyncio

        from fastapi import HTTPException
        from starlette.requests import Request

        from api.core.problems import handle_http

        req = Request({"type": "http", "method": "POST", "path": "/api/v1/auth/login", "headers": []})
        r = asyncio.run(handle_http(req, HTTPException(429, "Demasiados intentos", headers={"Retry-After": "900"})))
        assert r.status_code == 429 and r.headers["retry-after"] == "900"

    def test_unhandled_error_without_trace(self) -> None:
        import asyncio
        import json

        from starlette.requests import Request

        from api.core.problems import handle_unhandled

        req = Request({"type": "http", "method": "GET", "path": "/x", "headers": []})
        r = asyncio.run(handle_unhandled(req, RuntimeError("secreto interno")))
        body = json.loads(r.body)
        assert r.status_code == 500 and "secreto" not in body["detail"]


class TestInitWithOldNames:
    def test_missing_database_explains_how_to_migrate(self, monkeypatch) -> None:
        from sqlalchemy.exc import OperationalError

        from scripts import initialize_platform as init

        class Failing:
            def __enter__(self):
                raise OperationalError("SELECT 1", {}, Exception('FATAL:  database "aquality" does not exist'))

            def __exit__(self, *a):
                return False

        monkeypatch.setattr(init, "build_engine", lambda url: SimpleNamespace(connect=Failing, dispose=lambda: None))
        monkeypatch.setattr(init.time, "sleep", lambda s: None)
        with pytest.raises(RuntimeError, match="compat_nombres.sh --aplicar"):
            init.wait_for_database(attempts=5, pause_s=0)


class TestDocumentation:
    def test_c4_adr_product_and_readme(self) -> None:
        c4 = (ROOT / "docs/arquitectura/README.md").read_text(encoding="utf-8")
        for level in ("## 1. Contexto", "## 2. Contenedores", "## 3. Componentes"):
            assert level in c4
        adrs = sorted(p.name for p in (ROOT / "docs/adr").glob("0*.md"))
        assert len(adrs) >= 6
        for topic in ("celery", "alembic", "wasm", "martin", "red", "despliegue"):
            assert any(topic in a for a in adrs), topic
        product = (ROOT / "PRODUCT.md").read_text(encoding="utf-8")
        assert "WASM" not in product.replace("motor WASM en el navegador", "")
        assert "latencia cero" not in product.replace('"latencia cero"', "")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for section in (
            "módulos",
            "Arquitectura",
            "Requisitos",
            "Instalación",
            "Seguridad",
            "Respaldos",
            "Normativa colombiana",
            "Estructura del repositorio",
            "contribuir",
            "Licencia",
        ):
            assert section in readme, section
        assert "docs/assets/aquality-logo.svg" in readme and (ROOT / "docs/assets/aquality-logo.svg").exists()
