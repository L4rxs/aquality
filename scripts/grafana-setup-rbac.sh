#!/bin/bash
# ═══════════════════════════════════════════════════════
# BlueMetrics v10.3.0 — Setup RBAC en Grafana
# ═══════════════════════════════════════════════════════
# Configura roles y usuarios Grafana para BI Self-Service
# ═══════════════════════════════════════════════════════

set -e

GF_URL="http://localhost:3000"
GF_ADMIN_USER="${GF_ADMIN_USER:-admin}"
GF_ADMIN_PASS="${GF_SECURITY_ADMIN_PASSWORD:-admin}" # Default fallback

echo "🔐 Configurando RBAC en Grafana..."

# 1. Crear organization para BI (si no existe)
curl -s -X POST -u "${GF_ADMIN_USER}:${GF_ADMIN_PASS}" \
  -H "Content-Type: application/json" \
  -d '{"name":"BlueMetrics BI"}' \
  "${GF_URL}/api/orgs" || true

# 2. Asignar configuración base global para usuarios nuevos si quisiéramos hacerlo vía API
# Sin embargo, crearemos un usuario de ejemplo Viewer:
curl -s -X POST -u "${GF_ADMIN_USER}:${GF_ADMIN_PASS}" \
  -H "Content-Type: application/json" \
  -d '{"name":"Gerente Cereté","email":"gerente@cerete.gov.co","login":"gerente_cerete","password":"TempPass123!","role":"Viewer"}' \
  "${GF_URL}/api/admin/users" || echo "Usuario ya existe o error en creación"

echo "✅ RBAC configurado. Crear usuarios manualmente desde UI según perfil:"
echo "   - Usuarios gerencia: rol Viewer"
echo "   - Usuarios analistas: rol Editor"
echo "   - Administradores BM: rol Admin"
