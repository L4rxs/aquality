#!/usr/bin/env bash
# Spike DES-CI 20: variante del ci.yml propuesto con las acciones oficiales en sus mayores
# con runtime node24 (SHAs de 04_versiones_acciones), para el paso 2 de G-CI-04.
# 1) cada entrada `with:` usada en el ci.yml existe en el action.yml de ese SHA;
# 2) actionlint 1.7.12 sin shellcheck sobre la variante.
set -euo pipefail
cd "$(dirname "$0")/.."
SRC=/home/claude/guia/evidencia/des-ci/archivos/ci.propuesto.yml
T=$(mktemp -d); mkdir -p "$T/.github/workflows"
sed -e 's#actions/checkout@34e114876b0b11c390a56381ad16ebd13914f8d5 \# v4.3.1#actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 \# v7.0.1#' \
    -e 's#actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065 \# v5.6.0#actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 \# v7.1.0#' \
    -e 's#actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020 \# v4.4.0#actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce \# v7.2.0#' \
    -e 's#actions/cache@0057852bfaa89a56745cba8c7296529d2fc39830 \# v4.3.0#actions/cache@55cc8345863c7cc4c66a329aec7e433d2d1c52a9 \# v6.1.0#' \
    -e 's#actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02 \# v4.6.2#actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 \# v7.0.2#' \
    "$SRC" > "$T/.github/workflows/ci.yml"
echo "== líneas cambiadas: $(diff "$SRC" "$T/.github/workflows/ci.yml" | grep -c '^>')"
python3 - "$T/.github/workflows/ci.yml" <<'PY'
import sys, yaml, urllib.request, collections
d = yaml.safe_load(open(sys.argv[1]))
usos = collections.defaultdict(set)
for j in d["jobs"].values():
    for s in j.get("steps", []):
        if "uses" in s:
            usos[s["uses"].split("#")[0].strip()].update((s.get("with") or {}).keys())
for ref, entradas in sorted(usos.items()):
    repo, sha = ref.split("@")
    if not repo.startswith("actions/"):
        continue
    txt = None
    for nombre in ("action.yml", "action.yaml"):
        try:
            txt = urllib.request.urlopen(f"https://raw.githubusercontent.com/{repo}/{sha}/{nombre}", timeout=30).read()
            break
        except Exception:
            pass
    a = yaml.safe_load(txt)
    faltan = sorted(entradas - set((a.get("inputs") or {}).keys()))
    print(f"{repo}@{sha[:12]} runs.using={a['runs']['using']} entradas usadas={sorted(entradas)} faltan={faltan or 'ninguna'}")
PY
echo "== actionlint -shellcheck= (variante node24)"
herramientas/actionlint -shellcheck= "$T/.github/workflows/ci.yml" && echo "exit=0"
rm -rf "$T"
