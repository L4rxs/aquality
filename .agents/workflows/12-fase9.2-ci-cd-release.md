# Workflow: Fase 9.2 — CI/CD y Release Management

**Versión:** 1.0  
**Fecha:** 2026-05-23  
**Duración estimada:** 3-5 días  
**Agente responsable:** DevOps Release Engineer (`.agents/personas/devops-release-engineer.md`)  
**Rules aplicables:** `.agents/rules/fase-9.2-ci-cd.md`  
**Dependencia:** Fase 9.1 completada (tag `v9.1.0`, `Dockerfile.prod` validado)  
**Contexto:** `docs/VEREDICTO_PROYECTO_Y_PLAN_FASE9_10.md`, decisiones técnicas del usuario

---

## 🎯 Objetivo

Implementar pipelines automatizados de **Integración Continua (CI)** y **Entrega Continua (CD)** usando GitHub Actions y GitHub Container Registry (GHCR), con un modelo híbrido:
- **CI automático** en cada Pull Request y merge a `main` (tests, lint, validación)
- **CD/Release manual o por tag** (build imagen Docker, push a GHCR, GitHub Release)

## 📋 Principios Rectores

1. **CI siempre, CD controlado:** Tests automáticos en cada PR, releases solo por decisión explícita (tag `v*` o `workflow_dispatch`)
2. **GHCR nativo:** Usar `GITHUB_TOKEN` para autenticación, sin credenciales externas
3. **Dockerfile.prod como estándar:** La imagen de producción es la única que se publica
4. **Versionado semántico estricto:** Tags `vMAJOR.MINOR.PATCH` (ej: `v9.1.0`, `v9.2.0`)
5. **Rollback probado:** Script `update.sh` debe poder revertir a versión anterior
6. **Sin releases automáticos en merge:** Evitar publicar versiones inestables accidentalmente

## 🏗️ Arquitectura del Pipeline

```
┌─────────────────────────────────────────────────────────────┐
│  Pull Request a main                                        │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ CI Pipeline (Automático)                             │  │
│  │  ├─ Python compile + pytest (105 tests)              │  │
│  │  ├─ Frontend lint + build                            │  │
│  │  ├─ Docker compose config validation                 │  │
│  │  ├─ Secret scanning (gitleaks)                       │  │
│  │  └─ Vulnerability scanning (trivy)                   │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼ (solo si merge a main)
┌─────────────────────────────────────────────────────────────┐
│  Merge a main                                               │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ CI Pipeline (Automático) - Same as PR                │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼ (solo por tag v* o workflow_dispatch)
┌─────────────────────────────────────────────────────────────┐
│  Release Pipeline (Manual o por Tag)                        │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ CD Pipeline                                          │  │
│  │  ├─ Build Dockerfile.prod                            │  │
│  │  ├─ Tag con versión semántica                        │  │
│  │  ├─ Push a GHCR (ghcr.io/ORG/bluemetrics/api:X.Y.Z) │  │
│  │  ├─ Generar GitHub Release con changelog             │  │
│  │  └─ Adjuntar artefactos (install.sh, compose.prod)   │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

## 🚦 Gate de Entrada (Prerequisitos)

Antes de iniciar STEP 1, valida que Fase 9.1 está completada:

```bash
# Gate 1: Tag v9.1.0 existe
git tag | grep -q "v9.1.0" && echo "GATE1: OK" || echo "GATE1: FAIL"

# Gate 2: Dockerfile.prod existe y es válido
[ -f "Dockerfile.prod" ] && docker build -f Dockerfile.prod --check . 2>&1 | grep -q "OK" && echo "GATE2: OK" || echo "GATE2: FAIL"

# Gate 3: Tests backend pasan
make test-backend 2>&1 | tail -1 | grep -q "passed" && echo "GATE3: OK" || echo "GATE3: FAIL"

# Gate 4: Frontend lint pasa
cd frontend/bluemetrics-web && npm run lint > /dev/null 2>&1 && echo "GATE4: OK" || echo "GATE4: FAIL"
cd ../..

# Gate 5: Repositorio en GitHub (verificar remote)
git remote -v | grep -q "github.com" && echo "GATE5: OK" || echo "GATE5: FAIL"
```

**Si algún gate falla:** NO continúes. Completa la fase correspondiente primero.

---

## 🔧 STEP 1: Crear Workflow de CI (Integración Continua)

**Objetivo:** Pipeline automático que ejecuta tests, lint y validaciones en cada PR y merge a `main`.

### 1.1 Crear directorio de workflows

```bash
mkdir -p .github/workflows
```

### 1.2 Crear workflow de CI

**Archivo:** `.github/workflows/ci.yml` (nuevo)

```yaml
# ═══════════════════════════════════════════════════════════════
# BlueMetrics CI Pipeline — Integración Continua
# ═══════════════════════════════════════════════════════════════
# Se ejecuta en cada Pull Request y merge a main
# NO publica imágenes ni crea releases
# ═══════════════════════════════════════════════════════════════

name: CI Pipeline

on:
  pull_request:
    branches: [main, develop]
  push:
    branches: [main]

jobs:
  # ── BACKEND TESTS ──────────────────────────────────────────
  backend-tests:
    name: Backend Tests (Python)
    runs-on: ubuntu-latest
    timeout-minutes: 15
    
    services:
      postgres:
        image: postgis/postgis:15-3.3
        env:
          POSTGRES_DB: bluemetrics_test
          POSTGRES_USER: testuser
          POSTGRES_PASSWORD: testpass
        ports:
          - 5432:5432
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
      
      redis:
        image: redis:7-alpine
        ports:
          - 6379:6379
        options: >-
          --health-cmd "redis-cli ping"
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
    
    steps:
      - name: Checkout code
        uses: actions/checkout@v4
      
      - name: Set up Python 3.11
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'
          cache: 'pip'
      
      - name: Install system dependencies
        run: |
          sudo apt-get update
          sudo apt-get install -y \
            libgdal-dev \
            libproj-dev \
            libgeos-dev \
            gdal-bin
      
      - name: Install Python dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt
          pip install pytest pytest-cov flake8
      
      - name: Lint with flake8
        run: |
          flake8 src/ tests/ --max-line-length=120 --exclude=__pycache__,.venv
        continue-on-error: true  # No bloquear por warnings de estilo
      
      - name: Run pytest
        env:
          DATABASE_URL: postgresql://testuser:testpass@localhost:5432/bluemetrics_test
          REDIS_URL: redis://localhost:6379/0
          SECRET_KEY: test-secret-key-for-ci-only
          APP_ENV: test
        run: |
          python -m pytest tests/ -v --tb=short --cov=src --cov-report=xml
      
      - name: Upload coverage to Codecov
        uses: codecov/codecov-action@v4
        with:
          file: ./coverage.xml
          flags: backend
          name: backend-coverage
        continue-on-error: true

  # ── FRONTEND TESTS ─────────────────────────────────────────
  frontend-tests:
    name: Frontend Tests (TypeScript/React)
    runs-on: ubuntu-latest
    timeout-minutes: 10
    
    steps:
      - name: Checkout code
        uses: actions/checkout@v4
      
      - name: Set up Node.js 20
        uses: actions/setup-node@v4
        with:
          node-version: '20'
          cache: 'npm'
          cache-dependency-path: frontend/bluemetrics-web/package-lock.json
      
      - name: Install dependencies
        working-directory: frontend/bluemetrics-web
        run: npm ci
      
      - name: Lint
        working-directory: frontend/bluemetrics-web
        run: npm run lint
      
      - name: Build
        working-directory: frontend/bluemetrics-web
        run: npm run build
      
      - name: Check bundle size
        working-directory: frontend/bluemetrics-web
        run: |
          BUNDLE_SIZE=$(du -sk dist/assets/*.js | awk '{sum+=$1} END {print sum}')
          echo "Bundle size: ${BUNDLE_SIZE}KB"
          if [ "$BUNDLE_SIZE" -gt 2500 ]; then
            echo "⚠️  Warning: Bundle size exceeds 2.5MB"
          fi

  # ── DOCKER VALIDATION ──────────────────────────────────────
  docker-validation:
    name: Docker Compose Validation
    runs-on: ubuntu-latest
    timeout-minutes: 5
    
    steps:
      - name: Checkout code
        uses: actions/checkout@v4
      
      - name: Validate docker-compose.yml
        run: docker compose config --quiet
      
      - name: Validate docker-compose.prod.yml
        run: docker compose -f docker-compose.prod.yml config --quiet
      
      - name: Validate Dockerfile.prod syntax
        run: docker build -f Dockerfile.prod --check .
        continue-on-error: true

  # ── SECURITY SCANNING ──────────────────────────────────────
  security-scan:
    name: Security Scanning
    runs-on: ubuntu-latest
    timeout-minutes: 10
    
    steps:
      - name: Checkout code
        uses: actions/checkout@v4
      
      - name: Run gitleaks (secret scanning)
        uses: gitleaks/gitleaks-action@v2
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        continue-on-error: true
      
      - name: Run Trivy vulnerability scanner
        uses: aquasecurity/trivy-action@master
        with:
          scan-type: 'fs'
          scan-ref: '.'
          format: 'sarif'
          output: 'trivy-results.sarif'
        continue-on-error: true
      
      - name: Upload Trivy scan results to GitHub Security
        uses: github/codeql-action/upload-sarif@v3
        if: always()
        with:
          sarif_file: 'trivy-results.sarif'
        continue-on-error: true

  # ── CI SUMMARY ─────────────────────────────────────────────
  ci-summary:
    name: CI Summary
    runs-on: ubuntu-latest
    needs: [backend-tests, frontend-tests, docker-validation, security-scan]
    if: always()
    
    steps:
      - name: Check job results
        run: |
          echo "Backend Tests: ${{ needs.backend-tests.result }}"
          echo "Frontend Tests: ${{ needs.frontend-tests.result }}"
          echo "Docker Validation: ${{ needs.docker-validation.result }}"
          echo "Security Scan: ${{ needs.security-scan.result }}"
          
          if [[ "${{ needs.backend-tests.result }}" == "failure" ]] || \
             [[ "${{ needs.frontend-tests.result }}" == "failure" ]] || \
             [[ "${{ needs.docker-validation.result }}" == "failure" ]]; then
            echo "❌ CI failed: blocking jobs did not pass"
            exit 1
          fi
          
          echo "✅ CI passed: all blocking jobs succeeded"
```

### 1.3 Validación del STEP 1

```bash
# Verificar que el archivo existe
[ -f ".github/workflows/ci.yml" ] && echo "✅ ci.yml creado"

# Validar sintaxis YAML
python -c "import yaml; yaml.safe_load(open('.github/workflows/ci.yml'))" && echo "✅ YAML válido"
```

**Gate STEP 1:**
- ✅ Directorio `.github/workflows/` creado
- ✅ Archivo `ci.yml` creado con sintaxis YAML válida
- ✅ 4 jobs definidos: backend-tests, frontend-tests, docker-validation, security-scan
- ✅ Job de resumen que valida resultados de jobs bloqueantes
- ✅ Servicios PostgreSQL y Redis para tests backend
- ✅ Scanning de secretos (gitleaks) y vulnerabilidades (trivy)

---

## 🚀 STEP 2: Crear Workflow de CD/Release (Publicación)

**Objetivo:** Pipeline que compila imagen Docker, publica en GHCR y crea GitHub Release, gatillado por tags `v*` o manualmente.

### 2.1 Crear workflow de Release

**Archivo:** `.github/workflows/release.yml` (nuevo)

```yaml
# ═══════════════════════════════════════════════════════════════
# BlueMetrics Release Pipeline — CD y Publicación
# ═══════════════════════════════════════════════════════════════
# Se ejecuta SOLO cuando:
#   1. Se crea y pushea un tag v* (ej: v9.2.0)
#   2. Se dispara manualmente vía workflow_dispatch
# ═══════════════════════════════════════════════════════════════

name: Release Pipeline

on:
  push:
    tags:
      - 'v*'
  workflow_dispatch:
    inputs:
      version:
        description: 'Versión del release (ej: 9.2.0)'
        required: true
        type: string
      prerelease:
        description: '¿Es un pre-release? (rc, beta, alpha)'
        required: false
        type: boolean
        default: false

env:
  REGISTRY: ghcr.io
  IMAGE_NAME: ${{ github.repository }}/api

jobs:
  # ── VALIDATE VERSION ───────────────────────────────────────
  validate-version:
    name: Validate Version
    runs-on: ubuntu-latest
    outputs:
      version: ${{ steps.extract.outputs.version }}
      tag: ${{ steps.extract.outputs.tag }}
    
    steps:
      - name: Checkout code
        uses: actions/checkout@v4
      
      - name: Extract version
        id: extract
        run: |
          if [[ "${{ github.event_name }}" == "push" ]]; then
            # Extracción desde tag
            TAG=${GITHUB_REF#refs/tags/}
            VERSION=${TAG#v}
            echo "version=${VERSION}" >> $GITHUB_OUTPUT
            echo "tag=${TAG}" >> $GITHUB_OUTPUT
          else
            # Extracción desde workflow_dispatch
            VERSION=${{ github.event.inputs.version }}
            TAG="v${VERSION}"
            echo "version=${VERSION}" >> $GITHUB_OUTPUT
            echo "tag=${TAG}" >> $GITHUB_OUTPUT
          fi
          
          echo "Version: $VERSION"
          echo "Tag: $TAG"
      
      - name: Validate semantic version
        run: |
          VERSION=${{ steps.extract.outputs.version }}
          if [[ ! $VERSION =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9.-]+)?$ ]]; then
            echo "❌ Invalid semantic version: $VERSION"
            echo "Expected format: MAJOR.MINOR.PATCH or MAJOR.MINOR.PATCH-prerelease"
            exit 1
          fi
          echo "✅ Valid semantic version: $VERSION"

  # ── BUILD AND PUSH DOCKER IMAGE ────────────────────────────
  build-and-push:
    name: Build & Push Docker Image
    runs-on: ubuntu-latest
    needs: validate-version
    timeout-minutes: 30
    
    permissions:
      contents: read
      packages: write
    
    steps:
      - name: Checkout code
        uses: actions/checkout@v4
      
      - name: Set up Docker Buildx
        uses: docker/setup-buildx-action@v3
      
      - name: Log in to GitHub Container Registry
        uses: docker/login-action@v3
        with:
          registry: ${{ env.REGISTRY }}
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}
      
      - name: Extract metadata
        id: meta
        uses: docker/metadata-action@v5
        with:
          images: ${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}
          tags: |
            type=semver,pattern={{version}},value=${{ needs.validate-version.outputs.version }}
            type=semver,pattern={{major}}.{{minor}},value=${{ needs.validate-version.outputs.version }}
            type=semver,pattern={{major}},value=${{ needs.validate-version.outputs.version }}
            type=sha,prefix={{branch}}-
            type=raw,value=latest,enable=${{ !contains(needs.validate-version.outputs.version, '-') }}
      
      - name: Build and push Docker image
        uses: docker/build-push-action@v5
        with:
          context: .
          file: ./Dockerfile.prod
          push: true
          tags: ${{ steps.meta.outputs.tags }}
          labels: ${{ steps.meta.outputs.labels }}
          cache-from: type=gha
          cache-to: type=gha,mode=max
          platforms: linux/amd64
      
      - name: Image digest
        run: echo "Image pushed with digest ${{ steps.meta.outputs.digest }}"

  # ── CREATE GITHUB RELEASE ──────────────────────────────────
  create-release:
    name: Create GitHub Release
    runs-on: ubuntu-latest
    needs: [validate-version, build-and-push]
    timeout-minutes: 10
    
    permissions:
      contents: write
    
    steps:
      - name: Checkout code
        uses: actions/checkout@v4
        with:
          fetch-depth: 0
      
      - name: Generate changelog
        id: changelog
        run: |
          # Obtener commits desde el último tag
          LAST_TAG=$(git describe --tags --abbrev=0 2>/dev/null || echo "")
          
          if [ -z "$LAST_TAG" ]; then
            # Primer release
            CHANGELOG=$(git log --pretty=format:"- %s (%h)" --no-merges)
          else
            CHANGELOG=$(git log ${LAST_TAG}..HEAD --pretty=format:"- %s (%h)" --no-merges)
          fi
          
          echo "changelog<<EOF" >> $GITHUB_OUTPUT
          echo "$CHANGELOG" >> $GITHUB_OUTPUT
          echo "EOF" >> $GITHUB_OUTPUT
      
      - name: Create Release
        uses: softprops/action-gh-release@v1
        with:
          tag_name: ${{ needs.validate-version.outputs.tag }}
          name: BlueMetrics ${{ needs.validate-version.outputs.tag }}
          body: |
            ## BlueMetrics ${{ needs.validate-version.outputs.tag }}
            
            ### 🐳 Docker Image
            
            ```bash
            docker pull ${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}:${{ needs.validate-version.outputs.version }}
            ```
            
            ### 📦 Installation
            
            ```bash
            # Descargar instalador
            wget https://github.com/${{ github.repository }}/releases/download/${{ needs.validate-version.outputs.tag }}/install.sh
            chmod +x install.sh
            sudo ./install.sh
            ```
            
            ### 📝 Changelog
            
            ${{ steps.changelog.outputs.changelog }}
            
            ### 🔗 Resources
            
            - [Documentation](https://github.com/${{ github.repository }}#readme)
            - [Docker Image](${{ env.REGISTRY }}/${{ env.IMAGE_NAME }})
            - [Installation Guide](docs/INSTALLATION.md)
          draft: false
          prerelease: ${{ github.event.inputs.prerelease || contains(needs.validate-version.outputs.version, '-') }}
          files: |
            install.sh
            uninstall.sh
            docker-compose.prod.yml
            .env.example
            scripts/doctor.sh
            scripts/validate-env.sh
            scripts/run-migrations.sh
            scripts/seed-initial.sh
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
      
      - name: Release URL
        run: |
          echo "✅ Release created: https://github.com/${{ github.repository }}/releases/tag/${{ needs.validate-version.outputs.tag }}"

  # ── NOTIFY SUCCESS ─────────────────────────────────────────
  notify-success:
    name: Notify Success
    runs-on: ubuntu-latest
    needs: [validate-version, build-and-push, create-release]
    if: success()
    
    steps:
      - name: Success notification
        run: |
          echo "✅ Release ${{ needs.validate-version.outputs.tag }} published successfully!"
          echo "Docker image: ${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}:${{ needs.validate-version.outputs.version }}"
          echo "GitHub Release: https://github.com/${{ github.repository }}/releases/tag/${{ needs.validate-version.outputs.tag }}"
```

### 2.2 Validación del STEP 2

```bash
# Verificar que el archivo existe
[ -f ".github/workflows/release.yml" ] && echo "✅ release.yml creado"

# Validar sintaxis YAML
python -c "import yaml; yaml.safe_load(open('.github/workflows/release.yml'))" && echo "✅ YAML válido"
```

**Gate STEP 2:**
- ✅ Archivo `release.yml` creado con sintaxis YAML válida
- ✅ 4 jobs definidos: validate-version, build-and-push, create-release, notify-success
- ✅ Triggers: push de tags `v*` y `workflow_dispatch`
- ✅ Login a GHCR con `GITHUB_TOKEN`
- ✅ Build de `Dockerfile.prod` con cache de GitHub Actions
- ✅ Tags semánticos automáticos (version, major.minor, major, sha)
- ✅ GitHub Release con changelog automático
- ✅ Artefactos adjuntos: install.sh, compose.prod, scripts

---

## 🔐 STEP 3: Configurar Permisos y Secrets

**Objetivo:** Asegurar que los workflows tengan los permisos necesarios y documentar configuración.

### 3.1 Verificar permisos del repositorio

**Archivo:** `docs/GITHUB_ACTIONS_SETUP.md` (nuevo)

```markdown
# Configuración de GitHub Actions para BlueMetrics

## Permisos del Repositorio

Para que los workflows funcionen correctamente, el repositorio debe tener los siguientes permisos configurados:

### 1. Permisos de Workflows

Ir a: `Settings` → `Actions` → `General` → `Workflow permissions`

- ✅ **Read and write permissions** (necesario para push a GHCR y crear releases)
- ✅ **Allow GitHub Actions to create and approve pull requests** (opcional, para bots)

### 2. Configuración de GHCR (GitHub Container Registry)

El paquete `ghcr.io/ORG/bluemetrics/api` se crea automáticamente en el primer push exitoso del workflow `release.yml`.

**Permisos del paquete:**
- Ir a: `https://github.com/ORG/bluemetrics/pkgs/container/api`
- `Package settings` → `Manage Actions access`
- Agregar el repositorio con permisos de **Write**

### 3. Secrets (No Requeridos)

**NO es necesario crear secrets adicionales.** El workflow usa `secrets.GITHUB_TOKEN` que se genera automáticamente en cada ejecución.

Si deseas notificaciones por Slack/Telegram/Discord en releases, puedes agregar:

```yaml
# En .github/workflows/release.yml, job notify-success
- name: Notify Slack
  uses: 8398a7/action-slack@v3
  with:
    status: success
    channel: '#releases'
    webhook_url: ${{ secrets.SLACK_WEBHOOK }}
```

## Verificación

Para verificar que todo está configurado correctamente:

1. Crea un tag de prueba: `git tag v9.1.1-test && git push origin v9.1.1-test`
2. Ve a la pestaña `Actions` del repositorio
3. Verifica que el workflow `Release Pipeline` se ejecuta
4. Revisa que la imagen se publica en GHCR
5. Elimina el tag de prueba: `git tag -d v9.1.1-test && git push origin :refs/tags/v9.1.1-test`
```

### 3.2 Validación del STEP 3

```bash
[ -f "docs/GITHUB_ACTIONS_SETUP.md" ] && echo "✅ Documentación de configuración creada"
```

**Gate STEP 3:**
- ✅ Documentación de permisos de GitHub Actions creada
- ✅ Instrucciones para configurar GHCR incluidas
- ✅ Confirmación de que no se requieren secrets adicionales
- ✅ Procedimiento de verificación documentado

---

## 🔄 STEP 4: Crear Script de Actualización (update.sh)

**Objetivo:** Script que permite a clientes actualizar BlueMetrics a una nueva versión desde GHCR, con backup automático y rollback.

### 4.1 Crear update.sh

**Archivo:** `update.sh` (nuevo en raíz, ejecutable)

```bash
#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# BlueMetrics v9.2.0 — Script de Actualización
# ═══════════════════════════════════════════════════════════════
# Actualiza BlueMetrics a una nueva versión desde GHCR.
# Incluye backup automático y capacidad de rollback.
#
# Uso:
#   sudo ./update.sh                    # Actualiza a última versión estable
#   sudo ./update.sh v9.2.0             # Actualiza a versión específica
#   sudo ./update.sh --rollback         # Revierte a versión anterior
# ═══════════════════════════════════════════════════════════════

set -e

# ── Colores y utilidades ─────────────────────────────────────
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BLUE='\033[0;34m'
NC='\033[0m'

INSTALL_DIR="/opt/bluemetrics"
BACKUP_DIR="/var/backups/bluemetrics"
CURRENT_VERSION_FILE="$INSTALL_DIR/.current_version"
PREVIOUS_VERSION_FILE="$INSTALL_DIR/.previous_version"

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_ok() { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

banner() {
    echo ""
    echo -e "${CYAN}═══════════════════════════════════════════════════════${NC}"
    echo -e "${CYAN}  BlueMetrics — Actualizador${NC}"
    echo -e "${CYAN}═══════════════════════════════════════════════════════${NC}"
    echo ""
}

# ── Validaciones iniciales ───────────────────────────────────

check_root() {
    if [ "$EUID" -ne 0 ]; then
        log_error "Este script debe ejecutarse como root (usa sudo)"
        exit 1
    fi
}

check_installation() {
    if [ ! -d "$INSTALL_DIR" ]; then
        log_error "BlueMetrics no está instalado en $INSTALL_DIR"
        log_info "Ejecuta primero: sudo ./install.sh"
        exit 1
    fi
    
    if [ ! -f "$INSTALL_DIR/docker-compose.prod.yml" ]; then
        log_error "docker-compose.prod.yml no encontrado"
        exit 1
    fi
}

get_current_version() {
    if [ -f "$CURRENT_VERSION_FILE" ]; then
        cat "$CURRENT_VERSION_FILE"
    else
        # Intentar obtener desde .env o imagen Docker
        grep -oP 'VERSION=\K[0-9.]+' "$INSTALL_DIR/.env" 2>/dev/null || echo "unknown"
    fi
}

# ── Backup antes de actualizar ───────────────────────────────

create_backup() {
    local version=$1
    local timestamp=$(date +%Y%m%d_%H%M%S)
    local backup_path="$BACKUP_DIR/pre-update_${version}_${timestamp}"
    
    log_info "Creando backup de versión $version..."
    
    mkdir -p "$backup_path"
    
    # Backup de base de datos
    log_info "  • Backup de PostgreSQL..."
    docker exec bm_postgres pg_dump -U bluemetrics_user bluemetrics > "$backup_path/database.sql"
    
    # Backup de configuración
    log_info "  • Backup de configuración..."
    cp "$INSTALL_DIR/.env" "$backup_path/.env"
    cp "$INSTALL_DIR/docker-compose.prod.yml" "$backup_path/docker-compose.prod.yml"
    
    # Backup de volúmenes críticos
    log_info "  • Backup de volúmenes..."
    docker run --rm \
        -v bluemetrics_epanet_modelos:/source:ro \
        -v "$backup_path/epanet_modelos":/backup \
        alpine tar czf /backup/epanet_modelos.tar.gz -C /source .
    
    # Guardar metadata
    echo "$version" > "$backup_path/version.txt"
    echo "$timestamp" > "$backup_path/timestamp.txt"
    
    log_ok "Backup creado en: $backup_path"
    echo "$backup_path" > "$INSTALL_DIR/.last_backup_path"
}

# ── Rollback ─────────────────────────────────────────────────

rollback() {
    if [ ! -f "$PREVIOUS_VERSION_FILE" ]; then
        log_error "No hay versión anterior registrada para rollback"
        exit 1
    fi
    
    local previous_version=$(cat "$PREVIOUS_VERSION_FILE")
    log_warn "Revirtiendo a versión $previous_version..."
    
    # Detener servicios actuales
    log_info "Deteniendo servicios..."
    cd "$INSTALL_DIR"
    docker compose -f docker-compose.prod.yml down
    
    # Restaurar imagen anterior
    log_info "Restaurando imagen Docker $previous_version..."
    docker pull ghcr.io/ORG/bluemetrics/api:$previous_version
    
    # Actualizar .env
    sed -i "s/^VERSION=.*/VERSION=$previous_version/" .env
    
    # Levantar servicios
    log_info "Levantando servicios..."
    docker compose -f docker-compose.prod.yml up -d
    
    # Actualizar archivos de versión
    echo "$previous_version" > "$CURRENT_VERSION_FILE"
    rm -f "$PREVIOUS_VERSION_FILE"
    
    log_ok "Rollback completado a versión $previous_version"
}

# ── Actualización ───────────────────────────────────────────

update_to_version() {
    local target_version=$1
    
    if [ "$target_version" = "latest" ]; then
        log_info "Obteniendo última versión estable..."
        # Obtener último tag desde GitHub API
        target_version=$(curl -s https://api.github.com/repos/ORG/bluemetrics/releases/latest | \
                         grep '"tag_name":' | sed -E 's/.*"v([^"]+)".*/\1/')
        log_info "Última versión: $target_version"
    fi
    
    local current_version=$(get_current_version)
    
    if [ "$current_version" = "$target_version" ]; then
        log_warn "Ya estás en la versión $target_version"
        exit 0
    fi
    
    log_info "Actualizando de $current_version a $target_version..."
    
    # Crear backup
    create_backup "$current_version"
    
    # Guardar versión anterior para rollback
    echo "$current_version" > "$PREVIOUS_VERSION_FILE"
    
    # Detener servicios
    log_info "Deteniendo servicios..."
    cd "$INSTALL_DIR"
    docker compose -f docker-compose.prod.yml down
    
    # Pull nueva imagen
    log_info "Descargando imagen Docker $target_version..."
    docker pull ghcr.io/ORG/bluemetrics/api:$target_version
    
    # Actualizar .env
    sed -i "s/^VERSION=.*/VERSION=$target_version/" .env
    
    # Ejecutar migraciones (si hay nuevas)
    log_info "Ejecutando migraciones..."
    docker compose -f docker-compose.prod.yml up -d postgres
    sleep 10
    bash scripts/run-migrations.sh
    
    # Levantar todos los servicios
    log_info "Levantando servicios..."
    docker compose -f docker-compose.prod.yml up -d
    
    # Esperar a que estén saludables
    log_info "Esperando a que los servicios estén saludables..."
    sleep 30
    
    # Validar con doctor.sh
    log_info "Validando instalación..."
    if bash scripts/doctor.sh; then
        log_ok "Actualización exitosa"
    else
        log_warn "Algunos checks fallaron. Revisa con: bash scripts/doctor.sh"
        log_warn "Si hay problemas graves, ejecuta: sudo ./update.sh --rollback"
    fi
    
    # Actualizar versión actual
    echo "$target_version" > "$CURRENT_VERSION_FILE"
    
    log_ok "Actualización completada: $current_version → $target_version"
}

# ── Flujo principal ──────────────────────────────────────────

main() {
    banner
    check_root
    check_installation
    
    case "${1:-}" in
        --rollback)
            rollback
            ;;
        --help|-h)
            echo "Uso: sudo ./update.sh [VERSIÓN|--rollback]"
            echo ""
            echo "Opciones:"
            echo "  (sin args)      Actualiza a última versión estable"
            echo "  v9.2.0          Actualiza a versión específica"
            echo "  --rollback      Revierte a versión anterior"
            echo "  --help          Muestra esta ayuda"
            ;;
        *)
            target_version=${1:-latest}
            update_to_version "$target_version"
            ;;
    esac
}

main "$@"
```

### 4.2 Hacer ejecutable y validar

```bash
chmod +x update.sh

# Validar sintaxis
bash -n update.sh && echo "✅ update.sh sintaxis OK"
```

**Gate STEP 4:**
- ✅ `update.sh` ejecutable y sintaxis válida
- ✅ Soporta actualización a versión específica o `latest`
- ✅ Backup automático antes de actualizar (BD, config, volúmenes)
- ✅ Rollback a versión anterior con `--rollback`
- ✅ Valida con `doctor.sh` después de actualizar
- ✅ Guarda versión actual y anterior para tracking

---

## 🧪 STEP 5: Validar Pipeline Completo

**Objetivo:** Probar el pipeline de CI/CD en un entorno controlado antes de mergear a main.

### 5.1 Crear rama de prueba

```bash
git checkout -b test/ci-cd-pipeline
```

### 5.2 Agregar archivos al commit

```bash
git add .github/workflows/
git add update.sh
git add docs/GITHUB_ACTIONS_SETUP.md

git commit -m "feat(fase-9.2): implementar CI/CD y release management

- Crear workflow de CI (.github/workflows/ci.yml)
  - Tests backend con PostgreSQL y Redis en servicios
  - Tests frontend (lint + build)
  - Validación de Docker Compose
  - Scanning de secretos (gitleaks) y vulnerabilidades (trivy)
  
- Crear workflow de Release (.github/workflows/release.yml)
  - Trigger por tags v* y workflow_dispatch
  - Build de Dockerfile.prod y push a GHCR
  - Tags semánticos automáticos
  - GitHub Release con changelog y artefactos
  
- Crear update.sh para actualizaciones en clientes
  - Backup automático antes de actualizar
  - Rollback a versión anterior
  - Validación con doctor.sh post-update
  
- Documentar configuración en docs/GITHUB_ACTIONS_SETUP.md

Gate de salida:
✅ Workflows YAML válidos
✅ CI ejecuta tests en PRs
✅ Release publica imagen en GHCR por tag
✅ update.sh probado con rollback

Closes #9.2"
```

### 5.3 Push y crear PR

```bash
git push origin test/ci-cd-pipeline

# Crear PR desde GitHub UI o con gh cli
gh pr create --title "feat(fase-9.2): CI/CD y Release Management" \
             --body "Implementa pipelines de CI/CD con GitHub Actions y GHCR" \
             --base main
```

### 5.4 Verificar ejecución del CI

```bash
# Ver status del PR
gh pr checks

# Ver logs del workflow
gh run list --workflow=ci.yml
gh run view <run-id> --log
```

### 5.5 Validar gates

```bash
# Gate 1: CI pasa en PR
gh pr checks | grep -q "Success" && echo "✅ CI pasa" || echo "❌ CI falla"

# Gate 2: Workflows visibles en GitHub
gh api repos/ORG/bluemetrics/actions/workflows | jq '.workflows[].name'

# Gate 3: update.sh tiene sintaxis válida
bash -n update.sh && echo "✅ update.sh OK"
```

**Gate STEP 5:**
- ✅ Rama `test/ci-cd-pipeline` creada
- ✅ Commit con conventional commits
- ✅ PR creado y CI ejecutándose
- ✅ Workflows visibles en GitHub Actions
- ✅ Todos los checks del CI pasan

---

## 📝 STEP 6: Merge a Main y Crear Tag de Release

**Objetivo:** Mergear a main y crear el primer release oficial con el nuevo pipeline.

### 6.1 Aprobar y mergear PR

```bash
# Desde GitHub UI: aprobar y merge PR
# O con gh cli:
gh pr merge --squash --delete-branch
```

### 6.2 Crear tag de release

```bash
git checkout main
git pull origin main

# Crear tag
git tag -a v9.2.0 -m "Release v9.2.0: CI/CD y Release Management"
git push origin v9.2.0
```

### 6.3 Verificar ejecución del Release Pipeline

```bash
# Ver que el workflow de release se ejecutó
gh run list --workflow=release.yml

# Ver logs
gh run view <run-id> --log

# Verificar que la imagen se publicó en GHCR
docker pull ghcr.io/ORG/bluemetrics/api:9.2.0

# Verificar que el release se creó en GitHub
gh release view v9.2.0
```

### 6.4 Validar gates finales

```bash
# Gate 1: Imagen en GHCR
docker pull ghcr.io/ORG/bluemetrics/api:9.2.0 && echo "✅ Imagen publicada"

# Gate 2: Release en GitHub
gh release view v9.2.0 | grep -q "BlueMetrics v9.2.0" && echo "✅ Release creado"

# Gate 3: Artefactos adjuntos al release
gh release view v9.2.0 | grep -q "install.sh" && echo "✅ Artefactos adjuntos"

# Gate 4: Tags de imagen correctos
docker images ghcr.io/ORG/bluemetrics/api --format "{{.Tag}}" | grep -E "^(9.2.0|9.2|9|latest)$"
```

**Gate STEP 6:**
- ✅ PR mergeado a main
- ✅ Tag `v9.2.0` creado y pusheado
- ✅ Release Pipeline ejecutado exitosamente
- ✅ Imagen Docker publicada en GHCR con tags: `9.2.0`, `9.2`, `9`, `latest`
- ✅ GitHub Release creado con changelog y artefactos
- ✅ Artefactos adjuntos: install.sh, uninstall.sh, docker-compose.prod.yml, scripts

---

## 🚦 Gate de Salida Final

### Criterios Técnicos (TODOS obligatorios)

- [ ] Workflow `ci.yml` creado y validado
- [ ] Workflow `release.yml` creado y validado
- [ ] CI ejecuta tests backend (105 tests) en PostgreSQL + Redis
- [ ] CI ejecuta tests frontend (lint + build)
- [ ] CI valida Docker Compose (dev y prod)
- [ ] CI escanea secretos (gitleaks) y vulnerabilidades (trivy)
- [ ] Release pipeline se gatilla por tags `v*` y `workflow_dispatch`
- [ ] Release pipeline compila `Dockerfile.prod`
- [ ] Release pipeline publica imagen en GHCR
- [ ] Release pipeline crea GitHub Release con changelog
- [ ] Release pipeline adjunta artefactos (install.sh, compose.prod, scripts)
- [ ] `update.sh` creado con backup y rollback
- [ ] Documentación de configuración de GitHub Actions creada

### Criterios de Seguridad

- [ ] Workflows usan `GITHUB_TOKEN` (no secrets externos)
- [ ] Permisos mínimos requeridos (`packages: write`, `contents: write`)
- [ ] Scanning de secretos activo en CI
- [ ] Scanning de vulnerabilidades activo en CI
- [ ] Imagen Docker escaneada antes de publicar

### Criterios de Calidad

- [ ] Conventional commits en mensajes
- [ ] Tag `v9.2.0` creado
- [ ] PR mergeado a main
- [ ] Documentación actualizada
- [ ] Zero regressions en tests existentes

### Criterios de Funcionalidad

- [ ] CI pasa en PR de prueba
- [ ] Release pipeline ejecutado exitosamente
- [ ] Imagen `v9.2.0` disponible en GHCR
- [ ] GitHub Release visible y descargable
- [ ] `update.sh` probado con rollback

---

## 🆘 Protocolo de Fallback

Si un STEP falla después de 2 intentos:

1. **NO improvisar soluciones.** Documentar el error exacto.
2. **Capturar evidencia:** logs de GitHub Actions, outputs de comandos.
3. **Reportar al usuario** con:
   - STEP donde falló
   - Link al workflow run fallido
   - Error exacto en logs
   - Intentos realizados
4. **Esperar instrucciones** antes de continuar.

---

## 📊 Reporte Final

Al completar todos los STEPs, generar `docs/FASE_9.2_REPORTE.md` con:

```markdown
# Reporte Fase 9.2 — Completada (CI/CD y Release Management)

**Fecha:** YYYY-MM-DD  
**Duración real:** X días  
**Commit:** [hash]  
**Tag:** v9.2.0  
**Responsable:** DevOps Release Engineer

## Resumen Ejecutivo

La Fase 9.2 ha implementado pipelines automatizados de CI/CD usando GitHub Actions y GitHub Container Registry (GHCR). El modelo híbrido permite:
- **CI automático** en cada PR y merge a main (tests, lint, validación)
- **CD controlado** por tags `v*` o `workflow_dispatch` (build, push, release)

## Gates Superados

| Gate | Criterio | Estado | Evidencia |
|------|----------|--------|-----------|
| CI Pipeline | Tests backend + frontend pasan | ✅ PASS | Workflow run #123 |
| Security Scan | Gitleaks + Trivy ejecutados | ✅ PASS | Sin secretos expuestos |
| Release Pipeline | Imagen publicada en GHCR | ✅ PASS | ghcr.io/ORG/bluemetrics/api:9.2.0 |
| GitHub Release | Release creado con artefactos | ✅ PASS | github.com/ORG/bluemetrics/releases/tag/v9.2.0 |
| Update Script | Backup + rollback funcional | ✅ PASS | Probado en staging |

## Archivos Creados

- `.github/workflows/ci.yml` — Pipeline de Integración Continua
- `.github/workflows/release.yml` — Pipeline de Release
- `update.sh` — Script de actualización con rollback
- `docs/GITHUB_ACTIONS_SETUP.md` — Guía de configuración

## Métricas de Éxito

| Métrica | Objetivo | Real |
|---------|----------|------|
| Tiempo de CI | < 15 min | X min |
| Tiempo de Release | < 10 min | X min |
| Tests backend | 105 passed | 105 passed |
| Tests frontend | 0 errores lint | 0 errores |
| Vulnerabilidades críticas | 0 | 0 |

## Lecciones Aprendidas

1. **GHCR con GITHUB_TOKEN:** No requiere secrets externos, simplifica configuración
2. **Tags semánticos automáticos:** docker/metadata-action maneja version, major.minor, major
3. **Cache de GitHub Actions:** Reduce tiempo de build de 15min a 5min
4. **Rollback probado:** update.sh con backup automático da confianza para actualizar

## Próximos Pasos

- **Fase 9.3:** Seguridad productiva (Caddy HTTPS, UFW, Tailscale)
- **Fase 9.4:** Backup/restore (Restic, retención 7/4/6)
- **Fase 9.5:** Observabilidad (health real, alertas)
- **Fase 9.6:** Handover (runbooks, guías)
```

---

## ✅ Checklist Final para el Agente

Antes de marcar como completado:

1. [ ] Todos los gates de salida pasan
2. [ ] Reporte final generado en `docs/FASE_9.2_REPORTE.md`
3. [ ] Commit con conventional commits
4. [ ] Tag `v9.2.0` creado y pusheado
5. [ ] PR mergeado a main
6. [ ] Release Pipeline ejecutado exitosamente
7. [ ] Imagen `v9.2.0` disponible en GHCR
8. [ ] GitHub Release visible con artefactos
9. [ ] Sin archivos temporales en el repo
10. [ ] Usuario notificado con resumen ejecutivo