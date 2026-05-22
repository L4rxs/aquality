# Rule: Git & Release Workflow
- Branches: `feat/fase8a-infra`, `feat/fase8b-map`, `feat/fase8c-dashboards`
- PRs: template con checklist de gate, métricas, screenshots, comandos de validación
- Pre-commit: `lint-staged` + `pytest tests/` + `npm run test` + `npm run build`
- Merge: squash + conventional commit. Requiere 1 aprobación + gates verdes.
- Tags: `v8.0.0-alpha`, `v8.0.0-beta`, `v8.0.0` tras gate final
- Rollback: mantener `v7.5` tag. Docker images versionadas.
- Documentación: actualizar `ESTADO_ACTUAL_PROYECTO.md` y `README.md` en cada subfase
- Demo: branch `demo/comercial` con datos seed y configuración lista para presentación