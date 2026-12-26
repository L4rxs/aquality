"""F24c: CI with one run per branch and a pinned secret scanner (same version in CI and pre-commit)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
CI = ROOT / ".github" / "workflows" / "ci.yml"


def _ci() -> dict:
    return yaml.safe_load(CI.read_text(encoding="utf-8"))


def test_one_run_per_branch_that_cancels_the_previous():
    c = _ci()["concurrency"]
    assert c["cancel-in-progress"] is True
    assert "github.head_ref || github.ref" in c["group"]


def test_gitleaks_with_the_same_version_and_checksum_in_ci_and_pre_commit():
    steps = _ci()["jobs"]["security-scan"]["steps"]
    step = next(p for p in steps if "gitleaks" in p.get("name", "").lower())
    assert "continue-on-error" not in step, "Un secreto debe detener el CI"
    version = step["env"]["GITLEAKS_VERSION"]
    assert re.fullmatch(r"[0-9a-f]{64}", step["env"]["GITLEAKS_SHA256"])
    assert "sha256sum -c" in step["run"] and 'gitleaks" git' in step["run"] and 'gitleaks" dir' in step["run"]
    pre = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    repo = next(r for r in pre["repos"] if r["repo"].endswith("gitleaks/gitleaks"))
    assert repo["rev"] == f"v{version}"
    assert not any("gitleaks-action" in str(p.get("uses", "")) for p in steps)


def test_the_baseline_does_not_silence_the_retired_token():
    base = (ROOT / ".gitleaksignore").read_text(encoding="utf-8")
    fingerprints = [line for line in base.splitlines() if line and not line.startswith("#")]
    assert fingerprints and all(":" in h for h in fingerprints)
    assert not any("github-pat" in h for h in fingerprints)
    assert "useDefault = true" in (ROOT / ".gitleaks.toml").read_text(encoding="utf-8")


def test_actions_are_pinned_by_commit():
    """E6a: a tag (or `@master`) can change its content without the file changing."""
    uses = [s["uses"] for job in _ci()["jobs"].values() for s in job["steps"] if "uses" in s]
    assert uses and all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", u) for u in uses)


def test_heavy_jobs_wait_for_the_light_ones_and_the_summary_sees_all():
    jobs = _ci()["jobs"]
    heavy = {n for n, j in jobs.items() if "outputs.heavy" in str(j.get("if", ""))}
    assert heavy == {"backend-tests", "e2e", "docker-validation"}
    assert all(jobs[n]["needs"] == ["python-quality"] for n in heavy)
    assert set(jobs["ci-summary"]["needs"]) == jobs.keys() - {"ci-summary"}


def _needs_heavy(repo: Path, event: str, draft: str, changed: str) -> bool:
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t.invalid"]
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "base"], cwd=repo, check=True)
    (repo / changed).parent.mkdir(parents=True, exist_ok=True)
    (repo / changed).write_text("x")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run([*git, "commit", "-q", "-m", "cambio"], cwd=repo, check=True)
    step = next(s for s in _ci()["jobs"]["python-quality"]["steps"] if s.get("id") == "scope")
    env = {**os.environ, "GITHUB_EVENT_NAME": event, "DRAFT": draft, "GITHUB_OUTPUT": str(repo / "out")}
    subprocess.run(["bash", "-eo", "pipefail", "-c", step["run"]], cwd=repo, env=env, check=True)
    return (repo / "out").read_text() == "heavy=true\n"


@pytest.mark.parametrize(
    ("event", "draft", "changed", "heavy"),
    [
        ("pull_request", "false", "src/a.py", True),
        ("pull_request", "true", "src/a.py", False),
        ("pull_request", "false", "docs/proximos-pasos/a.md", False),
        ("pull_request", "false", "docs/operacion/a.md", True),  # a test reads that guide
        ("push", "false", "docs/proximos-pasos/a.md", True),
        ("workflow_dispatch", "false", "docs/proximos-pasos/a.md", True),
    ],
)
def test_when_heavy_jobs_run(tmp_path, event, draft, changed, heavy):
    assert _needs_heavy(tmp_path, event, draft, changed) is heavy


@pytest.mark.skipif(shutil.which("gitleaks") is None, reason="requiere gitleaks")
def test_gitleaks_blocks_ai_model_identifiers(tmp_path):
    def scan(content: str) -> int:
        (tmp_path / "a.md").write_text(content)
        cmd = ["gitleaks", "dir", str(tmp_path), "--no-banner", "--config", str(ROOT / ".gitleaks.toml")]
        return subprocess.run(cmd, capture_output=True).returncode

    assert scan("Un modelo de la familia " + "gem" + "ma, licencia abierta") == 0
    assert scan("modelo: " + "gem" + "ma-99b") == 1
