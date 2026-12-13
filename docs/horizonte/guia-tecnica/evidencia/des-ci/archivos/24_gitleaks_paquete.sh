#!/usr/bin/env bash
# Spike DES-CI 24: ¿se puede escanear con gitleaks 8.30.1 el contenido de las imágenes del paquete?
# Parte 1: `gitleaks dir` sobre el archivo de `docker save | gzip` con --max-archive-depth
#          (control positivo: imagen con un identificador FICTICIO, versión 99).
# Parte 2: exportar el sistema de archivos de cada imagen (docker create + docker export) y
#          correr `gitleaks dir` sobre (a) todo el árbol y (b) solo /app (código de Aquality).
# Config: la propuesta (reglas por defecto + identificador-modelo-ia). Solo conteos; texto redactado.
set -uo pipefail
GL="$(realpath "${1:?gitleaks}")"; CONF="$(realpath "${2:?config}")"; CONTROL_TGZ="${3:?control.tar.gz}"; shift 3
resumen() { python3 - "$1" <<'PY'
import json, sys, collections
r = json.load(open(sys.argv[1]))
print("   hallazgos:", len(r))
c = collections.Counter((x["RuleID"], "/".join(x["File"].split("/")[:6])[:80]) for x in r)
for (regla, arch), k in c.most_common(8):
    print(f"   {k:5d}  {regla:26s} {arch}")
PY
}
escanear() { "$GL" dir "$1" --config "$CONF" --no-banner --redact=100 --max-target-megabytes 50 \
               --report-format json --report-path /tmp/gl24.json "${@:2}" >/tmp/gl24.log 2>&1
  echo "   exit=$? · $(grep -o 'scanned ~[^)]*)' /tmp/gl24.log)"; resumen /tmp/gl24.json; }
echo "== Parte 1: docker save | gzip del control, --max-archive-depth 8"
D=$(mktemp -d); cp "$CONTROL_TGZ" "$D/"; escanear "$D" --max-archive-depth 8; rm -rf "$D"
echo "== Parte 2: sistema de archivos exportado"
for img in "$@"; do
  D=$(mktemp -d); c=$(docker create "$img" sh 2>/dev/null || docker create --entrypoint sh "$img")
  docker export "$c" | tar -x -C "$D" 2>/dev/null; docker rm "$c" >/dev/null
  echo "-- $img (árbol exportado: $(du -sh "$D" | cut -f1))"
  echo "   (a) todo el árbol"; escanear "$D"
  if [ -d "$D/app" ]; then echo "   (b) solo /app"; escanear "$D/app"; fi
  if [ -d "$D/etc/aquality" ]; then echo "   (b) solo /etc/aquality"; escanear "$D/etc/aquality"; fi
  rm -rf "$D"
done
