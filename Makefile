# ═══════════════════════════════════════════════════════
# BlueMetrics Makefile v9.0.0 — Comandos Estandarizados
# ═══════════════════════════════════════════════════════

.PHONY: help test test-backend test-frontend lint build compose-config smoke doctor clean status logs

help: ## Mostrar ayuda
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# ── TESTING ────────────────────────────────────────────
test: test-backend test-frontend ## Todos los tests

test-backend: ## Tests backend en Docker
	@echo "🧪 Tests backend..."
	docker compose exec -T app python -m pytest tests/ -v --tb=short
	@echo "✅ Tests backend completados"

test-backend-quick: ## Tests backend (solo fallos)
	@docker compose exec -T app python -m pytest tests/ -q --tb=no

test-frontend: ## Tests frontend (lint + build)
	@echo "🧪 Tests frontend..."
	cd frontend/bluemetrics-web && npm run lint && npm run build
	@echo "✅ Tests frontend completados"

# ── LINTING ────────────────────────────────────────────
lint: lint-backend lint-frontend ## Todos los linters

lint-backend: ## Lint backend (flake8 básico)
	@docker compose exec -T app python -m flake8 src/ tests/ \
		--max-line-length=120 --exclude=__pycache__,.venv || true

lint-frontend: ## Lint frontend
	@cd frontend/bluemetrics-web && npm run lint

# ── BUILD ──────────────────────────────────────────────
build: ## Construir imágenes + frontend
	@docker compose build
	@cd frontend/bluemetrics-web && npm run build

# ── VALIDACIÓN ─────────────────────────────────────────
compose-config: ## Validar docker-compose.yml
	@docker compose config --quiet && echo "✅ docker-compose.yml válido"

smoke: ## Smoke test de flujos críticos
	@bash scripts/smoke-test.sh

doctor: ## Diagnóstico post-instalación
	@bash scripts/doctor.sh

# ── UTILIDADES ─────────────────────────────────────────
clean: ## Limpiar todo
	@docker compose down -v --remove-orphans
	@docker system prune -f
	@rm -rf frontend/bluemetrics-web/node_modules frontend/bluemetrics-web/dist

status: ## Estado de servicios
	@docker compose ps

logs: ## Logs de todos los servicios
	@docker compose logs -f --tail 50

restart: ## Reiniciar stack
	@docker compose restart
