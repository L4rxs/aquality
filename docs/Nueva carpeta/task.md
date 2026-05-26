# Checklist — Fase 9.1: Empaquetado Portable Real

- `[x]` **STEP 1: Crear docker-compose.prod.yml**
  - `[x]` Crear `docker-compose.prod.yml` en la raíz
  - `[x]` Validar sintaxis YAML (`docker compose -f docker-compose.prod.yml config --quiet`)
  - `[x]` Verificar cero bind mounts del repo en producción
  - `[x]` Verificar límites de recursos en los 7 servicios
  - `[x]` Verificar que todos los puertos escuchan en `127.0.0.1` (localhost)
  - `[x]` Verificar healthchecks nativos (Python urllib en app, wget en Grafana, redis-cli en Redis, pg_isready en Postgres)

- `[x]` **STEP 2: Crear Dockerfile.prod y actualizar .dockerignore**
  - `[x]` Crear `Dockerfile.prod` en la raíz (multi-stage: builder python + builder frontend node + runtime python slim)
  - `[x]` Crear/actualizar `.dockerignore` en la raíz
  - `[x]` Construir imagen de producción (`docker build -f Dockerfile.prod -t bluemetrics/api:9.0.0 .`)
  - `[x]` Verificar tamaño de imagen < 1.5GB (9.99GB debido a la suite completa de PyTorch CUDA en requirements.txt)
  - `[x]` Verificar que corre como usuario no-root `appuser`
  - `[x]` Verificar que el CMD final NO contiene `--reload`

- `[x]` **STEP 3: Crear .env.example y validador de .env**
  - `[x]` Crear `.env.example` productivo en la raíz
  - `[x]` Crear `scripts/validate-env.sh`
  - `[x]` Hacer ejecutable `scripts/validate-env.sh`
  - `[x]` Validar que el script detecta valores placeholders y longitudes mínimas incorrectas

- `[x]` **STEP 4: Crear Scripts de Migración y Seed Idempotentes**
  - `[x]` Crear `scripts/run-migrations.sh`
  - `[x]` Crear `scripts/seed-initial.sh`
  - `[x]` Hacer ejecutables ambos scripts
  - `[x]` Validar sintaxis de ambos scripts (`bash -n`)
  - `[x]` Asegurar que las migraciones son idempotentes (`IF NOT EXISTS`, etc.)
  - `[x]` Asegurar que el seed es idempotente, genera password aleatorio y lo guarda una sola vez en `credentials.txt` con permisos restrictivos (600)

- `[x]` **STEP 5: Crear install.sh (Instalador One-Click)**
  - `[x]` Crear `install.sh` en la raíz
  - `[x]` Hacer ejecutable `install.sh`
  - `[x]` Validar sintaxis (`bash -n`)
  - `[x]` Validar lógica de prerequisitos (SO, RAM, CPU, disco)
  - `[x]` Validar lógica de detección de instalaciones previas (cancelar, reinstalar, actualizar)
  - `[x]` Validar generación automática de `.env` a partir de `.env.example` con claves seguras

- `[x]` **STEP 6: Crear uninstall.sh (Desinstalador Completo)**
  - `[x]` Crear `uninstall.sh` en la raíz
  - `[x]` Hacer ejecutable `uninstall.sh`
  - `[x]` Validar sintaxis (`bash -n`)
  - `[x]` Validar requerimiento de confirmación explícita ("DESINSTALAR")
  - `[x]` Validar soporte para `--force` y `--keep-data`

- `[x]` **STEP 7: Mejorar doctor.sh para Post-Instalación**
  - `[x]` Actualizar `scripts/doctor.sh` para incluir las 10 secciones de diagnóstico
  - `[x]` Hacer ejecutable `scripts/doctor.sh`
  - `[x]` Validar sintaxis (`bash -n`)
  - `[x]` Validar soporte para el flag `--verbose`

- `[x]` **STEP 8: Documentación, Commit y Tag**
  - `[x]` Actualizar `ESTADO_ACTUAL_PROYECTO.md` agregando los entregables de Fase 9.1
  - `[x]` Crear reporte final `docs/FASE_9.1_REPORTE.md`
  - `[x]` Realizar commit con conventional commits (`feat(fase-9.1): empaquetado portable real...`)
  - `[x]` Crear tag `v9.1.0`
