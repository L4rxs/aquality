"""
F1 — Deployable production.

It watches what cannot break without the deployment ceasing to work:
- the beat only schedules tasks of the `ml` queue if there is an ML worker;
- the API image does not drag PyTorch or AI libraries;
- the production compose file uses fixed versions, a configurable registry and internal
  ports only on 127.0.0.1;
- the start-up step (init) is idempotent and knows all its SQL.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _beat_schedule(ml: str) -> set[str]:
    env = {**os.environ, "ML_HABILITADO": ml, "PYTHONPATH": str(ROOT / "src")}
    output = subprocess.run(
        [sys.executable, "-c", "from core.celery_app import celery_app as c; print(' '.join(c.conf.beat_schedule))"],
        env=env,
        capture_output=True,
        text=True,
        check=True,
        cwd=ROOT,
    ).stdout
    return set(output.split())


class TestBeatWithoutMLWorker:
    def test_without_the_ml_profile_no_ai_tasks_are_scheduled(self):
        tasks = _beat_schedule("false")
        assert "simulate-every-hour" in tasks
        assert not {"train-nhits", "detect-stumpy-anomalies"} & tasks

    def test_with_the_ml_profile_ai_tasks_are_scheduled(self):
        tasks = _beat_schedule("true")
        assert {"train-nhits", "detect-stumpy-anomalies"} <= tasks


def _packages(file: str) -> set[str]:
    names = set()
    for line in (ROOT / file).read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if line and not line.startswith("-"):
            names.add(re.split(r"[<>=\[ ]", line)[0].lower())
    return names


class TestSeparateDependencies:
    AI = {"torch", "neuralforecast", "stumpy", "scikit-learn", "utilsforecast"}

    def test_api_without_ai_libraries(self):
        assert not (_packages("requirements-core.txt") | _packages("requirements-sim.txt")) & self.AI

    def test_api_without_test_tools(self):
        assert not (_packages("requirements-core.txt") | _packages("requirements-sim.txt")) & {"pytest", "httpx"}

    def test_requirements_gathers_everything(self):
        txt = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        for f in ("core", "sim", "ml", "dev"):
            assert f"-r requirements-{f}.txt" in txt

    def test_api_image_does_not_install_ml(self):
        dockerfile = (ROOT / "Dockerfile.prod").read_text(encoding="utf-8")
        # Only instructions (no comments) before the worker-ml stage
        api_stage = dockerfile.split("AS worker-ml")[0]
        instructions = "\n".join(l for l in api_stage.splitlines() if not l.lstrip().startswith("#"))
        assert "requirements-ml" not in instructions
        # No frontend stage: Next.js has its own image
        assert "npm " not in dockerfile and "/frontend-build" not in dockerfile


class TestProductionCompose:
    def _compose(self):
        return yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))

    def test_without_latest_or_sample_registry(self):
        text_value = (ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")
        assert "tu-org" not in text_value
        for name, svc in self._compose()["services"].items():
            image = svc.get("image", "")
            assert image and not image.endswith(":latest") and ":" in image, name

    def test_martin_pinned_and_away_from_uptime_kuma(self):
        svc = self._compose()["services"]
        assert "martin" in svc
        assert "@sha256:" in svc["martin"]["image"] or re.search(r":v?\d+\.\d+\.\d+", svc["martin"]["image"])
        ports = [p.split(":")[-2] for s in svc.values() for p in s.get("ports", []) if p.count(":") == 2]
        assert len(ports) == len(set(ports)), "dos servicios publican el mismo puerto"

    def test_internal_ports_only_on_localhost(self):
        for name, svc in self._compose()["services"].items():
            for p in svc.get("ports", []):
                if name == "caddy":
                    continue
                assert str(p).startswith("127.0.0.1:"), f"{name} publica {p} fuera de 127.0.0.1"

    def test_ml_worker_only_with_the_profile(self):
        svc = self._compose()["services"]
        assert svc["worker-ml"]["profiles"] == ["ml"]
        assert not any("ml" in s.get("profiles", []) for n, s in svc.items() if n != "worker-ml")

    def test_frontend_without_url_fixed_at_build(self):
        front = self._compose()["services"]["frontend-hub"]["environment"]
        assert not any(k.startswith("NEXT_PUBLIC_") for k in front)
        assert front["AQUALITY_MARTIN_URL"] == "/tiles"

    def test_api_and_workers_wait_for_init(self):
        svc = self._compose()["services"]
        for name in ("api", "worker-general", "worker-sim", "worker-sim-interactivo", "worker-auditoria", "beat"):
            assert svc[name]["depends_on"]["init"]["condition"] == "service_completed_successfully", name


class TestCaddySameDomain:
    def test_api_tiles_and_frontend_routes(self):
        caddy = (ROOT / "Caddyfile").read_text(encoding="utf-8")
        assert "/api/*" in caddy
        assert "handle_path /tiles/*" in caddy
        assert "FRONT_UPSTREAM" in caddy


class TestIdempotentInit:
    def test_every_legacy_sql_exists(self):
        from scripts.legacy_schema import SQL_ORDER

        missing = [f for f in SQL_ORDER if not (ROOT / "sql" / "legacy" / f).exists()]
        assert not missing

    def test_second_run_reapplies_nothing(self):
        # F9: the init migrates with Alembic; the second time the database is already versioned
        from api.core.database import engine
        from scripts.initialize_platform import apply_schema
        from scripts.migrations import current_version, revision_head

        apply_schema()  # the test database may come from before F9: it is stamped
        assert apply_schema() == "versionada"
        assert current_version(engine) == revision_head()

    def test_initial_admin_is_not_created_without_variables(self, monkeypatch):
        from scripts.initialize_platform import create_initial_admin

        monkeypatch.delenv("ADMIN_INICIAL_USUARIO", raising=False)
        monkeypatch.delenv("ADMIN_INICIAL_PASSWORD", raising=False)
        assert create_initial_admin() is False
