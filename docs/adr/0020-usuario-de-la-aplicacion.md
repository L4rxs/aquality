# 0020 — Usuario de la aplicación separado del dueño de la base

**Estado.** Aceptada (28 de diciembre de 2026). Se construye en la fase `E0c2` (`0025a_app_role`). Es el diseño que pide
`G-HAL-04` #4 (`G-E0-45`).

**Decisión.** Opción A ahora, con la B preparada, y `APP_DB_PASSWORD` obligatoria. La opción B se revisa **antes de tener
varios clientes en un mismo servidor**. Lo que cambió al construirla está en la [sección 9](#9-lo-que-cambió-al-construirla).

## Contexto

La API, los *workers*, *beat*, el `init` y los respaldos entran a PostgreSQL con el mismo usuario: `POSTGRES_USER`. La
imagen de PostgreSQL lo crea como **superusuario**, y además es el dueño de todas las tablas. Cada transacción cambia
de rol al empezar (`src/api/core/rls.py`):

| Modo | Rol de la transacción | Quién lo usa |
|---|---|---|
| `organizacion` y `cerrado` | `aquality_rls`, sujeto a la RLS | Las pantallas y las tareas de una organización |
| `sistema` | Ninguno: queda el dueño, que se salta la RLS | Ingreso y renovación de sesión, clave `aqs_`, enlace de visita, verificación pública de un documento, `/health`, registro de accesos, tareas de *beat*, `init`, respaldos |

El aislamiento funciona y está probado. El problema es lo que queda detrás si algo falla:

- quien lograra ejecutar SQL propio en la API podría volver al dueño (`set_config('role', 'none', …)`) y tendría todo el
  servidor: otras organizaciones, el esquema y las huellas de las contraseñas;
- también podría quitar los disparadores de `access_logs`, recalcular la cadena y dejarla como si nada;
- la contraseña del superusuario está en las variables de cada contenedor de la API y de los *workers*.

## Opciones

### A. Un usuario de aplicación y un rol para el modo sistema

Tres identidades en vez de una:

| Rol | Entra con contraseña | Qué puede |
|---|---|---|
| `POSTGRES_USER` (el actual) | Sí. Solo `init`, respaldo y restauración | Dueño del esquema: migraciones, permisos y roles |
| `aquality_app_login` *(nuevo)* | Sí. API, *workers* y *beat* | Nada por sí mismo (`NOINHERIT`). Puede pasar a uno de los dos roles de abajo |
| `aquality_rls` | No | Igual que hoy: su organización |
| `aquality_system` *(nuevo)* | No | Todas las organizaciones, con permisos de datos y sin ser dueño de nada |

El modo `sistema` pasa de `role = none` a `role = aquality_system`. Hoy `rls.py` cierra cualquier
transacción sin modo, pero una conexión que no pase por él queda con el dueño; con la opción A no leería nada.

- **A favor:** un solo cambio en `rls.apply()`, una sola conexión compartida y una contraseña nueva. Quita el superusuario,
  el esquema y la cadena del registro de accesos del alcance de la aplicación.
- **En contra:** quien ejecute SQL propio en la API todavía puede pasar a `aquality_system` y leer otras organizaciones.

### B. Un usuario para la API y otro para los *workers*

Como la A, pero el usuario de la API **no** puede pasar a `aquality_system`. Los usos del modo sistema dentro de la API
(ingreso, renovación, clave `aqs_`, enlace de visita, verificación pública, `/health`, registro de accesos) se reescriben
como funciones `SECURITY DEFINER` pequeñas, una por pregunta.

- **A favor:** la barrera más fuerte. Ni con SQL propio la API lee otra organización.
- **En contra:** unas diez funciones nuevas en el camino del ingreso, dos contraseñas y dos configuraciones. Una función
  `SECURITY DEFINER` mal escrita es un hueco nuevo, y un error en el ingreso deja a todos por fuera.

### C. Seguir con el dueño y activar `FORCE ROW LEVEL SECURITY`

Descartada: un superusuario se salta la RLS aunque esté forzada, así que no cambia nada mientras el usuario sea ese. Si
dejara de ser superusuario seguiría siendo el dueño, y podría quitar políticas y disparadores.

### Comparación

| | Hoy | A | B |
|---|---|---|---|
| Una conexión que no pase por `rls.py` | Queda el dueño | No lee nada | No lee nada |
| SQL propio en la API: cambiar el esquema o el servidor | Sí | No | No |
| SQL propio en la API: rehacer el registro de accesos | Sí | No | No |
| SQL propio en la API: leer otra organización | Sí | Sí | No |
| Contraseñas nuevas en el `.env` | — | 1 | 2 |
| Riesgo de la actualización | — | Medio | Alto |

## Recomendación

**Opción A en `E0c2`, dejando preparada la B.** La A elimina lo más grave con un cambio que cabe en un PR y se puede
devolver. La B usa los mismos roles: más adelante basta con quitarle a la API el paso a `aquality_system` cuando sus
funciones existan, sin rehacer nada de la A. Conviene revisarla antes de abrir la plataforma a varios clientes en un
mismo servidor.

## Diseño de la opción A

### 1. Modo sistema

- `aquality_system`: `NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE`.
- Lee todas las organizaciones con una política propia en cada tabla con RLS, `aq_system … TO aquality_system USING (true)
  WITH CHECK (true)`, y **no** con `BYPASSRLS`. Así una prueba puede enumerar qué tablas abre, y no hace falta un atributo
  que un servicio administrado puede no permitir.
- Permisos en `aq_rls_permissions`, con una columna para cada rol, y `aq_grant_rls()` los aplica en cada arranque.
- `SET ROLE` exige pertenecer al rol: `GRANT aquality_rls, aquality_system TO aquality_app_login WITH INHERIT FALSE, SET TRUE`.
- Las vistas usan los permisos de quien consulta, así que no cambian. Las funciones `SECURITY DEFINER` actuales siguen
  siendo del dueño y tampoco cambian.
- `aq_schema_renames_0020b`, `alembic_version` y los demás datos internos quedan sin permisos para la aplicación; solo se
  permite leer `alembic_version` si `/health` lo necesita.

### 2. Registro de accesos

- `aquality_system` y `aquality_rls`: solo `SELECT` e `INSERT` en `access_logs`, como hoy `aquality_rls`. Nada sobre
  `aq_access_log_head`: la escribe el disparador, que es `SECURITY DEFINER`.
- `aq_verify_access_logs()` sigue cerrada para `PUBLIC` y se le da a `aquality_system`: solo lee y la usa el respaldo.
- Resultado: la aplicación ya no puede quitar los disparadores ni recalcular la cadena. Quien administra la base sí, y para
  eso sigue el manifiesto del respaldo.

### 3. Lo que hoy funciona porque el usuario es el dueño

| Qué | Cambio |
|---|---|
| Crear y retirar particiones (`aq_ensure_month_partition`, `aq_retain_partitions`) | `SECURITY DEFINER` con `search_path` fijo, solo para las tablas particionadas conocidas y con un mínimo de meses de retención. Se ejecutan con `aquality_system`; `PUBLIC` y `aquality_rls` no pueden |
| Refrescar y limpiar las vistas de reportes (`0025_bi_views`) | `GRANT MAINTAIN` a `aquality_system` en las seis vistas (PostgreSQL 17 o posterior). El privilegio permite refrescar, no leer |
| Permisos de `grafana_bi` y su contraseña | Sin cambio: ya los pone el `init` |
| Tablas temporales de la carga masiva | Falta dar `TEMPORARY` a `aquality_system`; `aquality_rls` ya lo tiene |
| Avanzar secuencias y cerrar tareas después de restaurar (`scripts.backup`) | Corren con el servicio `init`, que conserva al dueño |

Antes de programar se corre la suite actual con el usuario nuevo para encontrar lo que falte en esta tabla.

### 4. Instalación (`init`)

- Variable nueva y obligatoria, `APP_DB_PASSWORD`. El compose arma con ella la `DATABASE_URL` de la API, los *workers* y
  *beat*; el `init` recibe además la del dueño en `MIGRATIONS_DATABASE_URL`.
- Orden del `init`: migraciones, roles, permisos, contraseña de `aquality_app_login` y contraseña de `grafana_bi`. La
  contraseña se envía ya convertida (SCRAM), como se hace en `E0c` con `grafana_bi`.
- La API y los *workers* ya esperan a que el `init` termine, así que nunca intentan entrar antes de que el usuario exista.
- La contraseña del superusuario queda solo en `postgres` y en el `init`.
- La migración sería `0025a_app_role`: `0026` está reservada para `E1`, y ya existe el precedente de `0020a`.

### 5. Respaldo y restauración

- `pg_dump` sigue con el dueño: con otro usuario, la RLS lo detiene o deja filas por fuera.
- `restore.sh` crea `aquality_system` y `aquality_app_login` (sin contraseña) antes de `pg_restore`, igual que hoy
  `aquality_rls` y `grafana_bi`; las políticas del respaldo los nombran. El `init` devuelve permisos y contraseñas.
- Los pasos de `restore.sh` que hoy usan `run --rm api` y escriben en la base pasan a `run --rm init`.
- Un respaldo anterior se restaura igual: el `init` aplica la migración que falta.
- `scripts/rotate-secrets.sh` debe cambiar también la contraseña dentro de PostgreSQL. **Hoy solo cambia
  `POSTGRES_PASSWORD` en el `.env`, no en la base:** es un defecto anterior a `E0c`, y conviene corregirlo en esta fase.

### 6. Una instalación que ya existe

1. Respaldo con la versión instalada.
2. `APP_DB_PASSWORD` en el `.env`. Si falta, `docker compose` se detiene, dice qué agregar y no toca los contenedores.
3. Código nuevo, `stop` y `up -d`. El `init` crea los roles; los datos no se mueven y ninguna tabla cambia de dueño.
4. Las tareas en espera se ejecutan igual: sus cabeceras guardan el modo, no el usuario.

### 7. Volver atrás

La versión anterior entra con `POSTGRES_USER`, cuya contraseña no cambia. Basta con volver al código anterior; no es
obligatorio devolver la migración. Si se devuelve, `downgrade()` retira las políticas `aq_system` y los permisos, y deja
las funciones de particiones como estaban. Los roles son del servidor y se quedan, `aquality_app_login` sin poder entrar.
No se pierde ninguna fila.

### 8. Pruebas necesarias

1. La suite completa con la API y los *workers* reales entrando como `aquality_app_login`; solo los datos de prueba los
   prepara el dueño.
2. Con ese usuario, sin elegir rol: cero filas y ningún permiso de escritura.
3. `aquality_system` no puede: crear o cambiar tablas, quitar disparadores, borrar o editar `access_logs`, leer
   `pg_authid`, crear roles ni pasar al dueño.
4. Cada tabla con RLS tiene exactamente una política `aq_system`. Una tabla nueva sin ella falla la prueba.
5. Aislamiento entre dos organizaciones, igual que hoy.
6. Las tareas de *beat*, una por una, incluidas las de particiones con un cambio de mes, la retención y el refresco de las
   vistas.
7. Ingreso, renovación, clave `aqs_`, enlace de visita y verificación pública.
8. Migración: ida, vuelta hasta `0014` e ida; esquema equivalente; una base con datos que no pierda filas.
9. Compose de producción: instalación nueva, actualización desde `E0c` con tareas en espera, respaldo, restauración en un
   servidor sin roles y vuelta atrás.
10. Ningún contenedor distinto de `postgres` e `init` tiene la contraseña del superusuario (`docker inspect`).
11. Tiempo de una petición y conexiones ocupadas, antes y después.

### 9. Lo que cambió al construirla

La suite corrió primero con el usuario nuevo. Además de lo que ya decía la sección 3, aparecieron cosas que PostgreSQL
**omite con un aviso, sin error**: la tarea decía que había terminado bien.

| Qué | Cómo quedó |
|---|---|
| Limpieza (`VACUUM`) de las vistas de reportes | Corre fuera de una transacción y perdía el rol. Ahora lo fija en la conexión, comprueba el permiso y avisa si falta |
| Estadísticas (`ANALYZE`) después de cargar un modelo | Solo las puede el dueño. **Ya se omitían antes** para todo modelo cargado por un usuario. Función nueva: `aq_analyze_network_model()` |
| Conteo de filas en la partición por defecto | La aplicación no lee particiones sueltas, porque no tienen políticas propias. Función nueva: `aq_default_partition_rows()` |
| Manifiesto y secuencias del respaldo | Corren con el servicio `init` |

Otras diferencias con el diseño:

- **El `init` también usa el usuario de la aplicación** después de migrar. El dueño queda para migraciones, roles, permisos,
  contraseñas y respaldo.
- **Las funciones `SECURITY DEFINER` sí cambiaron.** `PUBLIC` podía ejecutar cuatro que ya existían, y alguna muestra
  códigos de red de todas las organizaciones. Ahora solo pueden los dos roles de la aplicación. Una partición nueva nace cerrada.
- **`organizations` y las tablas de las migraciones no se escriben en modo sistema:** el producto no lo necesita.
- **Volver atrás sí exige devolver la migración,** al contrario de lo que dice la sección 7: el `init` de la versión
  anterior no reconoce la revisión `0025a_app_role` y se detiene. Los pasos están en la guía de actualización, sección 10.

**Para la opción B** basta con quitarle a la API el paso a `aquality_system` cuando existan sus funciones. Nada de lo
construido en la A se rehace.

## Consecuencias

- Una variable más en el `.env` y una sección más en la guía de actualización.
- Cada tabla nueva con RLS necesita su fila de permisos para dos roles; la prueba 4 avisa.
- La API todavía puede ver todas las organizaciones en modo sistema. Se cierra con la opción B.

## Lo que se decidió al aprobar

1. Opción A ahora y B después: se revisa antes de tener varios clientes en un mismo servidor.
2. `APP_DB_PASSWORD` es obligatoria desde la primera versión: con un valor de respaldo, la instalación quedaría como antes
   sin que nadie lo notara.
