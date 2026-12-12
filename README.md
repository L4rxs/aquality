<p align="center">
  <img src="docs/assets/aquality-banner.png" alt="Aquality — Gemelo digital hidráulico" width="100%">
</p>

<p align="center">
  <b>Gemelo digital hidráulico para acueductos en Colombia.</b><br>
  Modelos EPANET confiables, auditoría normativa con firma profesional y decisiones de operación con su nivel de confianza a la vista.
</p>

<p align="center">
  <img alt="CI" src="https://img.shields.io/badge/CI-8%20trabajos%20en%20verde-2ea44f">
  <img alt="E2E" src="https://img.shields.io/badge/E2E-Playwright%20×2%20corridas-2ea44f">
  <img alt="Accesibilidad" src="https://img.shields.io/badge/axe-WCAG%202.2%20AA%20sin%20violaciones-2ea44f">
  <img alt="Pruebas" src="https://img.shields.io/badge/pytest-1.015%20pruebas-2ea44f">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.14-1E6FC4">
  <img alt="Next.js" src="https://img.shields.io/badge/Next.js-16-111111">
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-18%20%2B%20PostGIS%203.6-1E6FC4">
  <img alt="EPANET" src="https://img.shields.io/badge/EPANET-2.2%20(WNTR)-12A4EE">
  <img alt="Licencia" src="https://img.shields.io/badge/licencia-propietaria-555555">
</p>

<p align="center">
  <img src="docs/assets/aquality-logo.svg" alt="Logo de Aquality" width="56">
</p>

---

> **In English:** Aquality is a hydraulic digital twin for water utilities in Colombia. It
> imports any EPANET `.inp` model, keeps a human-approved, versioned model of each network,
> runs hourly simulations with confidence levels (N0–N3), analyses valve shutdowns on the
> full network, prepares field visits from the office, and audits new designs against the
> literal text of Colombian water regulation (RAS, Res. 0330/2017 and 0799/2021), producing
> a PDF verdict electronically signed by a licensed engineer, with a SHA-256 fingerprint and
> a public verification QR. Python 3.14 · FastAPI · Celery · WNTR/EPANET 2.2 · PostgreSQL 18 +
> PostGIS · Next.js 16 · MapLibre · S3/Azure object storage. Same code on-premises or in the
> cloud (AWS or Azure).

## Lo más destacado

| | |
|---|---|
| **Cualquier red, sin preparación** | Importa cualquier modelo EPANET `.inp` (codificaciones Latin-1 y Windows-1252, orígenes MAGNA-SIRGAS, coordenadas locales o sin coordenadas, todas las válvulas, PDD) con un informe previo antes de confirmar. Probado con un corpus de 28 redes públicas de hasta 12.523 nudos. |
| **El modelo solo cambia con una persona** | Cada red tiene un historial de versiones del modelo, inmutable, con hash, origen y aprobador. Las calibraciones se promueven de forma atómica y solo con aprobación explícita. |
| **Confianza a la vista** | Cada nodo muestra su nivel N0–N3 (de "solo modelo" a "medido en campo") y su banda de incertidumbre Monte Carlo. Sin datos se dice "Sin datos", nunca un valor inventado. |
| **Auditoría con la norma literal** | Diseños nuevos y ampliaciones se evalúan en cinco escenarios contra la Res. 0330 de 2017 y la 0799 de 2021, citando el artículo de cada hallazgo. |
| **Firma profesional verificable** | El dictamen lo firma un ingeniero con matrícula COPNIA validada, con reautenticación, huella SHA-256, QR de verificación pública e inmutabilidad (solo se anula y reemplaza, con bitácora). |
| **Cierres en segundos** | Encuentra las válvulas reales de aislamiento y simula el cierre sobre la red completa: unos 15 s en una red de 5.000 nodos, con la zona afectada dibujada en el mapa. |
| **De la oficina al campo** | La oficina prepara la visita (puntos sugeridos por incertidumbre, presión esperada a la hora de la visita, hoja PDF con QR y enlace de solo lectura para el celular) y las lecturas vuelven a subir la confianza del modelo. |
| **Listo para producción** | Docker Compose de producción, respaldos cifrados con age y restauración verificada, almacén de objetos con bloqueo de retención (SeaweedFS, AWS S3 o Azure Blob) y workers sin estado que escalan en varios servidores. |

## Capturas

Plataforma funcionando con una **red de demostración** de Cereté (Córdoba): sintética,
construida con información pública (SSPD, DANE, OSM); no son datos de un operador. La
telemetría de las capturas es **de prueba** (`scripts/sembrar_telemetria_prueba`), rotulada
así en la base; nunca se muestra una serie simulada como medición. Tema oscuro, mapa base
de CARTO con datos de OpenStreetMap.

<p align="center">
  <img src="docs/assets/capturas/01-mapa.webp" alt="Mapa de la red de demostración de Cereté con miles de nodos marcados con un cuadrado rojo de alarma por presión bajo 15 m.c.a., panel de alarmas a la izquierda, leyenda y línea de tiempo de la simulación de 24 horas" width="100%"><br>
  <sub><b>Mapa:</b> la presión de cada nodo frente a la norma (Res. 0330, art. 61), con su forma (■ alarma, ▲ advertencia) y no solo su color, la leyenda automática y la línea de tiempo de la simulación.
  La red de demostración reproduce las presiones bajas que reporta la SSPD para el sistema (8–10 m.c.a.): por eso tantas alarmas, 4.096 de 4.975 nodos bajo el mínimo de 15 m.c.a.</sub>
</p>

<table>
  <tr>
    <td width="50%"><img src="docs/assets/capturas/06-lanzador-mapa.webp" alt="Lanzador de módulos abierto sobre el mapa, con los módulos agrupados en Operación, Campo, Modelo, Gestión y Administración"><br><sub><b>Lanzador de módulos (Ctrl+K):</b> todos los módulos agrupados por tarea, sin salir del mapa.
    Se maneja entero con el teclado (flechas, Inicio/Fin, Esc) y respeta el movimiento reducido del sistema.</sub></td>
    <td width="50%"><img src="docs/assets/capturas/02-anadir-red.webp" alt="Informe previo al añadir una red EPANET: archivo, elementos, diagnóstico topológico, lo que se respeta y lo que no, y el sistema de coordenadas detectado"><br><sub><b>Añadir red:</b> cualquier modelo EPANET <code>.inp</code> pasa por un informe previo antes de confirmar: unidades, elementos, sistema de coordenadas, topología y una simulación de prueba.
    Dice qué respeta del modelo y qué no usa; nada se carga sin que una persona lo confirme.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/assets/capturas/03-cierre.webp" alt="Análisis del cierre de una tubería: válvulas reales que la aíslan, zona de cierre en el mapa y nodos sin servicio"><br><sub><b>Cierres:</b> encuentra las válvulas reales que aíslan una tubería y simula el cierre sobre los 4.981 nodos de la red, en segundos.
    Muestra los nodos sin servicio, los que quedan bajo el mínimo y la zona afectada, y prepara el borrador de la orden de trabajo.</sub></td>
    <td width="50%"><img src="docs/assets/capturas/04-auditoria.webp" alt="Auditoría de un proyecto acoplado a la red existente con veredicto Con observaciones y la sección Impacto sobre usuarios existentes"><br><sub><b>Auditoría normativa:</b> un proyecto nuevo, acoplado a la red existente, se evalúa contra la Res. 0330 citando el artículo de cada hallazgo.
    El impacto sobre los usuarios existentes compara la presión sin y con el proyecto (ADR 0017); el dictamen lo firma un ingeniero con matrícula.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/assets/capturas/05-telemetria.webp" alt="Módulo de telemetría con seis tarjetas de sensores de presión, caudal y cloro residual, cada una con su serie de 24 horas y su banda normal"><br><sub><b>Telemetría:</b> cada sensor con su serie de 24 horas, su tendencia y su banda normal; lo que sale de la banda o pierde conexión se dice con texto.
    Una red sin lecturas dice «Sin datos de sensores» y no dibuja series simuladas.</sub></td>
    <td width="50%"><img src="docs/assets/capturas/07-visitas.webp" alt="Plan de visita de campo con los puntos a medir, la presión esperada con su banda y por qué se mide cada uno"><br><sub><b>Visitas de campo:</b> la oficina elige qué medir y por qué (incertidumbre del modelo, alertas, auditorías), con la presión esperada a la hora de la visita.
    La cuadrilla sale con una hoja PDF con QR y un enlace de solo lectura; las lecturas vuelven a subir la confianza del modelo.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/assets/capturas/08-calibracion.webp" alt="Calibración del modelo con la carga del CSV de facturación y el historial de versiones del modelo activo"><br><sub><b>Calibración:</b> con la facturación del último periodo se genera un modelo candidato aparte; el modelo activo no cambia.
    Solo una aprobación explícita lo promueve, y cada versión queda en un historial inmutable con su huella.</sub></td>
    <td width="50%"><img src="docs/assets/capturas/f24b/01-centro-operaciones.webp" alt="Centro de operaciones con alarmas, presión de la red y confianza del modelo"><br><sub><b>Centro de operaciones:</b> lo que necesita atención ahora, con su forma (■ alarma, ▲ advertencia), la presión de la red y la confianza del modelo.
    Es el punto de partida del operador de turno.</sub></td>
  </tr>
</table>

<table>
  <tr>
    <td width="25%"><img src="docs/assets/capturas/f24b/03-balance.webp" alt="Balance hídrico con IANC"><br><sub><b>Balance:</b> IANC frente a la banda de la SSPD; sin macromedición dice que es una estimación.</sub></td>
    <td width="25%"><img src="docs/assets/capturas/f24b/04-calidad.webp" alt="Calidad del agua por punto de muestreo"><br><sub><b>Calidad:</b> cloro residual y edad del agua según la simulación de calidad (no son muestras de laboratorio).</sub></td>
    <td width="25%"><img src="docs/assets/capturas/f24b/05-reportes.webp" alt="Reportes regulatorios firmados"><br><sub><b>Reportes:</b> PDF semanal firmado e inmutable, con su huella SHA-256.</sub></td>
    <td width="25%"><img src="docs/assets/capturas/f24b/06-firma.webp" alt="Firma profesional del ingeniero"><br><sub><b>Firma profesional:</b> matrícula COPNIA validada, firma de dictámenes y aval de reglas.</sub></td>
  </tr>
</table>

## Índice

1. [Qué es y para quién](#1-qué-es-y-para-quién)
2. [Módulos](#2-módulos)
3. [Arquitectura](#3-arquitectura)
4. [Requisitos](#4-requisitos)
5. [Instalación y despliegue](#5-instalación-y-despliegue)
6. [Desarrollo local y pruebas](#6-desarrollo-local-y-pruebas)
7. [Seguridad](#7-seguridad)
8. [Respaldos](#8-respaldos)
9. [Normativa colombiana](#9-normativa-colombiana)
10. [Estructura del repositorio](#10-estructura-del-repositorio)
11. [Cómo contribuir internamente](#11-cómo-contribuir-internamente)
12. [Licencia](#12-licencia)
13. [Estado del proyecto](#13-estado-del-proyecto)

## 1. Qué es y para quién

Aquality mantiene un modelo hidráulico EPANET 2.2 **confiable y aprobado por una
persona** de cada red de acueducto, y lo usa para decisiones de operación con su nivel de
confianza a la vista: simulación horaria con alertas contra la norma, análisis de cierres
sobre la red completa, visitas de campo preparadas desde la oficina, calibración con
aprobación explícita y auditoría normativa de proyectos con dictamen firmado y verificable.

Está pensado para:
- **operadores de servicios públicos (ESP) medianos y alcaldías:** ingeniería y operación
  de oficina, gerencia y cuadrillas de campo;
- **consultores, proyectistas e interventores** que necesitan revisar diseños de redes
  contra el RAS con un dictamen trazable;
- **entidades del sector** que reciben y verifican esos dictámenes.

Roles: `admin`, `gerencia`, `ingeniero` y `operador`.

Principios: el modelo solo cambia por una aprobación humana registrada; sin datos se
muestra "Sin datos", nunca un valor inventado; los umbrales normativos son datos
editables con su artículo, no constantes del código; la responsabilidad técnica del
dictamen es del ingeniero que lo firma. Detalle del producto en
[`PRODUCT.md`](PRODUCT.md), del diseño en [`DESIGN.md`](DESIGN.md) y de la marca y el
logo en [`docs/marca/GUIA_DE_MARCA.md`](docs/marca/GUIA_DE_MARCA.md).

## 2. Módulos

| Módulo | Ruta | Propósito |
|---|---|---|
| Centro de operaciones | `/overview` | Lo que necesita atención en la red elegida: alarmas, presión, telemetría y confianza del modelo. Se llega por el logo. |
| Lanzador de módulos | barra superior, `Ctrl+K` | La pastilla del módulo activo abre todos los módulos agrupados por tarea (Operación, Campo, Modelo, Gestión, Administración), con flechas, `Inicio`/`Fin`, `Esc` y foco atrapado. |
| Telemetría | `/telemetria` | Una tarjeta por sensor con su serie de 24 h, su banda normal y su estado (■ fuera de banda, sin conexión). **Sin lecturas dice "Sin datos de sensores"** y no dibuja series. |
| Mapa | `/mapa` | Red con teselas vectoriales por versión del modelo, presión y confianza N0–N3 por nodo, sectores y alertas de presión. |
| Añadir red | `/anadir-red` | Carga de cualquier `.inp` con informe previo asíncrono (codificación, sistema de coordenadas, sectores, simulación de prueba) antes de confirmar. |
| Análisis de cierre | `/watermain` | Válvulas de aislamiento en la topología real, simulación base y con el cierre (WNTR) de todos los nodos y polígono de la zona afectada. |
| Escenarios | `/escenarios` | Modificaciones virtuales de la red y comparación de presiones. |
| Telecontrol | `/telecontrol` | Orden con simulación previa y rechazo por riesgo. Hoy es un registro de órdenes ("Orden registrada"), no una actuación física. |
| Visitas de campo | `/visitas`, `/visita` | Puntos sugeridos con su porqué, presión esperada y banda a la hora de la visita, hoja PDF con QR y enlace público de solo lectura. |
| Campo | `/campo` | Lecturas de manómetro y *data logger*; medido contra simulado. |
| Calibración | `/calibracion` | CSV de facturación, comparación con el modelo activo, aprobación con confirmación explícita y versiones del modelo. |
| Auditoría normativa | `/auditoria` | Diseños nuevos y ampliaciones, cinco escenarios, reglas por tipo de fuente, población y zona, y dictamen PDF con huella SHA-256 y verificación pública. |
| Firma profesional | `/firma` | Perfil del ingeniero (matrícula COPNIA, certificado de vigencia, firma escaneada, validación por un administrador), firma de dictámenes y reportes, anulación y reemplazo, y aval del conjunto de reglas. |
| Balance y calidad | `/balance`, `/calidad` | IANC y calidad del agua. |
| Reportes regulatorios | `/reportes` | Reporte semanal en PDF, firmado e inmutable, con SHA-256. |
| IA | `/stumpy`, `/nhits` | Anomalías y pronóstico **solo con telemetría real**; sin sensores dice "Sin datos de sensores". |
| Accesos | `/accesos` | Bitácora y desbloqueo de accesos (solo `admin`). |

## 3. Arquitectura

```mermaid
flowchart LR
    nav["Navegador"] --> caddy["Caddy<br/>TLS y rutas"]
    caddy -- "/" --> front["Frontend<br/>Next.js 16"]
    caddy -- "/api" --> api["API<br/>FastAPI"]
    caddy -- "/tiles (con sesión)" --> martin["Martin<br/>teselas MVT"]
    api --> pg[("PostgreSQL 18 + PostGIS")]
    api --> cola[("Valkey / Redis")]
    api --> obj[("Almacén de objetos<br/>SeaweedFS · S3 · Azure Blob")]
    cola --> workers["Workers Celery sin estado<br/>simulación, cierres, auditoría,<br/>general, IA (opcional)"]
    workers --> pg
    workers --> obj
    martin --> pg
```

- **Backend:** FastAPI síncrono, SQLAlchemy Core con `text()` sobre psycopg 3, Celery con
  colas separadas, WNTR con EPANET 2.2, ReportLab (PDF con SHA-256 y QR).
- **Datos:** PostgreSQL 18 + PostGIS 3.6 con esquema solo por Alembic y particionado
  mensual de las series de tiempo; modelos, dictámenes y reportes en un almacén de objetos
  detrás de una interfaz propia (`AlmacenObjetos`), con bloqueo de retención para los
  documentos firmados.
- **Frontend:** Next.js 16 + React 19, TanStack Query, Zustand, MapLibre GL.
- **Despliegue:** un solo `docker-compose.prod.yml` para servidores propios y nube; el
  proveedor de almacenamiento se elige por configuración.

Diagramas C4 completos en [`docs/arquitectura/`](docs/arquitectura/README.md) y
15 decisiones de arquitectura en [`docs/adr/`](docs/adr/README.md).

## 4. Requisitos

**Producción:** Linux x86-64 con Docker Engine y Docker Compose v2; 4 vCPU y 8 GB de RAM
recomendados (el simulacro de restauración necesita unos 6 GB libres); un dominio con los
puertos 80 y 443 abiertos para Let's Encrypt. El paquete de instalación para servidores
del operador se prepara en F20.

**Desarrollo:** Python 3.14 (como las imágenes; dependencias exactas en `requirements-dev.lock`), Node.js 24 LTS, PostgreSQL 18 + PostGIS 3.6 y Valkey 9 o Redis 7.4 (versiones y motivos en el [ADR 0012](docs/adr/0012-versiones-de-la-plataforma.md)).

## 5. Instalación y despliegue

```bash
git clone https://github.com/L4rxs/aquality.git && cd aquality
cp .env.example .env        # completar contraseñas y claves (ver comentarios del archivo)
docker compose -f docker-compose.prod.yml up -d
BASE_URL=https://<dominio> HUMO_USUARIO=<admin> HUMO_PASSWORD=<clave> scripts/humo_produccion.sh
```

- El servicio `init` aplica las migraciones (`alembic upgrade head`), crea el
  administrador inicial (`ADMIN_INICIAL_USUARIO`, `ADMIN_INICIAL_PASSWORD`) e importa y
  simula las redes; la API y los workers esperan a que termine bien.
- Variables principales: `POSTGRES_PASSWORD`, `SECRET_KEY` (`openssl rand -hex 32`),
  `DOMAIN`, `PUBLIC_URL`, `GRAFANA_ADMIN_PASSWORD`. Por defecto la base es `aquality` y el
  usuario `aquality_app`.
- Perfil opcional de IA: `docker compose -f docker-compose.prod.yml --profile ml up -d`
  con `ML_HABILITADO=true`.
- Copias que siguen con el nombre anterior del repositorio:
  `git remote set-url origin https://github.com/L4rxs/aquality.git`.
- **Instalaciones anteriores a F10a** (base con el nombre antiguo): ejecutar
  `scripts/compat_nombres.sh --aplicar` antes de actualizar. Ver
  [`docs/operacion/GUIA_BACKUP_RESTORE.md`](docs/operacion/GUIA_BACKUP_RESTORE.md), sección 5.5.

Operación diaria e incidentes: [`docs/operacion/`](docs/operacion/).

## 6. Desarrollo local y pruebas

Entorno de referencia: plan maestro §1.4 (PostgreSQL + PostGIS en el puerto 5433, Redis
en 6379, `PYTHONPATH=src:.`, `APP_ENV=test`).

```bash
pip install -r requirements.txt --extra-index-url https://download.pytorch.org/whl/cpu
pre-commit install
PYTHONPATH=src:. python -m scripts.migraciones migrar          # esquema con Alembic
PYTHONPATH=src:. uvicorn api.main:app --port 8000               # API
PYTHONPATH=src:. celery -A core.celery_app worker \
  --queues=celery,general,simulacion_batch,simulacion_interactiva,simulacion,ml,auditoria
cd frontend/aquality-web && npm ci && npm run dev               # frontend en :3000
```

| Verificación | Comando |
|---|---|
| Backend completo | `PYTHONPATH=src:. pytest tests/` (el hash de `epanet/modelos/*/red_activa.inp` no debe cambiar) |
| Lint, formato y tipos | `ruff check .`, `ruff format --check .`, `mypy` (o `make lint-backend`) |
| Ganchos | `pre-commit run --all-files` |
| Frontend | `npm run lint`, `npm run build`, `npm run test` (Vitest) en `frontend/aquality-web` |
| E2E (flujos, axe WCAG 2.2 AA y regresión visual) | `e2e/contenedor.sh --trace off --retries 0` en `frontend/aquality-web`: corre en el contenedor oficial de Playwright 1.60, igual que el CI, para que las capturas de referencia coincidan. Variables: `E2E_USER`/`E2E_PASSWORD` (cuenta `ingeniero` local), `E2E_ADMIN_USER`/`E2E_ADMIN_PASSWORD` (cuenta `admin` local), nunca en el repositorio. Telemetría de prueba: `python -m scripts.sembrar_telemetria_prueba --red <id>`. La suite se puede correr dos veces seguidas sobre la misma base (el CI lo hace). |
| Video de demostración | `npx playwright test --config playwright.video.config.ts` (guion en [`docs/marca/video-demo/`](docs/marca/video-demo/README.md)) |

## 7. Seguridad

- Acceso de 30 minutos y *refresh* rotativo en cookie httpOnly, revocables en Redis;
  límite de intentos de login por IP y por usuario (429 con `Retry-After`).
- `require_role` en todo endpoint no público; un test transversal recorre todas las rutas.
  Rutas públicas: `/health`, `/auth/login`, `/auditoria/verificar/{huella}` y
  `POST /visitas/enlace` (solo con un token vigente de un plan).
- Teselas, WebSocket de SCADA, `/docs` y `/openapi.json` exigen sesión (estos dos, rol `admin`).
- `bitacora_accesos`: inicios de sesión, aprobaciones, reglas editadas, órdenes de
  telecontrol y enlaces de visita (creados, reimpresos, usados, revocados).
- Errores en formato RFC 9457 sin trazas internas; `gitleaks` en pre-commit y CI.

## 8. Respaldos

`scripts/respaldo.sh` empaqueta la base, el almacén de objetos (modelos, dictámenes y
reportes, incluidos los objetos con bloqueo de retención) y un manifiesto de SHA-256,
cifrado con age, en disco o S3. `scripts/restore.sh` restaura y
verifica huellas, conteos y la verificación pública de cada dictamen;
`scripts/prueba_restauracion.sh` hace el simulacro en un entorno aparte. Procedimiento
completo en [`docs/operacion/GUIA_BACKUP_RESTORE.md`](docs/operacion/GUIA_BACKUP_RESTORE.md).

## 9. Normativa colombiana

- **Resolución 0330 de 2017 y Resolución 0799 de 2021 (MVCT, RAS):** las reglas se
  cotejaron contra el texto literal ([`docs/normativa/`](docs/normativa/)): presión mínima
  con tolerancias por área (art. 61), presión estática máxima (art. 62), diámetro mínimo
  (art. 63), dotación (art. 43), pérdidas (art. 44), K1 y K2 (art. 47), incendio con N
  hidrantes simultáneos según la población (art. 70), disposición y diámetro de hidrantes
  (arts. 71 y 72) y lavado a 1,8 m/s (art. 92A).
- **Tipo de fuente por regla:** solo una regla `normativa` puede rechazar un diseño; los
  `criterio_tecnico` y `criterio_operativo` generan advertencias u observaciones. Cada
  regla vive en la base de datos con su artículo y es editable; un cambio crea una versión
  nueva del conjunto de reglas, que queda "sin aval profesional" hasta que un ingeniero la
  avale.
- **Firma electrónica (Ley 527 de 1999, Decreto 2364 de 2012) y ejercicio profesional
  (Ley 842 de 2003):** el dictamen lo firma un ingeniero con matrícula COPNIA validada;
  interfaz preparada para firma digital PAdES con una entidad acreditada por ONAC
  ([ADR 0014](docs/adr/0014-firma-electronica-y-preparacion-pades.md)).
- **Reportes a la SSPD:** IANC y calidad del agua en el reporte semanal.
- **Datos personales (Ley 1581 de 2012), accesibilidad y regulación del sector:** fase F22.

## 10. Estructura del repositorio

```
src/
  api/          routers/ (HTTP), services/ (lógica), tasks/ (Celery), core/ (incl. la capa de datos única), schemas/
  core/         configuración de Celery, TareaRastreada, configuración general
  epanet/       importador y simulador WNTR
  scripts/      comandos de la imagen: init, migraciones, respaldo, comparación de esquemas
alembic/        revisiones del esquema (alembic/sql: SQL de la revisión base, congelado)
sql/legacy/     cadena SQL anterior a F9 (congelada; solo para estampar y comparar)
frontend/
  aquality-web/      plataforma (Next.js): src/app, src/features, src/hooks, e2e/
  aquality-landing/  landing heredada, en retiro (la web comercial nueva se hace desde cero)
epanet/         modelos .inp de las redes y ejemplos de auditoría
scripts/        respaldo, restauración, simulacro, humo, compatibilidad, utilidades de servidor
grafana/ martin/ caddy/   configuración de servicios
tests/          pytest (por fase)
docs/           arquitectura/, adr/, operacion/, piloto/, proximos-pasos/, horizonte/, marca/, archive/
.agents/        skills de agentes y reglas vigentes
```

## 11. Cómo contribuir internamente

1. Lea el plan maestro: cada fase va en su rama `fase/FNN-nombre` y entra a `main`
   solo por PR con el CI en verde, que fusiona el titular. Nunca se hace push directo a
   `main`.
2. Cumpla el estándar de la sección 1.5 del plan: capas (routers → services), tipos,
   ruff, sin `print()` ni `except` vacíos, errores RFC 9457, textos en español de
   Colombia, cada cambio con su test.
3. Commits en español (`tipo(ámbito): resumen`), sin identificadores de modelos de IA.
4. Toda migración del esquema es una revisión de Alembic con su test. `red_activa.inp` solo
   cambia por una aprobación humana registrada.
5. Antes de cerrar: pytest, lint, build, Vitest, E2E y el hash de `red_activa.inp`; si el
   cambio toca el despliegue, también el humo de producción.

## 12. Licencia

Software propietario y confidencial. Todos los derechos reservados a Aquality S.A.S. (en
constitución); ver [`LICENSE`](LICENSE). Los componentes de terceros y sus licencias están
en [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).


## 13. Estado del proyecto

**Hito M2:** la plataforma está en un estado presentable y funcional, verificada en el PC
del titular con la red de demostración de 4.981 nodos (actualización de una instalación
con datos, auditorías de proyectos acoplados, cierres, visitas de campo, login, E2E con
axe WCAG 2.2 AA) y con el CI en verde. Desde M2 todo el progreso entra a `main` por pull
request que fusiona el titular.

Lo que sigue, en este orden: una investigación de proyectos y tecnologías de código
abierto (F29) y el análisis que lleva Aquality de gemelo digital a plataforma de IA para
la gestión de acueductos (F30); después, la analítica con datos reales (pronóstico,
fugas, calibración por grupos), la calidad continua y el cumplimiento colombiano, el
paquete de instalación en servidores del operador y el despliegue en AWS y Azure. El plan,
las decisiones tomadas y el registro de cada fase están en
[`docs/proximos-pasos/PLAN_MAESTRO.md`](docs/proximos-pasos/PLAN_MAESTRO.md).
