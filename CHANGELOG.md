# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.0.0/).
Versionado sigue [Semantic Versioning](https://semver.org/lang/es/).

## [Unreleased]

### Added
- **Pronóstico de red para el calendario del mapa**: tarea `generar_pronostico_red` (cada 3h y tras subir una red) que corre EPANET 7 días hacia el futuro con la demanda prevista por N-HiTS y guarda el estado por nodo en `pronosticos_red` (migración 018). Endpoint `GET /api/v1/pronostico/estado-red` (histórico si la hora ya pasó, pronóstico si es futura) y `POST /api/v1/pronostico/generar`. El mapa colorea los nodos con la presión de la hora elegida y muestra si es histórico o pronóstico.
- **Predicciones N-HiTS persistidas**: tarea horaria `predecir_demanda_nhits` escribe `predicciones_demanda`; el entrenamiento calcula `mape_val` con validación de 24h.

### Fixed
- Dashboard en 0: STUMPY ahora registra `detecciones_anomalias` (con severidad real), N-HiTS guarda MAPE y predicciones, el timeline usa la red seleccionada.
- Patrones de demanda alineados con la hora real (`pattern_start`): antes cada corrida horaria agregaba siempre el valor de la hora 23 del patrón y la serie quedaba plana.
- STUMPY y N-HiTS separan series por (municipio, nodo): redes distintas pueden repetir IDs.
- `016` idempotente; `run-migrations.sh` incluye 014/016/018.
- `pyarrow<21`: con pandas 2.1.3 (numpy<2) un build nuevo dejaba neuralforecast sin importar; los imports de IA ya no se apagan en cadena.

## [10.6.0] - 2026-07-21

### Added
- **Dashboard Overview Real-Time (Fase 2D)**: Integración completa del frontend con PostgreSQL. Los paneles de estado del sistema (IANC, Volumen), balance hídrico y el timeline de actividades ahora consumen datos reales a través de los nuevos endpoints (`/api/v1/overview/dashboard` y `/api/v1/overview/timeline`).
- **Escalabilidad Multirred**: La estructura multi-tenant en la base de datos (tabla `municipios`) ha sido validada para aislar de forma segura datos y vistas MVT para múltiples redes, agregando un acceso directo de "Añadir nueva red" desde el selector principal en el Hub.

### Changed
- **Zero-Flash Map Rendering**: Optimización en `HydraulicMap` que inyecta el filtro `municipio_id` (con tipado robusto) directamente en el proceso de creación de capas, eliminando parpadeos visuales al cargar mapas de ciudades.
- **Inmersión y Foco 3D**: El mapa inicia automáticamente en perspectiva 3D (pitch: 60) con el zoom anclado al centro de la ciudad. El panel de operaciones lateral arranca oculto (colapsado) por defecto.
- **Identidad Perfil de Usuario**: Rediseño del menú de usuario para mostrar el rol de "Administrador" con el logotipo de la plataforma, priorizando la estética y ocultando información de contacto directo.
- **Resiliencia de Interfaz**: Se aplicó fusión profunda (*deep merge*) en el hook `useOverviewDashboard` y defensas contra valores nulos en paneles, para evitar que la UI falle si el backend omite campos.

## [10.5.1] - 2026-07-18

### Added
- **Dockerización Frontend Hub (Next.js)**: Containerización completa del Hub operativo con Dockerfile multi-stage (deps → builder → runner) usando `output: 'standalone'`.
- Imagen de producción optimizada (~200MB) con usuario no-root (`nextjs`) y healthcheck integrado.
- Integración con `docker-compose.yml` (desarrollo) y `docker-compose.prod.yml` (producción con límites de recursos).
- Configuración de proxy reverso (Caddy/Nginx) para servir el Hub desde el mismo dominio que el backend.

### Changed
- **Hardening Técnico (Deuda Cero)**:
  - Aislamiento estricto de workers de Celery en 4 contenedores (general, wntr, ml, beat) en `docker-compose.yml`.
  - Enrutamiento estricto (`task_routes`) para garantizar thread-safety en simulaciones WNTR.
  - Tabla de usuarios oficializada en SQL (`013_usuarios_formal.sql`) para RBAC.
- Eliminada la necesidad de ejecutar `npm run dev` manualmente. Todo el stack backend y frontend (Hub) ahora se levanta integrado con `docker compose up -d`.

## [10.5.0] - 2026-07-01

### Added
- **UI/UX (Landing Page)**: Rediseño integral con animaciones fluidas usando `framer-motion`. Efectos de "Fade in" y revelado al hacer scroll en Hero, Showcase y CTA.
- **Scroll Espía (Sticky Scroll)**: Transformación de la sección interactiva "FeatureSplitSection" para anclar la vista (widescreen 16:10) y cambiar opciones automáticamente a medida que el usuario hace scroll.
- **Identidad Visual Corporativa**: Se unificó el logo (isotipo "X" entrelazada dual-color) en formato vector SVG, liberándolo de la fuente estática antigua ("Syncopate") para que adopte globalmente la tipografía "Outfit".

### Fixed
- **Sincronización del Mapa Base (Camera/Zoom)**: Resuelto bug donde la cámara no volaba hacia el municipio correcto al navegar desde el Hub debido a la desincronización de `activeNetworkConfig`. Se implementó un mapeo de coordenadas global en `MapStore` (`NETWORK_CONFIGS`) y un mecanismo de escucha en `MapControls` y `HydraulicMap` para disparar el evento `flyTo` automáticamente.
- **Filtros Prematuros (Condiciones de Carrera)**: Solucionado error en el mapa que cargaba temporalmente todas las redes ignorando la preselección inicial. Se inyectó un estado `layersLoaded` en el canvas de Mapbox/Maplibre para garantizar que el filtro por municipio espere hasta la carga completa de las capas (layers).
- **Estética de Sidebar en Mapa**: El mini-logo del menú lateral flotante dentro de la plataforma (AppSidebar) fue actualizado y su efecto glow fue realzado con `brightness-125`.
- **Botones Discordantes**: Ajuste del color (Cian `#06B6D4`) y sombra del botón de contacto del Landing Page para lograr una cohesión 100% nativa con la plataforma operativa.

## [10.4.0] - 2026-06-30

### Added
- **Gestión de Redes (UI)**: Nueva funcionalidad para añadir redes hidráulicas arrastrando o seleccionando archivos `.inp` directamente desde la interfaz web.
- Integración segura en backend para procesar el `.inp`, generar estructura de almacenamiento, realizar backup si hay reemplazo y lanzar importación automática hacia la BD PostgreSQL.

## [9.6.2] - 2026-06-02

### Changed
- **Rediseño UI (Floating Dashboard)**: Se reemplazó el Layout estático por un sistema *Fullscreen* (`absolute z-50`).
- **Sidebar**: Desacople del sidebar en dos componentes flotantes independientes: Botón "Operaciones" (completamente transparente) y un Menú Desplegable con efecto *Glassmorphism*.
- **User Profile**: Nuevo widget flotante en esquina superior derecha con submenú interactivo (simulación de Modo Desarrollo, Centro de Ayuda, Cerrar Sesión).
- **UX/UI**: Refinamiento de *paddings*, tipografías, alineación del control de Zoom del mapa, y contraste en el MapTimeline (Cian brillante).
- **Propiedades Hidráulicas**: Reubicación de la botonera "What-If" al interior del scroll para evitar superposición con la barra de tiempo.

## [9.6.1] - 2026-06-01

### Added
- Rediseño estético del mapa MVT a un estilo Premium Minimal (Placemark/Figma GIS).
- Generador de iconos SVG en Canvas (`iconGenerator.ts`) para minimizar bundle (<500KB).
- Efecto visual de profundidad (glow) en tuberías basado en la presión y activado solo en zoom cercano (performance optimizado).
- Leyenda flotante interactiva y uso de `feature-state` para interacción inmediata de hover/click.

### Fixed
- Error de hidratación (SSR Hydration Mismatch) del componente de Leyenda en Next.js usando patrón `isMounted`.
- Supresión de overlays de error molestos en modo desarrollo para hooks de contingencia, degradando a `console.warn`.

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
