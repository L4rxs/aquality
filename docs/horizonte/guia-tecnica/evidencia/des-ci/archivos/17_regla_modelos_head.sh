#!/usr/bin/env bash
# Spike DES-CI 17: la regla identificador-modelo-ia y la línea base propuestas, aplicadas
# como en CI (gitleaks dir . desde la raíz, SIN --config: gitleaks lee .gitleaks.toml y
# .gitleaksignore del directorio), sobre:
#   (a) el HEAD actual de la rama del roadmap (incluye docs/horizonte/guia-tecnica/ ya subido);
#   (b) (a) + los archivos de la guía en borrador (/home/claude/guia/*.md) copiados a
#       docs/horizonte/guia-tecnica/, como quedarán al integrarse.
# Solo se imprime archivo:línea:regla; el texto encontrado se redacta al 100 %.
set -euo pipefail
GL="$(realpath "${1:?gitleaks}")"; TOML="$(realpath "${2:?gitleaks.toml propuesto}")"; IGN="$(realpath "${3:?gitleaksignore propuesto}")"
T=$(mktemp -d)
git -C /home/claude/aquality archive HEAD | tar -x -C "$T"
echo "HEAD: $(git -C /home/claude/aquality rev-parse --short HEAD)"
cp "$TOML" "$T/.gitleaks.toml"; cp "$IGN" "$T/.gitleaksignore"
correr() {
  set +e; ( cd "$T" && "$GL" dir . --no-banner --redact=100 --report-format json --report-path /tmp/gl17.json >/dev/null 2>&1 ); rc=$?; set -e
  echo "exit=$rc"
  python3 -c '
import json; r=json.load(open("/tmp/gl17.json"))
print("hallazgos:", len(r))
for x in r: print("  ", x["File"], x["StartLine"], x["RuleID"])'
}
echo "== (a) HEAD tal cual, con la regla y la línea base propuestas"
correr
echo "== (b) HEAD + borradores de la guía en docs/horizonte/guia-tecnica/"
mkdir -p "$T/docs/horizonte/guia-tecnica"
cp /home/claude/guia/[0-9]*.md /home/claude/guia/_T-*.md "$T/docs/horizonte/guia-tecnica/" 2>/dev/null || true
ls "$T/docs/horizonte/guia-tecnica/" | tr '\n' ' '; echo
correr
echo "== (c) (b) + la carpeta de evidencia de la guía en borrador (/home/claude/guia/evidencia)"
rm -rf "$T/docs/horizonte/guia-tecnica/evidencia"; cp -r /home/claude/guia/evidencia "$T/docs/horizonte/guia-tecnica/evidencia"
echo "archivos de evidencia: $(find "$T/docs/horizonte/guia-tecnica/evidencia" -type f | wc -l)"
correr
rm -rf "$T"
