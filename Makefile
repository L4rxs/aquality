# ═══════════════════════════════════════════════════════
# Aquality — Comandos de desarrollo
# ═══════════════════════════════════════════════════════
# Supone un entorno local como el de docs/proximos-pasos/PLAN_MAESTRO.md §1.4
# (PostgreSQL + PostGIS, Redis y las variables DATABASE_URL, REDIS_URL,
# SECRET_KEY y APP_ENV=test). Ver también el README.

FRONT := frontend/aquality-web
PY ?= python
export PYTHONPATH := src:.

.PHONY: help test test-backend test-frontend lint lint-backend lint-frontend formato build compose-config humo pre-commit-todo secretos flujos ci-rapido ci-completo

help: ## Mostrar ayuda
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-16s\033[0m %s\n", $$1, $$2}'

test: test-backend test-frontend ## Todos los tests (backend y unitarios del frontend)

test-backend: ## pytest completo (red_activa.inp no debe cambiar)
	sha256sum epanet/modelos/*/red_activa.inp > /tmp/aq_red_activa.antes
	APP_ENV=test PYTHONPATH=src:. $(PY) -m pytest tests/ -q
	sha256sum -c /tmp/aq_red_activa.antes

test-frontend: ## Tests unitarios del frontend (Vitest)
	cd $(FRONT) && npm run test

lint: lint-backend lint-frontend ## Todos los linters

lint-backend: ## ruff (lint y formato) y mypy
	ruff check .
	ruff format --check .
	mypy

lint-frontend: ## ESLint del frontend
	cd $(FRONT) && npm run lint

formato: ## Formatea el backend con ruff
	ruff format .
	ruff check --fix .

build: ## Imágenes de producción y build del frontend
	docker compose -f docker-compose.prod.yml build
	cd $(FRONT) && npm run build

# Con el ejemplo basta para validar, y no obliga a tener un .env con secretos en el árbol
COMPOSE_ENV ?= .env.example

compose-config: ## Valida los dos compose
	docker compose --env-file $(COMPOSE_ENV) config --no-env-resolution --quiet
	docker compose --env-file $(COMPOSE_ENV) -f docker-compose.prod.yml config --no-env-resolution --quiet

humo: ## Humo contra un despliegue (BASE_URL, HUMO_USUARIO, HUMO_PASSWORD)
	scripts/humo_produccion.sh

# ── CI sin GitHub Actions (E6a) ─────────────────────────────
# Las mismas comprobaciones que .github/workflows/ci.yml, para verificar un PR cuando
# Actions está pausado. Herramientas: gitleaks 8.30.1 y actionlint 1.7.12.
BASE ?= origin/main

pre-commit-todo: ## Ganchos de pre-commit en todo el árbol (mypy va en lint-backend)
	SKIP=mypy pre-commit run --all-files

secretos: ## gitleaks sobre el árbol y los commits de la rama frente a BASE
	gitleaks dir . --redact --no-banner
	gitleaks git . --redact --no-banner --log-opts="$(BASE)..HEAD"

flujos: ## actionlint sobre los flujos de GitHub Actions
	actionlint -shellcheck= .github/workflows/*.yml

ci-rapido: lint pre-commit-todo test-frontend secretos flujos ## Trabajos livianos del CI
	cd $(FRONT) && npm run build

# E2E, humo y restauración necesitan la plataforma levantada: ver los trabajos e2e y
# docker-validation de ci.yml.
ci-completo: ci-rapido test-backend compose-config ## Livianos y suite del backend
