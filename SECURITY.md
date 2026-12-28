# Política de Seguridad de Aquality

Este documento describe el modelo de confianza de Aquality, identifica las fronteras de seguridad que el proyecto considera estructurales (*load-bearing*), define el alcance para el reporte de vulnerabilidades y establece la lista de endurecimiento para despliegues en producción.

---

## 1. Reporte de vulnerabilidades

Si descubres una vulnerabilidad de seguridad en Aquality, repórtala de forma **privada** a través de [GitHub Security Advisories](https://github.com/L4rxs/aquality/security/advisories/new). **No abras issues públicos** ni divulgues detalles técnicos antes de coordinar una corrección.

> Aquality no opera actualmente un programa público de recompensas (*bug bounty*).

Un reporte útil incluye:

- Una descripción concisa del problema y su severidad estimada.
- El componente afectado, con ruta de archivo y rango de líneas cuando aplique (por ejemplo, `src/api/core/rls.py:55-90`).
- Detalles del entorno (commit SHA o versión desplegada, sistema operativo, Python/Node, modo de despliegue).
- Pasos claros y reproducibles contra `main` o la última versión estable.
- Qué **frontera de confianza de la sección §2** se cruza y cuál es el impacto concreto.

Lee las secciones §2 y §3 antes de enviar un reporte. Las propuestas de endurecimiento, mejoras defensivas o hallazgos fuera de alcance (§3.2) son bienvenidos como issues o pull requests regulares, pero no se tramitan por el canal privado de seguridad.

---

## 2. Modelo de confianza

Aquality es una plataforma multi-organización (*multi-tenant*) de gemelo digital hidráulico y auditoría normativa para acueductos, diseñada para operar con el mismo código tanto en infraestructura propia del operador (*on-premises*) como en nube (AWS o Azure). Su postura de seguridad se organiza en capas; las siguientes definiciones y fronteras determinan qué se considera una vulnerabilidad crítica.

### 2.1 Definiciones

- **Organización (*tenant*):** entidad cliente (empresa de servicios públicos, alcaldía o consultora) aislada mediante `organizacion_id`. Cada red (`red_id`) pertenece a una única organización.
- **Proceso de aplicación:** la API síncrona (FastAPI/uvicorn) y los workers asíncronos (Celery) que ejecutan consultas, simulaciones WNTR/EPANET 2.2, auditorías normativas y generación de PDFs.
- **Capa de datos con RLS:** PostgreSQL 18 + PostGIS 3.6 ejecutando políticas de *Row-Level Security* bajo el rol `aquality_rls` (sin `BYPASSRLS`).
- **Superficie de entrada:** todo canal por el cual ingresan datos a la plataforma: peticiones HTTP/WebSocket, archivos EPANET `.inp`, archivos CSV de facturación, lecturas de campo, telemetría de sensores y tokens de enlaces públicos.
- **Postura declarada:** garantías explícitas documentadas en la plataforma sobre lo que Aquality hace y no hace — por ejemplo: *«el modelo hidráulico activo solo cambia por aprobación humana registrada»*, *«Telecontrol registra órdenes pero nunca actúa físicamente sobre infraestructura OT/SCADA»* y *«sin datos se muestra "Sin datos", nunca valores fabricados»*.

### 2.2 Fronteras de seguridad estructurales

Las siguientes fronteras son de cumplimiento obligatorio. Cualquier camino del código que permita evadirlas constituye una vulnerabilidad en alcance (§3.1).

#### A. Aislamiento multi-organización en base de datos (PostgreSQL RLS — *fail-closed*)

El aislamiento entre organizaciones y redes no depende de recordar filtros `WHERE` en cada consulta: se aplica en PostgreSQL mediante *Row-Level Security* ([ADR 0016](docs/adr/0016-organizaciones-y-rls.md)).

- Cada transacción fija su contexto con `set_config(..., true)` (local a la transacción; nunca se filtra a otra petición que reutilice la conexión del *pool*).
- El modo por defecto de la API y de los workers es **`cerrado`** (`role = aquality_rls` sin organización): cualquier ruta o tarea que olvide establecer contexto recibe cero filas y no puede escribir.
- Las tareas asíncronas en Celery propagan el contexto mediante cabeceras (`before_task_publish` → `TrackedTask`), y las consultas de estado en `/tareas/{id}` verifican visibilidad antes de leer resultados en Valkey/Redis.
- Las particiones mensuales de series de tiempo no se consultan directamente y las vistas operan con `security_invoker`.
- Las seis vistas materializadas de reportes (`mv_*`) no pueden aplicar RLS: el rol `aquality_rls` no tiene permiso sobre ellas y la API no las lee.
- El almacén de objetos (`ObjectStorage`: SeaweedFS, AWS S3 o Azure Blob) segrega los archivos bajo prefijos `org/<id>/` y verifica pertenencia antes de entregar cualquier documento, respondiendo «no existe» a organizaciones ajenas.
- Una prueba transversal en CI falla si se crea una tabla con `red_id` u `organizacion_id` sin política RLS.

#### B. Perímetro de red y proxy inverso (Caddy)

- En producción (`docker-compose.prod.yml`), **solo Caddy expone los puertos 80 y 443** con TLS automático (Let's Encrypt) y cabeceras defensivas (`Strict-Transport-Security`, `X-Frame-Options: SAMEORIGIN`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, eliminación de cabecera `Server`).
- PostgreSQL, Valkey/Redis, SeaweedFS y los workers permanecen exclusivamente en la red interna de contenedores (sin exposición directa al exterior). Valkey exige además contraseña (`REDIS_PASSWORD`).
- Las teselas del mapa (`/tiles/*`) las sirve la API con la sesión del usuario ([ADR 0019](docs/adr/0019-teselas-por-la-api.md)): comprueba que la red u organización pedida sea suya y, aparte, la consulta corre con la RLS de su organización; si fallara la primera comprobación, la tesela saldría vacía.
- La API solo acepta la IP del cliente que le informa Caddy (`FORWARDED_ALLOW_IPS`): un `X-Forwarded-For` escrito por el cliente no cambia la registrada en `access_logs`.

#### C. Identidad, sesiones y control de acceso por rol (RBAC)

- Autenticación con token de acceso de corta duración (30 minutos) y *refresh token* rotativo en cookie `httpOnly`, ambos revocables en Valkey/Redis.
- Protección contra fuerza bruta mediante límite de intentos de inicio de sesión por IP y por usuario (`429 Too Many Requests` con `Retry-After`).
- Control de acceso obligatorio con `require_role([...])` sobre los cuatro roles válidos (`admin`, `gerencia`, `ingeniero`, `operador`) en **todo endpoint no público**, validado por una prueba transversal que recorre todas las rutas registradas.
- **Claves para otros sistemas (cuentas de servicio, `aqs_…`).** Cada una pertenece a una organización y la RLS la limita a ella. Hoy solo sirven para enviar telemetría; en cualquier otra ruta protegida reciben `401`.
  - La clave se muestra una vez. La base guarda su SHA-256 y los primeros 12 caracteres, para distinguirla en la lista.
  - Solo un `admin` las crea, las ve o las revoca. Crear y revocar piden la contraseña, y las tres acciones quedan en `access_logs`. La revocación lleva motivo y no se deshace; la fila no se borra.
  - Veinte claves rechazadas desde una misma IP en 15 minutos la bloquean durante ese tiempo (`429`).
- Los usuarios de una organización inactiva reciben `401 Unauthorized`, también al renovar la sesión.
- Cada `admin` ve y levanta solo los bloqueos de acceso de las cuentas de su organización. Los bloqueos por IP solo se gestionan si la instalación tiene una única organización.
- El WebSocket de telecontrol comprueba sesión, rol y red al abrir y en cada envío: si el usuario pierde el acceso, la conexión se cierra.
- Documentación interactiva (`/docs`, `/redoc`, `/openapi.json`) y endpoints administrativos (`/access-logs`) restringidos estrictamente al rol `admin`.

#### D. Integridad documental y trazabilidad profesional

- Los dictámenes de auditoría normativa y los reportes regulatorios se firman electrónicamente por un ingeniero con matrícula COPNIA validada, exigiendo reautenticación.
- Cada documento emitido conserva huella criptográfica **SHA-256**, código QR de verificación pública y bloqueo de retención (inmutabilidad) en el almacén de objetos.
- Un documento firmado nunca se sobreescribe: solo puede anularse y reemplazarse dejando registro permanente en la bitácora.
- Los eventos críticos (inicios de sesión, aprobaciones de modelos, cambios de reglas normativas, órdenes de telecontrol y ciclo de vida de enlaces de visita) se registran en `bitacora_accesos`.

#### E. Frontera física OT / SCADA y control humano del modelo

- **Sin escritura hacia infraestructura OT/SCADA:** Aquality es una plataforma de análisis, simulación y soporte a la decisión. El módulo de telecontrol registra y simula órdenes, pero **no ejecuta actuaciones físicas** sobre válvulas, bombas ni PLC/SCADA.
- **Inmutabilidad del modelo activo:** `red_activa.inp` solo se reemplaza mediante promoción atómica con aprobación humana explícita y registrada en el historial de versiones.
- **Consultas SQL parametrizadas:** todo acceso a base de datos utiliza SQLAlchemy Core síncrono con `psycopg 3` y consultas `text()` parametrizadas; nunca se interpolan datos de usuario en SQL.

### 2.3 Reglas uniformes de superficies de entrada

1. **Autorización obligatoria en toda superficie que cruza frontera.** Solo son públicas las rutas explícitamente declaradas: `/health`, `/auth/login`, `/audits/verify/{fingerprint}` y `/auditoria/verificar/{huella}` (verificación de autenticidad por huella; la segunda es la dirección impresa en los códigos QR) y `POST /visits/link` (exclusivamente con un token vigente de un plan de visita).
2. **Fallar cerrado por defecto.** Tanto RLS (`CERRADO`) como la autorización de cada petición y las validaciones de archivos `.inp`/CSV rechazan cualquier entrada sin contexto o fuera de contrato.
3. **Los identificadores no sustituyen la autorización.** Conocer el UUID/ID de una tarea de Celery, un dictamen, una red o una visita no otorga acceso si no pasa las políticas de organización y rol.
4. **Separación entre operación de infraestructura y clientes.** Las herramientas de observabilidad del servidor, como Grafana, son para quien opera la instalación y no deben exponerse a clientes finales: ven los datos de **todas** las organizaciones. Todas las fuentes de Grafana entran con el rol `grafana_bi` y su propia contraseña: solo lee las vistas de reportes y unas pocas columnas de cuatro tablas, no puede escribir, no ve usuarios ni claves, y cada consulta se corta a los 5 segundos.
5. **Errores sin fuga interna.** Toda respuesta de error de la API sigue **RFC 9457** (`application/problem+json`) sin exponer trazas de pila, consultas SQL ni detalles internos del servidor.

---

## 3. Alcance

### 3.1 En alcance

- **Evasión de aislamiento multi-tenant:** cualquier lectura o escritura entre organizaciones o hacia redes fuera de la lista asignada al usuario (`usuarios_redes`), a través de la API, Celery, las teselas o el almacén de objetos.
- **Omisión de autenticación o autorización:** acceso a endpoints protegidos, teselas MVT, WebSocket de SCADA o documentación de administración sin sesión válida o sin el rol requerido.
- **Exfiltración de credenciales o secretos:** fuga de `SECRET_KEY`, contraseñas, tokens de sesión o credenciales de almacenamiento mediante logs, respuestas de error o cachés.
- **Compromiso de integridad documental:** alteración de un dictamen o reporte firmado sin invalidar su huella SHA-256, suplantación de firma profesional o evasión del historial de versiones del modelo.
- **Inyección o ejecución arbitraria:** inyección SQL, ejecución de código al procesar archivos `.inp` o CSV de facturación, *path traversal* o XSS almacenado/reflejado en el frontend.
- **Violación de posturas declaradas (§2.1):** código que contradiga las garantías documentadas de seguridad o aislamiento.

### 3.2 Fuera de alcance

«Fuera de alcance» significa que no se tramita como vulnerabilidad con aviso de seguridad bajo esta política, aunque las mejoras siguen siendo bienvenidas mediante issues o pull requests regulares:

- **Configuraciones inseguras de despliegue:** ejecutar el entorno de desarrollo en producción, usar contraseñas débiles o de ejemplo (`.env.example`), o exponer PostgreSQL, Valkey/Redis o Grafana directamente a internet sin Caddy, firewall ni VPN.
- **Errores de modelado hidráulico del usuario:** resultados hidráulicos inesperados provocados por un archivo `.inp` mal configurado que no impliquen impacto de seguridad ni corrupción del servidor.
- **Denegación de servicio volumétrica (DDoS)** a nivel de red sin un defecto específico de amplificación en la aplicación.
- **Ataques que requieran acceso previo de administrador del host** o acceso físico/root al servidor donde corre Docker.
- **Ingeniería social o phishing** contra operadores o ingenieros.

---

## 4. Endurecimiento de despliegue

Recomendaciones obligatorias antes de poner Aquality en producción:

- **Secretos robustos:** generar `SECRET_KEY` con `openssl rand -hex 32` y utilizar contraseñas únicas de alta entropía para `POSTGRES_PASSWORD`, `APP_DB_PASSWORD`, `REDIS_PASSWORD`, `GRAFANA_BI_PASSWORD`, `ADMIN_INICIAL_PASSWORD` y `GRAFANA_ADMIN_PASSWORD`. Nunca incluir `.env` ni credenciales en el repositorio (`gitleaks` se ejecuta en `pre-commit` y CI).
- **Superficie mínima de red:** **nunca** publicar los puertos de PostgreSQL, Valkey ni la API. Mantener únicamente los puertos `80` y `443` de Caddy expuestos al exterior; restringir los subdominios administrativos (`caddy/admin/*.caddy`, Grafana, Uptime Kuma) mediante `BasicAuth`, lista de IPs o VPN.
- **Respaldos cifrados y verificados:** programar `scripts/respaldo.sh` (cifrado con `age` y manifiesto SHA-256) y validar periódicamente la recuperación con `scripts/prueba_restauracion.sh` (ver [`docs/operacion/GUIA_BACKUP_RESTORE.md`](docs/operacion/GUIA_BACKUP_RESTORE.md)).
- **Almacenamiento con retención:** habilitar bloqueo de retención (WORM / Object Lock) en SeaweedFS, AWS S3 o Azure Blob para los dictámenes y reportes firmados.
- **Verificación tras despliegue:** ejecutar `scripts/humo_produccion.sh` tras cada actualización y revisar periódicamente `bitacora_accesos` desde `/access-logs`.
- **Control de cambios del modelo:** validar que el hash de `epanet/modelos/*/red_activa.inp` nunca cambie fuera del flujo oficial de aprobación.

---

## 5. Divulgación coordinada

- **Ventana de divulgación coordinada:** 90 días desde la confirmación del reporte, o hasta la publicación de la corrección, lo que ocurra primero.
- **Canal oficial:** hilo privado en [GitHub Security Advisories](https://github.com/L4rxs/aquality/security/advisories/new).
- **Reconocimiento:** los investigadores que reporten vulnerabilidades válidas de forma responsable serán acreditados en las notas de versión, salvo que soliciten anonimato.
