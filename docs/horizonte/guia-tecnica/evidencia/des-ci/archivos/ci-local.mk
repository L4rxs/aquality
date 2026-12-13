
# ── CI en local (G-CI de la guía técnica) ──────────────────
# Las mismas comprobaciones que .github/workflows/ci.yml, para verificar un PR
# mientras GitHub Actions no corre. Herramientas: gitleaks 8.30.1 y actionlint 1.7.12.
GITLEAKS ?= gitleaks
ACTIONLINT ?= actionlint
BASE ?= origin/main

.PHONY: pre-commit-todo secretos secretos-rama flujos ci-liviano ci-pesado

pre-commit-todo: ## Ganchos de pre-commit en todo el árbol (mypy va en lint-backend)
	SKIP=mypy pre-commit run --all-files

secretos: ## gitleaks sobre el árbol actual (.gitleaks.toml y .gitleaksignore)
	$(GITLEAKS) dir . --redact --no-banner

secretos-rama: ## gitleaks sobre los commits de la rama frente a BASE
	$(GITLEAKS) git . --redact --no-banner --log-opts="$(BASE)..HEAD"

flujos: ## actionlint sobre .github/workflows (sin shellcheck: 3 avisos ya existentes)
	$(ACTIONLINT) -shellcheck= .github/workflows/*.yml

ci-liviano: lint-backend pre-commit-todo lint-frontend test-frontend secretos secretos-rama flujos ## Trabajos livianos del CI

ci-pesado: test-backend compose-config build ## Trabajos pesados del CI que no necesitan un despliegue
