# E0c2 · Usuario de la aplicación separado del dueño de la base

Fecha: 28 de diciembre de 2026. Rama `HorizonF11`. Banco de pruebas en la nube: 4 CPU y 15 GB, Python 3.14, PostgreSQL 18, Valkey 9, Grafana 12.4.16, Caddy 2.11, Node 24. Datos de prueba.

- **La API, los workers y beat entran con `aquality_app_login`,** sin permisos propios. Cada transacción pasa a `aquality_rls` (una organización) o a `aquality_system` (todas, sin `BYPASSRLS`).
- **La contraseña del dueño** queda solo en `postgres` y en el `init`.
- **`scripts/rotate-secrets.sh`** cambia las claves también dentro de PostgreSQL y de Grafana, y se devuelve si algo falla.

Diseño: [ADR 0020](../adr/0020-usuario-de-la-aplicacion.md), opción A. Cómo actualizar: [`GUIA_ACTUALIZACION.md`](../operacion/GUIA_ACTUALIZACION.md), sección 10. Migración `0025a_app_role`.

## Qué dependía del dueño

Antes de programar se corrió la suite con el código anterior y un usuario sin privilegios: 1.251 pruebas pasaron, 78 fallaron y 303 dieron error. Buena parte de los errores eran un efecto en cadena: una limpieza de prueba que fallaba dejaba organizaciones de más. Las causas reales:

| Qué | Cómo falla sin el dueño | Arreglo |
| --- | --- | --- |
| Tablas temporales de la carga masiva | Error | Permiso `TEMPORARY` a los dos roles; `PUBLIC` lo pierde |
| Crear y retirar particiones | Error | Funciones `SECURITY DEFINER`, solo para las tres tablas conocidas |
| Refrescar las seis vistas de reportes | Error | Permiso `MAINTAIN`, que no deja leerlas |
| Verificar la cadena del registro de accesos | Error | Permiso sobre `aq_verify_access_logs()` |
| Manifiesto del respaldo y lectura de `alembic_version` | Error | Corren en el servicio `init` |
| **Limpieza (`VACUUM`) de las vistas** | **Aviso, sin error** | El rol se fija en la conexión y se comprueba el permiso |
| **Estadísticas (`ANALYZE`) después de cargar un modelo** | **Aviso, sin error** | Función `aq_analyze_network_model()` |
| **Filas de la partición por defecto** | **Responde 0** | Función `aq_default_partition_rows()` |
| **Secuencias después de restaurar** | **Responde vacío** | Corre en el servicio `init`, y `restore.sh` avisa si falla |

Las cuatro últimas no estaban en el ADR: la tarea decía que había terminado bien. La de estadísticas **ya fallaba antes** para todo modelo cargado por un usuario.

También se cerró algo que no se buscaba: cualquier conexión podía ejecutar cuatro funciones que responden con códigos o identificadores de redes de otras organizaciones.

## Resultados

| Comprobación | Resultado |
| --- | --- |
| `ruff check`, `ruff format --check`, `mypy` (189 archivos), `guardrails.py` | Sin errores |
| Pruebas del servidor, con un worker real, entrando como `aquality_app_login` | 1.792 correctas y 2 omitidas (antes de E0c2: 1.622 y las mismas omitidas) |
| `npm run lint`, `npm run build`, Vitest | Sin errores; 193 de 193 |
| Pruebas en navegador, `e2e/contenedor.sh --trace off`, dos veces seguidas sobre la misma base | 51 de 51 en cada una, sin regenerar capturas |
| Compose de producción: instalación nueva, actualización, respaldo, restauración, rotación y vuelta atrás | Correcto |
| `red_activa.inp`, `sql/legacy/` y `0001_esquema_base.sql` | Sin cambios |

**La suite corrió en tres grupos a la vez,** cada uno con su base, su Valkey y su worker. El CI la corre junta.

**Las pruebas omitidas** son las mismas de antes: `test_voided_opinion_is_not_a_reason` (necesita un perfil profesional que no hay) y la de `gitleaks`, que no estaba instalado; se corrió después aparte y pasa.

## Las 11 pruebas del ADR

| # | Prueba | Resultado |
| --- | --- | --- |
| 1 | Suite completa con el usuario nuevo; el dueño solo prepara datos | Correcto |
| 2 | Sin elegir rol: ninguna tabla se lee ni se escribe | `permission denied` |
| 3 | `aquality_system` no cambia el esquema, los disparadores, el registro de accesos ni los roles | Rechazado (tabla siguiente) |
| 4 | Una política `aq_system` por cada tabla con RLS | Exactamente una; una tabla nueva sin ella hace fallar la prueba |
| 5 | Aislamiento entre dos organizaciones | Igual que antes |
| 6 | Tareas de *beat*, una por una, particiones con cambio de año, retención y vistas | Correctas y sin ningún aviso de permisos |
| 7 | Ingreso, renovación, clave `aqs_`, enlace de visita y verificación pública | Correcto |
| 8 | Migración: ida, vuelta hasta `0014` e ida, con datos | Ninguna fila perdida; al devolverla, esquema y permisos quedan idénticos |
| 9 | Compose de producción | Correcto (abajo) |
| 10 | `docker inspect` de todos los contenedores | Solo `init` y `postgres` tienen la contraseña del dueño |
| 11 | Tiempo de una petición y conexiones | Sin diferencia (abajo) |

## Intentos de romperlo

Desde una conexión de `aquality_app_login`, sin rol y con cada uno de los dos roles:

| Intento | Resultado |
| --- | --- |
| Crear, cambiar, vaciar o borrar tablas, funciones, esquemas o extensiones | Rechazado |
| Quitar disparadores o políticas, apagar la RLS, `session_replication_role` | Rechazado |
| Editar, borrar o vaciar `access_logs`, o su cabecera | Rechazado |
| Leer `pg_authid` o `pg_shadow` | Rechazado |
| Crear roles, darse atributos o pasar al dueño o a `grafana_bi` | Rechazado |
| Leer archivos del servidor, `COPY … TO PROGRAM`, `ALTER SYSTEM`, crear bases | Rechazado |
| Pasar sus permisos a otro rol | PostgreSQL solo avisa; nadie recibe nada |
| Leer vistas de reportes o particiones sueltas, que no filtran por organización | Rechazado |
| Funciones `SECURITY DEFINER` con otra tabla, meses absurdos, retención 0 o negativa, o SQL en el nombre | Rechazado |
| Engañarlas con una tabla temporal que se llama igual que una real | Responden lo mismo que antes |

**Lo que sí puede todavía:** quien lograra ejecutar SQL propio en la API puede pasar a `aquality_system` y leer todas las organizaciones. Es el límite conocido de la opción A; lo cierra la B.

## Compose de producción

1. **Instalación de E0c** con un reporte y un escenario en espera, y respaldo.
2. **Código nuevo sin `APP_DB_PASSWORD`:** `up`, `ps`, `stop` y el respaldo se detienen, dicen qué agregar y dónde leerlo. Los contenedores siguieron iguales.
3. **Con la clave:** 21 segundos detenida. Las tareas en espera terminaron, la sesión abierta siguió sirviendo y no se perdió ninguna fila.
4. **Restauración en servidores vacíos, sin roles:** el respaldo de E0c y el nuevo. Documentos con el mismo SHA-256 y humo completo en ambos.
5. **Restauración en sitio** e **instalación nueva** desde cero: humo completo.
6. **Vuelta atrás** según la sección 10.5: ninguna fila cambió, humo completo con la versión anterior y `aquality_app_login` sin poder entrar. Después se actualizó otra vez.

| Rotación de claves | Cómo quedó |
| --- | --- |
| Falla provocada con la base ya cambiada y el `.env` no | Vuelve sola a las claves anteriores |
| Apagón (`kill -9`) en ese mismo punto | El `.env` y la base quedan distintos; al correr el script otra vez, los iguala antes de preguntar |
| Apagón justo después de cambiar el `.env` | Quedan iguales; al correrlo otra vez, termina lo que faltaba |
| `.env` ya desigual por la versión anterior del script | Avisa y los iguala |
| Rotación completa | Humo completo, Grafana acepta la clave nueva y ninguna clave aparece en el registro de PostgreSQL |

Probarlo de verdad mostró dos fallas del script nuevo, ya corregidas: se comía la respuesta cuando llegaba por una tubería, y no cambiaba la clave de Grafana después de un apagón.

### Antes y después

300 peticiones por dirección, cuatro a la vez, con el mismo servidor y los mismos datos:

| Mediana (percentil 95), ms | E0c | E0c2 |
| --- | --- | --- |
| Lista de redes | 20,1 (32,5) | 19,8 (33,6) |
| Tesela del mapa | 20,8 (33,0) | 20,0 (29,1) |
| Usuario de la sesión | 16,3 (24,5) | 17,2 (25,3) |
| Tuberías de una red | 25,6 (33,1) | 25,5 (34,0) |
| Conexiones trabajando a la vez, máximo | 4 | 4 |

Entre corridas de la misma versión la mediana varió hasta 6 ms, así que no hay diferencia medible. Conexiones abiertas: 10 u 11 en E0c y entre 10 y 15 en E0c2. La API abre 8 en las dos; el resto depende de qué workers habían trabajado antes de medir.

## Escenarios al cambiar de red

Se reprodujo primero: con el escenario de una red abierto, al pasar a otra seguían a la vista la capa de diferencia de presión, su panel y el escenario en el formulario. También al abrir la página en otra red. Ahora solo se ven en la red del escenario, y vuelven al regresar a ella. Cuatro pruebas nuevas; tres fallaban antes del arreglo.

## Diferencias con la instalación real

- La imagen de la API se construyó sobre `python:3.14-trixie` y no sobre la versión `slim`, porque los servidores de Debian no están permitidos en este entorno. El CI construye la normal.
- No se probó PostgreSQL administrado (RDS o Azure), donde `POSTGRES_USER` no es superusuario.
- No se probó el perfil de IA (`--profile ml`) con el usuario nuevo en producción. Su configuración es la misma de los demás workers.

## Lo que queda

- Opción B del ADR 0020: revisarla **antes de tener varios clientes en un mismo servidor**.
- En Escenarios, un borrador con cambios sin guardar no se borra al cambiar de red.
