<p align="center">
  <img src="docs/assets/aquality-logo.svg" alt="Aquality" width="96">
</p>

<h1 align="center">Aquality</h1>

<p align="center">
  Gemelo digital hidráulico para operadores de acueducto en Colombia.<br>
  Software propietario de Aquality S.A.S. (en constitución). Repositorio privado.
</p>

---

> **Primera versión del README (F10a).** Las capturas de pantalla finales y el video de
> demostración se agregan en F24, cuando el lenguaje visual esté terminado. La fuente de
> verdad del trabajo en curso es [`docs/proximos-pasos/PLAN_MAESTRO.md`](docs/proximos-pasos/PLAN_MAESTRO.md).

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

## 1. Qué es y para quién

Aquality mantiene un modelo hidráulico EPANET 2.2 **confiable y aprobado por una
persona** de cada red de acueducto, y lo usa para decisiones de operación con su nivel de
confianza a la vista: simulación horaria con alertas contra la norma, análisis de cierres
sobre la red completa, visitas de campo preparadas desde la oficina, calibración con
aprobación explícita y auditoría normativa de proyectos con dictamen verificable.

Está pensado para **operadores de servicios públicos (ESP) medianos y alcaldías** de
Colombia: ingenieros y operadores de oficina, gerencia y cuadrillas de campo. Roles:
`admin`, `gerencia`, `ingeniero` y `operador`.

Principios: el modelo solo cambia por una aprobación humana registrada; sin datos se
muestra "Sin datos", nunca un valor inventado; los umbrales normativos son datos
editables con su artículo, no constantes del código. Detalle del producto en
[`PRODUCT.md`](PRODUCT.md) y del diseño en [`DESIGN.md`](DESIGN.md).

## 2. Módulos

| Módulo | Ruta | Propósito |
|---|---|---|
| Resumen | `/overview` | Estado de la plataforma y de las redes. |
| Mapa | `/mapa` | Red con teselas vectoriales, presión y confianza N0–N3 por nodo, alertas de presión. |
| Análisis de cierre | `/watermain` | Válvulas de aislamiento en la topología real y simulación base y con el cierre (WNTR) de todos los nodos. |
| Escenarios | `/escenarios` | Modificaciones virtuales de la red y comparación de presiones. |
| Telecontrol | `/telecontrol` | Orden con simulación previa y rechazo por riesgo. Hoy es un registro de órdenes ("Orden registrada"), no una actuación física. |
| Visitas de campo | `/visitas`, `/visita` | Puntos sugeridos con su porqué, presión esperada y banda a la hora de la visita, hoja PDF con QR y enlace público de solo lectura. |
| Campo | `/campo` | Lecturas de manómetro y *data logger*; medido contra simulado. |
| Calibración | `/calibracion` | CSV de facturación, comparación con el modelo activo, aprobación con confirmación explícita y versiones del modelo. |
| Auditoría normativa | `/auditoria` | Diseños nuevos y ampliaciones, cinco escenarios, dictamen PDF con huella SHA-256 y verificación pública. |
| Balance y calidad | `/balance`, `/calidad` | IANC y calidad del agua. |
| Reportes regulatorios | `/reportes` | Reporte semanal en PDF bloqueado con SHA-256. |
| IA | `/stumpy`, `/nhits` | Anomalías y pronóstico **solo con telemetría real**; sin sensores dice "Sin datos de sensores". |
| Añadir red / accesos | `/anadir-red`, `/accesos` | Carga de modelos `.inp`; bitácora y desbloqueo de accesos (solo `admin`). |

## 3. Arquitectura

```mermaid
flowchart LR
    nav["Navegador"] --> caddy["Caddy<br/>TLS y rutas"]
    caddy -- "/" --> front["Frontend<br/>Next.js"]
    caddy -- "/api" --> api["API<br/>FastAPI"]
    caddy -- "/tiles (con sesión)" --> martin["Martin<br/>teselas MVT"]
    api --> pg[("PostgreSQL + PostGIS")]
    api --> redis[("Redis")]
    redis --> workers["Workers Celery<br/>simulación, auditoría,<br/>general, IA (opcional)"]
    workers --> pg
    martin --> pg
```

- **Backend:** FastAPI síncrono, SQLAlchemy Core con `text()`, Celery + Redis con colas
  separadas, WNTR con EPANET 2.2, ReportLab (PDF con SHA-256 y QR).
- **Base de datos:** PostgreSQL + PostGIS; esquema solo por Alembic.
- **Frontend:** Next.js + React, TanStack Query, Zustand, MapLibre GL.
- **Despliegue:** un solo `docker-compose.prod.yml` para servidores propios y nube.

Diagramas C4 completos en [`docs/arquitectura/`](docs/arquitectura/README.md) y
decisiones en [`docs/adr/`](docs/adr/README.md).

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
| E2E | `npx playwright test --trace off` con `E2E_USER` y `E2E_PASSWORD` de una cuenta `ingeniero` local (nunca en el repositorio) |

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

`scripts/respaldo.sh` empaqueta la base, los modelos, los dictámenes y los reportes con un
manifiesto de SHA-256, cifrado con age, en disco o S3. `scripts/restore.sh` restaura y
verifica huellas, conteos y la verificación pública de cada dictamen;
`scripts/prueba_restauracion.sh` hace el simulacro en un entorno aparte. Procedimiento
completo en [`docs/operacion/GUIA_BACKUP_RESTORE.md`](docs/operacion/GUIA_BACKUP_RESTORE.md).

## 9. Normativa colombiana

- **Resolución 0330 de 2017 (MVCT, RAS):** presiones mínimas por población (Art. 61) y
  máxima estática (Art. 62), caudal y presión de incendio, diámetros mínimos. Viven en la
  tabla `audit_rules`, editables desde "Reglas normativas" y con su artículo; algunas
  reglas operativas están marcadas como pendientes de revisión del ingeniero civil.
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
  aquality-landing/  página de presentación
epanet/         modelos .inp de las redes y ejemplos de auditoría
scripts/        respaldo, restauración, simulacro, humo, compatibilidad, utilidades de servidor
grafana/ martin/ caddy/   configuración de servicios
tests/          pytest (por fase)
docs/           arquitectura/, adr/, operacion/, piloto/, proximos-pasos/, horizonte/, archive/
.agents/        skills de agentes y reglas vigentes
```

## 11. Cómo contribuir internamente

1. Lea el plan maestro: cada fase va en su rama `fase/FNN-nombre`, que sale de la última
   fase hecha. No se trabaja sobre `main` y no se abren PR sin pedirlo.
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
