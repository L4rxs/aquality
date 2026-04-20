# BlueMetrics - Gemelo Digital Hidráulico

## Plataforma de Gemelo Digital Hidráulico para Utilities de Agua
**Versión 2.0 - Fase 1: Arquitectura Asíncrona y API REST**

---

## Índice

1. [Descripción](#descripción)
2. [Arquitectura](#arquitectura)
3. [Requisitos](#requisitos)
4. [Estructura del Proyecto](#estructura-del-proyecto)
5. [Instalación con Docker (Recomendado)](#instalación-con-docker-recomendado)
6. [Instalación Local (Desarrollo)](#instalación-local-desarrollo)
7. [Configuración (.env)](#configuración-env)
8. [Uso de la API](#uso-de-la-api)
9. [Comandos CLI](#comandos-cli)
10. [Dashboards y Visualización](#dashboards-y-visualización)
11. [Solución de Problemas](#solución-de-problemas)

---

## Descripción

BlueMetrics es una plataforma de **Gemelo Digital Hidráulico** diseñada para automatizar la gestión de redes de acueducto. Permite la integración de modelos EPANET, la ejecución de simulaciones hidráulicas en tiempo real y la visualización de indicadores críticos (presión, demanda, calidad) en dashboards operativos.

**Hitos alcanzados en Fase 1:**
- **API REST con FastAPI:** Endpoints para gestión de municipios, nodos y control de simulaciones.
- **Procesamiento Asíncrono:** Uso de Celery y Redis para ejecutar simulaciones pesadas en background.
- **Contenerización:** Stack completo listo para desplegar con Docker Compose.
- **Soporte Multi-municipio:** Gestión centralizada de Cereté, Ciénaga de Oro, Sahagún y San Carlos.

---

## Arquitectura

El sistema utiliza una arquitectura distribuida para garantizar que las simulaciones no bloqueen la interfaz de usuario:

```
┌──────────────────────────────────────────────────────────────────────┐
│                    DOCKER COMPOSE STACK                              │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ┌──────────────┐     ┌──────────────┐       ┌──────────────┐        │
│  │   FastAPI    │────>│ Redis Broker │<──────│ Celery Worker│        │
│  │ (API REST)   │     └──────┬───────┘       │ (Simulación) │        │
│  └──────┬───────┘            │               └──────┬───────┘        │
│         │                    │                      │                │
│         │             ┌──────▼───────┐              │                │
│         └────────────>│  PostgreSQL  │<─────────────┘                │
│                       │  + PostGIS   │                               │
│  ┌──────────────┐     └──────┬───────┘       ┌──────────────┐        │
│  │  .inp files  │────────────┘               │   Grafana    │        │
│  │  (EPANET)    │                            │  Dashboard   │        │
│  └──────────────┘                            └──────────────┘        │
│                                                                      │
└──────────────────────────────────────────────────────────────────────┘
```

---

## Requisitos

### Software Requerido
*   **Docker y Docker Compose** (Recomendado para producción/pruebas rápidas)
*   **Python 3.11+** (Para desarrollo local)
*   **PostgreSQL 15+ con PostGIS 3.3**
*   **Redis 7+** (Como broker de mensajes)

### Dependencias Principales
*   **WNTR:** Motor de simulación hidráulica basado en EPANET.
*   **FastAPI:** Framework web para la API de alto rendimiento.
*   **Celery:** Sistema de colas de tareas distribuido.
*   **SQLAlchemy/Psycopg2:** Gestión de base de datos y consultas espaciales.

---

## Estructura del Proyecto

```
gemelo-hidraulico/
├── src/
│   ├── api/                 # Aplicación FastAPI y Routers
│   │   ├── routers/         # Endpoints (municipios, nodos, simulaciones)
│   │   └── main.py          # Punto de entrada de la API
│   ├── core/                # Configuración central, Celery App y DB Session
│   ├── tasks/               # Tareas de fondo (Simulaciones WNTR)
│   ├── epanet/              # Lógica de importación y motor de simulación
│   ├── orchestrator/        # Programador de tareas (Scheduler)
│   ├── schemas/             # Modelos de validación Pydantic
│   ├── db/                  # Lógica base de conexión
│   ├── cli.py               # Interfaz de línea de comandos
│   └── main.py              # Script de inicio legacy/CLI
├── epanet/
│   └── modelos/             # Archivos .inp por municipio
├── sql/                     # Scripts de inicialización de base de datos
├── docker-compose.yml       # Orquestación de servicios
└── Dockerfile               # Imagen base para App y Worker
```

---

## Instalación con Docker (Recomendado)

1.  **Configurar Entorno:**
    ```bash
    cp .env.example .env
    # Edita .env con tus credenciales
    ```

2.  **Levantar el Stack:**
    ```bash
    docker compose up -d --build
    ```

3.  **Verificar Servicios:**
    La API estará disponible en `http://localhost:8000` y la documentación interactiva en `http://localhost:8000/docs`.

---

## Instalación Local (Desarrollo)

1.  **Crear Entorno Virtual:**
    ```bash
    python -m venv venv
    source venv/bin/activate  # o venv\Scripts\activate en Windows
    ```

2.  **Instalar Dependencias:**
    ```bash
    pip install -r requirements.txt
    ```

3.  **Iniciar Servicios Manualmente:**
    *   **API:** `uvicorn src.api.main:app --reload`
    *   **Worker:** `celery -A src.core.celery_app worker --loglevel=info`
    *   **Scheduler:** `python src/main.py` (Opcional, la API ya inicia uno interno)

---

## Configuración (.env)

| Variable | Descripción | Ejemplo |
|----------|-------------|---------|
| `DATABASE_URL` | URL para Docker | `postgresql://user:pass@postgres:5432/db` |
| `DATABASE_URL_HOST` | URL para scripts locales | `postgresql://user:pass@localhost:5432/db` |
| `REDIS_URL` | URL del broker | `redis://redis:6379/0` |
| `MUNICIPIOS` | Municipios activos | `cerete,sahagun,san_carlos` |
| `SIMULATION_INTERVAL_HOURS` | Frecuencia de auto-simulación | `1` |

---

## Uso de la API

La API permite interactuar con el Gemelo Digital programáticamente:

*   **GET `/municipios`**: Lista municipios activos y su estado.
*   **POST `/simulaciones/run/{municipio_id}`**: Dispara una simulación asíncrona.
*   **GET `/nodos/{municipio_id}`**: Obtiene información geoespacial de los nodos.
*   **GET `/health`**: Estado de salud del sistema y del Scheduler.

---

## Comandos CLI

El sistema conserva una interfaz de comandos para tareas administrativas:

```bash
# Importar red desde archivo .inp a la base de datos
python src/main.py --import cerete

# Correr simulación manual inmediata
python src/main.py --simulate

# Verificar conexión a base de datos
python src/main.py --check
```

---

## Dashboards y Visualización

### Grafana
1. Conectar a PostgreSQL (`localhost:5433` si usas Docker).
2. Importar el JSON desde `grafana/dashboard_gerencia.json`.
3. Los paneles mostrarán:
    * Evolución de presiones en las últimas 48h.
    * Nodos con presiones críticas (< 10 mca).
    * Mapa de calor de demanda horaria.

---

## Solución de Problemas

*   **Celery no procesa tareas:** Verifica que Redis esté corriendo y que el `celery-worker` tenga acceso a la misma `DATABASE_URL`.
*   **Error de PostGIS:** Asegúrate de que la base de datos tenga instalada la extensión (`CREATE EXTENSION postgis;`).
*   **Archivos .inp no encontrados:** Verifica que la ruta `INP_DIR` en el `.env` coincida con la ubicación real de los archivos.

---

## Licencia
Confidencial - Solo para uso interno.
**BlueMetrics v2.0** - 2026.
