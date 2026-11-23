#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════
# Aquality — Prueba de humo del despliegue de producción (F1)
# ═══════════════════════════════════════════════════════════════
# Recorre el criterio "Hecho cuando" de F1 contra un despliegue vivo, por el
# mismo dominio que usará el navegador (Caddy):
#   1. /health sano y /config.json del frontend
#   2. una tesela de Martin por /tiles con datos de una red importada
#   3. login con un usuario real
#   4. auditoría de epanet/ejemplos/proyecto_nuevo_epsg9377.inp → APROBADO
#   5. reporte semanal generado y descargable
#
# Uso:
#   BASE_URL=https://localhost HUMO_USUARIO=... HUMO_PASSWORD=... \
#     scripts/humo_produccion.sh
# Las credenciales vienen del entorno; nunca se escriben en el repositorio.
# Requiere curl y python3.
# ═══════════════════════════════════════════════════════════════
set -euo pipefail

BASE_URL="${BASE_URL:-https://localhost}"
USUARIO="${HUMO_USUARIO:?definir HUMO_USUARIO}"
CLAVE="${HUMO_PASSWORD:?definir HUMO_PASSWORD}"
RED="${HUMO_RED:-cerete}"
INP="${HUMO_INP:-$(dirname "$0")/../epanet/ejemplos/proyecto_nuevo_epsg9377.inp}"
# Tesela z14 que cubre el casco urbano de Cereté (la red de ejemplo)
TESELA="${HUMO_TESELA:-14/4742/7785}"
ESPERA_S="${HUMO_ESPERA_S:-180}"

CURL=(curl -sS --fail-with-body --max-time 60)
[[ "$BASE_URL" == https://localhost* ]] && CURL+=(-k)   # CA interna de Caddy

ok()    { printf '  ✓ %s\n' "$*"; }
falla() { printf '  ✗ %s\n' "$*" >&2; exit 1; }
json()  { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }

echo "Humo de producción contra $BASE_URL"

# ── 1. Salud y configuración en ejecución ─────────────────────
estado=$("${CURL[@]}" "$BASE_URL/health" | json 'd["status"]') || falla "/health no responde"
[[ "$estado" == "healthy" ]] || falla "/health: $estado"
ok "/health: healthy"

martin=$("${CURL[@]}" "$BASE_URL/config.json" | json 'd["martinUrl"]') || falla "/config.json no responde"
ok "/config.json: martinUrl=$martin"

# ── 2. Tesela de Martin ───────────────────────────────────────
bytes=$("${CURL[@]}" -o /dev/null -w '%{size_download}' "$BASE_URL/tiles/mvt_nodos/$TESELA") \
  || falla "tesela mvt_nodos/$TESELA no responde"
[[ "$bytes" -gt 0 ]] || falla "tesela mvt_nodos/$TESELA vacía (¿red importada?)"
ok "tesela mvt_nodos/$TESELA: $bytes bytes"

# ── 3. Login ──────────────────────────────────────────────────
token=$("${CURL[@]}" -X POST "$BASE_URL/api/v1/auth/login" \
  --data-urlencode "username=$USUARIO" --data-urlencode "password=$CLAVE" \
  | json 'd["access_token"]') || falla "login rechazado"
AUTH=(-H "Authorization: Bearer $token")
ok "login de '$USUARIO'"

# ── 4. Auditoría del diseño nuevo de ejemplo ──────────────────
pid=$("${CURL[@]}" "${AUTH[@]}" -X POST "$BASE_URL/api/v1/auditoria/proyectos" \
  -F "nombre=Humo F1 $(date +%Y%m%d-%H%M%S)" -F "tipo=diseno_nuevo" -F "poblacion_diseno=2900" \
  -F "file=@$INP;type=text/plain" | json 'd["id"]') || falla "no se pudo crear el proyecto de auditoría"
run=$("${CURL[@]}" "${AUTH[@]}" -X POST "$BASE_URL/api/v1/auditoria/proyectos/$pid/ejecutar" \
  | json 'd["run_id"]') || falla "no se pudo lanzar la auditoría"

veredicto=""
for _ in $(seq 1 "$ESPERA_S"); do
  r=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/auditoria/proyectos/$pid/auditorias/$run")
  est=$(echo "$r" | json 'd["estado"]')
  if [[ "$est" == "completado" || "$est" == "error" ]]; then
    veredicto=$(echo "$r" | json 'd.get("veredicto") or d.get("error")')
    break
  fi
  sleep 1
done
[[ "$veredicto" == "APROBADO" ]] || falla "auditoría $run: estado=$est veredicto=$veredicto (se esperaba APROBADO)"
"${CURL[@]}" "${AUTH[@]}" -o /dev/null "$BASE_URL/api/v1/auditoria/proyectos/$pid/dictamen.pdf" \
  || falla "dictamen PDF no disponible"
ok "auditoría $run del proyecto $pid: APROBADO, dictamen PDF disponible"

# ── 5. Reporte semanal ────────────────────────────────────────
tarea=$("${CURL[@]}" "${AUTH[@]}" -X POST "$BASE_URL/api/v1/reportes/semanal?municipio=$RED" \
  | json 'd["task_id"]') || falla "no se pudo pedir el reporte"
estado=""
for _ in $(seq 1 "$ESPERA_S"); do
  estado=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/tareas/$tarea" | json 'd["state"]')
  [[ "$estado" == "SUCCESS" || "$estado" == "FAILURE" ]] && break
  sleep 1
done
[[ "$estado" == "SUCCESS" ]] || falla "reporte $tarea: $estado"
rid=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/reportes/historial" \
  | json 'd["datos"][0]["id"]') \
  || falla "historial de reportes vacío"
"${CURL[@]}" "${AUTH[@]}" -o /dev/null "$BASE_URL/api/v1/reportes/descargar/$rid" || falla "reporte $rid no descargable"
ok "reporte semanal de $RED generado (id $rid) y descargable"

echo "Humo de producción: OK"
