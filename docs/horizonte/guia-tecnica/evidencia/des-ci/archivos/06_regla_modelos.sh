#!/usr/bin/env bash
# Spike DES-CI 06: regla de gitleaks 8.30.1 para identificadores de modelos de IA (R-PRI-06).
# 1) archivo sintético (versiones ficticias 99): deben salir 8 hallazgos y ninguno en las
#    líneas permitidas; 2) el árbol del repositorio en f9e802d+roadmap: cuántos hallazgos
#    habría hoy (solo archivo y línea; el texto se redacta al 100 %).
set -euo pipefail
GL="$(realpath "${1:?ruta a gitleaks}")"; CONF="$(realpath "${2:?config}")"; PRUEBA="${3:?carpeta de prueba}"; REPO="${4:?árbol del repo}"
echo "== 1) archivo sintético"
set +e
"$GL" dir "$PRUEBA" --config "$CONF" --no-banner --redact=100 --report-format json --report-path /tmp/gl-prueba.json 2>&1 | tail -2
echo "exit=$?"
set -e
python3 -c '
import json; r=json.load(open("/tmp/gl-prueba.json"))
print("hallazgos:", len(r)); print("reglas:", sorted({x["RuleID"] for x in r})); print("líneas:", sorted(x["StartLine"] for x in r))'
echo "== 2) árbol del repositorio (solo la regla nueva cuenta aquí)"
set +e
"$GL" dir "$REPO" --config "$CONF" --no-banner --redact=100 --report-format json --report-path /tmp/gl-repo.json >/dev/null 2>&1
echo "exit=$?"
set -e
python3 -c '
import json,collections; r=[x for x in json.load(open("/tmp/gl-repo.json")) if x["RuleID"]=="identificador-modelo-ia"]
print("hallazgos de identificador-modelo-ia:", len(r))
c=collections.Counter(x["File"].split("/repo/",1)[-1] for x in r)
for f,n in c.most_common(): print(f"  {n:3d}  {f}")
otras=[x for x in json.load(open("/tmp/gl-repo.json")) if x["RuleID"]!="identificador-modelo-ia"]
print("hallazgos de otras reglas (por defecto + .gitleaksignore no aplicado en dir sin --gitleaks-ignore-path):", len(otras))'
echo "== 3) mismo árbol, como en CI (gitleaks dir . desde la raíz) con la regla ajustada y la línea base propuesta"
IGN="${5:-}"
if [ -n "$IGN" ]; then
  set +e
  ( cd "$REPO" && "$GL" dir . --config "$CONF" --gitleaks-ignore-path "$IGN" --no-banner --redact=100 --report-format json --report-path /tmp/gl-repo2.json >/dev/null 2>&1 ); rc=$?
  set -e
  echo "exit=$rc (0 = sin hallazgos)"
  python3 -c 'import json; r=json.load(open("/tmp/gl-repo2.json")); print("hallazgos:", len(r), sorted({x["RuleID"] for x in r}))'
fi
