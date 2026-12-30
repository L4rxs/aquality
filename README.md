<p align="center">
  <img src="docs/assets/aquality-banner.png" alt="Aquality — Gemelo digital hidráulico" width="100%">
</p>

<p align="center">
  <b>Gemelo digital hidráulico para acueductos en Colombia.</b><br>
  Modelos EPANET confiables, auditoría normativa con firma profesional y decisiones de operación con su nivel de confianza a la vista.
</p>

<p align="center">
  <img alt="E2E" src="https://img.shields.io/badge/E2E-Playwright%20×2%20corridas-2ea44f">
  <img alt="Accesibilidad" src="https://img.shields.io/badge/axe-WCAG%202.2%20AA%20sin%20violaciones-2ea44f">
  <img alt="Pruebas" src="https://img.shields.io/badge/pytest-1.261%20pruebas-2ea44f">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.14-1E6FC4">
  <img alt="Next.js" src="https://img.shields.io/badge/Next.js-16-111111">
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-18%20%2B%20PostGIS%203.6-1E6FC4">
  <img alt="EPANET" src="https://img.shields.io/badge/EPANET-2.2%20(WNTR)-12A4EE">
  <a href="SECURITY.md"><img alt="Seguridad" src="https://img.shields.io/badge/seguridad-SECURITY.md-0b5cad"></a>
  <a href="LICENSE"><img alt="Licencia" src="https://img.shields.io/badge/licencia-propietaria-555555"></a>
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

| Capacidad | Qué resuelve en la operación |
|---|---|
| **Cualquier red, sin preparación** | Importa cualquier modelo EPANET `.inp` (codificaciones Latin-1 y Windows-1252, orígenes MAGNA-SIRGAS, coordenadas locales o sin coordenadas, todas las válvulas, PDD) con un informe previo antes de confirmar. Probado con un corpus de 28 redes públicas de hasta 12.523 nudos. |
| **El modelo solo cambia con una persona** | Cada red tiene un historial de versiones del modelo, inmutable, con hash, origen y aprobador. Las calibraciones se promueven de forma atómica y solo con aprobación explícita. |
| **Confianza a la vista** | Cada nodo muestra su nivel N0–N3 (de «solo modelo» a «medido en campo») y su banda de incertidumbre Monte Carlo. Sin datos se dice «Sin datos», nunca un valor inventado. |
| **Auditoría con la norma literal** | Diseños nuevos y ampliaciones se evalúan en cinco escenarios contra la Res. 0330 de 2017 y la 0799 de 2021, citando el artículo de cada hallazgo. |
| **Firma profesional verificable** | El dictamen lo firma un ingeniero con matrícula COPNIA validada, con reautenticación, huella SHA-256, QR de verificación pública e inmutabilidad (solo se anula y reemplaza, con bitácora). |
| **Cierres en segundos** | Encuentra las válvulas reales de aislamiento y simula el cierre sobre la red completa: en una red de 4.981 nodos, 7,9 s con la simulación base ya guardada y 20,8 s en frío ([medido en un PC de 8 GB](docs/verificaciones/2026-12-12-m2b/INFORME.md)), con la zona afectada dibujada en el mapa. |
| **De la oficina al campo** | La oficina prepara la visita (puntos sugeridos por incertidumbre, presión esperada a la hora de la visita, hoja PDF con QR y enlace de solo lectura para el celular) y las lecturas vuelven a subir la confianza del modelo. |
| **Listo para producción** | Docker Compose de producción, aislamiento multi-organización con PostgreSQL RLS, respaldos cifrados con `age` y restauración verificada, almacén de objetos con bloqueo de retención (SeaweedFS, AWS S3 o Azure Blob) y workers sin estado. |

## Índice

1. [Qué es, para quién y ciclo general](#1-qué-es-para-quién-y-ciclo-general)
2. [Recorrido funcional y módulos](#2-recorrido-funcional-y-módulos)
3. [Arquitectura](#3-arquitectura)
4. [Requisitos](#4-requisitos)
5. [Instalación y despliegue](#5-instalación-y-despliegue)
6. [Desarrollo local y pruebas](#6-desarrollo-local-y-pruebas)
7. [Seguridad](#7-seguridad)
8. [Respaldos](#8-respaldos)
9. [Normativa colombiana](#9-normativa-colombiana)
10. [Estructura del repositorio](#10-estructura-del-repositorio)
11. [Cómo contribuir internamente](#11-cómo-contribuir-internamente)
12. [Licencia y propiedad intelectual](#12-licencia-y-propiedad-intelectual)
13. [Estado del proyecto](#13-estado-del-proyecto)

---

## 1. Qué es, para quién y ciclo general

Aquality mantiene un modelo hidráulico EPANET 2.2 **confiable y aprobado por una persona** de cada red de acueducto, y lo usa para decisiones de operación con su nivel de confianza a la vista: simulación horaria con alertas contra la norma, análisis de cierres sobre la red completa, visitas de campo preparadas desde la oficina, calibración con aprobación explícita y auditoría normativa de proyectos con dictamen firmado y verificable.

### Ciclo operativo del gemelo digital

```mermaid
flowchart LR
    subgraph entradas["Entradas del operador"]
        inp["Modelo EPANET .inp"]
        fact["Facturación (CSV)"]
        sens["Sensores / SCADA"]
        proy["Diseño / ampliación .inp"]
    end

    subgraph nucleo["Gemelo digital Aquality"]
        ingesta["Ingesta con informe previo<br/>y confirmación humana"]
        sim["Simulación horaria WNTR<br/>+ Confianza N0–N3"]
        op["Operación diaria<br/>Mapa · Cierres · Telemetría"]
        campo["Visitas de campo<br/>PDF con QR + lecturas"]
        calib["Calibración candidata<br/>y promoción atómica"]
        audit["Auditoría normativa RAS<br/>5 escenarios + impacto"]
    end

    subgraph salidas["Salidas trazables"]
        ot["Borrador de orden<br/>y zona de cierre"]
        dict["Dictamen PDF firmado<br/>COPNIA · SHA-256 · QR"]
        rep["Reporte semanal SSPD<br/>IANC y calidad"]
    end

    inp --> ingesta --> sim
    sim --> op
    sens -. "solo lecturas reales" .-> op
    op --> ot
    op --> campo
    campo -- "sube confianza del modelo" --> sim
    fact --> calib
    calib -- "aprobación explícita" --> sim
    proy --> audit
    sim --> audit
    audit --> dict
    sim --> rep
```

### Para quién está diseñado

- **Operadores de servicios públicos (ESP) medianos y alcaldías:** ingeniería y operación de oficina, gerencia y cuadrillas de campo.
- **Consultores, proyectistas e interventores:** revisión de diseños de redes contra el RAS con dictámenes trazables y verificables.
- **Entidades del sector:** recepción y verificación pública de dictámenes firmados.

**Roles del sistema:** `admin`, `gerencia`, `ingeniero` y `operador`.

**Principios de diseño:** el modelo solo cambia por una aprobación humana registrada; sin datos se muestra «Sin datos», nunca un valor inventado; los umbrales normativos son datos editables con su artículo, no constantes del código; la responsabilidad técnica del dictamen es del ingeniero que lo firma. Detalle del producto en [`PRODUCT.md`](PRODUCT.md), del diseño en [`DESIGN.md`](DESIGN.md) y de la marca y el logo en [`docs/marca/GUIA_DE_MARCA.md`](docs/marca/GUIA_DE_MARCA.md).

---

## 2. Recorrido funcional y módulos

> **Nota sobre las capturas:** muestran la plataforma operando con una **red de demostración** sintética de Cereté (Córdoba), construida con información pública (SSPD, DANE, OSM); no corresponden a datos de un operador real. La telemetría visible es **de prueba** (`scripts/seed_test_telemetry.py`), rotulada explícitamente en la base; nunca se presenta una serie simulada como medición. Tema oscuro, mapa base de CARTO con datos de OpenStreetMap.

### Operación diaria y mapa hidráulico

#### Mapa interactivo (`/map`)
Visualiza la red mediante teselas vectoriales (MVT) versionadas por modelo, con presión y nivel de confianza **N0–N3** por nodo, sectores y alertas contra la norma (Res. 0330, art. 61). Cada alerta se comunica con forma y color (`■` alarma, `▲` advertencia), leyenda automática y línea de tiempo de 24 horas.

<p align="center">
  <img src="docs/assets/capturas/01-mapa.webp" alt="Mapa de la red de demostración de Cereté con miles de nodos marcados con un cuadrado rojo de alarma por presión bajo 15 m.c.a., panel de alarmas a la izquierda, leyenda y línea de tiempo de la simulación de 24 horas" width="100%"><br>
  <sub><b>Mapa hidráulico:</b> la red de demostración reproduce las presiones bajas que reporta la SSPD para el sistema (8–10 m.c.a.): por eso se destacan 4.096 de 4.975 nodos bajo el mínimo de 15 m.c.a.</sub>
</p>

#### Centro de operaciones (`/overview`) y lanzador de módulos (`Ctrl+K`)
El **Centro de operaciones** resume lo que requiere atención inmediata en la red seleccionada: alarmas activas, distribución de presiones, telemetría y confianza del modelo. Desde cualquier vista, la pastilla del módulo activo o el atajo `Ctrl+K` abre el **lanzador de módulos** agrupado por tarea (*Operación, Campo, Modelo, Gestión, Administración*), navegable por completo con teclado y respetuoso de la preferencia de movimiento reducido.

<table>
  <tr>
    <td width="50%"><img src="docs/assets/capturas/f24b/01-centro-operaciones.webp" alt="Centro de operaciones con alarmas, presión de la red y confianza del modelo"><br><sub><b>Centro de operaciones (<code>/overview</code>):</b> punto de partida del operador de turno con alarmas por forma y color, presión general y confianza del modelo.</sub></td>
    <td width="50%"><img src="docs/assets/capturas/06-lanzador-mapa.webp" alt="Lanzador de módulos abierto sobre el mapa, con los módulos agrupados en Operación, Campo, Modelo, Gestión y Administración"><br><sub><b>Lanzador de módulos (<code>Ctrl+K</code>):</b> cambio rápido entre módulos sin perder el contexto del mapa, con foco atrapado y navegación por teclado.</sub></td>
  </tr>
</table>

---

### Ingesta de modelos y análisis de cierres

#### Añadir red (`/add-network`)
Cualquier archivo EPANET `.inp` pasa por un **informe previo asíncrono** antes de entrar en producción: detecta codificación, unidades, sistema de coordenadas, elementos, diagnóstico topológico y corre una simulación de prueba. Informa con claridad qué se respeta del archivo y qué no se utiliza; nada se activa sin confirmación explícita de una persona.

#### Análisis de cierres (`/watermain`)
Dada una tubería, el motor localiza las **válvulas reales de aislamiento** en la topología de la red, simula el estado base y el cierre completo en WNTR en cuestión de segundos (sobre los 4.981 nodos de la red de demostración), dibuja el polígono de la zona afectada, enumera los nodos sin servicio o bajo el mínimo normativo y prepara el borrador de orden de trabajo.

<table>
  <tr>
    <td width="50%"><img src="docs/assets/capturas/02-anadir-red.webp" alt="Informe previo al añadir una red EPANET: archivo, elementos, diagnóstico topológico, lo que se respeta y lo que no, y el sistema de coordenadas detectado"><br><sub><b>Añadir red (<code>/anadir-red</code>):</b> informe previo con validación topológica, coordenadas y simulación de prueba antes de confirmar la carga.</sub></td>
    <td width="50%"><img src="docs/assets/capturas/03-cierre.webp" alt="Análisis del cierre de una tubería: válvulas reales que la aíslan, zona de cierre en el mapa y nodos sin servicio"><br><sub><b>Análisis de cierre (<code>/watermain</code>):</b> aislamiento real por válvulas, simulación completa de impactos y polígono de la zona afectada.</sub></td>
  </tr>
</table>

---

### Auditoría normativa RAS y firma profesional

#### Auditoría normativa (`/audits`) y Firma profesional (`/signatures`)
Los diseños nuevos y ampliaciones se acoplan a la red existente y se evalúan en cinco escenarios frente al texto literal de la **Res. 0330 de 2017** y la **Res. 0799 de 2021**, citando el artículo exacto de cada hallazgo y calculando el **impacto incremental sobre usuarios existentes** ([ADR 0017](docs/adr/0017-impacto-incremental-sobre-usuarios-existentes.md)). El dictamen PDF lo firma un ingeniero con matrícula **COPNIA** validada, previa reautenticación, quedando sellado con huella **SHA-256**, código QR de verificación pública e inmutabilidad por retención.

<table>
  <tr>
    <td width="50%"><img src="docs/assets/capturas/04-auditoria.webp" alt="Auditoría de un proyecto acoplado a la red existente con veredicto Con observaciones y la sección Impacto sobre usuarios existentes"><br><sub><b>Auditoría normativa (<code>/auditoria</code>):</b> evaluación de proyecto acoplado a la red existente con cita normativa e impacto sobre usuarios actuales.</sub></td>
    <td width="50%"><img src="docs/assets/capturas/f24b/06-firma.webp" alt="Firma profesional del ingeniero"><br><sub><b>Firma profesional (<code>/firma</code>):</b> perfil con matrícula COPNIA validada por administrador, firma de dictámenes/reportes, anulación con reemplazo y aval de reglas.</sub></td>
  </tr>
</table>

---

### Telemetría, campo y calibración controlada

#### Telemetría (`/telemetry`), Visitas de campo (`/visits`, `/field`) y Calibración (`/calibrations`)
- **Telemetría:** muestra cada sensor con su serie de 24 horas, tendencia, banda normal y estado textual (`■` fuera de banda o sin conexión). Si una red no tiene sensores activos, indica **«Sin datos de sensores»** y nunca dibuja datos simulados como si fueran lecturas reales.
- **Visitas de campo:** desde la oficina se seleccionan los puntos a medir con su justificación (incertidumbre del modelo, alertas, auditorías) y la presión esperada a la hora de la visita. La cuadrilla sale con una hoja PDF con QR y un enlace de solo lectura para celular; al volver, las lecturas registradas en `/field` elevan la confianza del modelo.
- **Calibración:** a partir del CSV de facturación del último periodo se construye un **modelo candidato separado** sin tocar el modelo activo. Solo una aprobación explícita lo promueve atómicamente, conservando cada versión anterior en un historial inmutable con su huella.

<p align="center">
  <img src="docs/assets/capturas/05-telemetria.webp" alt="Módulo de telemetría con seis tarjetas de sensores de presión, caudal y cloro residual, cada una con su serie de 24 horas y su banda normal" width="100%"><br>
  <sub><b>Telemetría (<code>/telemetria</code>):</b> sensores de presión, caudal y cloro residual con banda normal y estado explícito.</sub>
</p>

<table>
  <tr>
    <td width="50%"><img src="docs/assets/capturas/07-visitas.webp" alt="Plan de visita de campo con los puntos a medir, la presión esperada con su banda y por qué se mide cada uno"><br><sub><b>Visitas de campo (<code>/visitas</code>):</b> planeación desde oficina con banda de presión esperada, hoja PDF con QR y enlace público acotado por token.</sub></td>
    <td width="50%"><img src="docs/assets/capturas/08-calibracion.webp" alt="Calibración del modelo con la carga del CSV de facturación y el historial de versiones del modelo activo"><br><sub><b>Calibración (<code>/calibracion</code>):</b> candidato separado, comparación frente al modelo activo e historial inmutable de versiones aprobadas.</sub></td>
  </tr>
</table>

---

### Balance hídrico, calidad del agua y reportes regulatorios

El seguimiento gerencial y regulatorio integra el **balance hídrico** (el IANC dice «Sin datos» mientras no haya macromedición y facturación, porque el modelo no puede medir pérdidas), la simulación de **cloro residual y edad del agua** (diferenciada de muestras de laboratorio) y la generación de **reportes semanales en PDF firmados e inmutables** con huella SHA-256.

<table>
  <tr>
    <td width="33%"><img src="docs/assets/capturas/f24b/03-balance.webp" alt="Balance hídrico con IANC"><br><sub><b>Balance (<code>/balance</code>):</b> caudales del modelo e IPUF agregado. La captura es anterior: hoy el IANC dice «Sin datos» sin macromedición.</sub></td>
    <td width="33%"><img src="docs/assets/capturas/f24b/04-calidad.webp" alt="Calidad del agua por punto de muestreo"><br><sub><b>Calidad (<code>/calidad</code>):</b> cloro residual y edad del agua de la simulación de calidad (no son muestras de laboratorio).</sub></td>
    <td width="34%"><img src="docs/assets/capturas/f24b/05-reportes.webp" alt="Reportes regulatorios firmados"><br><sub><b>Reportes (<code>/reportes</code>):</b> PDF semanal firmado e inmutable con su huella SHA-256.</sub></td>
  </tr>
</table>

### Catálogo completo de módulos

| Módulo | Ruta | Propósito |
|---|---|---|
| Centro de operaciones | `/overview` | Resumen ejecutivo de la red: alarmas, presión, telemetría y confianza del modelo. |
| Lanzador de módulos | barra superior, `Ctrl+K` | Acceso rápido por teclado a todos los módulos agrupados por tarea. |
| Mapa | `/map` | Teselas vectoriales por versión del modelo, presión, confianza N0–N3, sectores y alertas. |
| Añadir red | `/add-network` | Ingesta de cualquier `.inp` con informe previo asíncrono antes de confirmar. |
| Análisis de cierre | `/watermain` | Válvulas reales de aislamiento, simulación base vs. cierre (WNTR) y zona afectada. |
| Contingencias | `/contingency` | Falla de bomba, captación, tanque o tubería: quién se queda sin agua y cuándo, reserva de los tanques, orden de restablecimiento propuesto y borrador del aviso. |
| Escenarios | `/scenarios` | Modificaciones virtuales de la red y comparación de presiones. |
| Telecontrol | `/remote-control` | Registro de órdenes con simulación previa y rechazo por riesgo (sin actuación física sobre OT/SCADA). |
| Telemetría | `/telemetry` | Series de 24 h por sensor, banda normal y estado; sin lecturas muestra «Sin datos de sensores». |
| Visitas de campo | `/visits`, `/visit` | Puntos sugeridos, banda de presión esperada, hoja PDF con QR y enlace público de solo lectura. |
| Campo | `/field` | Captura de lecturas de manómetro y *data logger*; medido contra simulado. |
| Calibración | `/calibrations` | CSV de facturación, modelo candidato, aprobación explícita e historial de versiones. |
| Auditoría normativa | `/audits` | Diseños nuevos y ampliaciones en cinco escenarios contra RAS, con dictamen PDF firmado y QR. |
| Firma profesional | `/signatures` | Perfil COPNIA validado, firma de dictámenes/reportes, anulación con reemplazo y aval de reglas. |
| Balance y calidad | `/water-balance`, `/quality` | Indicador IANC y simulación de cloro residual / edad del agua. |
| Reportes regulatorios | `/reports` | Reporte semanal en PDF, firmado e inmutable, con huella SHA-256. |
| IA (opcional) | `/stumpy`, `/nhits` | Anomalías y pronóstico **solo con telemetría real**; sin sensores muestra «Sin datos de sensores». |
| Accesos | `/access-logs` | Bitácora de auditoría y desbloqueo de accesos (solo `admin`). |

---

## 3. Arquitectura

Aquality se despliega con el mismo código en infraestructura propia del operador (*on-premises*) o en nube (AWS / Azure) mediante `docker-compose.prod.yml`.

### Topología de contenedores y servicios

```mermaid
flowchart TB
    nav["Navegador / Cuadrilla móvil"]

    subgraph perimetro["Perímetro TLS (únicos puertos públicos: 80 / 443)"]
        caddy["Caddy 2.11<br/>TLS automático · cabeceras seguras<br/>/api → API · /tiles → API · / → Frontend"]
    end

    subgraph app["Capa web y mapas (red interna)"]
        front["Frontend<br/>Next.js 16 + React 19<br/>MapLibre GL · TanStack Query"]
        api["API FastAPI (y teselas MVT)<br/>Python 3.14 · uvicorn<br/>SQLAlchemy Core + psycopg 3"]
    end

    subgraph async["Procesamiento asíncrono (sin estado)"]
        cola[("Valkey 9 / Redis 7.4<br/>Broker · sesiones · rate-limit")]
        beat["Celery Beat<br/>Simulación horaria y tareas programadas"]
        wsim["Workers Simulación y Cierres<br/>WNTR / EPANET 2.2"]
        waud["Worker Auditoría y Reportes<br/>Motor RAS · ReportLab PDF"]
        wgen["Worker General + IA opcional<br/>Ingesta · Calibración · perfil ml"]
    end

    subgraph datos["Persistencia y almacenamiento"]
        pg[("PostgreSQL 18 + PostGIS 3.6<br/>Alembic · Particionado mensual · RLS")]
        obj[("Almacén de objetos (ObjectStorage)<br/>SeaweedFS · AWS S3 · Azure Blob<br/>Retención WORM para PDFs firmados")]
    end

    nav --> caddy
    caddy -- "/" --> front
    caddy -- "/api, /health, /tiles" --> api

    api --> pg
    api --> cola
    api --> obj

    beat --> cola
    cola --> wsim & waud & wgen
    wsim & waud & wgen --> pg
    wsim & waud & wgen --> obj
```

### Pilares técnicos

- **Backend:** FastAPI síncrono con routers delgados (`src/api/routers/`) y lógica de dominio en servicios (`src/api/services/`), SQLAlchemy Core con consultas `text()` parametrizadas sobre `psycopg 3`, Celery con colas separadas por carga (`simulacion_interactiva`, `simulacion_batch`, `auditoria`, `general`, `ml`), WNTR con EPANET 2.2 y ReportLab (PDF con SHA-256 y QR).
- **Datos y almacenamiento:** PostgreSQL 18 + PostGIS 3.6 con esquema gestionado exclusivamente por Alembic, particionado mensual nativo para series de tiempo y aislamiento multi-organización mediante *Row-Level Security* (RLS). Modelos, dictámenes y reportes viven detrás de la interfaz `ObjectStorage`, con bloqueo de retención para documentos firmados.
- **Frontend:** Next.js 16 + React 19, TanStack Query, Zustand, MapLibre GL y ECharts.
- **Despliegue:** un único `docker-compose.prod.yml` para servidores propios y nube; el proveedor de almacenamiento se selecciona por configuración.

Diagramas C4 completos en [`docs/arquitectura/`](docs/arquitectura/README.md) y **18 decisiones de arquitectura (ADR)** en [`docs/adr/`](docs/adr/README.md).

---

## 4. Requisitos

- **Producción:** Linux x86-64 con Docker Engine y Docker Compose v2; 4 vCPU y 8 GB de RAM recomendados (el simulacro de restauración requiere unos 6 GB libres); un dominio con los puertos `80` y `443` abiertos para Let's Encrypt.
- **Desarrollo:** Python 3.14 (como las imágenes; dependencias exactas en `requirements-dev.lock`), Node.js 24 LTS, PostgreSQL 18 + PostGIS 3.6 y Valkey 9 o Redis 7.4 (versiones y motivos en el [ADR 0012](docs/adr/0012-versiones-de-la-plataforma.md)).

---

## 5. Instalación y despliegue

**Paso a paso, para quien no conoce el proyecto: [`docs/operacion/GUIA_INSTALACION.md`](docs/operacion/GUIA_INSTALACION.md).** En resumen:

```bash
git clone --branch <versión entregada> https://github.com/L4rxs/aquality.git /opt/aquality && cd /opt/aquality
scripts/generate_env.sh <dominio>        # crea el .env con claves propias
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml up -d
COMPOSE_PROJECT_NAME=aquality BASE_URL=https://<dominio> HUMO_USUARIO=admin HUMO_PASSWORD=<clave> scripts/humo_produccion.sh
```

- El servicio `init` aplica las migraciones (`alembic upgrade head`), crea el administrador inicial (`ADMIN_INICIAL_USUARIO`, `ADMIN_INICIAL_PASSWORD`) e importa y simula las redes de demostración; la API y los workers esperan a que termine correctamente.
- La plataforma no arranca con las claves de ejemplo de `.env.example`. Por defecto la base es `aquality` y su dueño `aquality_app`, que solo usan `postgres` y el `init`; la API y los workers entran con `aquality_app_login`.
- Perfil opcional de IA: `docker compose -f docker-compose.prod.yml --profile ml up -d` con `ML_HABILITADO=true`.
- **Instalaciones anteriores a E0i3** (tareas y colas en español): vaciar las colas antes de actualizar. Pasos y nombres nuevos en [`docs/operacion/GUIA_ACTUALIZACION.md`](docs/operacion/GUIA_ACTUALIZACION.md).
- **Instalaciones anteriores a E0i4** (API, teselas y páginas en español): base, API, Caddy y frontend se actualizan juntos, y los programas propios que llamen a la API deben usar las rutas nuevas. Misma guía, sección 6.
- **Instalaciones anteriores a E0b**: agregar `REDIS_PASSWORD` al `.env` **antes** de actualizar; sin ella `docker compose` se detiene con un mensaje y no toca nada. Misma guía, sección 8.
- **Instalaciones anteriores a E0c2**: agregar `APP_DB_PASSWORD` al `.env` **antes** de actualizar. Misma guía, sección 10.
- **Instalaciones anteriores a F10a** (base con el nombre antiguo): ejecutar `scripts/compat_nombres.sh --aplicar` antes de actualizar. Ver [`docs/operacion/GUIA_BACKUP_RESTORE.md`](docs/operacion/GUIA_BACKUP_RESTORE.md), sección 5.5.

Operación diaria e incidentes: [`docs/operacion/`](docs/operacion/).

---

## 6. Desarrollo local y pruebas

Entorno de referencia: PostgreSQL + PostGIS en el puerto `5433`, Valkey/Redis en `6379`, `PYTHONPATH=src:.`, `APP_ENV=test`.

```bash
pip install -r requirements.txt --extra-index-url https://download.pytorch.org/whl/cpu
pre-commit install
PYTHONPATH=src:. python -m scripts.migrations migrar          # esquema con Alembic
PYTHONPATH=src:. uvicorn api.main:app --port 8000               # API
PYTHONPATH=src:. celery -A core.celery_app worker \
  --queues=celery,default,simulation_batch,simulation_interactive,simulation,ml,audit
cd frontend/aquality-web && npm ci && npm run dev               # frontend en :3000
```

| Verificación | Comando |
|---|---|
| Backend completo | `APP_ENV=test PYTHONPATH=src:. pytest tests/` (el hash de `epanet/modelos/*/red_activa.inp` no debe cambiar) |
| Lint, formato y tipos | `ruff check .`, `ruff format --check .`, `mypy` (o `make lint-backend`) |
| Ganchos | `pre-commit run --all-files` |
| Frontend | `npm run lint`, `npm run build`, `npm run test` (Vitest) en `frontend/aquality-web` |
| E2E (flujos, axe WCAG 2.2 AA y regresión visual) | `e2e/contenedor.sh --trace off --retries 0` en `frontend/aquality-web` (corre en el contenedor oficial de Playwright 1.60). Variables locales: `E2E_USER`/`E2E_PASSWORD` (`ingeniero`), `E2E_ADMIN_USER`/`E2E_ADMIN_PASSWORD` (`admin`), nunca en el repositorio. Telemetría de prueba: `python -m scripts.seed_test_telemetry --red <id>`. |
| Video de demostración | `npx playwright test --config playwright.video.config.ts` (guion en [`docs/marca/video-demo/`](docs/marca/video-demo/README.md)) |

---

## 7. Seguridad

Aquality aplica un modelo de **defensa en profundidad con fronteras de confianza explícitas** y comportamiento *fail-closed* (fallar cerrado por defecto). La política completa —incluyendo definiciones del modelo de confianza, alcance de vulnerabilidades, lista de endurecimiento y proceso de divulgación coordinada— vive en **[`SECURITY.md`](SECURITY.md)**.

### Flujo de fronteras de confianza y aislamiento multi-organización

```mermaid
flowchart LR
    req["Solicitud HTTP / WS<br/>(Cookie httpOnly + JWT)"] --> caddy["Caddy TLS<br/>HSTS · sin Server"]
    caddy -- "/api/* y /tiles/*" --> api["FastAPI<br/>require_role + ContextVar RLS"]
    api --> pg["PostgreSQL RLS<br/>rol aquality_rls (fail-closed)<br/>set_config local por transacción"]
    api -- "cabeceras org/usuario" --> celery["Celery Worker<br/>TrackedTask restaura RLS"]
    celery --> pg
    api & celery --> obj["ObjectStorage<br/>prefijo org/{id}/ + WORM"]
```

### Controles por capa

| Capa | Control implementado |
|---|---|
| **Perímetro y red** | Solo Caddy expone los puertos `80`/`443` con TLS automático y cabeceras defensivas (`HSTS`, `X-Frame-Options`, `nosniff`, `Referrer-Policy`). PostgreSQL, Valkey/Redis (con contraseña), SeaweedFS y workers quedan aislados en la red interna. La API solo cree la IP del cliente que le informa Caddy. |
| **Identidad y sesiones** | Token de acceso de 30 minutos y *refresh token* rotativo en cookie `httpOnly`, revocables en Valkey/Redis. Límite de intentos de login por IP y por usuario (`429` con `Retry-After`). Usuarios de organizaciones inactivas reciben `401`. |
| **Autorización (RBAC)** | `require_role([...])` obligatorio en todo endpoint no público, verificado por una prueba transversal sobre todas las rutas. Rutas públicas estrictamente acotadas: `/health`, `/auth/login`, `/audits/verify/{fingerprint}`, `/auditoria/verificar/{huella}` (la dirección impresa en los códigos QR) y `POST /visits/link` (solo con token vigente). `/docs`, `/redoc`, `/openapi.json` y `/access-logs` exigen rol `admin`. |
| **Aislamiento multi-tenant (RLS)** | PostgreSQL *Row-Level Security* ([ADR 0016](docs/adr/0016-organizaciones-y-rls.md)) con rol `aquality_rls` (sin `BYPASSRLS`) y modo por defecto **`cerrado`**: si una ruta o tarea olvida fijar contexto, ve cero filas y no puede escribir. Propagación automática a Celery (`before_task_publish` / `TrackedTask`), teselas del mapa servidas por la API en ese mismo contexto ([ADR 0019](docs/adr/0019-teselas-por-la-api.md)) y prefijos `org/<id>/` en el almacén de objetos. |
| **Integridad documental y auditoría** | Dictámenes y reportes firmados por ingeniero con matrícula COPNIA validada, reautenticación, huella SHA-256, QR público y bloqueo de retención. Bitácora `access_logs` para inicios de sesión, aprobaciones, cambios de reglas, telecontrol y enlaces de visita. |
| **Seguridad OT/SCADA y código** | Sin escritura hacia infraestructura física OT/SCADA; `red_activa.inp` inmutable salvo aprobación humana; SQL exclusivamente parametrizado (`psycopg 3` + `text()`); respuestas de error en **RFC 9457** sin trazas internas; `gitleaks` activo en `pre-commit` y CI. |

### Reporte responsable

- **Canal privado:** [GitHub Security Advisories](https://github.com/L4rxs/aquality/security/advisories/new) (no abrir issues públicos).
- **Ventana de divulgación coordinada:** 90 días o hasta liberar corrección.
- **Alcance y endurecimiento de producción:** consultar [`SECURITY.md`](SECURITY.md).

---

## 8. Respaldos

`scripts/respaldo.sh` empaqueta la base de datos, el almacén de objetos (modelos, dictámenes y reportes, incluidos los objetos con bloqueo de retención) y un manifiesto SHA-256, cifrado con `age`, en disco o S3. `scripts/restore.sh` restaura y verifica huellas, conteos y la verificación pública de cada dictamen; `scripts/prueba_restauracion.sh` ejecuta el simulacro en un entorno aislado. Procedimiento completo en [`docs/operacion/GUIA_BACKUP_RESTORE.md`](docs/operacion/GUIA_BACKUP_RESTORE.md).

---

## 9. Normativa colombiana

- **Resolución 0330 de 2017 y Resolución 0799 de 2021 (MVCT, RAS):** reglas cotejadas contra el texto literal ([`docs/normativa/`](docs/normativa/)): presión mínima con tolerancias por área (art. 61), presión estática máxima (art. 62), diámetro mínimo (art. 63), dotación (art. 43), pérdidas (art. 44), K1 y K2 (art. 47), incendio con N hidrantes simultáneos según la población (art. 70), disposición y diámetro de hidrantes (arts. 71 y 72) y lavado a 1,8 m/s (art. 92A).
- **Tipo de fuente por regla:** solo una regla `normativa` puede rechazar un diseño; los `criterio_tecnico` y `criterio_operativo` generan advertencias u observaciones. Cada regla vive en la base de datos con su artículo y es editable; un cambio crea una versión nueva del conjunto de reglas, que queda «sin aval profesional» hasta que un ingeniero la avale.
- **Firma electrónica (Ley 527 de 1999, Decreto 2364 de 2012) y ejercicio profesional (Ley 842 de 2003):** el dictamen lo firma un ingeniero con matrícula COPNIA validada; interfaz preparada para firma digital PAdES con una entidad acreditada por ONAC ([ADR 0014](docs/adr/0014-firma-electronica-y-preparacion-pades.md)).
- **Reportes a la SSPD:** IANC y calidad del agua en el reporte semanal.
- **Datos personales (Ley 1581 de 2012), accesibilidad y regulación del sector:** cubiertos en el plan de cumplimiento colombiano.

---

## 10. Estructura del repositorio

```text
src/
  api/          routers/ (HTTP), services/ (lógica), tasks/ (Celery), core/ (BD, RLS, seguridad, RFC 9457), schemas/
  core/         configuración de Celery, TrackedTask, configuración general
  epanet/       importador y simulador WNTR
  scripts/      comandos de la imagen: init, migraciones, respaldo, comparación de esquemas
alembic/        revisiones del esquema (alembic/sql: SQL de la revisión base, congelado)
sql/legacy/     cadena SQL anterior a F9 (congelada; solo para estampar y comparar)
frontend/
  aquality-web/      plataforma (Next.js): src/app, src/features, src/hooks, e2e/
  aquality-landing/  página pública: solo dice lo que el producto hace hoy
epanet/         modelos .inp de las redes y ejemplos de auditoría
scripts/        respaldo, restauración, simulacro, humo, compatibilidad, utilidades de servidor
grafana/ caddy/   configuración de servicios
tests/          pytest (por fase y pruebas transversales de seguridad/RLS)
docs/           arquitectura/, adr/, operacion/, piloto/, proximos-pasos/, horizonte/, marca/, archive/
.agents/        skills de agentes y reglas vigentes
SECURITY.md     política de seguridad, modelo de confianza y divulgación coordinada
LICENSE         licencia de software propietario
```

---

## 11. Cómo contribuir internamente

1. Trabaje en una rama `HorizonF<n>` desde `Horizon`; entra a `Horizon` por PR y `Horizon` pasa a `main` por PR con el CI en verde, fusionado por el titular. Nunca se hace push directo a `main`.
2. Cumpla el estándar de arquitectura: routers delgados → servicios, tipado estricto, `ruff`, sin `print()` ni `except` vacíos, errores RFC 9457, textos en español de Colombia y pruebas automatizadas por cada cambio.
3. Commits en español (`tipo(ámbito): resumen`), sin identificadores de modelos de IA.
4. Toda migración del esquema es una revisión de Alembic con `downgrade()` real y su prueba. `red_activa.inp` solo cambia por una aprobación humana registrada.
5. Instale los ganchos una vez (`pre-commit install`). `scripts/guardrails.py` detiene errores que ya ocurrieron: red supuesta, dato inventado, nombres nuevos en español.
6. Antes de cerrar: `pytest`, `ruff`, `mypy`, build y Vitest de frontend, E2E y verificación del hash de `red_activa.inp`; si el cambio toca despliegue, también el humo de producción.

---

## 12. Licencia y propiedad intelectual

**Software propietario y confidencial — Todos los derechos reservados.**  
Copyright © 2026 **Aquality S.A.S. (en constitución)**.

Aquality está protegido por derecho de autor como programa de ordenador conforme a la **Ley 23 de 1982**, la **Decisión Andina 351 de 1993** y las normas aplicables en la República de Colombia. El acceso a este repositorio no concede ninguna licencia implícita ni autorización de uso fuera de un contrato escrito con el Titular.

| Aspecto | Condición |
|---|---|
| **Uso comercial o despliegue** | Permitido **únicamente** bajo contrato de licencia escrito y firmado con el Titular (alcance de redes, instalaciones, modalidad y vigencia). |
| **Acceso de colaboradores** | Empleados, contratistas o asesores autorizados solo pueden usar el código para el encargo asignado y bajo obligación de confidencialidad. |
| **Copia, modificación o distribución** | **Prohibidas** sin autorización previa y escrita (incluye obras derivadas, reventa, arrendamiento, sublicenciamiento o provisión como servicio alojado). |
| **Ingeniería inversa y avisos** | **Prohibidos** la descompilación/ingeniería inversa (salvo excepciones legales irrenunciables) y el retiro o alteración de avisos de propiedad. |
| **Responsabilidad técnica** | Las simulaciones, auditorías, calibraciones y reportes son herramientas de apoyo a la decisión; no sustituyen el criterio ni la responsabilidad del profesional con matrícula COPNIA. |
| **Componentes de terceros** | Los paquetes de código abierto utilizados conservan sus propias licencias, detalladas en [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). |

Consulta los términos completos, limitaciones de responsabilidad y jurisdicción en **[`LICENSE`](LICENSE)**.

---

## 13. Estado del proyecto

**Hito M2 completado:** la plataforma está en estado funcional y verificada con la red de demostración de 4.981 nodos (actualización sobre instalación con datos, auditorías de proyectos acoplados, cierres, visitas de campo, aislamiento RLS, autenticación, y E2E con axe WCAG 2.2 AA). Después de M2 se corrigieron los hallazgos de la [auditoría del 14-dic-2026](docs/auditorias/README.md) (fase S0). Todavía no hay un operador piloto: ninguna cifra de este documento proviene de una red en operación. El estado y el orden de lo que sigue están en el [plan maestro](docs/proximos-pasos/PLAN_MAESTRO.md). Desde M2 todo el progreso entra a `main` mediante pull request revisado y fusionado por el titular.
