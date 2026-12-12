#!/usr/bin/env bash
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
#
# F24b · Corre la suite E2E dentro del contenedor oficial de Playwright, el mismo que usa
# el CI: igual Chromium, igual sistema y mismas fuentes. Así las capturas de referencia de
# la regresión visual (e2e/visual.spec.ts-snapshots) coinciden en cualquier máquina.
#
#   e2e/contenedor.sh                         # toda la suite
#   e2e/contenedor.sh e2e/visual.spec.ts --update-snapshots   # regenerar las referencias
#
# La plataforma (Next en :3002, API en :8000, Martin en :3001) corre en el anfitrión; el
# contenedor la alcanza por la red del anfitrión. Las credenciales de prueba se pasan por
# las variables E2E_* del entorno, nunca en el repositorio.
set -euo pipefail

IMAGEN="${PW_IMAGEN:-mcr.microsoft.com/playwright:v1.60.0-noble@sha256:9bd26ad900bb5e0f4dee75839e957a89ae89c2b7ab1e76050e559790e946b948}"
raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"

vars=()
while IFS= read -r v; do vars+=(-e "$v"); done < <(env | grep -oE '^(E2E_[A-Z0-9_]+|CI)=' | tr -d '=')

exec docker run --rm --network host --ipc=host \
  -v "$raiz:/repo" -w /repo/frontend/aquality-web \
  "${vars[@]}" "$IMAGEN" npx playwright test "$@"
