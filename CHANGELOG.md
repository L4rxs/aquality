# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.0.0/).
Versionado sigue [Semantic Versioning](https://semver.org/lang/es/).

## [9.0.0] - 2026-05-23

### Added
- Fase 9.0: Estabilización y Verdad Operacional
- Makefile con comandos estandarizados (test, lint, build, smoke)
- Script `scripts/smoke-test.sh` con 12 validaciones de flujos críticos
- Script `scripts/check-prereqs.sh` para validación de entorno
- Script `scripts/doctor.sh` para diagnóstico post-instalación
- Documentación de reproducibilidad en `docs/TESTING.md`

### Fixed
- Import faltante de `verify_password` en `auth.py`
- Registro de tareas Celery: `calibration`, `scenarios`, `report_tasks`
- Manejo transaccional en tareas Celery (evita transacciones anidadas)
- Ruta compartida `CALIBRATION_TMP_DIR` para CSVs temporales
- Lint frontend: 7 errores corregidos o documentados

### Changed
- Alineación de versiones: backend, frontend, health → v9.0.0
- Cookies `secure=True` en producción (APP_ENV=production)
- CORS configurado por variable de entorno

## [8.5.0] - 2026-05-22
### Added
- Plataforma Web React & Arquitectura Hub & Spoke
- Mapbox GL JS interactivo con estilos data-driven
- TanStack Query + Zustand para gestión de estado

## [8.0.0] - 2026-05-20
### Added
- Dashboards Gerenciales & UI Comercial
- MapLibre GL + Martin MVT Server
- React Frontend + Vite + Nginx

[9.0.0]: https://github.com/ORG/bluemetrics/compare/v8.5.0...v9.0.0
[8.5.0]: https://github.com/ORG/bluemetrics/compare/v8.0.0...v8.5.0
[8.0.0]: https://github.com/ORG/bluemetrics/releases/tag/v8.0.0
