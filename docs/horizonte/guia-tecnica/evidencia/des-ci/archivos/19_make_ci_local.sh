#!/usr/bin/env bash
# Spike DES-CI 19: objetivos de make para correr en local las comprobaciones del CI
# (archivos/ci-local.mk, añadido al Makefile de f9e802d en una COPIA: repo-ci).
# 1) make help y make -n de ci-liviano y ci-pesado (expansión, sin ejecutar);
# 2) se ejecutan de verdad `secretos` y `flujos` (gitleaks 8.30.1 y actionlint 1.7.12);
# 3) `secretos-rama` en un repositorio git temporal: commit base + commit de rama con un
#    identificador de modelo FICTICIO (versión 99, armado por concatenación): debe fallar.
set -uo pipefail
H="$(cd "$(dirname "$0")/../herramientas" && pwd)"
cd "$(dirname "$0")/../repo-ci"
echo "== 1) make help (líneas nuevas)"
make help | grep -E 'pre-commit-todo|secretos|flujos|ci-liviano|ci-pesado' | sed 's/\x1b\[[0-9;]*m//g'
echo "== make -n ci-liviano"
make -n ci-liviano GITLEAKS="$H/gitleaks" ACTIONLINT="$H/actionlint" | sed "s#$H/#<herramientas>/#g"
echo "== make -n ci-pesado"
make -n ci-pesado
echo "== 2) make secretos (árbol con la regla y la línea base propuestas)"
make secretos GITLEAKS="$H/gitleaks" 2>&1 | grep -E 'leaks|scanned' ; echo "exit=${PIPESTATUS[0]}"
echo "== make flujos (ci.yml propuesto)"
make flujos ACTIONLINT="$H/actionlint"; echo "exit=$?"
echo "== 3) make secretos-rama en un git temporal"
T=$(mktemp -d); cp -r . "$T/r"; cd "$T/r"
git init -q -b main . && git -c user.email=spike@ejemplo.invalid -c user.name=spike add -A >/dev/null \
  && git -c user.email=spike@ejemplo.invalid -c user.name=spike commit -qm base
git switch -q -c rama
printf 'Modelo de la instalación: %s%s\n' "mis" "tral-99" > docs/prueba_modelo.md
git -c user.email=spike@ejemplo.invalid -c user.name=spike add docs/prueba_modelo.md
git -c user.email=spike@ejemplo.invalid -c user.name=spike commit -qm "prueba: identificador ficticio"
make secretos-rama GITLEAKS="$H/gitleaks -v" BASE=main 2>&1 | grep -E 'RuleID|File:|Line:|leaks found|no leaks' ; echo "exit=${PIPESTATUS[0]}"
cd /; rm -rf "$T"
