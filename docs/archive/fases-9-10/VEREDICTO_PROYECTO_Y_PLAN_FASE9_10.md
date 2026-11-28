# Veredicto tecnico: estado actual de BlueMetrics y plan Fase 9/10

Fecha de auditoria: 2026-05-22  
Repositorio: `C:\Users\victo\Videos\gemelo-hidraulico`

## Veredicto ejecutivo

BlueMetrics no es "codigo basura apenas util". Esa seria una conclusion injusta y tecnicamente falsa. El proyecto tiene una base real: FastAPI, PostgreSQL/PostGIS, Celery, Redis, WNTR/EPANET, frontend React, migraciones SQL, Grafana, modelos hidraulicos, tareas IA y pruebas escritas por fase.

Pero tampoco esta listo para venderse como instalacion productiva portable. Hoy es un MVP tecnico avanzado con buena ambicion de producto, deuda acumulada por fases, documentacion mas optimista que la realidad verificable, y varios riesgos que pueden romper una instalacion de cliente.

Mi dictamen brutal:

- Estado de ingenieria general: 7.0/10.
- Estado de producto funcional: 7.0/10.
- Readiness de produccion portable: 4.6/10.
- Readiness de operacion por cliente sin soporte: 3.0/10.
- Calidad backend: 7.1/10.
- Calidad frontend: 5.8/10.
- Calidad de datos/migraciones: 6.0/10.
- Reproducibilidad de pruebas/CI: 6.0/10 en Docker, 2.0/10 fuera de Docker.
- Seguridad productiva: 4.0/10.
- Observabilidad real: 3.0/10.

Conclusion: el plan Fase 9/10 va en la direccion correcta, sobre todo al eliminar K3s y RLS. Pero esta incompleto y demasiado optimista porque asume que la Fase 8.5 esta cerrada de forma reproducible. No lo esta. Antes de empaquetar, hay que meter una Fase 9.0 de estabilizacion y verdad operacional.

No confirmaria "Opcion C" tal cual. Confirmaria una Opcion C corregida: primero cerrar gates tecnicos medibles, luego empaquetar, despues CI/CD, seguridad, backups y handover. WASM, PWA avanzada, BI avanzado y SCADA bidireccional deben quedarse fuera del primer cliente.

## Alcance de la revision

Revise:

- Estructura del repo.
- `README.md` y `ESTADO_ACTUAL_PROYECTO.md`.
- `docker-compose.yml`, `Dockerfile`, `.env.example`.
- Backend FastAPI: `src/api/main.py`, auth, seguridad, DB, routers principales.
- Celery: `src/core/celery_app.py`, `src/tasks/*`, `src/api/tasks/*`.
- Frontend React/Vite: `package.json`, `App.tsx`, cliente API, `SimulationEngine.ts`.
- Migraciones SQL principales.
- Tests y scripts de validacion.
- Auditorias/planes anteriores.

No lei `.env` deliberadamente para no exponer secretos locales.

## Verificacion ejecutada

Comandos y resultados:

- `npm run build`: pasa. Genera bundle grande: `2,183.36 kB` minificado, `615.38 kB gzip`. Vite advierte que hay chunks mayores a 500 kB.
- `npm run lint`: falla con 7 errores.
- `.\venv\Scripts\python.exe -m compileall -q src tests`: pasa. No hay errores sintacticos Python.
- `pytest -q`: no disponible globalmente.
- `.\venv\Scripts\python.exe -m pytest -q`: falla porque el venv no tiene `pytest`.
- `docker compose config --quiet`: pasa.
- `docker compose ps`: 7 servicios arriba y healthy: `postgres`, `redis`, `app`, `celery-general`, `celery-sim`, `celery-beat`, `grafana`.
- `docker compose exec -T app python -m pytest tests -q`: pasa con `105 passed, 6 warnings` en 140.51s.
- `/health` dentro del contenedor responde `{"status":"healthy","version":"7.5.0","dependencies":{"postgres":"up","redis":"up"}}`.
- Validacion inicial de Celery: `inspect registered` confirmaba tareas de IA, balance, calidad, telemetria y simulacion, pero no listaba calibracion ni escenarios.
- Despues de correcciones aplicadas durante esta auditoria: `celery inspect registered` confirma tambien `api.tasks.calibration.run_calibration_pipeline`, `api.tasks.scenarios.run_scenario_simulation` y `api.tasks.report_tasks.generar_pdf_semanal`.
- `docker compose exec -T app python -m pytest tests/test_calibracion.py tests/test_escenarios.py tests/test_fase6.py -q`: `61 passed, 5 warnings`.
- `docker compose exec -T app python -m pytest tests -q`: `105 passed, 6 warnings` en 129.10s.

Esto cambia el dictamen: la narrativa "105 tests passing" si es cierta dentro del entorno Docker activo. La brecha restante es que no es reproducible desde el venv local y no se observo aun un CI que lo ejecute automaticamente. Docker local esta sano; producto portable todavia no.

## Correcciones aplicadas durante esta auditoria

Estas correcciones ya quedaron editadas en el repo:

1. `src/api/routers/auth.py`: se importo `verify_password` para reparar el endpoint de cambio de contrasena.
2. `src/api/tasks/calibration.py`: `run_calibration_pipeline` quedo registrada como tarea Celery `api.tasks.calibration.run_calibration_pipeline`.
3. `src/api/tasks/scenarios.py`: `run_scenario_simulation` quedo registrada como tarea Celery `api.tasks.scenarios.run_scenario_simulation`.
4. `src/core/celery_app.py`: se agregaron `api.tasks.calibration` y `api.tasks.report_tasks` al `include` de Celery.
5. `src/api/tasks/calibration.py` y `src/api/tasks/scenarios.py`: se corrigio el uso de `with db.begin()` sobre sesiones que ya tenian transaccion implicita.
6. `src/api/routers/calibration.py`: los CSV temporales ahora se guardan en una ruta compartida (`CALIBRATION_TMP_DIR` o `./tmp`) y usan nombre unico con microsegundos + UUID.

Validacion posterior:

- Celery registra calibracion, escenarios y reportes en ambos workers.
- Calibracion Celery ejecuto tareas recientes con estado `exitoso`.
- Suite backend completa: `105 passed`.

## Hallazgos duros

### 1. La documentacion va mas rapido que el codigo

`README.md` y `ESTADO_ACTUAL_PROYECTO.md` declaran v8.5 completada. Pero el backend dice otra cosa:

- `src/api/main.py` declara FastAPI `version="0.1.0"`.
- `/health` reporta `"version": "7.5.0"`.
- El frontend `package.json` declara `"version": "0.0.0"`.

Impacto: no hay una identidad de release confiable. Para produccion portable, esto es grave: soporte, backups, rollbacks, changelog y actualizaciones dependen de saber exactamente que version corre el cliente.

### 2. Habia un bug real en auth, ya fue corregido

`src/api/routers/auth.py` usaba `verify_password` en `cambiar_password`, pero no lo importaba. El endpoint podia reventar con `NameError` cuando se llamaba.

Evidencia:

- Importa `authenticate_user`, `create_access_token`, `get_current_user`, `hash_password`.
- Luego llama `verify_password(request.current_password, row.hashed_password)`.

Impacto inicial: cambio de contrasena roto. Ya se corrigio importando `verify_password`; queda pendiente agregar prueba explicita del flujo de cambio de contrasena.

### 3. Cookies HttpOnly estan bien encaminadas, pero no productivas

El login setea cookie `httponly=True`, lo cual es correcto. Pero tambien setea `secure=False`.

Impacto: aceptable en desarrollo, incorrecto en HTTPS productivo. Debe depender de entorno (`APP_ENV=production`) y exigir `secure=True` + configuracion clara de dominio/SameSite.

### 4. La migracion de calibracion/escenarios a Celery estaba incompleta, ya fue corregida

Los routers encolan tareas con:

- `api.tasks.calibration.run_calibration_pipeline`
- `api.tasks.scenarios.run_scenario_simulation`

Inicialmente esas funciones no aparecian decoradas con `@shared_task` ni `@celery_app.task`. En el mismo repo, otras tareas si usaban decoradores (`ai_tasks`, `balance_tasks`, `quality_tasks`, `telemetry_tasks`, `simulation_tasks`).

Validacion inicial con Docker: `celery inspect registered` no listaba:

- `api.tasks.calibration.run_calibration_pipeline`
- `api.tasks.scenarios.run_scenario_simulation`

Impacto inicial: el broker podia aceptar el mensaje, pero el worker no reconocia la tarea. Durante la auditoria se corrigio registrando las tareas y agregando los modulos faltantes al `include` de Celery. Tambien se corrigieron dos fallos que aparecieron al ejecutar de verdad:

- transaccion anidada en `Session` por `with db.begin()`;
- CSV temporal guardado en `/tmp` de `app`, invisible para `celery-sim`.

Estado actual: ya no queda como bloqueante abierto, pero debe entrar a CI/smoke test para que no regrese.

### 5. Docker Compose local funciona, pero el compose actual sigue siendo de desarrollo

Docker local fue verificado y esta sano: 7 servicios arriba y `healthy`, incluyendo app, workers, beat, Redis, Postgres y Grafana.

Problemas observados:

- Monta todo el repo en `/app` con `.:/app:cached`.
- Expone Postgres, Redis, API y Grafana al host.
- Usa build local, no imagenes versionadas.
- No hay `docker-compose.prod.yml`.
- No hay limites de CPU/memoria.
- No hay instalador.
- No hay migracion/seed automatizada robusta.

Impacto: Fase 9.1 no puede ser "solo escribir install.sh". Primero hay que separar compose dev/prod y congelar artefactos versionados.

### 6. Frontend compila, pero no pasa lint

`npm run build` pasa, pero `npm run lint` falla:

- `button.tsx`: regla de Fast Refresh.
- `LoginView.tsx`: `any`.
- `useKpis.ts`: varios `any`.

Impacto: no bloquea demo, pero si bloquea CI serio. Si el plan exige release automatico, lint debe pasar o la regla debe ajustarse conscientemente.

### 7. Bundle frontend demasiado pesado para una app operacional inicial

El bundle principal queda en `2.18 MB` minificado (`615 KB gzip`). No es catastrofico, pero para operacion municipal, conexiones lentas y tablets, conviene code splitting por rutas y lazy loading de Mapbox/Recharts.

Impacto: no bloquea primer cliente si la red es buena, pero afecta UX y percepcion de calidad.

### 8. No hay pipeline reproducible visible

No encontre GitHub Actions en el listado de archivos. Tampoco hay scripts claros para:

- Ejecutar backend tests desde cero.
- Levantar test DB efimera.
- Construir imagenes versionadas.
- Publicar GHCR.
- Validar compose prod.

Impacto: Fase 9.2 es necesaria, pero debe empezar por CI basico, no por release automatico ambicioso.

### 9. El repo contiene artefactos pesados y temporales

Hay archivos como:

- `backup.sql`
- `pre_demo_v8.sql`
- `temp.bin`
- `temp.inp`
- `temp.rpt`
- logs y salidas temporales
- modelos IA binarios
- muchos backups `.inp`

Impacto: no todo debe vivir en el repo principal. Para produccion portable, hay que separar codigo, fixtures, modelos versionados, backups operativos y artefactos generados.

### 10. La estructura es potente, pero arrastra duplicidad historica

Hay varias capas de DB/config:

- `src/api/core/database.py`
- `src/core/database.py`
- `src/db/database.py`
- `src/db_helpers/*`

Tambien conviven routers legacy y routers modernos. No es "basura", pero si es una arquitectura con estratos historicos. Mientras funcione, se puede convivir; para produccion, hay que congelar fronteras y no seguir sumando deuda.

## Lo que esta bien hecho

### Dominio tecnico fuerte

El proyecto no es una CRUD generica. Tiene dominio real:

- EPANET/WNTR.
- PostGIS.
- calibracion por facturacion.
- escenarios what-if.
- IANC.
- calidad de agua.
- telemetria.
- N-HiTS/STUMPY.
- reportes.

Eso vale. Hay conocimiento de dominio codificado.

### Separacion conceptual razonable

Hay routers, tasks, schemas, SQL, frontend, grafana, modelos y docs. No esta perfectamente limpio, pero tampoco es una bola amorfa sin forma.

### Eleccion Docker Compose + systemd para primer cliente es correcta

Eliminar K3s y RLS es una buena decision. Para una instalacion por cliente en un servidor, Compose + systemd + Caddy + UFW + Tailscale + Restic es mas simple, auditable y barato de operar.

### Celery con cola de simulacion es el camino correcto

Separar `general` y `simulacion` con concurrencia 1 para WNTR es correcto. Hay que corregir el registro real de tareas, no cambiar la idea.

### Frontend existe y compila

La UI no es solo promesa. Hay Vite/React, rutas, TanStack Query, Zustand, Mapbox, hooks y vistas. Falta pulir calidad, testing y performance.

## Lo que esta mal hecho o inmaduro

### La version comercial no esta gobernada

Hay v8.5 en docs, 7.5 en health, 0.1.0 en FastAPI, 0.0.0 en frontend. Eso es inaceptable para actualizaciones de clientes.

### Hay demasiada confianza en documentos de fase

Las fases dicen "completo", pero algunas cosas no son reproducibles desde el workspace actual. En produccion manda lo verificable, no lo declarado.

### El instalador todavia no puede ser el primer paso

Un `install.sh` encima de compose dev crearia una falsa sensacion de produccion. Primero hay que tener:

- imagenes versionadas,
- compose prod,
- env validator,
- migraciones,
- seeds,
- backup/restore,
- health real,
- prueba de instalacion limpia.

### El plan subestima la estabilizacion

Cinco semanas para Fase 9 puede ser viable solo si antes se reconoce una Fase 9.0 corta y agresiva. Sin eso, esas cinco semanas se vuelven debugging disfrazado de DevOps.

## Evaluacion del plan propuesto

### Veredicto sobre Fase 9

La Fase 9 es conceptualmente buena, pero el orden y los supuestos deben corregirse.

Lo correcto:

- Eliminar K3s/Docker Swarm.
- Eliminar RLS multi-tenant.
- Mantener una instalacion fisica por cliente.
- Usar Caddy, UFW, Tailscale y Restic.
- Dejar WASM para post-produccion.
- Poner CI/CD y release management antes de actualizaciones de cliente.

Lo flojo:

- Asume que el sistema ya esta estable.
- Mezcla observabilidad de producto con observabilidad de infraestructura.
- Propone release automatico sin tests reproducibles.
- Propone update/rollback sin versionado unico ni compose prod.
- Promete handover de cliente antes de tener runbooks probados por incidentes reales.

### Veredicto sobre Fase 10

Fase 10 esta bien como lista de innovacion comercial, pero no debe contaminar el primer despliegue.

- WASM Engine: interesante, pero no urgente. Antes hay que tener backend confiable y simulaciones auditables.
- PWA avanzada: util para cuadrillas, pero solo despues de validar flujo operacional basico.
- BI avanzado: puede vender, pero Metabase/Superset anade otra superficie operativa.
- SCADA bidireccional: alto riesgo. Write-back a PLCs no debe tocarse sin seguridad industrial, permisos, auditoria y pruebas de campo.

## Diagnostico de sobreingenieria

El plan no es sobreingenieria en su nucleo. Es mas bien "ingenieria necesaria, pero demasiado pronto en algunas partes".

No es sobreingenieria:

- Docker Compose prod.
- Caddy.
- UFW.
- Tailscale.
- Restic.
- GHCR.
- healthchecks.
- rollback.
- logs JSON.
- alertas basicas.

Si puede ser sobreingenieria para el primer cliente:

- Uptime Kuma + Grafana + alertas completas + dashboards ops avanzados en la misma semana.
- Changelog automatico desde conventional commits si el equipo todavia no usa conventional commits disciplinadamente.
- Update con rollback automatico completo antes de tener backups/restore manuales probados.
- BI self-service.
- WASM.
- SCADA bidireccional.

## Plan correcto a seguir

### Fase 9.0 - Verdad operacional y estabilizacion

Duracion sugerida: 1 semana.

Objetivo: demostrar que lo existente funciona de forma reproducible antes de empaquetarlo.

Entregables:

1. Corregir bug de `verify_password` en `auth.py`.
2. Verificar en CI que siguen registradas como Celery tasks:
   - `api.tasks.calibration.run_calibration_pipeline`
   - `api.tasks.scenarios.run_scenario_simulation`
3. Alinear version unica:
   - backend,
   - `/health`,
   - frontend,
   - Docker tags,
   - changelog.
4. Crear `make`/scripts equivalentes:
   - `test-backend`,
   - `test-frontend`,
   - `lint`,
   - `build`,
   - `compose-config`,
   - `smoke`.
5. Hacer que la suite Python sea ejecutable de forma reproducible:
   - dentro de contenedor o venv documentado,
   - con base de datos de prueba o fixture controlado.
6. Arreglar lint frontend o ajustar reglas con decision explicita.
7. Validar `docker compose up -d --build` y `docker compose ps`.
8. Crear checklist de smoke test:
   - login,
   - `/health`,
   - listar municipios,
   - red/nodos,
   - disparar simulacion,
   - encolar calibracion,
   - encolar escenario,
   - consultar tarea.

Gate de salida:

- Backend tests reproducibles.
- Frontend build y lint verdes o waiver documentado.
- Celery ejecuta calibracion y escenarios de punta a punta.
- `/health` refleja version real y dependencias.
- No hay endpoint critico roto conocido.

### Fase 9.1 - Empaquetado portable real

Duracion sugerida: 1 semana.

Entregables:

- `docker-compose.prod.yml` sin bind mount del repo.
- Imagenes versionadas para API/workers.
- Volumenes claros:
  - Postgres,
  - Grafana,
  - reportes,
  - modelos EPANET,
  - artefactos IA,
  - backups.
- `.env.example` productivo con comentarios y sin defaults peligrosos.
- `check-prereqs.sh`.
- `install.sh`.
- `uninstall.sh`.
- `doctor.sh` para diagnostico post-instalacion.
- Migraciones/seeds idempotentes.

Gate:

- Instalacion limpia en Ubuntu vacio en menos de 15 minutos.
- `doctor.sh` verde.
- Usuario admin inicial creado por flujo seguro, no por password hardcodeado.

### Fase 9.2 - CI primero, CD despues

Duracion sugerida: 1 a 2 semanas.

Orden correcto:

1. CI de pull request:
   - Python compile/test,
   - frontend lint/build,
   - docker compose config,
   - escaneo de secretos,
   - Trivy o Docker Scout.
2. Build de imagenes:
   - API,
   - worker general,
   - worker simulacion.
3. Publicacion a GHCR por tag, no por cada merge ciego.
4. Release notes.
5. `update.sh`.

Recomendacion: no crear tags automaticos `v9.0.0` en cada merge a main. Mejor release por tag explicito o workflow manual con version indicada.

Gate:

- `v9.0.0-rc1` instalable desde GHCR.
- Rollback probado al menos una vez en servidor staging.

### Fase 9.3 - Seguridad productiva minima

Duracion sugerida: 1 semana.

Entregables:

- Caddy con HTTPS.
- Cookies `secure=True` en produccion.
- `CORS_ORIGINS` estricto.
- UFW con solo 80/443 publicos.
- SSH por Tailscale.
- BasicAuth o auth fuerte para Grafana/Kuma.
- Rotacion documentada de `SECRET_KEY`, DB password y Grafana admin.
- Escaneo CVEs en CI.

Gate:

- API no expone Postgres/Redis publicamente.
- Login funciona por HTTPS con cookie segura.
- Grafana no queda publico sin proteccion.

### Fase 9.4 - Backup/restore antes que observabilidad avanzada

Duracion sugerida: 1 semana.

Entregables:

- `backup.sh`.
- `restore.sh`.
- Restic con retencion 7/4/6.
- Backup de:
  - Postgres dump,
  - `.env`,
  - modelos `.inp`,
  - reportes,
  - artefactos IA necesarios.
- Prueba de restore en staging.

Gate:

- Restore completo validado en menos de 30 minutos.
- Evidencia escrita del ultimo restore exitoso.

### Fase 9.5 - Observabilidad pragmatica

Duracion sugerida: 1 semana.

Entregables:

- `/health` publico rate-limited con:
  - postgres,
  - redis,
  - celery workers,
  - celery beat,
  - version,
  - ultima simulacion,
  - frescura de telemetria.
- Logs JSON consistentes.
- Uptime Kuma con monitores minimos:
  - app HTTPS,
  - `/health`,
  - Grafana,
  - espacio en disco,
  - backup reciente.
- Alertas Telegram/email.
- Grafana ops basico.

Gate:

- Incidente simulado detectado en menos de 2 minutos.

### Fase 9.6 - Handover

Duracion sugerida: 3 a 5 dias despues de probar lo anterior.

Entregables:

- Runbook de operacion.
- Runbook de incidentes.
- Guia de actualizacion.
- Guia backup/restore.
- Matriz de responsabilidades: cliente vs soporte.
- Videos cortos solo despues de que el flujo final este congelado.

Gate:

- Una persona que no desarrollo el sistema puede ejecutar:
  - revisar salud,
  - subir CSV,
  - leer alerta,
  - correr backup,
  - restaurar en staging,
  - actualizar version.

## Roadmap consolidado recomendado

```text
FASE 9 - PRODUCCION PORTABLE CORREGIDA

Semana 0-1:
  9.0 Verdad operacional y estabilizacion
  - bugs bloqueantes
  - Celery real
  - version unica
  - tests reproducibles
  - lint/build
  - smoke tests

Semana 1-2:
  9.1 Empaquetado portable
  - docker-compose.prod.yml
  - install/check/uninstall/doctor
  - migraciones/seeds

Semana 2-3:
  9.2 CI y release candidate
  - CI PR
  - build imagenes
  - GHCR por tag
  - release rc

Semana 3-4:
  9.3 Seguridad productiva
  - Caddy
  - UFW
  - Tailscale
  - cookies secure
  - CVE scan

Semana 4:
  9.4 Backup/restore
  - Restic
  - restore probado

Semana 4-5:
  9.5 Observabilidad pragmatica
  - health real
  - Kuma
  - alertas
  - Grafana ops basico

Semana 5:
  9.6 Handover
  - runbooks
  - guias
  - videos
```

## Backlog P0 antes de primer cliente

1. Alinear version unica del sistema.
2. Separar `docker-compose.dev.yml` y `docker-compose.prod.yml`.
3. Eliminar bind mount del repo en produccion.
4. Hacer reproducible la suite de tests en CI, no solo en Docker local.
5. Corregir lint frontend.
6. Crear smoke tests de instalacion.
7. Implementar validacion estricta de `.env`.
8. Cambiar cookie `secure=True` en produccion.
9. Crear backup/restore probado.
10. Crear `doctor.sh`.
11. Agregar test/smoke de registro Celery para calibracion, escenarios y reportes.

## Backlog P1 despues de estabilizar

1. Code splitting del frontend.
2. Reducir duplicidad de DB helpers gradualmente.
3. Mejorar versionado de modelos `.inp`.
4. Mejorar particionamiento/retencion de telemetria.
5. Formalizar metricas de Celery y WNTR.
6. Pruebas de concurrencia calibracion/simulacion/escenarios.
7. E2E frontend con Playwright en CI.
8. Hardening de Grafana.
9. Reportes regulatorios con trazabilidad mas fuerte.

## Backlog que NO debe entrar al primer cliente

1. WASM Engine.
2. PWA offline avanzada.
3. BI self-service.
4. SCADA bidireccional.
5. Write-back a PLCs.
6. Multi-tenant logico.
7. Kubernetes/K3s.

## Alternativas al plan

### Alternativa A - DevOps primero

Hacer Fase 9 tal como esta, empezando por instalador y CI/CD.

Ventaja: se ve avance rapido hacia despliegue.  
Riesgo: empaquetas bugs y deuda no verificada.  
Veredicto: no recomendado.

### Alternativa B - Refactor tecnico profundo

Parar roadmap y limpiar arquitectura completa: DB layer, routers legacy, tests, frontend, modelos, migraciones.

Ventaja: mejora calidad de largo plazo.  
Riesgo: no llegas al primer cliente; se vuelve una reescritura.  
Veredicto: no recomendado ahora.

### Alternativa C corregida - Estabilizar, empaquetar, operar

Primero 9.0, luego 9.1-9.6 con gates duros.

Ventaja: protege el primer despliegue sin caer en reescritura.  
Riesgo: exige disciplina y aceptar que "completo" no significa "production ready".  
Veredicto: recomendado.

## Respuesta directa a la pregunta de fondo

Tu proyecto esta bien encaminado, pero esta en una zona peligrosa: tiene suficiente funcionalidad para impresionar y suficiente deuda para fallar feo si se instala en cliente sin estabilizacion.

No es basura. Es un prototipo avanzado que necesita convertirse en producto operable.

El plan Fase 9/10 es bueno como direccion estrategica, pero malo si se ejecuta sin una Fase 9.0. La primera obligacion ahora no es agregar mas features, ni WASM, ni BI, ni SCADA. La primera obligacion es demostrar, con comandos reproducibles, que lo actual instala, corre, se prueba, se monitorea, se respalda, se restaura y se actualiza.

Mi recomendacion final:

Adoptar "Opcion C corregida": produccion portable si, pero con gate de estabilizacion obligatorio. Si ese gate falla, no se instala en cliente. Si pasa, el proyecto deja de ser demo avanzada y empieza a comportarse como producto.
