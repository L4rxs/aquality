# Guía de Testing — BlueMetrics v9.0.0

Esta guía describe cómo ejecutar la suite de pruebas unitarias y de integración de forma reproducible en entornos locales y productivos.

## 🐳 Método Recomendado: Docker

### Prerequisitos
- Docker y Docker Compose instalados.
- Servicios levantados: `docker compose up -d`.

### Comandos de Ejecución

El `Makefile` unifica todas las tareas de control de pruebas:

| Comando | Descripción |
|---------|-------------|
| `make test` | Suite completa (backend + frontend) |
| `make test-backend` | Solo backend en Docker |
| `make test-frontend` | Solo frontend (lint + build) |
| `make smoke` | 12 tests de flujos críticos de extremo a extremo |
| `make doctor` | Diagnóstico post-instalación de servicios y base de datos |

### Ejecución de Tests Específicos

Para depurar un módulo específico, ejecute `pytest` dentro del contenedor `app` apuntando al archivo de test deseado:

```bash
docker compose exec -T app python -m pytest tests/test_calibracion.py -v
docker compose exec -T app python -m pytest tests/test_escenarios.py -v
docker compose exec -T app python -m pytest tests/test_ia.py -v
docker compose exec -T app python -m pytest tests/test_fase6.py -v
docker compose exec -T app python -m pytest tests/test_fase7.py -v
```

---

## 📊 Cobertura por Fases

El sistema cuenta con una cobertura de 105 pruebas distribuidas entre los diferentes módulos operativos:

| Archivo de Suite | Número de Tests | Fase de Negocio | Estado |
|------------------|:---------------:|:----------------|:------:|
| `test_calibracion.py` | 24 | Fase 3 (Calibración Hidráulica) | ✅ |
| `test_escenarios.py` | 26 | Fase 4 (Escenarios What-If) | ✅ |
| `test_ia.py` | 17 | Fase 5 (Inteligencia Predictiva) | ✅ |
| `test_fase6.py` | 11 | Fase 6 (Balance e Inmutabilidad) | ✅ |
| `test_fase7.py` | 26 | Fase 7 (Telemetría IoT/SCADA) | ✅ |
| `test_concurrencia.py` | 1 | Fase 7.5 (Bloqueo Transaccional) | ✅ |
| **Total General** | **105** | **Fases 3 a 7.5** | **100% ✅** |

---

## 🚨 Solución de Problemas (Troubleshooting)

### 1. "ModuleNotFoundError: No module named 'src'"
* **Causa:** El entorno de ejecución local no tiene configurado el `PYTHONPATH`.
* **Solución:** Fuerza la variable de entorno al invocar pytest:
  ```bash
  docker compose exec -e PYTHONPATH=/app/src app python -m pytest tests/
  ```

### 2. Los tests fallan por inconsistencias en la base de datos
* **Causa:** Datos residuales o migraciones de base de datos desalineadas.
* **Solución:** Reconstruye el volumen de la base de datos de pruebas limpiando el stack completo:
  ```bash
  docker compose down -v
  docker compose up -d
  ```

### 3. Celery no registra o no procesa tareas de calibración/escenarios
* **Causa:** Los workers no han importado las tareas asíncronas correctas tras una edición de archivos.
* **Solución:** Reinicia los contenedores de los workers de Celery e inspecciona su registro:
  ```bash
  docker compose restart celery-general celery-sim celery-beat
  docker compose exec -T celery-general celery -A src.core.celery_app inspect registered
  ```
