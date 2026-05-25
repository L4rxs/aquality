# Rules: Fase 9.2 — CI/CD y Release Management

**Versión:** 1.0  
**Aplica a:** Fase 9.2 exclusivamente  
**Última actualización:** 2026-05-23  
**Dependencia:** `.agents/rules/fase-9-estabilizacion.md` (reglas generales)

---

## 🎯 Principio Fundamental

**CI SIEMPRE, CD CONTROLADO.** 
- **CI (Integración Continua):** Automático en cada Pull Request y merge a `main` (tests, lint, validación, scanning)
- **CD/Release (Publicación):** Solo por decisión explícita mediante tags `v*` o `workflow_dispatch` (build imagen, push a GHCR, GitHub Release)

Nunca liberar versiones inestables automáticamente. El cliente municipal recibe software validado, no experimentos de desarrollo.

---

## 🔧 Estructura de Workflows YAML

### Reglas Generales para `.github/workflows/`

1. **Nomenclatura clara de archivos**
   ```
   .github/workflows/
   ├── ci.yml          # Integración Continua (PRs y merges)
   ├── release.yml     # Release Pipeline (tags y manual)
   └── security.yml    # Security scanning periódico (opcional)
   ```

2. **Headers descriptivos en cada workflow**
   ```yaml
   # ═══════════════════════════════════════════════════════════════
   # BlueMetrics CI Pipeline — Integración Continua
   # ═══════════════════════════════════════════════════════════════
   # Se ejecuta en cada Pull Request y merge a main
   # NO publica imágenes ni crea releases
   # ═══════════════════════════════════════════════════════════════
   ```

3. **Nombres descriptivos de jobs y steps**
   ```yaml
   # ✅ Correcto
   jobs:
     backend-tests:
       name: Backend Tests (Python)
       steps:
         - name: Run pytest with coverage
   
   # ❌ Incorrecto
   jobs:
     test:
       steps:
         - run: pytest
   ```

4. **Timeouts explícitos en cada job**
   ```yaml
   jobs:
     backend-tests:
       timeout-minutes: 15  # Prevenir jobs colgados
   ```

5. **Uso de acciones oficiales y versionadas**
   ```yaml
   # ✅ Correcto — versión específica
   uses: actions/checkout@v4
   uses: actions/setup-python@v5
   
   # ❌ Evitar — ramas inestables
   uses: actions/checkout@main
   ```

---

## 🧪 CI Pipeline (Integración Continua)

### Reglas Obligatorias para `ci.yml`

1. **Triggers correctos**
   ```yaml
   on:
     pull_request:
       branches: [main, develop]
     push:
       branches: [main]
   ```

2. **Jobs bloqueantes y no-bloqueantes**
   ```yaml
   # Jobs bloqueantes (deben pasar para merge)
   backend-tests:  # Crítico
   frontend-tests: # Crítico
   docker-validation: # Crítico
   
   # Jobs no-bloqueantes (informativos)
   security-scan:
     continue-on-error: true  # No bloquea PR
   ```

3. **Servicios para tests backend**
   ```yaml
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
   ```

4. **Tests backend con cobertura**
   ```yaml
   - name: Run pytest
     env:
       DATABASE_URL: postgresql://testuser:testpass@localhost:5432/bluemetrics_test
       REDIS_URL: redis://localhost:6379/0
       SECRET_KEY: test-secret-key-for-ci-only
       APP_ENV: test
     run: |
       python -m pytest tests/ -v --tb=short \
         --cov=src --cov-report=xml
   ```

5. **Validación de frontend completa**
   ```yaml
   - name: Install dependencies
     run: npm ci  # NO npm install
   
   - name: Lint
     run: npm run lint
   
   - name: Build
     run: npm run build
   
   - name: Check bundle size
     run: |
       BUNDLE_SIZE=$(du -sk dist/assets/*.js | awk '{sum+=$1} END {print sum}')
       if [ "$BUNDLE_SIZE" -gt 2500 ]; then
         echo "⚠️  Bundle exceeds 2.5MB"
       fi
   ```

6. **Validación de Docker Compose**
   ```yaml
   - name: Validate docker-compose.yml
     run: docker compose config --quiet
   
   - name: Validate docker-compose.prod.yml
     run: docker compose -f docker-compose.prod.yml config --quiet
   ```

7. **Scanning de seguridad (no-bloqueante)**
   ```yaml
   - name: Run gitleaks
     uses: gitleaks/gitleaks-action@v2
     continue-on-error: true
   
   - name: Run Trivy
     uses: aquasecurity/trivy-action@master
     with:
       scan-type: 'fs'
       scan-ref: '.'
       format: 'sarif'
       output: 'trivy-results.sarif'
     continue-on-error: true
   ```

8. **Job de resumen final**
   ```yaml
   ci-summary:
     needs: [backend-tests, frontend-tests, docker-validation, security-scan]
     if: always()
     steps:
       - name: Check job results
         run: |
           if [[ "${{ needs.backend-tests.result }}" == "failure" ]]; then
             echo "❌ CI failed"
             exit 1
           fi
   ```

---

## 🚀 Release Pipeline (CD Controlado)

### Reglas Obligatorias para `release.yml`

1. **Triggers estrictos (NO en cada merge)**
   ```yaml
   on:
     push:
       tags:
         - 'v*'  # Solo tags semánticos
     workflow_dispatch:
       inputs:
         version:
           description: 'Versión del release (ej: 9.2.0)'
           required: true
           type: string
         prerelease:
           description: '¿Es un pre-release?'
           required: false
           type: boolean
           default: false
   ```

2. **Validación de versión semántica**
   ```yaml
   - name: Validate semantic version
     run: |
       VERSION=${{ steps.extract.outputs.version }}
       if [[ ! $VERSION =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9.-]+)?$ ]]; then
         echo "❌ Invalid semantic version: $VERSION"
         exit 1
       fi
   ```

3. **Permisos mínimos requeridos**
   ```yaml
   permissions:
     contents: read
     packages: write  # Solo para push a GHCR
   ```

4. **Autenticación con GITHUB_TOKEN (NO secrets externos)**
   ```yaml
   - name: Log in to GHCR
     uses: docker/login-action@v3
     with:
       registry: ghcr.io
       username: ${{ github.actor }}
       password: ${{ secrets.GITHUB_TOKEN }}  # NO PATs
   ```

5. **Uso de Docker Buildx con cache**
   ```yaml
   - name: Set up Docker Buildx
     uses: docker/setup-buildx-action@v3
   
   - name: Build and push
     uses: docker/build-push-action@v5
     with:
       context: .
       file: ./Dockerfile.prod
       push: true
       tags: ${{ steps.meta.outputs.tags }}
       cache-from: type=gha
       cache-to: type=gha,mode=max
       platforms: linux/amd64
   ```

6. **Tags semánticos automáticos (docker/metadata-action)**
   ```yaml
   - name: Extract metadata
     uses: docker/metadata-action@v5
     with:
       images: ghcr.io/${{ github.repository }}/api
       tags: |
         type=semver,pattern={{version}}
         type=semver,pattern={{major}}.{{minor}}
         type=semver,pattern={{major}}
         type=sha,prefix={{branch}}-
         type=raw,value=latest,enable=${{ !contains(version, '-') }}
   ```

7. **GitHub Release con changelog automático**
   ```yaml
   - name: Generate changelog
     id: changelog
     run: |
       LAST_TAG=$(git describe --tags --abbrev=0 2>/dev/null || echo "")
       if [ -z "$LAST_TAG" ]; then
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
         ## Docker Image
         ```bash
         docker pull ghcr.io/${{ github.repository }}/api:${{ version }}
         ```
         
         ## Installation
         ```bash
         wget https://github.com/${{ github.repository }}/releases/download/${{ tag }}/install.sh
         chmod +x install.sh
         sudo ./install.sh
         ```
         
         ## Changelog
         ${{ steps.changelog.outputs.changelog }}
       draft: false
       prerelease: ${{ contains(version, '-') }}
       files: |
         install.sh
         uninstall.sh
         docker-compose.prod.yml
         .env.example
         scripts/doctor.sh
         scripts/validate-env.sh
         scripts/run-migrations.sh
         scripts/seed-initial.sh
   ```

---

## 📦 GitHub Container Registry (GHCR)

### Reglas para Imágenes Docker

1. **Naming consistente**
   ```
   ghcr.io/ORG/bluemetrics/api:9.2.0
   ghcr.io/ORG/bluemetrics/api:9.2
   ghcr.io/ORG/bluemetrics/api:9
   ghcr.io/ORG/bluemetrics/api:latest  # Solo para releases estables
   ghcr.io/ORG/bluemetrics/api:main-abc123  # Para debugging
   ```

2. **NUNCA usar `:latest` para producción**
   ```bash
   # ❌ Prohibido en docker-compose.prod.yml de cliente
   image: ghcr.io/ORG/bluemetrics/api:latest
   
   # ✅ Correcto — versión específica
   image: ghcr.io/ORG/bluemetrics/api:9.2.0
   ```

3. **Labels informativos en la imagen**
   ```dockerfile
   LABEL org.opencontainers.image.source="https://github.com/ORG/bluemetrics"
   LABEL org.opencontainers.image.description="BlueMetrics API"
   LABEL org.opencontainers.image.licenses="Proprietary"
   ```

---

## 🔐 Seguridad en Pipelines

### Reglas Críticas

1. **NO usar secrets externos para GHCR**
   ```yaml
   # ✅ Correcto — token efímero del workflow
   password: ${{ secrets.GITHUB_TOKEN }}
   
   # ❌ Prohibido — PAT de larga duración
   password: ${{ secrets.DOCKER_PASSWORD }}
   ```

2. **NO exponer secretos en logs**
   ```yaml
   # ❌ Prohibido
   run: echo "DB_PASSWORD=$DB_PASSWORD"
   
   # ✅ Correcto — enmascarado
   run: echo "::add-mask::$DB_PASSWORD"
   ```

3. **Variables de test explícitamente marcadas**
   ```yaml
   env:
     SECRET_KEY: test-secret-key-for-ci-only  # Claro que es de test
     APP_ENV: test
   ```

4. **Scanning obligatorio de secretos**
   ```yaml
   - name: Run gitleaks
     uses: gitleaks/gitleaks-action@v2
     env:
       GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
   ```

5. **Scanning de vulnerabilidades en imágenes**
   ```yaml
   - name: Scan image with Trivy
     uses: aquasecurity/trivy-action@master
     with:
       image-ref: ghcr.io/${{ github.repository }}/api:${{ version }}
       format: 'sarif'
       output: 'trivy-results.sarif'
   ```

---

## 📜 Versionado Semántico

### Reglas Estrictas

1. **Formato MAJOR.MINOR.PATCH**
   ```
   v9.2.0      # Release estable
   v9.2.1      # Patch (bug fix)
   v9.3.0      # Minor (nueva feature compatible)
   v10.0.0     # Major (breaking change)
   v9.2.0-rc1  # Release candidate
   v9.2.0-beta # Pre-release
   ```

2. **Cuándo incrementar cada número**
   - **MAJOR**: Cambios incompatibles en API, BD schema, o formato de .env
   - **MINOR**: Nuevas features compatibles hacia atrás
   - **PATCH**: Correcciones de bugs, mejoras de performance

3. **Tags de Git obligatoriamente con prefijo `v`**
   ```bash
   # ✅ Correcto
   git tag -a v9.2.0 -m "Release v9.2.0"
   
   # ❌ Prohibido
   git tag -a 9.2.0 -m "Release 9.2.0"
   ```

4. **NO crear tags automáticos en cada merge**
   ```yaml
   # ❌ Prohibido — libera versiones inestables
   on:
     push:
       branches: [main]
   # ... crear tag automático
   
   # ✅ Correcto — solo por decisión explícita
   on:
     push:
       tags: ['v*']
     workflow_dispatch:
   ```

---

## 🔄 Script de Actualización (`update.sh`)

### Reglas para Clientes

1. **Backup automático antes de actualizar**
   ```bash
   create_backup() {
       local version=$1
       # Backup BD + config + volúmenes críticos
       docker exec bm_postgres pg_dump -U user db > backup.sql
   }
   ```

2. **Capacidad de rollback**
   ```bash
   ./update.sh --rollback  # Revierte a versión anterior
   ```

3. **Validación post-update**
   ```bash
   # Siempre ejecutar doctor.sh después de actualizar
   bash scripts/doctor.sh
   ```

4. **Actualización a versión específica o latest**
   ```bash
   ./update.sh              # Última versión estable
   ./update.sh v9.2.1       # Versión específica
   ./update.sh --rollback   # Revertir
   ```

---

## 📋 Artefactos del Release

### Archivos Obligatorios en GitHub Release

Todo release `v*` debe adjuntar:

1. ✅ `install.sh` — Instalador one-click
2. ✅ `uninstall.sh` — Desinstalador
3. ✅ `docker-compose.prod.yml` — Orquestación producción
4. ✅ `.env.example` — Plantilla de configuración
5. ✅ `scripts/doctor.sh` — Diagnóstico
6. ✅ `scripts/validate-env.sh` — Validador
7. ✅ `scripts/run-migrations.sh` — Migraciones
8. ✅ `scripts/seed-initial.sh` — Seed inicial
9. ✅ `update.sh` — Script de actualización (opcional)
10. ✅ Checksums SHA256 de todos los archivos (recomendado)

---

## 🚫 Anti-Patrones Prohibidos en Fase 9.2

1. **Releases automáticos en cada merge a main**
   - Libera versiones inestables a clientes
   - Rompe el principio de "CD controlado"

2. **Uso de `:latest` en producción**
   - Imposibilita rollbacks confiables
   - No hay trazabilidad de qué versión corre el cliente

3. **Secrets externos para GHCR**
   - PATs de larga duración son riesgo de seguridad
   - `GITHUB_TOKEN` es efímero y suficiente

4. **Tests sin servicios de BD/Redis**
   - Tests que pasan localmente pero fallan en CI
   - Siempre usar `services:` en workflow

5. **Sin timeouts en jobs**
   - Jobs colgados consumen minutos de GitHub Actions
   - Siempre definir `timeout-minutes`

6. **Cache no utilizado**
   - Builds lentos (15+ min en vez de 5 min)
   - Siempre usar `cache-from: type=gha`

7. **Changelog manual**
   - Propenso a errores y omisiones
   - Generar automáticamente desde conventional commits

8. **Sin validación de versión semántica**
   - Tags como `v9.2` o `release-1` rompen tooling
   - Validar formato MAJOR.MINOR.PATCH

9. **Imágenes sin escanear**
   - CVEs críticos pueden llegar a producción
   - Trivy o Docker Scout obligatorios

10. **Sin job de resumen**
    - Difícil saber qué falló en CI complejo
    - Job final que valida resultados de jobs bloqueantes

---

## 📊 Métricas de Éxito de Fase 9.2

| Métrica | Objetivo | Medición |
|---------|----------|----------|
| Tiempo de CI | < 15 min | Duración total del workflow `ci.yml` |
| Tiempo de Release | < 10 min | Desde push de tag hasta release creado |
| Tests backend | 105 passed | `pytest` en CI con servicios |
| Tests frontend | 0 errores lint | `npm run lint` limpio |
| Cache hit rate | > 70% | Reutilización de capas Docker |
| Vulnerabilidades críticas | 0 | Trivy scan sin CVEs críticos |
| Secretos expuestos | 0 | Gitleaks sin hallazgos |
| Imagen en GHCR | Disponible | `docker pull` exitoso |
| GitHub Release | Creado | Con changelog y artefactos |
| Rollback probado | 1 vez mínimo | `update.sh --rollback` funcional |

---

## 🎓 Mentalidad del Agente en Fase 9.2

1. **CI es la red de seguridad:** Si pasa en CI, pasa en cualquier entorno.
2. **CD es una decisión, no un evento:** Solo liberar cuando hay certeza de calidad.
3. **Los tags son sagrados:** Un tag `v9.2.0` es inmutable y confiable.
4. **GHCR es el single source of truth:** Todas las instalaciones vienen de ahí.
5. **El cliente no debe saber que existe CI/CD:** Solo recibe software que funciona.
6. **Los releases son eventos, no rutinas:** Cada release merece changelog y validación.
7. **La seguridad es no-negociable:** Scanning obligatorio en cada PR y release.
8. **El cache es tu amigo:** Builds rápidos = feedback rápido = developers felices.
9. **Los artefactos adjuntos son el producto:** El cliente descarga del Release, no clona el repo.
10. **El rollback debe ser aburrido:** Si asusta hacer rollback, algo está mal diseñado.

---

## 📚 Referencias

### Guías del Proyecto
- `.agents/rules/fase-9-estabilizacion.md` — Reglas generales
- `.agents/rules/fase-9.1-empaquetado.md` — Empaquetado portable
- `.agents/workflows/12-fase9.2-ci-cd-release.md` — Workflow STEP a STEP
- `BlueMetrics_Guia_Construccion_v2.0.docx` — Sección de producción

### Recursos Externos
- [GitHub Actions Documentation](https://docs.github.com/en/actions)
- [GitHub Container Registry](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry)
- [Docker Build Push Action](https://github.com/docker/build-push-action)
- [Semantic Versioning](https://semver.org/)
- [Conventional Commits](https://www.conventionalcommits.org/)
- [Keep a Changelog](https://keepachangelog.com/)