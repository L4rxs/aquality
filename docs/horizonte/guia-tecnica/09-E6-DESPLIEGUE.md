# 09 · E6. Empaquetado y despliegue

| Campo | Valor |
|---|---|
| ID del documento | `G-E6` (09-E6-DESPLIEGUE) |
| Versión | 0.1 |
| Fecha | 2026-12-12 |
| Base | `f9e802d` |
| Estado | borrador para revisión |

**Para qué sirve.** Dice cómo construir la etapa E6 del roadmap (`R-ETA-06`): el paquete para servidores del operador sin Internet (F20), el despliegue en nube pública como fase final (F21) y la calidad continua (F23).

**Qué se usa de otros documentos:**
- `10-TRANSVERSAL.md` (parte 6): el diseño técnico de despliegue (`G-DES-…`) y de integración continua (`G-CI-…`), con sus spikes. Aquí se cita y no se repite.
- `10-TRANSVERSAL.md` (parte 2): el servidor de modelo local (`G-MOD-…`) y el egreso con `NUB` (`G-NUB-06`).
- `10-TRANSVERSAL.md` (parte 3): el banco de evaluación (`G-EVA-…`).
- `03-E0-PUESTA-EN-PILOTO.md`: los cambios de Compose y CI de E0 (`G-E0-10`), que E6 da por hechos.
- `06-E3-ASISTENTE-LOCAL.md`: perfiles `asistente` y `modelo` (`G-E3-10`).

**Cómo leer las citas:** igual que en `10-TRANSVERSAL.md` (parte 6). La evidencia está en `evidencia/des-ci/`.

---

## G-E6-01 · Objetivo y `R-ETA` que cumple

Instalar Aquality, con el modelo local, en servidores del operador o en la nube [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:874. Salidas [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:877:

| Salida | Qué entrega E6 | Diseño |
|---|---|---|
| **F20** paquete para servidores del operador, sin Internet | Paquete con imágenes fijadas por digest, `SHA256SUMS`, override de Compose generado, TLS sin ACME, instalación, actualización y reversión sin red; paquete de modelo aparte | `G-DES-03`–`G-DES-13`, `G-DES-15` |
| **F21** nube pública, fase final | La misma VM y el mismo Compose (ADR 0006), Let's Encrypt, respaldos a S3 con Object Lock, modelo en una VM privada sin egreso | `G-DES-16` |
| **F23** calidad continua | CI con trabajos livianos siempre y pesados con PR listo, push a `main`, `workflow_dispatch` o `ci-completo`; acciones por SHA; gitleaks con regla contra identificadores de modelos; banco EVA; verificación local mientras Actions no corra | `G-CI-01`–`G-CI-11` |

Principios que la etapa hace cumplir: `R-PRI-04` (sin Internet en operación) y `R-PRI-06` (sin secretos ni identificadores de modelos en el repositorio ni en el paquete) [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:42, :44. `R-PRI-01`..`R-PRI-03` y `R-PRI-05` [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:39-43 no cambian con E6; el paquete no altera el comportamiento del producto, y las cifras que se publiquen sobre el paquete son solo las medidas (`R-PRI-05`).

**Criterios de `R-ETA-06`** [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:879: 1) instalación y actualización en una VM limpia sin Internet, con servidor de modelo, conservando los datos; 2) humo, E2E y una restauración; 3) el banco EVA en la VM; 4) ningún archivo del paquete con secretos ni identificadores de modelos. `G-E6-14` los convierte en comandos.

## G-E6-02 · Prerrequisitos y compuertas

| Condición | Por qué | Fuente |
|---|---|---|
| **E3 terminada** | El paquete incluye el servidor de modelo y el banco corre en la VM | [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:875, :892 |
| **`R-DEC-05`** decidida (servidor del operador o nube) | Decide si F20 basta para el piloto o si F21 se adelanta. **No se decide aquí:** `G-DES-15` y `G-DES-16` dan las dos rutas | [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:107, :904 |
| **`R-DEC-03`** decidida (hardware del modelo) | Cambia el paquete de modelo (CPU o GPU, mismo servidor o equipo aparte) | `G-DES-08`, `G-MOD-09` |
| `R-COMP-01` pasada | E6 instala funciones de E1 en adelante en el piloto; sin la compuerta no se activan | [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:799-808 |
| E0 integrada, en particular `G-E0-10` | E6 parte del Compose y del CI que deja E0 (sin puertos de Martin; con la opción B, sin Martin) | `G-E0-10` |
| **Actions disponible** o el procedimiento local de `G-CI-09` aceptado por el usuario | Hoy Actions no corre por facturación o límite de gasto (dato del coordinador, `[NO VERIFICADO]` desde aquí) | `G-CI-01` |
| Pesos de un modelo con licencia verificada en su ficha (`R-CAT-09`) | Entrada de E6 | [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:876; `G-MOD-06` |
| Una VM Linux limpia sin ruta a Internet | Criterios 1–3 | `G-DES-19` |

Decisiones del usuario que E6 necesita y no toma: mapa base sin Internet (`G-DES-14`), Grafana y Uptime Kuma dentro o fuera del paquete, redistribución de la imagen de Ollama con bibliotecas NVIDIA (`G-DES-18`), opción A o B de TLS con el operador (`G-DES-07`).

## G-E6-03 · Diseño

### Componentes

```text
Máquina de empaquetado (con Internet; CI o equipo de Aquality)
  docker compose … build  ──►  ids de imagen  ──►  docker-compose.paquete.yml (digests, pull_policy: never)
  docker save | gzip -1   ──►  imagenes/*.tar.gz + imagenes.lst + SHA256SUMS
  gitleaks dir (texto del paquete) + gitleaks dir (/app exportado de cada imagen propia)
            │  medio físico o transferencia del operador; huella de SHA256SUMS por otro canal
            ▼
Servidor del operador (sin Internet)                        Paquete de modelo (aparte)
  sha256sum -c → docker load → id == imagenes.lst           imagen del servidor de modelo + pesos
  COMPOSE_FILE=prod:paquete  → up -d --pull never           con nombre genérico + LICENSE + SHA256SUMS
  init migra · Caddy con CA interna o certificado del operador
  respaldo.sh a NAS (+ PKI de Caddy) · humo · simulacro
```

### Conexión con el código actual

- **Compose de producción como referencia única** de los dos modos (ADR 0006) [AQUALITY] docs/adr/0006-dos-modos-de-despliegue.md:6-13. E6 no lo bifurca: el override `docker-compose.paquete.yml` se genera en el empaquetado y solo fija `image` por digest y `pull_policy: never` en los servicios con imagen propia [EJECUTADO](evidencia/des-ci/23_override_digests.out.txt) (`G-DES-04`). Las imágenes propias hoy no van por digest [AQUALITY] docker-compose.prod.yml:32, :369, :463.
- **`COMPOSE_FILE` con dos archivos** separados por `:`, que ya aceptan los scripts de respaldo [AQUALITY] docs/operacion/GUIA_BACKUP_RESTORE.md:116.
- **Migraciones por el `init`** en cada arranque [AQUALITY] docker-compose.prod.yml:223-226; E6 no añade migraciones.
- **Caddy**: dos `import` en el `Caddyfile` (`global/*.caddy` y `tls/*.caddy`), con el mismo patrón que ya usa `import admin/*.caddy` [AQUALITY] Caddyfile:73; `G-DES-07` [EJECUTADO](evidencia/des-ci/03_caddy_tls_sin_red.out.txt).
- **Respaldo y restauración**: `scripts/respaldo.sh`, `scripts/restore.sh`, `scripts/prueba_restauracion.sh` sin cambiar su mecanismo; se añade la PKI de Caddy (`G-DES-12`) [EJECUTADO](evidencia/des-ci/21_respaldo_ca_interna.out.txt).
- **Humo**: `make humo` → `scripts/humo_produccion.sh` [AQUALITY] Makefile:50-51.
- **CI**: `.github/workflows/ci.yml` con los cambios de `G-CI-03`–`G-CI-07`, validados con actionlint y act [EJECUTADO](evidencia/des-ci/08_actionlint.out.txt), [EJECUTADO](evidencia/des-ci/09_logica_disparo.out.txt).
- **Servidor de modelo**: el servicio `modelo` del perfil `modelo` de `G-MOD`/`G-E3-10`, en red `internal: true`; su imagen va en el paquete de modelo (`G-DES-08`).

### Decisiones de diseño (y por qué)

| Decisión | Alternativa descartada | Razón |
|---|---|---|
| Imágenes guardadas con `docker save` y cargadas con `docker load` | Registro privado en el servidor del operador | Menos piezas que operar sin Internet; comprobado de punta a punta en un daemon sin red [EJECUTADO](evidencia/des-ci/02_cargar_sin_red.out.txt), [EJECUTADO](evidencia/des-ci/16_imagen_propia_por_digest.out.txt) |
| Override generado con digests | Editar `docker-compose.prod.yml` en cada versión | Un solo compose versionado (ADR 0006); el override no se versiona |
| Paquete de modelo aparte | Un único paquete | La imagen de Ollama pesa unos 3,2 GiB guardada [EJECUTADO](evidencia/des-ci/14_imagen_servidor_modelo.out.txt) más los pesos; cambia a otro ritmo; el identificador del modelo queda solo en el `.env` (`R-PRI-06`) |
| Gitleaks sobre `/app` de las imágenes exportadas | Gitleaks sobre el `docker save` | El `docker save` no se escanea por dentro (control positivo no detectado) [EJECUTADO](evidencia/des-ci/24_gitleaks_contenido_imagenes.out.txt) |
| Reversión por respaldo si hubo migraciones | `alembic downgrade` | No deshace los datos de la versión nueva; `restore.sh` ya verifica y rechaza respaldos más nuevos que el código (`G-DES-11`) |

## G-E6-04 · Archivos a crear y a modificar

| Ruta | Acción | Contenido | Diseño |
|---|---|---|---|
| `scripts/paquete_crear.sh` | Crear | Ids de imagen, override con digests, `docker save`, `imagenes.lst`, `SHA256SUMS`, escaneo con gitleaks | `G-DES-04`; piezas en [01_empaquetar.sh](evidencia/des-ci/archivos/01_empaquetar.sh), [23_override_digests.sh](evidencia/des-ci/archivos/23_override_digests.sh), [24_gitleaks_paquete.sh](evidencia/des-ci/archivos/24_gitleaks_paquete.sh) |
| `scripts/paquete_instalar.sh` | Crear | `sha256sum -c`, `docker load`, comparación de ids, comprobación del almacén containerd | `G-DES-06`; [02_cargar_sin_red.sh](evidencia/des-ci/archivos/02_cargar_sin_red.sh), [16_imagen_propia_por_digest.sh](evidencia/des-ci/archivos/16_imagen_propia_por_digest.sh) |
| `Caddyfile` | Modificar | Bloque global con `import global/*.caddy` e `import tls/*.caddy` dentro del sitio | `G-DES-07` |
| `caddy/global/interno.caddy.example`, `caddy/tls/operador.caddy.example` | Crear | Opción A (`local_certs`, `skip_install_trust`) y opción B (`tls <cert> <clave>`) | `G-DES-07` |
| `docker-compose.prod.yml` | Modificar | Montar `./caddy/global` y `./caddy/tls` (solo lectura) y `./caddy/certs` en el servicio `caddy`, como `./caddy/admin` hoy | `G-DES-07` `[ESTIMACIÓN]` (el montaje se ejecutó en el compose del spike, no en el de producción) |
| `scripts/respaldo.sh`, `scripts/restore.sh`, `scripts/lib_respaldo.sh` | Modificar | Incluir `/data/caddy/pki` en el respaldo y restaurarlo antes de levantar Caddy | `G-DES-12` |
| `docs/operacion/GUIA_BACKUP_RESTORE.md` | Modificar | Corregir "Caddy los vuelve a pedir a Let's Encrypt" para el modo sin Internet; "copiar el paquete" en lugar de "clonar el repositorio" | `G-DES-03`, `G-DES-12` |
| `docs/operacion/GUIA_INSTALACION_SIN_INTERNET.md` | Crear | Pasos de `G-DES-09`–`G-DES-11` para el administrador, en español | `G-DES-09` |
| `scripts/generar_avisos_terceros.py` y `THIRD_PARTY_NOTICES.md` | Modificar | Fila de SeaweedFS (Apache-2.0); servidor de modelo y licencia de los pesos | `G-DES-18` |
| `.github/workflows/ci.yml` | Modificar | Disparo liviano/pesado, `calidad-python`, `banco-eva`, acciones por SHA | `G-CI-11`; [ci.diff](evidencia/des-ci/archivos/ci.diff) |
| `.gitleaks.toml`, `.gitleaksignore` | Modificar | Regla `identificador-modelo-ia` y línea base | `G-CI-06` |
| `Makefile` | Modificar | `pre-commit-todo`, `secretos`, `secretos-rama`, `flujos`, `ci-liviano`, `ci-pesado` | `G-CI-09`; [ci-local.mk](evidencia/des-ci/archivos/ci-local.mk) |
| `requirements-eval.txt`, `requirements-eval.lock`, `scripts/bloquear_dependencias.sh` | Crear y modificar | Bloqueo propio del banco | `G-CI-07`; [requirements-eval.txt](evidencia/des-ci/archivos/requirements-eval.txt) |
| `tests/test_paquete_override.py` | Crear | Pruebas del generador del override (ver `G-E6-13`) | `[ESTIMACIÓN]` |

## G-E6-05 · Modelo de datos

**No aplica en esta etapa.** E6 empaqueta y despliega el esquema que dejan E0–E5; no crea tablas, columnas, índices ni políticas RLS, y no necesita migraciones (E6 no agrega migraciones; ver `G-IND-07`). Las migraciones viajan dentro de la imagen api y las aplica el `init` [AQUALITY] docker-compose.prod.yml:223-226. Lo único "de datos" que cambia es qué se respalda: la PKI de Caddy entra en el respaldo (`G-DES-12`).

## G-E6-06 · Contratos de API

**No aplica en esta etapa.** No hay endpoints nuevos ni esquemas Pydantic. E6 solo comprueba contratos existentes:
- `/health` y el login, por el humo [AQUALITY] Makefile:50-51.
- Que `/mcp/` **no** se publica por Caddy: el matcher `@api` solo envía `/api/*`, `/health`, `/docs`, `/redoc` y `/openapi.json` a la API [AQUALITY] Caddyfile:40-41 (`G-DES-13`, `G-E2-10`).

## G-E6-07 · Tareas Celery y colas

**No aplica en esta etapa** en cuanto a tareas nuevas. Toca a la red del worker de la cola `agentes` (contrato 4 del brief): sin egreso con `NUB` apagado y con salida limitada solo cuando el administrador lo active (`G-DES-13`, `G-NUB-06`) `[ESTIMACIÓN]`. Las colas y los límites de `src/core/celery_app.py` no cambian.

## G-E6-08 · Pantallas del frontend

**No aplica en esta etapa** como pantallas nuevas. Dos dependencias de Internet del frontend afectan al paquete:
- **Construcción:** `next/font/google` descarga las fuentes al construir [AQUALITY] frontend/aquality-web/src/app/layout.tsx:3; la imagen del frontend se construye en la máquina de empaquetado, con salida, y en ejecución no pide nada a Google [EJECUTADO](evidencia/des-ci/11_imagen_frontend.out.txt).
- **Ejecución:** el mapa base sale de `basemaps.cartocdn.com` y `server.arcgisonline.com` [AQUALITY] frontend/aquality-web/src/lib/maplibre/estiloBase.ts:16, :23. Sin Internet no hay fondo. Si el usuario decide un fondo local (`G-DES-14`), habrá un cambio en `estiloBase.ts` que se diseñará entonces.

## G-E6-09 · Configuración y variables de entorno (sin secretos)

| Variable | Dónde | Valor | Fuente |
|---|---|---|---|
| `COMPOSE_FILE` | Entorno del servicio y del cron | `docker-compose.prod.yml:docker-compose.paquete.yml` | [EJECUTADO](evidencia/des-ci/23_override_digests.out.txt); [AQUALITY] docs/operacion/GUIA_BACKUP_RESTORE.md:116 |
| `VERSION` | `.env` | La del paquete | [AQUALITY] docker-compose.prod.yml:32 |
| `DOMAIN` | `.env` | Nombre interno del operador (opción A o B) o dominio público (nube) | [AQUALITY] Caddyfile:12-13, :24 |
| `RESPALDO_DESTINO` | `.env` | `local:/ruta` a un NAS (operador) o `s3://…` (nube) | [AQUALITY] docs/operacion/GUIA_BACKUP_RESTORE.md:92-107 |
| `POSTGRES_PASSWORD`, `SECRET_KEY`, `GRAFANA_ADMIN_PASSWORD` | `.env` del servidor (600) y gestor del operador o de la nube | En los ejemplos: `cambiar-en-instalacion` | Obligatorias en el compose [EJECUTADO](evidencia/des-ci/13_bake_y_docs_docker.out.txt) |
| Nombre del modelo local | `.env` (`G-E3-09`) | Nunca en el repositorio ni en el nombre de archivo de los pesos | `R-PRI-06` |
| Variables del repositorio de GitHub para el banco (b) | Configuración del repositorio | URL de origen y SHA-256 de los pesos; no son secretos | `G-CI-07` `[ESTIMACIÓN]` |
| `GITLEAKS`, `ACTIONLINT`, `BASE` | Variables de `make` | Rutas de las herramientas y rama base | [ci-local.mk](evidencia/des-ci/archivos/ci-local.mk) |

## G-E6-10 · Cambios en Compose y en CI

**Compose** (detalle en `10-TRANSVERSAL.md` (parte 6)):
- Override generado `docker-compose.paquete.yml` con `image: …@sha256:…` y `pull_policy: never` (`G-DES-04`) [EJECUTADO](evidencia/des-ci/23_override_digests.out.txt).
- Servicio `caddy`: montajes de `caddy/global`, `caddy/tls` y `caddy/certs` (`G-DES-07`) `[ESTIMACIÓN]`.
- Perfil `modelo` y red `aq_modelo` sin cambios respecto a `G-MOD`/`G-E3-10`.
- Arranque con `docker compose up -d --pull never` (`G-DES-09`).
- No se contradice `G-E0-10`: se parte de su compose (sin puertos de Martin; con la opción B, sin Martin).

**CI** (`G-CI-03`–`G-CI-08`):
- Livianos siempre (`calidad-python`, `pre-commit`, `frontend-tests`, `security-scan`); pesados (`backend-tests`, `e2e`, `docker-validation`, `banco-eva`) solo con PR listo, push a `main`, `workflow_dispatch` o la etiqueta `ci-completo` [EJECUTADO](evidencia/des-ci/09_logica_disparo.out.txt). Tras `G-CI-05`, ruff y mypy pasan de `backend-tests` a `calidad-python`; lo que `G-E0-10` describe del trabajo de backend se mantiene en lo demás.
- Acciones por SHA, paso 1 y paso 2 (node24) (`G-CI-04`) [EJECUTADO](evidencia/des-ci/04_versiones_acciones.out.txt), [EJECUTADO](evidencia/des-ci/20_acciones_node24.out.txt).
- Regla de gitleaks contra identificadores de modelos; contiene **patrones de detección**, no identificadores (`G-CI-06`) [EJECUTADO](evidencia/des-ci/17_regla_modelos_head.out.txt).
- `banco-eva` con bloqueo propio (`G-CI-07`) [EJECUTADO](evidencia/des-ci/18_lock_eval.out.txt).
- Validación de perfiles nuevos y trabajo `paquete` solo con `workflow_dispatch` (`G-CI-08`) `[ESTIMACIÓN]`.
- Mientras Actions no corra: `make ci-liviano` y `make ci-pesado` sobre el SHA de cabeza del PR y el resultado en el PR (`G-CI-09`) [EJECUTADO](evidencia/des-ci/19_make_ci_local.out.txt).

## G-E6-11 · Seguridad (IEC 62443)

Zona: la plataforma completa es la zona de Aquality (niveles 4–5), sin conducto hacia la OT (E4 recibe telemetría empujada por el operador). En el modo del operador, el servidor está en su red; en la nube, en una red privada del proveedor. El servidor de modelo es una zona propia sin egreso; si `R-DEC-03` lo pone en otro equipo, el conducto es una regla que solo deja al servidor de la plataforma hablar con su puerto (`G-DES-13`).

| FR (IEC 62443-3-3) | Control en E6 | Evidencia |
|---|---|---|
| FR1 Identificación y autenticación | Sin cambios en usuarios; el `.env` con secretos generados en el servidor; ningún secreto en el paquete; la clave privada de `age` fuera del servidor | [AQUALITY] docs/operacion/GUIA_BACKUP_RESTORE.md:72-86, :36; `G-DES-17` |
| FR2 Control de uso | Administración del anfitrión por el operador (o por la cuenta de la nube); ejecutores autoalojados de CI no recomendados en repositorio privado sin aislamiento | `G-DES-15`, `G-CI-10` |
| FR3 Integridad del sistema | `SHA256SUMS` verificado antes de cargar; imágenes arrancadas por digest con `--pull=never` (un digest distinto falla con `No such image`); acciones de CI por SHA; huella de `SHA256SUMS` por otro canal | [EJECUTADO](evidencia/des-ci/16_imagen_propia_por_digest.out.txt); `G-CI-04` |
| FR4 Confidencialidad de los datos | TLS con CA interna o del operador; respaldos cifrados con `age`; gitleaks en CI y sobre el paquete | [EJECUTADO](evidencia/des-ci/03_caddy_tls_sin_red.out.txt); [EJECUTADO](evidencia/des-ci/24_gitleaks_contenido_imagenes.out.txt) |
| FR5 Flujo de datos restringido | Solo 80/443 publicados; el resto en `127.0.0.1`; Docker se salta ufw, por eso no se publica nada más; `/mcp/` no publicado; modelo en red `internal`; worker `agentes` sin egreso salvo `NUB` | [AQUALITY] docker-compose.prod.yml:21-25, :498-499; [AQUALITY] Caddyfile:40-41; [EJECUTADO](evidencia/des-ci/13_bake_y_docs_docker.out.txt) |
| FR6 Respuesta oportuna a eventos | Aviso de Uptime Kuma si falta el respaldo; humo después de cada instalación o actualización | [AQUALITY] docs/operacion/GUIA_BACKUP_RESTORE.md:108 |
| FR7 Disponibilidad de recursos | Respaldo diario a un NAS; simulacro de restauración; reversión documentada; imágenes anteriores conservadas tras actualizar; respaldo de la PKI de Caddy | `G-DES-10`–`G-DES-12`; [EJECUTADO](evidencia/des-ci/21_respaldo_ca_interna.out.txt) |

**SL objetivo.** El roadmap no fija uno. Se mantiene la propuesta de **SL 2** para la zona de Aquality de `G-E3-11`, a confirmar con el operador `[ESTIMACIÓN]`.

## G-E6-12 · Observabilidad

Solo lo que ya existe:
- **Logs de los contenedores** con el ancla `*logs` del compose de producción [AQUALITY] docker-compose.prod.yml:243.
- **Uptime Kuma** (opcional en el paquete) y su monitor *push* del respaldo [AQUALITY] docs/operacion/GUIA_BACKUP_RESTORE.md:108.
- **Grafana** (opcional) [AQUALITY] docker-compose.prod.yml:518.
- **Log del respaldo** en `/var/log/aquality/respaldo.log` por cron [AQUALITY] docs/operacion/GUIA_BACKUP_RESTORE.md:110-114.
- **Log de Caddy:** en la opción A debe registrar la emisión local y ningún intento ACME [EJECUTADO](evidencia/des-ci/03_caddy_tls_sin_red.out.txt); en el modo sin Internet, una línea con `acme-v02.api.letsencrypt.org` indica una configuración equivocada [EJECUTADO](evidencia/des-ci/03b_caddy_sin_local_certs.out.txt).
- **Log del servidor de modelo:** `Ollama cloud disabled: true` (`G-E3-12`).
- En CI: el resumen de `ci-summary` y, en local, la salida de `make ci-liviano`/`ci-pesado` pegada en el PR (`G-CI-09`).

No se añade ningún sistema nuevo de métricas ni trazas.

## G-E6-13 · Plan de pruebas

Datos: **sintéticos** (los del humo y los de la suite) y las redes de prueba del repositorio con la licencia que el repositorio documenta. No hay datos de suscriptores ni archivos derivados de OpenStreetMap.

| Prueba | Qué comprueba | Base ejecutada |
|---|---|---|
| `tests/test_paquete_override.py` (nueva) | El override generado da digest a todo servicio con imagen propia; con el override, ningún servicio del `config` queda sin digest | [EJECUTADO](evidencia/des-ci/23_override_digests.out.txt) (como script, no como prueba pytest) |
| Pruebas existentes que leen `ci.yml` | Siguen pasando con el `ci.yml` propuesto | [EJECUTADO](evidencia/des-ci/10_pruebas_repo_ci.out.txt) |
| `make flujos` (actionlint) y la prueba negativa de un contexto mal escrito | Sintaxis y expresiones del flujo | [EJECUTADO](evidencia/des-ci/08_actionlint.out.txt) |
| Lógica de disparo con act (9 eventos) | Livianos y pesados según el evento | [EJECUTADO](evidencia/des-ci/09_logica_disparo.out.txt) |
| `make secretos`, `make secretos-rama` | Regla de identificadores: 8/8 sintéticos detectados, 0 en el árbol con la línea base, detección en un commit de rama | [EJECUTADO](evidencia/des-ci/06_regla_modelos.out.txt), [EJECUTADO](evidencia/des-ci/19_make_ci_local.out.txt) |
| Carga sin red | `sha256sum -c`, `docker load`, ids iguales, arranque por digest, digest alterado falla | [EJECUTADO](evidencia/des-ci/02_cargar_sin_red.out.txt), [EJECUTADO](evidencia/des-ci/16_imagen_propia_por_digest.out.txt) |
| TLS sin red | Opción A y B verificadas con `curl`; sin la raíz falla; sin `local_certs` no hay apretón | [EJECUTADO](evidencia/des-ci/03_caddy_tls_sin_red.out.txt), [EJECUTADO](evidencia/des-ci/03b_caddy_sin_local_certs.out.txt) |
| Respaldo de la PKI de Caddy | Misma raíz tras restaurar en un volumen nuevo | [EJECUTADO](evidencia/des-ci/21_respaldo_ca_interna.out.txt) |
| Escaneo del paquete | Control positivo detectado en el sistema de archivos exportado; `/app` de api y frontend con 0 hallazgos | [EJECUTADO](evidencia/des-ci/24_gitleaks_contenido_imagenes.out.txt) |
| Bloqueo del banco | Instala con `--require-hashes --no-deps` y pasa `uv pip check` | [EJECUTADO](evidencia/des-ci/18_lock_eval.out.txt) |
| Prueba en VM sin red (criterios 1–4) | Procedimiento de `G-DES-19` | `[NO VERIFICADO]`: sin VM e imagen de Martin no descargable aquí |
| Banco EVA en la VM | Criterio 3 | `[NO VERIFICADO]`: sin modelo (huggingface.co bloqueado) |

## G-E6-14 · Criterios "Hecho cuando" con el comando que los verifica

Los comandos marcados como **propuesto** son objetivos o scripts que E6 crea; su mecanismo se ejecutó en el spike citado.

| # | Criterio | Comando |
|---|---|---|
| 1 | Suite del backend verde | `make test-backend` [AQUALITY] Makefile:20-23 |
| 2 | Lint y tipos | `make lint` [AQUALITY] Makefile:28-35 |
| 3 | Compose válido, también con el override y con perfiles | `make compose-config` [AQUALITY] Makefile:46-48; `COMPOSE_FILE=docker-compose.prod.yml:docker-compose.paquete.yml docker compose config --quiet` y `docker compose -f docker-compose.prod.yml --profile asistente --profile modelo config --quiet` [EJECUTADO](evidencia/des-ci/23_override_digests.out.txt) |
| 4 | Imágenes construidas; la api por debajo de 1 GB | `make build` [AQUALITY] Makefile:42-44; el control de tamaño del CI [AQUALITY] .github/workflows/ci.yml:475-477 |
| 5 | Flujo de CI válido | `make flujos` (propuesto; sin él: `actionlint -shellcheck= .github/workflows/*.yml`) [EJECUTADO](evidencia/des-ci/19_make_ci_local.out.txt) |
| 6 | **Criterio 4 de `R-ETA-06`**: sin secretos ni identificadores de modelos en el repositorio | `make secretos secretos-rama` (propuesto; sin él: `gitleaks dir . --redact --no-banner`) [EJECUTADO](evidencia/des-ci/19_make_ci_local.out.txt) y, en CI, `security-scan` [AQUALITY] .github/workflows/ci.yml:563-585 |
| 7 | **Criterio 4 de `R-ETA-06`**: sin secretos ni identificadores en el paquete | `gitleaks dir <paquete> --redact --no-banner` sobre los archivos de texto y sobre el `/app` exportado de cada imagen propia, dentro de `scripts/paquete_crear.sh` (propuesto) [EJECUTADO](evidencia/des-ci/24_gitleaks_contenido_imagenes.out.txt) |
| 8 | Integridad del paquete en el servidor | `sha256sum -c SHA256SUMS` (en `scripts/paquete_instalar.sh`, propuesto) [EJECUTADO](evidencia/des-ci/02_cargar_sin_red.out.txt) |
| 9 | **Criterio 1**: instalación sin Internet con servidor de modelo | En la VM sin red: `scripts/paquete_instalar.sh` (propuesto) y `docker compose up -d --pull never` con los perfiles `asistente` y `modelo`; `curl` a un host externo debe fallar (`G-DES-19`) |
| 10 | **Criterio 2**: humo | `BASE_URL=https://<dominio> make humo` [AQUALITY] Makefile:50-51 |
| 11 | **Criterio 2**: E2E | `E2E_BASE_URL=https://<dominio> E2E_API_URL=https://<dominio> frontend/aquality-web/e2e/contenedor.sh` [AQUALITY] frontend/aquality-web/playwright.config.ts:23-26 |
| 12 | **Criterio 2**: restauración | `scripts/respaldo.sh` y `scripts/prueba_restauracion.sh <respaldo>` [AQUALITY] docs/operacion/GUIA_BACKUP_RESTORE.md:347-362 |
| 13 | **Criterio 1**: actualización conservando los datos | Paquete N+1 en la misma VM (`G-DES-10`), luego los comandos 10 y 12; el manifiesto del respaldo nuevo no pierde dictámenes ni reportes |
| 14 | **Criterio 3**: banco EVA en la VM | `tests/evaluacion_ia/correr_ci.sh` contra el servicio `modelo` de la VM (lo crea E2/EVA, `G-EVA`) |
| 15 | TLS sin Internet | `curl --cacert root.crt https://<dominio>/health` responde 200; el log de Caddy no contiene `acme-v02` (opción A) [EJECUTADO](evidencia/des-ci/03_caddy_tls_sin_red.out.txt) |
| 16 | La raíz de la CA interna sobrevive a una restauración | Restaurar el respaldo en volúmenes nuevos y comparar la huella de `root.crt` [EJECUTADO](evidencia/des-ci/21_respaldo_ca_interna.out.txt) |
| 17 | Verificación de un PR mientras Actions no corra | `make ci-liviano` y `make ci-pesado` (propuestos) sobre el SHA de cabeza del PR, con el resultado en el PR (`G-CI-09`) |
| 18 | **F21** (solo si se llega a la fase final) | Los comandos 10–12 contra el dominio público, con `RESPALDO_DESTINO=s3://…` y Object Lock (`G-DES-16`) |

## G-E6-15 · Riesgos

| Riesgo | Efecto | Mitigación |
|---|---|---|
| Tamaño del paquete con los pesos (`R-ETA-06`) | Transporte lento; disco insuficiente | Paquete de modelo aparte; Grafana y Uptime Kuma opcionales (de 1,68 a 0,84 GiB) `[ESTIMACIÓN]`; medir el disco del servidor (imagen de Ollama 8,56 GB descomprimida) [EJECUTADO](evidencia/des-ci/14_imagen_servidor_modelo.out.txt) |
| Actualizaciones sin Internet (`R-ETA-06`) | Una versión rota deja al operador sin servicio | Respaldo antes de actualizar, imágenes anteriores conservadas, reversión documentada y simulacro (`G-DES-10`, `G-DES-11`) |
| Se pierde el volumen de Caddy con CA interna | Todos los equipos dejan de confiar; HSTS impide saltarse el error | Respaldar la PKI (`G-DES-12`); opción B si el operador tiene PKI |
| Almacén clásico de Docker en el servidor | El arranque por digest de imágenes propias no está probado | Exigir Docker 29 con almacén containerd y comprobarlo en `paquete_instalar.sh` (`G-DES-06`) |
| La imagen api supera 1 GB al añadir dependencias de E2–E3 | El CI falla | Margen de 14 MB medido [EJECUTADO](evidencia/des-ci/07_imagen_api.out.txt); revisar el límite o la imagen antes de E3 |
| Actions sigue sin correr | Sin CI obligatorio; dependencia de la disciplina local | `G-CI-09`; estado de commit `ci-local` opcional; resolver la facturación |
| El ejecutor alojado privado (8 GB, 14 GB) no admite el banco con modelo | El modo (b) no corre en CI | Modelo más pequeño, otro servidor o ejecutor efímero propio (`G-CI-07`, `G-CI-10`) |
| Línea base de gitleaks por número de línea | Falsos positivos reaparecen al editar el roadmap | Revisar y actualizar la huella; reescribir esas líneas si el usuario lo decide (`G-CI-06`) |
| Mapa base sin Internet | Mapa sin fondo en el piloto | Decisión del usuario (`G-DES-14`) |
| Licencias de NVIDIA en la imagen de Ollama | No poder redistribuir la imagen | Revisión legal o que el operador obtenga la imagen (`G-DES-18`) |
| Datos personales en la nube (Ley 1581) | F21 bloqueada por motivos jurídicos | Revisión jurídica antes de F21 (`G-DES-16`) |

## G-E6-16 · Orden de commits sugerido

Estilo del repositorio: convencional y en español (`docs(plan): …`, `perf(cierre): …`, `fix(login): …`) [AQUALITY] `git log --oneline f9e802d` (por ejemplo `622aea1 perf(cierre): …`, `8e540f5 fix(login): …`).

1. `ci: acciones fijadas por SHA en los mismos mayores`
2. `ci: trabajos livianos siempre y pesados con PR listo, main, workflow_dispatch o ci-completo`
3. `ci(seguridad): regla de gitleaks contra identificadores de modelos de IA y línea base`
4. `build(make): objetivos ci-liviano y ci-pesado para verificar un PR en local`
5. `build(eva): requirements-eval y su bloqueo propio fuera de las imágenes`
6. `ci(eva): trabajo banco-eva que corre el banco cuando exista`
7. `feat(caddy): imports global y tls para CA interna o certificado del operador`
8. `feat(respaldo): la PKI de Caddy entra en el respaldo y la restauración`
9. `feat(paquete): scripts paquete_crear y paquete_instalar con digests y SHA256SUMS`
10. `docs(avisos): SeaweedFS, servidor de modelo y licencia de los pesos en los avisos de terceros`
11. `docs(operacion): guía de instalación y actualización sin Internet`
12. `ci: acciones con runtime node24` (aparte, para poder revertirlo solo)
13. `docs(plan): E6 verificada en una VM sin red`

## G-E6-17 · Esfuerzo `[ESTIMACIÓN]`

| Bloque | Semanas-persona |
|---|---|
| CI: disparo, SHA, gitleaks, `make` local, `banco-eva` (`G-CI`) | 0,75 |
| Scripts del paquete, override, escaneo del paquete (`G-DES-03`–`G-DES-06`) | 1,0 |
| TLS, respaldo de la PKI, cambios en la guía de respaldo (`G-DES-07`, `G-DES-12`) | 0,5 |
| Red y egreso del worker `agentes`; servidor de modelo en el paquete (`G-DES-08`, `G-DES-13`) | 0,5 |
| Guía de instalación, actualización y reversión (`G-DES-09`–`G-DES-11`) | 0,5 |
| Prueba en VM sin red: instalación, actualización, humo, E2E, restauración y banco (`G-DES-19`) | 1,0 |
| **Subtotal F20 + F23** | **4,25** (rango 3,5–5) |
| F21 nube (fase final): VM, DNS y TLS público, S3 con Object Lock, secretos del proveedor, prueba (`G-DES-16`) | 1,0–1,5 |
| **Total con F21** | **5,25–5,75** |

**Comparación con `R-ETA-07`:** el roadmap estima 3–5 semanas-persona para E6 [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:892. F20 + F23 cabe en el rango. Con F21 queda por encima, entre 5 y 6. Excluye el mapa base local (`G-DES-14`), la revisión legal, la compra de hardware y la resolución de la facturación de Actions.

---

## Hallazgos para 11-HALLAZGOS

### Contradicciones o correcciones

- **`R-DEC-05`, nombre de la opción:** §0 dice "servidor del operador o nube" [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:107, y §10 dice "servidor del operador / servidor de Aquality con dominio" [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:904. `G-E0-10` usa la segunda. Esta etapa usa "nube" porque F21 habla de nube pública (`G-DES-16`). Conviene unificar.
- **`R-ETA-07` frente a F21:** 3–5 semanas-persona alcanzan para F20 + F23, no para F21 (`G-E6-17`).
- **Criterio 4 de `R-ETA-06`:** no es verificable con gitleaks sobre las imágenes guardadas; propuesta de acotarlo al texto del paquete y al código propio de las imágenes (detalle en `10-TRANSVERSAL.md` (parte 6)).
- **Guía de respaldo:** "`caddy_data` no se respalda; Caddy los vuelve a pedir a Let's Encrypt" no vale sin Internet [AQUALITY] docs/operacion/GUIA_BACKUP_RESTORE.md:34 (`G-DES-12`).
- **`R-PRI-04` y el mapa base** (`G-DES-14`) y **las fuentes del frontend al construir** (`G-E6-08`).
- **`G-EVA-10` frente al bloqueo del banco:** las pruebas de scorers no pueden ir en el pytest normal (`G-CI-07`).
- **Evidencia de E0 que haría fallar el CI** si se sube: `evidencia/e0/scripts/env.sh:3` dispara `generic-api-key` [EJECUTADO](evidencia/des-ci/17_regla_modelos_head.out.txt).

### Lo que quedó `[NO VERIFICADO]`

| Qué | Causa | Qué haría falta |
|---|---|---|
| Criterios 1–3 de `R-ETA-06` de punta a punta | Sin VM; imagen de Martin no descargable (ghcr.io bloqueado) | VM limpia; o la opción B de `G-E0-10`, que quita Martin |
| Banco EVA con modelo real | huggingface.co bloqueado | Hardware de `R-DEC-03` y pesos con licencia |
| CI propuesto en GitHub, incluido node24 | Actions no corre en el repositorio | Resolver la facturación |
| E2E desde un kit de pruebas sin red | No se armó el kit | Guardar la imagen de Playwright y `node_modules` |
| Montajes de Caddy en el compose de producción | Solo en el compose del spike | Integrarlo y correr `make compose-config` |
| F21 completa | No hay cuenta de nube ni decisión | `R-DEC-05` y el primer contrato |

### Preguntas

- **Para el usuario:** las de `10-TRANSVERSAL.md` (parte 6) (mapa base, Grafana/Kuma en el paquete, imagen de Ollama, ejecutor propio, checks requeridos), y si F21 entra en el alcance del piloto o queda para después.
- **Para el operador o el ingeniero:** PKI y DNS internos; destino de respaldos fuera del servidor; Docker 29 con almacén containerd en el servidor; quién transporta el paquete y por qué canal se entrega la huella.

---

## Versiones usadas

E6 no añade dependencias de ejecución al producto. Las herramientas y acciones nuevas están en la sección "Versiones usadas" de `10-TRANSVERSAL.md` (parte 6). Resumen:

| Paquete o herramienta | Versión exacta | Licencia | Dónde se verificó | Fuente |
|---|---|---|---|---|
| actionlint (desarrollo y CI) | 1.7.12 | MIT | Release oficial, SHA-256 verificado | [EJECUTADO](evidencia/des-ci/08_actionlint.out.txt) |
| gitleaks (ya en el repo) | 8.30.1 | MIT | Ya en el repositorio | [AQUALITY] .github/workflows/ci.yml:569 |
| inspect-ai (solo CI, bloqueo propio) | 0.3.297 | MIT | `G-EVA-02` | [EJECUTADO](evidencia/des-ci/18_lock_eval.out.txt) |
| openai (solo CI, bloqueo propio) | 3.68.0 | Apache-2.0 | `G-VER` | Ídem |
| Acciones de GitHub, paso 1 y paso 2 | Ver `G-CI-04` | MIT / Apache-2.0 | `[NO VERIFICADO]` (gh api 403) | [EJECUTADO](evidencia/des-ci/04_versiones_acciones.out.txt), [EJECUTADO](evidencia/des-ci/20_acciones_node24.out.txt) |
| Docker Engine en el servidor | 29 con almacén containerd (probado con 29.10.2) | Apache-2.0 | `[NO VERIFICADO]` | [EJECUTADO](evidencia/des-ci/16_imagen_propia_por_digest.out.txt) |
| Docker Compose | Probado con 5.8.1; mínimo de la guía de respaldo: 2.24 | Apache-2.0 | `[NO VERIFICADO]` | [EJECUTADO](evidencia/des-ci/23_override_digests.out.txt); [AQUALITY] docs/operacion/GUIA_BACKUP_RESTORE.md:193 |
| Caddy, SeaweedFS, Ollama | 2.11.9, 4.56, 0.40.22 (las del repositorio y de `G-MOD`) | Apache-2.0, Apache-2.0, MIT + NVIDIA | Ver `10-TRANSVERSAL.md` (parte 6) | Ídem |
