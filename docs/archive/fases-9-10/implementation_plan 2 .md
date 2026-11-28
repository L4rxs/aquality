# Análisis y Plan de Evolución - BlueMetrics Gemelo Digital Hidráulico

A continuación se presenta el análisis del proyecto basándose en tu MVP (Fase 0), la visión descrita en la guía `GUIA_COMPLETA_BLUEMETRICS.md` y la estructura de directorios actual.

## 1. Resumen del estado actual del MVP (Fase 0)
El sistema actual es una versión local, monozona (funcional para municipios específicos mediante bash/CLI), que sienta una excelente base para la geometría e hidráulica de la red:
- **Estructura Creada:** Se ha migrado y estructurado el código de manera modular en `src/` (`core/`, `db/`, `epanet/`, `orchestrator/`, `cli.py`, `main.py`).
- **Simulación:** Utiliza el motor WNTR en Python (dependencia `wntr==1.2.0`) para importar archivos `.inp` directamente a una base de datos PostgreSQL + PostGIS (esquema `schema.sql` robusto de 19 KB).
- **Orquestación Básica:** Utiliza un orquestador / manejador básico (posiblemente un hilo del sistema `threading.Timer` o ejecuciones manuales del `main.py`) para correr simulaciones en intervalos sin el uso de tareas distribuidas en background.
- **Visualización:** Depende de una instancia local opcional de Grafana a través de `dashboard_gerencia.json` leyendo de la DB.
- **Contenedores:** No se usan en esta fase; `docker-compose.yml` existe pero como propuesta de migración futura.

## 2. Qué dice la guía que debes construir (La Plataforma Final)
La **Guía Completa (Versión 2.0)** visiona una plataforma de gemelo digital distribuida, automatizada e inteligente con stack de producción y los siguientes 8 módulos funcionales:
1. **Infraestructura Contenerizada:** Todo basado en Docker (con hasta 12 servicios), gestionado formalmente.
2. **Servidor API:** Uso de FastAPI para servir rutas RESTful que comunican la BD y las tareas.
3. **Orquestación Asíncrona:** Celery y Celery Beat apoyados por Redis para automatizar la inserción, simulación horaria en paralelo e ingestión de datos.
4. **GIS en Web (Geoserver):** Publicación de mapas dinámicos interactivos sobre la web y no solo dashboards de Grafana.
5. **Progressive Web App (PWA):** Una app móvil para operadores y cuadrillas (reporte y visualización en campo).
6. **Módulo IA (Prophet):** Predicción de consumo y demanda con series temporales.
7. **Módulo ML (Isolation Forest):** Clasificación no supervisada para la detección de anomalías y posibles fugas en la red en tiempo real.
8. **Manejo de Pérdidas y Calibración:** Ajuste automatizado (demanda cruzada contra facturación comercial) y el Indice de Agua No Contabilizada (IANC).

## 3. Análisis de Gaps (Qué falta)
La base `src/` y PostgreSQL/PostGIS solucionan gran parte del *core*, pero la brecha radica principalmente en las capas de aplicación, asincronía y frontend:
- **API y Networking:** Falta toda la estructura de FastApi para conectar a un frontend o PWA. Hasta ahora la interacción es vía CLI (`python src/main.py --simulate`).
- **Simulación Automática Escalable:** El script de orquestación local con `threading` (o similar) se saturará al añadir varios municipios a simular en el servidor cada hora. Falta Celery/Redis.
- **Despliegue e Infraestructura:** El `docker-compose.yml` existe en la raíz, pero el proyecto está corriendo en `venv` local. Falta implementar el archivo para servicios no-relacionales (Redis) y FastAPI.
- **Análisis Espacial en Tiempo Real (Geoserver):** Existen coordenadas PostGIS y métricas, pero falta la capa de publicación WMS/WFS vectorial.
- **Módulos de IA / ML:** No existe actualmente estructura para MLFlow, entrenamiento de Isolation Forest ni Prophet.
- **Frontends Oficiales:** El MVP depende fuertemente de Grafana. Falta construir un frontend real (Web para gerencia/analítica y PWA con Vue, React o Svelte).

---

## 4. Propuesta de Roadmap en 6 Fases

Para no quebrar lo que ya funciona, propongo 6 fases incrementales (como lo pide la guía pero adaptadas a tu proyecto):

### 1. Fase 1: Dockerización y Asincronía (Backend Core)
- Configurar y activar el `docker-compose.yml` oficial involucrando: PostgreSQL (con PostGIS), la aplicación (FastAPI inicial), Redis y Celery worker.
- Migrar el orquestador actual (`src/orchestrator/` y CLI) a tareas explícitas de **Celery** (ej. `@app.task` para `simulate_network`).
- Establecer las transacciones con **SQLAlchemy/GeoAlchemy** si se requiere un ORM, u optimizar las llamadas puras actuales en FastAPI.

### 2. Fase 2: APIs RESTful con FastAPI
- Construir los *endpoints* principales protegidos con autenticación (JWT).
- Enrutadores (Routers) para: Gestión de Municipios, Lanzamiento de Simulaciones Manuales, Métricas en Tiempo Real (lectura de las simulaciones), Gestión de Nodos/Tuberías.
- Crear validaciones con **Pydantic**. 

### 3. Fase 3: Integración Cartográfica (Geoserver)
- Añadir **Geoserver** al stack de Docker.
- Conectar Geoserver directamente con las vistas de la base de datos `bluemetrics` para exponer WMS (Mapas temáticos de presión y edad del agua).
- Definir estilos `.sld` dinámicos que dependan de las presiones simuladas.

### 4. Fase 4: Inteligencia Artificial y Calibración
- Crear un microservicio (o *worker* pesado) orientado a ML.
- Configurar el módulo de **Prophet** que se entrene con un histórico guardados en la BD (Demandas) para la predicción de consumo a 48h.
- Implementar **Isolation Forest** detectando patrones raros en presión de nodos y generando alertas.
- Módulo para ajustar simulaciones usando modelos de facturación periódicos.

### 5. Fase 5: Aplicaciones Cliente (PWA y Gerencia)
- Desarrollar la PWA (React o Vue.js) con Service Workers para capacidades offline, para el despliegue a operadores y cuadrillas.
- Interfaz gráfica web de administración que consuma la API (visualizando los mapas en Leaflet unidos a Geoserver).

### 6. Fase 6: Sistema de Observabilidad de Producción y Testing
- Monitoreo en Uptime-Kuma, agregación de logs.
- Dashboards avanzados finales en Grafana ya consumiendo IA y simulaciones predictivas. 
- Balance Hídrico consolidado del sistema automático semanal.

---

> [!IMPORTANT]
> **User Review Required**
> 1. ¿Estás de acuerdo con el orden de las fases propuestas? 
> 2. Una gran decisión inmediata para la Fase 1 será si quieres seguir usando consultas SQL manuales con `psycopg2` y armar tú mismo los JSON de salida para FastAPI, o si prefieres estructurar el proyecto hacia un framework ORM robusto como **SQLAlchemy** o **SQLModel**. ¡Revisa esto antes de empezar a programar la siguiente fase!

## Verificación
Una vez aprobado este plan, podemos empezar con la **Fase 1**. Por favor dime en qué sección específica quieres enfocar mi siguiente contribución de código.
