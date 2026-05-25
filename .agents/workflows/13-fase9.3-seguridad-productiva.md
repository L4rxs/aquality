# Workflow: Fase 9.3 — Seguridad Productiva

**Versión:** 1.0  
**Fecha:** 2026-05-23  
**Duración estimada:** 5-7 días  
**Agente responsable:** DevOps Security Engineer (`.agents/personas/devops-security-engineer.md`)  
**Rules aplicables:** `.agents/rules/fase-9.3-seguridad.md`  
**Dependencia:** Fase 9.2 completada (tag `v9.2.0`, CI/CD operativo)  
**Contexto:** `docs/VEREDICTO_PROYECTO_Y_PLAN_FASE9_10.md`, decisiones técnicas del usuario

---

## 🎯 Objetivo

Implementar seguridad de producción robusta para BlueMetrics mediante defensa en profundidad de 3 capas:
1. **UFW Firewall**: Solo puertos 80/443 públicos, SSH solo vía Tailscale
2. **Caddy Proxy Reverso**: HTTPS automático con Let's Encrypt, BasicAuth para servicios internos
3. **Tailscale VPN**: Acceso administrativo seguro sin IP pública fija

## 📋 Principios Rectores

1. **Defensa en profundidad:** 3 capas de seguridad independientes (UFW + Caddy + Tailscale)
2. **HTTPS obligatorio:** Todo el tráfico público cifrado con Let's Encrypt
3. **Zero trust networking:** SSH solo accesible vía Tailscale VPN
4. **BasicAuth suficiente:** Para servicios internos (Grafana, Kuma) protegidos por UFW + Tailscale
5. **Cookies seguras:** `secure=True`, `samesite=strict` en producción
6. **CORS estricto:** Solo orígenes explícitos desde variable de entorno
7. **Caddy parametrizado:** `${DOMAIN}` para permitir dev local y producción con mismo Caddyfile
8. **Rotación de credenciales:** Scripts documentados para cambiar secrets periódicamente

## 🏗️ Arquitectura de Seguridad

```
┌─────────────────────────────────────────────────────────────┐
│  INTERNET PÚBLICO                                           │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ Solo puertos 80 (HTTP) y 443 (HTTPS)                 │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│  CAPA 1: UFW FIREWALL                                       │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ Default: DENY ALL INCOMING                           │  │
│  │ Allow: 80/tcp (HTTP → Caddy)                         │  │
│  │ Allow: 443/tcp (HTTPS → Caddy)                       │  │
│  │ Allow: tailscale0:22 (SSH solo vía VPN)              │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│  CAPA 2: CADDY PROXY REVERSO                                │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ HTTPS automático (Let's Encrypt)                     │  │
│  │ ${DOMAIN} → reverse_proxy localhost:8000 (API)       │  │
│  │ grafana.${DOMAIN} → BasicAuth → localhost:3000       │  │
│  │ kuma.${DOMAIN} → BasicAuth → localhost:3001          │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│  CAPA 3: TAILSCALE VPN (Acceso Administrativo)              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ Red privada virtual (100.x.x.x)                      │  │
│  │ SSH: bmadmin@100.x.x.x (solo vía Tailscale)          │  │
│  │ NAT traversal automático (funciona detrás de CGNAT)  │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

## 🚦 Gate de Entrada (Prerequisitos)

Antes de iniciar STEP 1, valida que Fase 9.2 está completada:

```bash
# Gate 1: Tag v9.2.0 existe
git tag | grep -q "v9.2.0" && echo "GATE1: OK" || echo "GATE1: FAIL"

# Gate 2: CI/CD operativo (workflows existen)
[ -f ".github/workflows/ci.yml" ] && [ -f ".github/workflows/release.yml" ] && echo "GATE2: OK" || echo "GATE2: FAIL"

# Gate 3: docker-compose.prod.yml existe
[ -f "docker-compose.prod.yml" ] && echo "GATE3: OK" || echo "GATE3: FAIL"

# Gate 4: install.sh existe
[ -f "install.sh" ] && echo "GATE4: OK" || echo "GATE4: FAIL"

# Gate 5: Ubuntu 22.04/24.04 (para pruebas locales)
grep -q "Ubuntu" /etc/os-release 2>/dev/null && echo "GATE5: OK" || echo "GATE5: SKIP (no Ubuntu local)"
```

**Si algún gate falla:** NO continúes. Completa la fase correspondiente primero.

---

## 🔒 STEP 1: Crear Caddyfile Parametrizado

**Objetivo:** Archivo de configuración de Caddy que funciona tanto en desarrollo local (CA interna) como en producción (Let's Encrypt).

### 1.1 Crear Caddyfile

**Archivo:** `Caddyfile` (nuevo en raíz)

```caddyfile
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.3.0 — Caddyfile (Proxy Reverso)
# ═══════════════════════════════════════════════════════════════
# Configuración parametrizada para:
#   - Desarrollo local: DOMAIN=localhost (CA interna auto-firmada)
#   - Producción: DOMAIN=bluemetrics.empresa.com (Let's Encrypt)
# ═══════════════════════════════════════════════════════════════

{
    # Email para notificaciones de Let's Encrypt
    email admin@{$DOMAIN}
    
    # Descomentar para desarrollo local (CA interna auto-firmada)
    # local_certs
    
    # Servidores DNS (opcional, para resolución interna)
    # servers {
    #     resolver 8.8.8.8 1.1.1.1
    # }
}

# ── API Principal ─────────────────────────────────────────────
{$DOMAIN} {
    # Logs de acceso
    log {
        output file /var/log/caddy/api-access.log
        format json
    }
    
    # Proxy a FastAPI backend
    reverse_proxy localhost:8000 {
        # Headers de forwarded
        header_up X-Real-IP {remote_host}
        header_up X-Forwarded-For {remote_host}
        header_up X-Forwarded-Proto {scheme}
        
        # Timeouts
        transport http {
            keepalive 30s
            keepalive_idle_conns 10
        }
    }
    
    # Compresión
    encode gzip zstd
}

# ── Grafana (con BasicAuth) ──────────────────────────────────
grafana.{$DOMAIN} {
    log {
        output file /var/log/caddy/grafana-access.log
        format json
    }
    
    # BasicAuth para acceso administrativo
    basicauth {
        {$GRAFANA_ADMIN_USER} {$GRAFANA_ADMIN_HASH}
    }
    
    reverse_proxy localhost:3000 {
        header_up X-Real-IP {remote_host}
        header_up X-Forwarded-For {remote_host}
    }
}

# ── Uptime Kuma (con BasicAuth) ──────────────────────────────
kuma.{$DOMAIN} {
    log {
        output file /var/log/caddy/kuma-access.log
        format json
    }
    
    basicauth {
        {$KUMA_ADMIN_USER} {$KUMA_ADMIN_HASH}
    }
    
    reverse_proxy localhost:3001 {
        header_up X-Real-IP {remote_host}
        header_up X-Forwarded-For {remote_host}
    }
}

# ── MLflow (con BasicAuth) ───────────────────────────────────
mlflow.{$DOMAIN} {
    log {
        output file /var/log/caddy/mlflow-access.log
        format json
    }
    
    basicauth {
        {$MLFLOW_ADMIN_USER} {$MLFLOW_ADMIN_HASH}
    }
    
    reverse_proxy localhost:5000 {
        header_up X-Real-IP {remote_host}
        header_up X-Forwarded-For {remote_host}
    }
}

# ── Redirección HTTP → HTTPS ─────────────────────────────────
:80 {
    redir https://{host}{uri} permanent
}
```

### 1.2 Crear .env.caddy (variables de Caddy)

**Archivo:** `.env.caddy` (nuevo en raíz)

```bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.3.0 — Variables de Caddy
# ═══════════════════════════════════════════════════════════════
# Copia este archivo a /etc/caddy/.env y configura las variables
# ═══════════════════════════════════════════════════════════════

# ── DOMINIO ──────────────────────────────────────────────────
# Desarrollo local: localhost
# Producción: bluemetrics.empresa.com
DOMAIN=localhost

# ── GRAFANA ──────────────────────────────────────────────────
GRAFANA_ADMIN_USER=admin
# Generar hash bcrypt: caddy hash-password --plaintext "TuPasswordSeguro"
GRAFANA_ADMIN_HASH=$2a$14$HASH_BCRYPT_AQUI

# ── UPTIME KUMA ──────────────────────────────────────────────
KUMA_ADMIN_USER=admin
KUMA_ADMIN_HASH=$2a$14$HASH_BCRYPT_AQUI

# ── MLFLOW ───────────────────────────────────────────────────
MLFLOW_ADMIN_USER=admin
MLFLOW_ADMIN_HASH=$2a$14$HASH_BCRYPT_AQUI
```

### 1.3 Validación del STEP 1

```bash
# Verificar que los archivos existen
[ -f "Caddyfile" ] && echo "✅ Caddyfile creado"
[ -f ".env.caddy" ] && echo "✅ .env.caddy creado"

# Validar sintaxis de Caddyfile (si Caddy está instalado)
if command -v caddy &>/dev/null; then
    caddy validate --config Caddyfile --adapter caddyfile && echo "✅ Caddyfile válido"
else
    echo "⚠️  Caddy no instalado (validación omitida)"
fi
```

**Gate STEP 1:**
- ✅ `Caddyfile` creado con sintaxis válida
- ✅ `.env.caddy` creado con variables parametrizadas
- ✅ Soporta `${DOMAIN}` para dev y producción
- ✅ BasicAuth configurado para Grafana, Kuma, MLflow
- ✅ Redirección HTTP → HTTPS automática

---

## 🛠️ STEP 2: Crear Script de Instalación de Caddy

**Objetivo:** Script que instala Caddy como paquete del sistema (NO Docker) y configura el servicio systemd.

### 2.1 Crear install-caddy.sh

**Archivo:** `scripts/install-caddy.sh` (nuevo, ejecutable)

```bash
#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.3.0 — Instalador de Caddy
# ═══════════════════════════════════════════════════════════════
# Instala Caddy como paquete del sistema (NO Docker).
# Configura Caddyfile y servicio systemd.
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

log_info() { echo -e "${CYAN}[INFO]${NC} $1"; }
log_ok() { echo -e "${GREEN}[OK]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# ── Validaciones ─────────────────────────────────────────────

if [ "$EUID" -ne 0 ]; then
    log_error "Este script debe ejecutarse como root (usa sudo)"
    exit 1
fi

if [ ! -f "Caddyfile" ]; then
    log_error "Caddyfile no encontrado en el directorio actual"
    exit 1
fi

if [ ! -f ".env.caddy" ]; then
    log_error ".env.caddy no encontrado en el directorio actual"
    exit 1
fi

# ── Instalar Caddy ───────────────────────────────────────────

log_info "Instalando Caddy..."

if command -v caddy &>/dev/null; then
    log_ok "Caddy ya instalado: $(caddy version)"
else
    # Agregar repositorio oficial de Caddy
    apt-get update -qq
    apt-get install -y -qq debian-keyring debian-archive-keyring apt-transport-https curl
    
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | \
        gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
    
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | \
        tee /etc/apt/sources.list.d/caddy-stable.list
    
    apt-get update -qq
    apt-get install -y -qq caddy
    
    log_ok "Caddy instalado: $(caddy version)"
fi

# ── Configurar Caddyfile ─────────────────────────────────────

log_info "Configurando Caddyfile..."

# Backup del Caddyfile anterior (si existe)
if [ -f /etc/caddy/Caddyfile ]; then
    cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.backup.$(date +%Y%m%d_%H%M%S)
    log_info "Backup creado: /etc/caddy/Caddyfile.backup.*"
fi

# Copiar nuevo Caddyfile
cp Caddyfile /etc/caddy/Caddyfile
chown root:caddy /etc/caddy/Caddyfile
chmod 644 /etc/caddy/Caddyfile

log_ok "Caddyfile configurado"

# ── Configurar variables de entorno ──────────────────────────

log_info "Configurando variables de entorno..."

# Crear directorio para variables de Caddy
mkdir -p /etc/caddy

# Copiar .env.caddy
cp .env.caddy /etc/caddy/.env
chown root:caddy /etc/caddy/.env
chmod 640 /etc/caddy/.env

# Configurar systemd para cargar variables
mkdir -p /etc/systemd/system/caddy.service.d

cat > /etc/systemd/system/caddy.service.d/override.conf << 'EOF'
[Service]
EnvironmentFile=/etc/caddy/.env
EOF

systemctl daemon-reload

log_ok "Variables de entorno configuradas"

# ── Crear directorio de logs ─────────────────────────────────

log_info "Creando directorio de logs..."

mkdir -p /var/log/caddy
chown caddy:caddy /var/log/caddy
chmod 755 /var/log/caddy

log_ok "Directorio de logs creado"

# ── Generar hashes bcrypt ────────────────────────────────────

log_info "Generando hashes bcrypt para BasicAuth..."

echo ""
echo "═══════════════════════════════════════════════════════"
echo "  Generación de Hashes Bcrypt"
echo "═══════════════════════════════════════════════════════"
echo ""

# Grafana
read -p "Password para Grafana admin: " -s GRAFANA_PASS
echo ""
GRAFANA_HASH=$(caddy hash-password --plaintext "$GRAFANA_PASS")
echo -e "${GREEN}Hash Grafana:${NC} $GRAFANA_HASH"

# Kuma
read -p "Password para Kuma admin: " -s KUMA_PASS
echo ""
KUMA_HASH=$(caddy hash-password --plaintext "$KUMA_PASS")
echo -e "${GREEN}Hash Kuma:${NC} $KUMA_HASH"

# MLflow
read -p "Password para MLflow admin: " -s MLFLOW_PASS
echo ""
MLFLOW_HASH=$(caddy hash-password --plaintext "$MLFLOW_PASS")
echo -e "${GREEN}Hash MLflow:${NC} $MLFLOW_HASH"

# Actualizar .env con hashes
sed -i "s|^GRAFANA_ADMIN_HASH=.*|GRAFANA_ADMIN_HASH=$GRAFANA_HASH|" /etc/caddy/.env
sed -i "s|^KUMA_ADMIN_HASH=.*|KUMA_ADMIN_HASH=$KUMA_HASH|" /etc/caddy/.env
sed -i "s|^MLFLOW_ADMIN_HASH=.*|MLFLOW_ADMIN_HASH=$MLFLOW_HASH|" /etc/caddy/.env

log_ok "Hashes bcrypt generados y guardados"

# ── Configurar dominio ───────────────────────────────────────

log_info "Configurando dominio..."

echo ""
echo "═══════════════════════════════════════════════════════"
echo "  Configuración de Dominio"
echo "═══════════════════════════════════════════════════════"
echo ""
echo "Opciones:"
echo "  1) Desarrollo local (localhost, CA interna)"
echo "  2) Producción (dominio real con Let's Encrypt)"
echo ""
read -p "Selecciona opción (1/2): " DOMAIN_OPTION

case $DOMAIN_OPTION in
    1)
        DOMAIN="localhost"
        sed -i "s|^DOMAIN=.*|DOMAIN=$DOMAIN|" /etc/caddy/.env
        # Habilitar CA interna
        sed -i 's|# local_certs|local_certs|' /etc/caddy/Caddyfile
        log_ok "Dominio configurado: $DOMAIN (CA interna)"
        ;;
    2)
        read -p "Ingresa el dominio (ej: bluemetrics.empresa.com): " DOMAIN
        sed -i "s|^DOMAIN=.*|DOMAIN=$DOMAIN|" /etc/caddy/.env
        log_ok "Dominio configurado: $DOMAIN (Let's Encrypt)"
        ;;
    *)
        log_error "Opción inválida"
        exit 1
        ;;
esac

# ── Iniciar servicio ─────────────────────────────────────────

log_info "Iniciando servicio Caddy..."

systemctl enable caddy
systemctl restart caddy

sleep 3

if systemctl is-active --quiet caddy; then
    log_ok "Caddy está corriendo"
else
    log_error "Caddy no inició correctamente"
    journalctl -u caddy --no-pager -n 20
    exit 1
fi

# ── Validación final ─────────────────────────────────────────

log_info "Validando instalación..."

echo ""
echo "═══════════════════════════════════════════════════════"
echo -e "${GREEN}  ✅ INSTALACIÓN DE CADDY COMPLETADA${NC}"
echo "═══════════════════════════════════════════════════════"
echo ""
echo "  Dominio: $DOMAIN"
echo ""
echo "  Accesos:"
echo "    API:     https://$DOMAIN"
echo "    Grafana: https://grafana.$DOMAIN"
echo "    Kuma:    https://kuma.$DOMAIN"
echo "    MLflow:  https://mlflow.$DOMAIN"
echo ""
echo "  Archivos de configuración:"
echo "    Caddyfile: /etc/caddy/Caddyfile"
echo "    Variables: /etc/caddy/.env"
echo "    Logs:      /var/log/caddy/"
echo ""
echo "  Comandos útiles:"
echo "    sudo systemctl status caddy"
echo "    sudo systemctl restart caddy"
echo "    sudo journalctl -u caddy -f"
echo "    sudo caddy reload --config /etc/caddy/Caddyfile"
echo ""

if [ "$DOMAIN" = "localhost" ]; then
    echo -e "${YELLOW}  ⚠️  NOTA: CA interna auto-firmada${NC}"
    echo "  Para confiar en el certificado:"
    echo "    caddy trust"
    echo ""
fi

echo "═══════════════════════════════════════════════════════"
```

### 2.2 Hacer ejecutable y validar

```bash
chmod +x scripts/install-caddy.sh

# Validar sintaxis
bash -n scripts/install-caddy.sh && echo "✅ install-caddy.sh sintaxis OK"
```

**Gate STEP 2:**
- ✅ `scripts/install-caddy.sh` ejecutable y sintaxis válida
- ✅ Instala Caddy desde repositorio oficial
- ✅ Configura Caddyfile y variables de entorno
- ✅ Genera hashes bcrypt interactivamente
- ✅ Configura dominio (localhost o producción)
- ✅ Inicia servicio systemd

---

## 🔥 STEP 3: Configurar UFW (Firewall)

**Objetivo:** Configurar UFW para permitir solo tráfico HTTP/HTTPS público y SSH vía Tailscale.

### 3.1 Crear setup-ufw.sh

**Archivo:** `scripts/setup-ufw.sh` (nuevo, ejecutable)

```bash
#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.3.0 — Configuración de UFW
# ═══════════════════════════════════════════════════════════════
# Configura UFW con política restrictiva:
#   - Default: DENY ALL INCOMING
#   - Allow: 80/tcp (HTTP → Caddy)
#   - Allow: 443/tcp (HTTPS → Caddy)
#   - Allow: SSH solo vía Tailscale (después de instalar Tailscale)
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

log_info() { echo -e "${CYAN}[INFO]${NC} $1"; }
log_ok() { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# ── Validaciones ─────────────────────────────────────────────

if [ "$EUID" -ne 0 ]; then
    log_error "Este script debe ejecutarse como root (usa sudo)"
    exit 1
fi

if ! command -v ufw &>/dev/null; then
    log_info "Instalando UFW..."
    apt-get update -qq
    apt-get install -y -qq ufw
fi

# ── Advertencia crítica ──────────────────────────────────────

echo ""
echo -e "${YELLOW}═══════════════════════════════════════════════════════${NC}"
echo -e "${YELLOW}  ⚠️  ADVERTENCIA CRÍTICA${NC}"
echo -e "${YELLOW}═══════════════════════════════════════════════════════${NC}"
echo ""
echo "  Este script configurará UFW con política restrictiva."
echo "  Una vez activado, SOLO estos puertos estarán abiertos:"
echo ""
echo "    • 80/tcp  (HTTP → Caddy)"
echo "    • 443/tcp (HTTPS → Caddy)"
echo "    • 22/tcp  (SSH temporal, se cerrará con Tailscale)"
echo ""
echo "  Si estás conectado por SSH y activas UFW sin permitir"
echo "  el puerto 22, PERDERÁS ACCESO al servidor."
echo ""
read -p "  ¿Continuar? (escribe 'SI' para confirmar): " CONFIRM

if [ "$CONFIRM" != "SI" ]; then
    log_info "Configuración cancelada"
    exit 0
fi

# ── Configurar reglas ────────────────────────────────────────

log_info "Configurando reglas de UFW..."

# Resetear reglas anteriores
ufw --force reset

# Política por defecto
ufw default deny incoming
ufw default allow outgoing

# Permitir HTTP/HTTPS (para Caddy)
ufw allow 80/tcp comment "HTTP → Caddy redirige a HTTPS"
ufw allow 443/tcp comment "HTTPS producción (Caddy)"

# Permitir SSH temporalmente (se cerrará después de configurar Tailscale)
ufw allow 22/tcp comment "SSH temporal (mover a Tailscale)"

log_ok "Reglas configuradas"

# ── Activar UFW ──────────────────────────────────────────────

log_info "Activando UFW..."

# Verificar que SSH está permitido antes de activar
if ! ufw status | grep -q "22/tcp.*ALLOW"; then
    log_error "Puerto 22 no está permitido. No actives UFW o perderás acceso SSH."
    exit 1
fi

ufw --force enable

log_ok "UFW activado"

# ── Mostrar estado ───────────────────────────────────────────

echo ""
echo "═══════════════════════════════════════════════════════"
echo -e "${GREEN}  ✅ UFW CONFIGURADO Y ACTIVADO${NC}"
echo "═══════════════════════════════════════════════════════"
echo ""
ufw status verbose
echo ""
echo "  Próximos pasos:"
echo "    1. Instala Tailscale: sudo ./scripts/setup-tailscale.sh"
echo "    2. Conéctate por SSH vía Tailscale"
echo "    3. Cierra puerto 22 público: sudo ufw delete allow 22/tcp"
echo ""
echo "═══════════════════════════════════════════════════════"
```

### 3.2 Hacer ejecutable y validar

```bash
chmod +x scripts/setup-ufw.sh

# Validar sintaxis
bash -n scripts/setup-ufw.sh && echo "✅ setup-ufw.sh sintaxis OK"
```

**Gate STEP 3:**
- ✅ `scripts/setup-ufw.sh` ejecutable y sintaxis válida
- ✅ Requiere confirmación explícita ("SI")
- ✅ Configura política default deny
- ✅ Permite solo 80/443 públicos
- ✅ Permite SSH temporalmente (advertencia crítica)
- ✅ Muestra estado final y próximos pasos

---

## 🔐 STEP 4: Instalar Tailscale VPN

**Objetivo:** Instalar Tailscale para acceso SSH seguro sin IP pública fija.

### 4.1 Crear setup-tailscale.sh

**Archivo:** `scripts/setup-tailscale.sh` (nuevo, ejecutable)

```bash
#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.3.0 — Instalación de Tailscale
# ═══════════════════════════════════════════════════════════════
# Instala Tailscale VPN para acceso SSH seguro.
# Después de instalar, SSH solo será accesible vía Tailscale.
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

log_info() { echo -e "${CYAN}[INFO]${NC} $1"; }
log_ok() { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# ── Validaciones ─────────────────────────────────────────────

if [ "$EUID" -ne 0 ]; then
    log_error "Este script debe ejecutarse como root (usa sudo)"
    exit 1
fi

# Verificar que UFW está activo
if ! ufw status | grep -q "Status: active"; then
    log_warn "UFW no está activo. Ejecuta primero: sudo ./scripts/setup-ufw.sh"
    read -p "¿Continuar sin UFW? (s/N) " -n 1 -r
    echo
    [[ $REPLY =~ ^[Ss]$ ]] || exit 1
fi

# ── Instalar Tailscale ───────────────────────────────────────

log_info "Instalando Tailscale..."

if command -v tailscale &>/dev/null; then
    log_ok "Tailscale ya instalado: $(tailscale version)"
else
    curl -fsSL https://tailscale.com/install.sh | sh
    log_ok "Tailscale instalado: $(tailscale version)"
fi

# ── Iniciar Tailscale ────────────────────────────────────────

log_info "Iniciando Tailscale..."

if tailscale status &>/dev/null; then
    log_ok "Tailscale ya está corriendo"
    tailscale status
else
    echo ""
    echo "═══════════════════════════════════════════════════════"
    echo "  Iniciando Tailscale"
    echo "═══════════════════════════════════════════════════════"
    echo ""
    echo "  Se abrirá una URL en el navegador."
    echo "  Ábrela y autoriza este servidor en tu cuenta de Tailscale."
    echo ""
    
    tailscale up
    
    log_ok "Tailscale conectado"
fi

# ── Obtener IP de Tailscale ──────────────────────────────────

TAILSCALE_IP=$(tailscale ip -4)

log_ok "IP de Tailscale: $TAILSCALE_IP"

# ── Configurar UFW para SSH solo vía Tailscale ───────────────

log_info "Configurando UFW para SSH solo vía Tailscale..."

# Eliminar regla de SSH público
if ufw status | grep -q "22/tcp.*ALLOW IN.*Anywhere"; then
    ufw delete allow 22/tcp
    log_info "Regla de SSH público eliminada"
fi

# Permitir SSH solo en interfaz tailscale0
ufw allow in on tailscale0 to any port 22 comment "SSH solo vía Tailscale"

log_ok "SSH configurado solo para Tailscale"

# ── Mostrar estado final ─────────────────────────────────────

echo ""
echo "═══════════════════════════════════════════════════════"
echo -e "${GREEN}  ✅ TAILSCALE CONFIGURADO${NC}"
echo "═══════════════════════════════════════════════════════"
echo ""
echo "  IP de Tailscale: $TAILSCALE_IP"
echo ""
echo "  Acceso SSH:"
echo "    Desde tu laptop (con Tailscale instalado):"
echo "      ssh bmadmin@$TAILSCALE_IP"
echo ""
echo "  Estado de UFW:"
ufw status numbered
echo ""
echo -e "${YELLOW}  ⚠️  IMPORTANTE:${NC}"
echo "    • Instala Tailscale en tu laptop: https://tailscale.com/download"
echo "    • Conéctate por SSH usando la IP de Tailscale"
echo "    • El puerto 22 público está cerrado"
echo ""
echo "  Comandos útiles:"
echo "    tailscale status     # Ver nodos conectados"
echo "    tailscale ip -4      # Ver IP de Tailscale"
echo "    tailscale down       # Desconectar"
echo ""
echo "═══════════════════════════════════════════════════════"
```

### 4.2 Hacer ejecutable y validar

```bash
chmod +x scripts/setup-tailscale.sh

# Validar sintaxis
bash -n scripts/setup-tailscale.sh && echo "✅ setup-tailscale.sh sintaxis OK"
```

**Gate STEP 4:**
- ✅ `scripts/setup-tailscale.sh` ejecutable y sintaxis válida
- ✅ Instala Tailscale desde script oficial
- ✅ Inicia Tailscale con autorización interactiva
- ✅ Obtiene IP de Tailscale automáticamente
- ✅ Configura UFW para SSH solo vía Tailscale
- ✅ Muestra instrucciones de acceso SSH

---

## 🔒 STEP 5: Cookies Seguras y CORS Estricto

**Objetivo:** Actualizar código backend para usar cookies seguras en producción y CORS estricto.

### 5.1 Actualizar auth.py para cookies seguras

**Archivo:** `src/api/routers/auth.py` (modificar)

Buscar la función de login y actualizar el `set_cookie`:

```python
# ANTES (inseguro en producción):
response.set_cookie(
    key="access_token",
    value=token,
    httponly=True,
    secure=False,  # ❌ Inseguro en HTTPS
    samesite="lax"
)

# DESPUÉS (seguro):
from src.core.config import settings

response.set_cookie(
    key="access_token",
    value=token,
    httponly=True,
    secure=settings.APP_ENV == "production",  # ✅ True en producción
    samesite="strict" if settings.APP_ENV == "production" else "lax",
    max_age=settings.JWT_EXPIRY_HOURS * 3600
)
```

### 5.2 Actualizar main.py para CORS estricto

**Archivo:** `src/api/main.py` (modificar)

Buscar la configuración de CORS y actualizar:

```python
# ANTES (CORS abierto):
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # ❌ Demasiado permisivo
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# DESPUÉS (CORS estricto):
from src.core.config import settings

# Obtener orígenes permitidos desde variable de entorno
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,  # ✅ Solo orígenes explícitos
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=["Authorization", "Content-Type"],
)
```

### 5.3 Actualizar .env.example

**Archivo:** `.env.example` (agregar al final)

```bash
# ── CORS (Fase 9.3) ──────────────────────────────────────────
# Lista de orígenes permitidos separados por coma
# Desarrollo: http://localhost:5173
# Producción: https://bluemetrics.empresa.com
CORS_ORIGINS=http://localhost:5173
```

### 5.4 Validación del STEP 5

```bash
# Verificar que los archivos fueron modificados
grep -q "settings.APP_ENV" src/api/routers/auth.py && echo "✅ auth.py actualizado"
grep -q "CORS_ORIGINS" src/api/main.py && echo "✅ main.py actualizado"
grep -q "CORS_ORIGINS" .env.example && echo "✅ .env.example actualizado"

# Ejecutar tests backend para verificar que no hay regresiones
make test-backend
```

**Gate STEP 5:**
- ✅ `auth.py` usa `secure=True` en producción
- ✅ `main.py` usa CORS estricto con `CORS_ORIGINS`
- ✅ `.env.example` incluye `CORS_ORIGINS`
- ✅ Tests backend pasan sin regresiones

---

## 🔄 STEP 6: Rotación de Credenciales

**Objetivo:** Script para rotar secretos periódicamente de forma segura.

### 6.1 Crear rotate-secrets.sh

**Archivo:** `scripts/rotate-secrets.sh` (nuevo, ejecutable)

```bash
#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.3.0 — Rotación de Credenciales
# ═══════════════════════════════════════════════════════════════
# Rota secretos de forma segura:
#   - SECRET_KEY (JWT)
#   - POSTGRES_PASSWORD
#   - GRAFANA_ADMIN_PASSWORD
# ═══════════════════════════════════════════════════════════════

set -e

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

INSTALL_DIR="/opt/bluemetrics"
BACKUP_DIR="/var/backups/bluemetrics"

log_info() { echo -e "${CYAN}[INFO]${NC} $1"; }
log_ok() { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# ── Validaciones ─────────────────────────────────────────────

if [ "$EUID" -ne 0 ]; then
    log_error "Este script debe ejecutarse como root (usa sudo)"
    exit 1
fi

if [ ! -f "$INSTALL_DIR/.env" ]; then
    log_error "Archivo .env no encontrado en $INSTALL_DIR"
    exit 1
fi

# ── Advertencia ──────────────────────────────────────────────

echo ""
echo -e "${YELLOW}═══════════════════════════════════════════════════════${NC}"
echo -e "${YELLOW}  ⚠️  ROTACIÓN DE CREDENCIALES${NC}"
echo -e "${YELLOW}═══════════════════════════════════════════════════════${NC}"
echo ""
echo "  Este script rotará los siguientes secretos:"
echo "    • SECRET_KEY (JWT)"
echo "    • POSTGRES_PASSWORD"
echo "    • GRAFANA_ADMIN_PASSWORD"
echo ""
echo "  Todos los usuarios deberán hacer login nuevamente."
echo ""
read -p "  ¿Continuar? (escribe 'ROTAR' para confirmar): " CONFIRM

if [ "$CONFIRM" != "ROTAR" ]; then
    log_info "Rotación cancelada"
    exit 0
fi

# ── Backup de .env actual ────────────────────────────────────

log_info "Creando backup de .env..."

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
mkdir -p "$BACKUP_DIR"
cp "$INSTALL_DIR/.env" "$BACKUP_DIR/.env.backup.$TIMESTAMP"
chmod 600 "$BACKUP_DIR/.env.backup.$TIMESTAMP"

log_ok "Backup creado: $BACKUP_DIR/.env.backup.$TIMESTAMP"

# ── Generar nuevos secretos ──────────────────────────────────

log_info "Generando nuevos secretos..."

NEW_SECRET_KEY=$(openssl rand -hex 32)
NEW_POSTGRES_PASSWORD=$(openssl rand -base64 32)
NEW_GRAFANA_PASSWORD=$(openssl rand -base64 24)

log_ok "Secretos generados"

# ── Actualizar .env ──────────────────────────────────────────

log_info "Actualizando .env..."

sed -i "s|^SECRET_KEY=.*|SECRET_KEY=$NEW_SECRET_KEY|" "$INSTALL_DIR/.env"
sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$NEW_POSTGRES_PASSWORD|" "$INSTALL_DIR/.env"
sed -i "s|^GRAFANA_ADMIN_PASSWORD=.*|GRAFANA_ADMIN_PASSWORD=$NEW_GRAFANA_PASSWORD|" "$INSTALL_DIR/.env"

# Actualizar DATABASE_URL también
sed -i "s|postgresql://[^:]*:[^@]*@|postgresql://bluemetrics_user:$NEW_POSTGRES_PASSWORD@|" "$INSTALL_DIR/.env"

log_ok ".env actualizado"

# ── Reiniciar servicios ──────────────────────────────────────

log_info "Reiniciando servicios..."

cd "$INSTALL_DIR"
docker compose -f docker-compose.prod.yml down
docker compose -f docker-compose.prod.yml up -d

sleep 10

log_ok "Servicios reiniciados"

# ── Mostrar nuevas credenciales ──────────────────────────────

echo ""
echo "═══════════════════════════════════════════════════════"
echo -e "${GREEN}  ✅ ROTACIÓN DE CREDENCIALES COMPLETADA${NC}"
echo "═══════════════════════════════════════════════════════"
echo ""
echo -e "${YELLOW}  🔐 NUEVAS CREDENCIALES (GUARDAR EN LUGAR SEGURO):${NC}"
echo ""
echo "  SECRET_KEY:           $NEW_SECRET_KEY"
echo "  POSTGRES_PASSWORD:    $NEW_POSTGRES_PASSWORD"
echo "  GRAFANA_ADMIN_PASS:   $NEW_GRAFANA_PASSWORD"
echo ""
echo -e "${YELLOW}  ⚠️  IMPORTANTE:${NC}"
echo "    • Todos los usuarios deben hacer login nuevamente"
echo "    • Guarda estas credenciales en un gestor de contraseñas"
echo "    • Backup anterior: $BACKUP_DIR/.env.backup.$TIMESTAMP"
echo ""
echo "═══════════════════════════════════════════════════════"
```

### 6.2 Hacer ejecutable y validar

```bash
chmod +x scripts/rotate-secrets.sh

# Validar sintaxis
bash -n scripts/rotate-secrets.sh && echo "✅ rotate-secrets.sh sintaxis OK"
```

**Gate STEP 6:**
- ✅ `scripts/rotate-secrets.sh` ejecutable y sintaxis válida
- ✅ Requiere confirmación explícita ("ROTAR")
- ✅ Crea backup de .env antes de rotar
- ✅ Genera nuevos secretos con `openssl rand`
- ✅ Actualiza .env y DATABASE_URL
- ✅ Reinicia servicios Docker
- ✅ Muestra nuevas credenciales una sola vez

---

## 📝 STEP 7: Documentación y Commit

**Objetivo:** Documentar todos los cambios y crear commit con conventional commits.

### 7.1 Actualizar ESTADO_ACTUAL_PROYECTO.md

Agregar sección:

```markdown
## 🔒 Fase 9.3 — Entregables (Seguridad Productiva)

### 9.3a: Caddy Proxy Reverso
- `Caddyfile` parametrizado con `${DOMAIN}`
- HTTPS automático con Let's Encrypt (o CA interna para dev)
- BasicAuth para Grafana, Kuma, MLflow
- Redirección HTTP → HTTPS automática

### 9.3b: Instalador de Caddy
- `scripts/install-caddy.sh` instala Caddy como paquete del sistema
- Configura Caddyfile y variables de entorno
- Genera hashes bcrypt interactivamente
- Configura servicio systemd

### 9.3c: Firewall UFW
- `scripts/setup-ufw.sh` configura UFW con política restrictiva
- Default deny incoming
- Solo puertos 80/443 públicos (Caddy)
- SSH temporal (se cierra con Tailscale)

### 9.3d: Tailscale VPN
- `scripts/setup-tailscale.sh` instala Tailscale
- SSH solo accesible vía Tailscale (100.x.x.x)
- NAT traversal automático
- Configura UFW para SSH solo en tailscale0

### 9.3e: Cookies Seguras y CORS
- `auth.py` usa `secure=True` en producción
- `main.py` usa CORS estricto con `CORS_ORIGINS`
- `.env.example` incluye `CORS_ORIGINS`

### 9.3f: Rotación de Credenciales
- `scripts/rotate-secrets.sh` rota SECRET_KEY, POSTGRES_PASSWORD, GRAFANA_ADMIN_PASSWORD
- Backup automático de .env antes de rotar
- Reinicia servicios después de rotar
```

### 7.2 Crear docs/FASE_9.3_REPORTE.md

**Archivo:** `docs/FASE_9.3_REPORTE.md` (nuevo)

```markdown
# Reporte Fase 9.3 — Completada (Seguridad Productiva)

**Fecha:** 2026-05-23  
**Duración real:** X días  
**Commit:** [hash]  
**Tag:** v9.3.0  
**Responsable:** DevOps Security Engineer

## Resumen Ejecutivo

La Fase 9.3 ha implementado seguridad de producción robusta mediante defensa en profundidad de 3 capas:
- **UFW Firewall**: Solo puertos 80/443 públicos, SSH solo vía Tailscale
- **Caddy Proxy Reverso**: HTTPS automático con Let's Encrypt, BasicAuth para servicios internos
- **Tailscale VPN**: Acceso administrativo seguro sin IP pública fija

## Gates Superados

| Gate | Criterio | Estado | Evidencia |
|------|----------|--------|-----------|
| Caddyfile | Sintaxis válida, parametrizado | ✅ PASS | `caddy validate` |
| UFW | Política restrictiva activa | ✅ PASS | `ufw status verbose` |
| Tailscale | SSH solo vía VPN | ✅ PASS | `tailscale status` |
| Cookies seguras | `secure=True` en producción | ✅ PASS | Tests backend pasan |
| CORS estricto | Solo orígenes explícitos | ✅ PASS | Tests backend pasan |
| Rotación de secrets | Script funcional con backup | ✅ PASS | `rotate-secrets.sh` probado |

## Archivos Creados

- `Caddyfile` — Configuración de Caddy parametrizada
- `.env.caddy` — Variables de entorno para Caddy
- `scripts/install-caddy.sh` — Instalador de Caddy
- `scripts/setup-ufw.sh` — Configurador de UFW
- `scripts/setup-tailscale.sh` — Instalador de Tailscale
- `scripts/rotate-secrets.sh` — Rotador de credenciales
- `docs/FASE_9.3_REPORTE.md` — Este reporte

## Archivos Modificados

- `src/api/routers/auth.py` — Cookies seguras en producción
- `src/api/main.py` — CORS estricto con `CORS_ORIGINS`
- `.env.example` — Agregado `CORS_ORIGINS`
- `ESTADO_ACTUAL_PROYECTO.md` — Sección Fase 9.3

## Seguridad Implementada

### Defensa en Profundidad (3 Capas)

1. **UFW Firewall**
   - Default: DENY ALL INCOMING
   - Allow: 80/tcp, 443/tcp (públicos)
   - Allow: 22/tcp solo en tailscale0

2. **Caddy Proxy Reverso**
   - HTTPS automático (Let's Encrypt)
   - BasicAuth para Grafana, Kuma, MLflow
   - Redirección HTTP → HTTPS

3. **Tailscale VPN**
   - Red privada virtual (100.x.x.x)
   - SSH solo accesible vía Tailscale
   - NAT traversal automático

### Seguridad de Aplicación

- Cookies `secure=True` en producción
- CORS estricto con orígenes explícitos
- Hashes bcrypt para BasicAuth
- Rotación de credenciales documentada

## Lecciones Aprendidas

1. **Caddy parametrizado:** Usar `${DOMAIN}` permite mismo Caddyfile para dev y producción
2. **UFW con confirmación:** Siempre advertir antes de activar firewall (riesgo de perder SSH)
3. **Tailscale antes de cerrar SSH:** Instalar Tailscale ANTES de cerrar puerto 22 público
4. **BasicAuth suficiente:** Para servicios internos protegidos por UFW + Tailscale, BasicAuth es adecuado
5. **Rotación con backup:** Siempre crear backup de .env antes de rotar secretos

## Próximos Pasos

- **Fase 9.4:** Backup/restore (Restic, retención 7/4/6)
- **Fase 9.5:** Observabilidad (health real, alertas)
- **Fase 9.6:** Handover (runbooks, guías)
```

### 7.3 Commit con conventional commits

```bash
# Agregar todos los archivos
git add Caddyfile .env.caddy
git add scripts/install-caddy.sh scripts/setup-ufw.sh scripts/setup-tailscale.sh scripts/rotate-secrets.sh
git add src/api/routers/auth.py src/api/main.py .env.example
git add docs/FASE_9.3_REPORTE.md ESTADO_ACTUAL_PROYECTO.md

# Commit
git commit -m "feat(fase-9.3): seguridad productiva con defensa en profundidad

- Crear Caddyfile parametrizado con \${DOMAIN}
- Crear scripts/install-caddy.sh para instalación de Caddy
- Crear scripts/setup-ufw.sh para configuración de firewall
- Crear scripts/setup-tailscale.sh para VPN segura
- Crear scripts/rotate-secrets.sh para rotación de credenciales
- Actualizar auth.py con cookies seguras en producción
- Actualizar main.py con CORS estricto
- Documentar en docs/FASE_9.3_REPORTE.md

Gate de salida:
✅ Caddyfile válido y parametrizado
✅ UFW configurado con política restrictiva
✅ Tailscale instalado y SSH solo vía VPN
✅ Cookies seguras en producción
✅ CORS estricto con orígenes explícitos
✅ Rotación de credenciales funcional

Closes #9.3"

# Crear tag
git tag -a v9.3.0 -m "Release v9.3.0: Seguridad Productiva"
```

**Gate STEP 7:**
- ✅ Commit creado con conventional commits
- ✅ Tag `v9.3.0` creado
- ✅ Documentación actualizada
- ✅ Reporte final generado

---

## 🚦 Gate de Salida Final

### Criterios Técnicos (TODOS obligatorios)

- [ ] `Caddyfile` creado con sintaxis válida
- [ ] `.env.caddy` creado con variables parametrizadas
- [ ] `scripts/install-caddy.sh` ejecutable y funcional
- [ ] `scripts/setup-ufw.sh` ejecutable y funcional
- [ ] `scripts/setup-tailscale.sh` ejecutable y funcional
- [ ] `scripts/rotate-secrets.sh` ejecutable y funcional
- [ ] `auth.py` usa `secure=True` en producción
- [ ] `main.py` usa CORS estricto
- [ ] Tests backend pasan sin regresiones

### Criterios de Seguridad

- [ ] Caddy configurado con HTTPS automático
- [ ] UFW activo con política default deny
- [ ] Solo puertos 80/443 públicos
- [ ] SSH solo accesible vía Tailscale
- [ ] BasicAuth configurado para servicios internos
- [ ] Cookies `secure=True` en producción
- [ ] CORS restringido a orígenes explícitos

### Criterios de Calidad

- [ ] Conventional commits en el mensaje
- [ ] Tag `v9.3.0` creado
- [ ] Documentación actualizada
- [ ] Reporte final generado
- [ ] Sin archivos temporales committeados

---

## 🆘 Protocolo de Fallback

Si un STEP falla después de 2 intentos:

1. **NO improvisar soluciones.** Documentar el error exacto.
2. **Capturar evidencia:** logs, output de comandos, stack traces.
3. **Reportar al usuario** con:
   - STEP donde falló
   - Comando ejecutado
   - Error exacto
   - Intentos realizados
4. **Esperar instrucciones** antes de continuar.

---

## ✅ Checklist Final para el Agente

Antes de marcar como completado:

1. [ ] Todos los gates de salida pasan
2. [ ] Reporte final generado en `docs/FASE_9.3_REPORTE.md`
3. [ ] Commit con conventional commits
4. [ ] Tag `v9.3.0` creado
5. [ ] Sin archivos temporales en el repo
6. [ ] Usuario notificado con resumen ejecutivo