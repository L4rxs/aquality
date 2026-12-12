"""F24c: CI con una ejecución por rama y escáner de secretos fijado (misma versión en CI y pre-commit)."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
CI = RAIZ / ".github" / "workflows" / "ci.yml"


def _ci() -> dict:
    return yaml.safe_load(CI.read_text(encoding="utf-8"))


def test_una_ejecucion_por_rama_que_cancela_la_anterior():
    c = _ci()["concurrency"]
    assert c["cancel-in-progress"] is True
    assert "github.head_ref || github.ref" in c["group"]


def test_gitleaks_con_la_misma_version_y_suma_en_ci_y_pre_commit():
    pasos = _ci()["jobs"]["security-scan"]["steps"]
    paso = next(p for p in pasos if "gitleaks" in p.get("name", "").lower())
    assert "continue-on-error" not in paso, "Un secreto debe detener el CI"
    version = paso["env"]["GITLEAKS_VERSION"]
    assert re.fullmatch(r"[0-9a-f]{64}", paso["env"]["GITLEAKS_SHA256"])
    assert "sha256sum -c" in paso["run"] and 'gitleaks" git' in paso["run"] and 'gitleaks" dir' in paso["run"]
    pre = yaml.safe_load((RAIZ / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    repo = next(r for r in pre["repos"] if r["repo"].endswith("gitleaks/gitleaks"))
    assert repo["rev"] == f"v{version}"
    assert not any("gitleaks-action" in str(p.get("uses", "")) for p in pasos)


def test_la_linea_base_no_silencia_el_token_retirado():
    base = (RAIZ / ".gitleaksignore").read_text(encoding="utf-8")
    huellas = [linea for linea in base.splitlines() if linea and not linea.startswith("#")]
    assert huellas and all(":" in h for h in huellas)
    assert not any("github-pat" in h for h in huellas)
    assert "useDefault = true" in (RAIZ / ".gitleaks.toml").read_text(encoding="utf-8")
