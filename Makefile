# ═══════════════════════════════════════════════════════
# Aquality — Comandos de desarrollo
# ═══════════════════════════════════════════════════════
# Supone un entorno local como el de docs/proximos-pasos/PLAN_MAESTRO.md §1.4
# (PostgreSQL + PostGIS, Redis y las variables DATABASE_URL, REDIS_URL,
# SECRET_KEY y APP_ENV=test). Ver también el README.

FRONT := frontend/aquality-web
PY ?= python
export PYTHONPATH := src:.

.PHONY: help test test-backend test-frontend lint lint-backend lint-frontend formato build compose-config humo

help: ## Mostrar ayuda
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-16s\033[0m %s\n", $$1, $$2}'

test: test-backend test-frontend ## Todos los tests (backend y unitarios del frontend)

test-backend: ## pytest completo (red_activa.inp no debe cambiar)
	sha256sum epanet/modelos/*/red_activa.inp > /tmp/aq_red_activa.antes
	$(PY) -m pytest tests/ -q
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

compose-config: ## Valida los dos compose
	docker compose config --quiet
	docker compose -f docker-compose.prod.yml config --quiet

humo: ## Humo contra un despliegue (BASE_URL, HUMO_USUARIO, HUMO_PASSWORD)
	scripts/humo_produccion.sh
