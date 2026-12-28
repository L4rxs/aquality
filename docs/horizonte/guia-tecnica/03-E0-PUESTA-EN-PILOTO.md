# 03 · E0 — Puesta en piloto: diseño exacto sobre el código real

| Campo | Valor |
|---|---|
| ID del documento | `G-E0` (archivo `03-E0-PUESTA-EN-PILOTO.md`) |
| Versión | 0.1 |
| Fecha | 2026-12-12 |
| Base de código | `f9e802d` (la rama `docs/roadmap-aquality`, `HEAD 32967c4`, solo agrega el roadmap) |
| Estado | borrador para revisión |
| Cumple | `R-ETA-00` (§9.1 del roadmap), compuerta `R-COMP-01` (§9.2), `R-EST-03`, `R-EST-04`, `R-AUT-02` |

Convenciones de este archivo: `[AQUALITY] ruta:línea` se verificó con `grep`/`sed` sobre una copia local del repositorio (solo lectura). `[EJECUTADO](evidencia/e0/…)` remite a la salida guardada. Todo lo que no está ejecutado va como `[ESTIMACIÓN]` (pseudocódigo o lista de campos) o `[NO VERIFICADO]` con su causa. Los IDs `G-E0-01` a `G-E0-17` son las 17 secciones de la plantilla. Los IDs `G-E0-20` en adelante son decisiones y pasos dentro de ellas.

**Resumen.** El spike aplicó la cadena Alembic real hasta `0020_presion_baja_alarma` y luego cinco migraciones nuevas, de `0021` a `0025`, sobre PostgreSQL 18 + PostGIS 3.6. Bajó a `0020` y volvió a subir a `head` sin errores [EJECUTADO](evidencia/e0/10_downgrade_y_upgrade.out.txt). El spike comprobó lo siguiente:

- **UPDATE y DELETE sobre `bitacora_accesos`:** fallan por falta de permiso con `aquality_rls` y por el disparador con el dueño del esquema [EJECUTADO](evidencia/e0/02_bitacora_inmutable_y_cadena.out.txt).
- **Teselas:** una tesela pedida para otra organización sale vacía con la RLS de la sesión y llena con el rol con que hoy conecta Martin [EJECUTADO](evidencia/e0/05_teselas_rls.out.txt), [EJECUTADO](evidencia/e0/16_teselas_por_api_pytest.out.txt).
- **Cuentas de servicio:** el ciclo completo funciona [EJECUTADO](evidencia/e0/07_cuentas_servicio_pytest.out.txt).
- **`statement_timeout`:** funciona por conexión [EJECUTADO](evidencia/e0/08_statement_timeout.out.txt).
- **BI:** las seis vistas se refrescan con `CONCURRENTLY` [EJECUTADO](evidencia/e0/09_vistas_bi.out.txt).
- **Reautenticación y "orden registrada" en el backend:** con estos cambios aplicados en la copia del repo, 156 de 157 pruebas pasan. La única que falla es la de `/health`, que depende del entorno [EJECUTADO](evidencia/e0/12_pytest_e0.out.txt).

---

## G-E0-01 · Objetivo y `R-ETA` que cumple

Cumple `R-ETA-00`. El objetivo es poner Aquality en manos de un operador real con los controles completos y con una red calibrada con datos de campo. Para eso, esta etapa cierra las brechas de control de `R-EST-03` que la compuerta `R-COMP-01` exige cerradas. Solo quedan fuera `R-EST-03.08` y `R-EST-03.09`, que la compuerta permite dejar abiertas.

| Trabajo | Brecha del roadmap | ID de diseño | Estado al cierre de esta guía |
|---|---|---|---|
| E0.1 Reautenticación al aprobar calibración y telecontrol | `R-EST-03.01`, `R-EST-03.02`, `R-AUT-02.02`, `R-AUT-02.04`, `R-BRE-03`, `R-CON-04` | `G-E0-20` | Backend validado en el spike; frontend en pseudocódigo |
| E0.2 Bitácora inmutable (y encadenada, opcional) | `R-EST-03.03`, `R-BRE-04` | `G-E0-21` | Migraciones `0021` y `0022` ejecutadas |
| E0.3 Teselas con RLS | `R-EST-03.04`, `R-BRE-11` | `G-E0-22` | Opción recomendada validada en el spike |
| E0.4 "Orden registrada", nunca "ejecutado" | `R-EST-03.02`, `R-BRE-08`, `R-CON-08` | `G-E0-23` | Migración `0023` y backend ejecutados |
| E0.5 Token de GitHub en el historial | `R-EST-03.05` | `G-E0-24` | **CERRADO** (corrección del usuario, ver `G-E0-24`) |
| E0.6a `statement_timeout` | `R-EST-03.07`, `R-BRE-11` | `G-E0-25` | Ejecutado |
| E0.6b Cuentas de servicio | `R-EST-03.06`, `R-BRE-07` | `G-E0-26` | Migración `0024` y módulo del spike ejecutados |
| E0.7 Landing sin cifras ni logos no medidos | `R-BRE-10`, `R-MAT-01.19`, `R-DEC-10` | `G-E0-27` | Inventario línea por línea |
| E0.8 Vistas BI en Alembic | `R-EST-04.03`, `R-EST-02.16` | `G-E0-28` | Migración `0025` ejecutada |
| E0.9 Verificación de F24d en el PC | `R-EST-04.01`, `R-CON-15`, `R-EST-04.06` | `G-E0-29` | Lista para el usuario (la hace él en su PC) |
| Requisitos que no son código | Salidas de `R-ETA-00` | `G-E0-30` | Lista de verificación con responsable |

## G-E0-02 · Prerrequisitos y compuertas

- **Etapas previas:** ninguna. E0 es la primera etapa y parte de `f9e802d`. Según PLAN_MAESTRO, F24d está "terminada, verificada en local" y "falta la verificación M2 en el PC" [AQUALITY] docs/proximos-pasos/PLAN_MAESTRO.md:199. De ahí sale E0.9.
- **Decisiones que no tomo yo** (según el brief y el roadmap §9.9):
  - `R-DEC-02`: operador del piloto. La decide el usuario.
  - `R-DEC-05`: modo de despliegue. Lo deciden el usuario y el operador.
  - `R-DEC-07`: puntos de campo. Los decide el ingeniero.
  - `R-DEC-10`: landing. La opción del roadmap es "corregirla en E0 sin ninguna cifra no medida".
  - `R-DEC-03` y `R-DEC-04` no aplican a E0.
  - Donde `R-DEC-05` cambia algo, el texto lo marca con bloques `SI R-DEC-05 = …` (ver `G-E0-10`).
- **Compuerta de salida:** `R-COMP-01`. La lista de verificación está en `G-E0-38`.
- **Orden interno obligatorio:**
  1. `0021`, porque fija la tabla `aq_permisos_rls`, que `0024` usa.
  2. `0022`.
  3. `0023`.
  4. `0024`.
  5. `0025`.

  Las migraciones son consecutivas y cada `down_revision` apunta a la anterior [EJECUTADO](evidencia/e0/10_downgrade_y_upgrade.out.txt).
- **Prerrequisito de CI:** la tabla del contrato `alembic_version.version_num` es `varchar(32)`. Un ID de revisión de 33 caracteres rompe el `upgrade` en la escritura final [EJECUTADO](evidencia/e0/01_upgrade_0020_a_0025.out.txt). Pasó en el spike y por eso la revisión se renombró a `0023_orden_registrada`. Ver `G-E0-41`.

## G-E0-03 · Diseño: componentes y conexión con el código actual

### G-E0-20 · E0.1 Reautenticación al aprobar calibración y telecontrol

**Mecanismo que ya existe (lo que se reutiliza):**

- `firma.reautenticar(db, usuario_id, password)` [AQUALITY] src/api/services/firma.py:290. Cómo funciona:
  - Compara con `verify_password` [AQUALITY] src/api/services/firma.py:44 contra `usuarios.hashed_password`.
  - Cuenta los fallos en Redis con la clave `aq:firma:fallos:{usuario_id}` [AQUALITY] src/api/services/firma.py:286.
  - Permite 5 fallos en 15 minutos [AQUALITY] src/api/services/firma.py:68-69.
  - Con una contraseña incorrecta responde **403** y no 401, porque la sesión sigue válida. Así lo explica el docstring en L291–294.
  - Después de 5 fallos responde **429**.
- **Llamadores actuales:**
  - `firmar` [AQUALITY] src/api/services/firma.py:334;
  - `aval_reglas.avalar` [AQUALITY] src/api/services/aval_reglas.py:176;
  - la excepción justificada de auditoría [AQUALITY] src/api/services/auditoria/excepcion.py:78.
- **Esquemas de entrada:** `password: str = Field(..., min_length=1, max_length=200)` en `FirmarIn` y `AvalarIn` [AQUALITY] src/api/routers/firmas.py:39-40, src/api/routers/firmas.py:56-58.
- **Patrón del router:** `except ErrorDeDominio as e: db.rollback(); bitacora.registrar(…, exito=False, detalle={…, "estado_http": e.status, "motivo": e.detalle}); raise` [AQUALITY] src/api/routers/firmas.py:91-97.

**No hay un diálogo de reautenticación reutilizable en el frontend.** El campo de contraseña está repetido inline en tres sitios:

- `features/firma/DocumentosFirma.tsx:40-41`;
- `features/firma/AvalReglas.tsx:102-103`;
- `features/auditoria/ImpactoExistentes.tsx:221`.

Las tres rutas son `[AQUALITY] frontend/aquality-web/src/…`.

**Diseño (validado en el backend del spike):**

1. **`reautenticar` recibe un argumento de palabra clave opcional `accion: str = "la firma"`.** Solo cambia el texto del 403: "Contraseña incorrecta: no se registró {accion}". El 429 pasa a un texto neutro: "Demasiados intentos con contraseña incorrecta: espere 15 minutos". La clave Redis, el límite y los códigos no cambian. **Decisión:** el contador de fallos es **uno solo por usuario**, compartido por firma, aval, excepción, calibración y telecontrol. Así, quien adivina contraseñas no puede repartir los intentos entre acciones. [EJECUTADO](evidencia/e0/parches/aplicar_e0.py), [EJECUTADO](evidencia/e0/parches/diff_src.patch).
2. **Calibración:**
   - `AprobarRequest` gana `password: str = Field(..., min_length=1, max_length=200)`.
   - El cuerpo del endpoint deja de ser opcional. Hoy es `body: AprobarRequest | None = None` [AQUALITY] src/api/routers/calibration.py:189.
   - `calibracion.aprobar(…, password)` llama a `reautenticar(…, accion="la aprobación de la calibración")` **antes** de `aprobar_calibracion`. Así tiene que ser, porque `aprobar_calibracion` confirma su propia transacción [AQUALITY] src/api/tasks/calibration.py:782 y no se puede deshacer después.
   - El router registra `CALIBRACION_APROBADA` con `exito=False` cuando falla, con el patrón de firmas.
   - Sin contraseña, la respuesta es 422. Con una contraseña incorrecta es 403 y el modelo activo no cambia [EJECUTADO](evidencia/e0/12_pytest_e0.out.txt), con la prueba `TestReautenticacionE0` en [parches](evidencia/e0/parches/aplicar_e0_pruebas.py).
3. **Telecontrol:**
   - Nuevo esquema `AprobarComandoRequest(password)` en `src/api/schemas/telecontrol.py`.
   - `telecontrol.aprobar(db, comando_id, usuario, password)` hace, en orden:
     1. bloquea la fila con `SELECT … FOR UPDATE`;
     2. verifica que el estado sea `simulacion_exitosa`;
     3. llama a `reautenticar(…, accion="la aprobación de la orden")`;
     4. pasa la orden a `orden_registrada` (ver `G-E0-23`).
   - Es el mismo orden que usa `firmar`: bloquear, verificar el estado y después reautenticar.
   - El router registra `TELECONTROL_APROBADO` con `exito=False` cuando falla.
   - Una contraseña incorrecta da 403 y el estado sigue en `simulacion_exitosa` [EJECUTADO](evidencia/e0/12_pytest_e0.out.txt).
4. **Bitácora del intento:** cada rechazo (403, 429, 400 o 404) queda en `bitacora_accesos` con `exito=False`, `estado_http` y `motivo`. La contraseña nunca se registra.

**Frontend (`[ESTIMACIÓN]`, no ejecutado):** el repo pide Node ≥24 <25 y en la máquina del spike hay Node 22. Ver `G-E0-08`.

**Hallazgo relacionado:** `aval_reglas.revocar` **no** reautentica [AQUALITY] src/api/services/aval_reglas.py:130. Sin embargo, `R-AUT-02.03` dice "Cumple" para "Avalar o revocar reglas". Ver `G-E0-40`. Arreglarlo cabe en E0, cuesta lo mismo que el punto 2 y se hace con `accion="la revocación del aval"`. Sigue la regla de no reabrir decisiones: lo dejo como hallazgo con la propuesta y que decida el coordinador.

### G-E0-21 · E0.2 Bitácora inmutable y encadenada

**Situación actual:**

- `aq_otorgar_rls()` [AQUALITY] alembic/versions/0016_organizaciones_rls.py:155 concede SELECT, INSERT, UPDATE y DELETE a `aquality_rls` sobre **todas** las tablas `r` y `p`, `bitacora_accesos` incluida.
- La función se vuelve a llamar desde tres sitios:
  - la migración [AQUALITY] alembic/versions/0016_organizaciones_rls.py:331;
  - el `init` [AQUALITY] src/scripts/migraciones.py:148-156, que después hace `REVOKE INSERT, UPDATE, DELETE ON organizaciones`;
  - la tarea de particiones.
- Por eso un simple `REVOKE` en una migración **no basta**: el siguiente `init` volvería a conceder los permisos.
- La bitácora se escribe con `sesion_de_sistema`, es decir, como dueño [AQUALITY] src/api/core/bitacora.py:82, src/api/core/bitacora.py:95.
- Tiene una FK `usuario_id → usuarios ON DELETE SET NULL` [AQUALITY] alembic/sql/0001_esquema_base.sql:3102.
- El patrón de inmutabilidad que se copia es `documentos_firmados_inmutable()` con su disparador `BEFORE UPDATE OR DELETE` [AQUALITY] alembic/versions/0010_documentos_firmados.py:79-102.

**Diseño de `0021_bitacora_inmutable` [EJECUTADO](evidencia/e0/migraciones/0021_bitacora_inmutable.py):**

1. **Tabla `aq_permisos_rls`:** `(tabla TEXT PK, permisos TEXT[] con CHECK de subconjunto de SELECT, INSERT, UPDATE y DELETE y no vacío, motivo TEXT)`. Lleva dos filas:
   - `bitacora_accesos` con `{SELECT,INSERT}`;
   - `organizaciones` con `{SELECT}`. Esta fila deja dentro de la función lo que hoy hace el `init` por fuera.
2. **`aq_otorgar_rls()` reescrita:** si la tabla está en `aq_permisos_rls`, hace `REVOKE ALL` y luego `GRANT` con su lista. Si no, mantiene el comportamiento de 0016. Correrla otra vez **no** devuelve UPDATE ni DELETE [EJECUTADO](evidencia/e0/02_bitacora_inmutable_y_cadena.out.txt). La prefijo `aq_` queda excluida igual que antes, así que la tabla no recibe permisos.
3. **Disparador `bitacora_accesos_inmutable()`:**
   - `BEFORE UPDATE OR DELETE` por fila y `BEFORE TRUNCATE` por sentencia.
   - Lanza la excepción con `ERRCODE = 'check_violation'`, igual que en `documentos_firmados`.
   - **Única excepción:** el `SET NULL` de la FK cuando se borra un usuario. Se reconoce porque `pg_trigger_depth() > 1`, `OLD.usuario_id` no es nulo, `NEW.usuario_id` es nulo y nada más cambia. Hoy hay pruebas que borran usuarios y el producto también los borra.
   - **Comprobado:**
     - el `SET NULL` funciona;
     - UPDATE y DELETE como `aquality_rls` dan `permission denied`;
     - como dueño dan `bitacora_inmutable: …`;
     - `TRUNCATE` se rechaza [EJECUTADO](evidencia/e0/02_bitacora_inmutable_y_cadena.out.txt).
4. El `downgrade` restaura la función de 0016 y el `REVOKE` sobre `organizaciones` que hacía el `init` [EJECUTADO](evidencia/e0/10_downgrade_y_upgrade.out.txt).

**Opcional, `0022_bitacora_encadenada`, compatible con REG [EJECUTADO](evidencia/e0/migraciones/0022_bitacora_encadenada.py):**

1. **Columnas nuevas:** `cadena_pos BIGINT`, `hash_anterior CHAR(64)` y `hash_fila CHAR(64)`, todas NOT NULL, con índice único sobre `cadena_pos`.
2. **`aq_hash_bitacora(...)`:** calcula `sha256(hash_anterior || '|' || jsonb_build_object(id, fecha en UTC con microsegundos, username, ip, accion, exito, recurso, detalle, organizacion_id)::text)` en hexadecimal. Deja **fuera** `usuario_id` para que el `SET NULL` no rompa la cadena. El usuario queda identificado igual por `username`, que es inmutable.
3. **Disparador `BEFORE INSERT`:** función `SECURITY DEFINER` con `search_path` fijo y `pg_advisory_xact_lock` global, para que dos inserciones no enlacen con la misma fila. Es `SECURITY DEFINER` porque la última fila puede ser de otra organización.
4. **`aq_verificar_bitacora()`:** devuelve `(cadena_pos, id, problema)` con `'enlace roto'` o `'hash alterado'`. La migración le hace `REVOKE` a PUBLIC.
5. **Relleno:** las filas existentes se rellenan en orden de `id`.
6. **Comprobado:**
   - la cadena queda íntegra (0 problemas);
   - una alteración hecha con el disparador desactivado se detecta (`hash alterado`);
   - el `SET NULL` no rompe la cadena;
   - todo sobrevive a un ciclo de downgrade y upgrade [EJECUTADO](evidencia/e0/02_bitacora_inmutable_y_cadena.out.txt), [EJECUTADO](evidencia/e0/10_downgrade_y_upgrade.out.txt).

**Compatibilidad con el contrato REG** (`registro_agente`, de `10-TRANSVERSAL`):

- Usa los mismos nombres de columna, `hash_anterior` y `hash_fila`, el mismo SHA-256 en hexadecimal y el mismo patrón de disparador.
- `[ESTIMACIÓN]` REG puede reutilizar tal cual `pg_advisory_xact_lock(hashtext('<tabla>_cadena'))` y la forma de `aq_verificar_bitacora()`.
- **Límite que hay que decir:** el dueño del esquema puede desactivar el disparador y **recalcular toda la cadena**. La cadena solo detecta alteraciones del dueño si el último `hash_fila` se ancla fuera de la base: en un documento firmado, en el respaldo o en un registro externo. Recomiendo dejar ese anclaje periódico en el diseño de REG (`G-E0-42`).

**Pruebas que hay que ajustar con E0.2:**

- `tests/test_f07_respaldos.py:287` y `:396` borran filas de la bitácora. Con el disparador fallan [EJECUTADO](evidencia/e0/13_pytest_bitacora_sin_ajustar.out.txt).
- La limpieza de `tests/test_f10a_servicios.py:84-90` también borra filas.
- En los tres casos, desactivar el disparador con `ALTER TABLE … DISABLE TRIGGER tr_bitacora_accesos_inmutable` alrededor del `DELETE`. Es el mismo recurso que ya usan las pruebas con `documentos_firmados`. Ajuste validado en `test_f10a` [EJECUTADO](evidencia/e0/parches/diff_tests.patch).
- Las pruebas que borran usuarios (`test_semana1_seguridad`, `test_f27b_usuarios`) pasan sin cambios [EJECUTADO](evidencia/e0/13_pytest_bitacora_sin_ajustar.out.txt).

### G-E0-22 · E0.3 Teselas con RLS

**Situación actual:**

- Martin 1.16.1 conecta con `connection_string: ${DATABASE_URL}` [AQUALITY] martin/config.yaml:26.
- En producción esa URL es la del dueño del esquema [AQUALITY] docker-compose.prod.yml:447. En el contenedor ese rol es superusuario con BYPASSRLS. Ver `G-E0-45`.
- Caddy aplica `forward_auth` contra `/api/v1/auth/teselas` en **cada** tesela antes de pasarla a Martin [AQUALITY] Caddyfile:61-65.
- `teselas.autorizar` solo **autoriza**: compara `?red=` y `?org=` con `aq_redes_visibles()` [AQUALITY] src/api/services/teselas.py:45-75.
- Las funciones `mvt_red_nodos` y `mvt_red_tuberias` filtran por `query->>'red'` u `query->>'org'` y son `SECURITY INVOKER`.

  Con el dueño, una consulta forjada lee cualquier organización si `forward_auth` falla o se salta. El spike lo comprobó: como dueño, la tesela `?org=B` pedida por un usuario de A trae 104 bytes con el nudo de B [EJECUTADO](evidencia/e0/05_teselas_rls.out.txt).
- El puerto de Martin además se publica en el anfitrión: `127.0.0.1:${PUERTO_MARTIN:-3100}:3000` [AQUALITY] docker-compose.prod.yml:450. Cualquier proceso local que llegue a ese puerto salta `forward_auth`. El ADR dice lo contrario: "Martin sigue solo en la red interna de los contenedores" [AQUALITY] docs/adr/0016-organizaciones-y-rls.md:79.

**Qué recibe una función fuente de Martin:** solo `z`, `x`, `y` y un JSON opcional `query` con los parámetros de la cadena de consulta. La documentación no menciona cabeceras ni variables de sesión [DOC: https://raw.githubusercontent.com/maplibre/martin/martin-v1.16.1/docs/content/sources-pg-functions.md, consultado 2026-12-12]. Conclusión: Martin no puede fijar `app.organizacion_id` por petición.

**Opciones comparadas:**

| Opción | Cómo | Protege si falla `forward_auth` | Costo y riesgo |
|---|---|---|---|
| **A. Rol de Martin sin BYPASSRLS** | Rol `aquality_martin` con LOGIN, sin BYPASSRLS, con EXECUTE solo sobre las funciones `mvt_*`. Como Martin no fija la organización, la función tendría que **deducirla** de un *ticket* firmado (HMAC) que la API pone en la URL y que una función `SECURITY DEFINER` verifica con una clave guardada en la base | Sí, si el ticket es correcto | Criptografía en SQL (pgcrypto) que no existe hoy. El ticket viaja en la URL y queda en registros y en la caché de Martin, que es por URL. Además, `set_config` dentro de una función `STABLE` es frágil. `[NO VERIFICADO]`: no se probó en el spike por su complejidad |
| **B. Teselas por la API** (recomendada) | Endpoint `GET /api/v1/teselas/{fuente}/{z}/{x}/{y}?red=&org=&v=` que ejecuta `SELECT mvt_red_<capa>(z,x,y,query)` **dentro del contexto RLS de la sesión** (`get_current_user` ya fija la organización [AQUALITY] src/api/core/security.py:422) | **Sí**: la RLS vacía la tesela aunque la consulta venga forjada | Quita Martin y `forward_auth` del camino de las teselas. Hoy cada tesela ya hace una autenticación completa en la API; con B se hace esa misma autenticación más una consulta, en lugar de autenticación, salto a Martin y consulta. Se pierde la caché en memoria de Martin; la reemplaza la caché HTTP privada, con `v=teselas_version` en la URL. Pesa sobre el pool de la API (ver `G-E0-25`) |
| **C. Filtrar en Caddy** | Más reglas en `forward_auth` | **No**: es la protección que ya existe y la que `R-EST-03.04` pide reforzar | No resuelve la brecha |

**Recomendación: B.** Comprobado en el spike, con un endpoint mínimo montado sobre la app real (login, sesión y RLS):

- un administrador de la organización inicial que pide la tesela de la red de B, por `?red=` o por `?org=`, recibe **HTTP 200 con 0 bytes**;
- un usuario de B recibe 104 bytes `application/vnd.mapbox-vector-tile`;
- sin sesión, la respuesta es 401 [EJECUTADO](evidencia/e0/16_teselas_por_api_pytest.out.txt).

A nivel SQL, la misma tesela forjada da 0 bytes como `aquality_rls` y 104 como dueño [EJECUTADO](evidencia/e0/05_teselas_rls.out.txt).

**Diseño de B:**

1. **Router nuevo `src/api/routers/teselas.py`.** Solo acepta las fuentes de `teselas.FUNCIONES` [AQUALITY] src/api/services/teselas.py:32, para no interpolar nada que no esté en la lista blanca. Valida `z` entre 0 y 22 y `x`, `y` dentro de `2^z`. Pasa a la función un JSON con `red` o `org`. Responde así:
   - `Response(media_type="application/vnd.mapbox-vector-tile")`;
   - `Cache-Control: private, max-age=<s>`. Con `private`, ninguna caché compartida guarda una tesela de una organización.
   - Puede devolver 204 si la tesela está vacía `[ESTIMACIÓN]`.
2. **`teselas.autorizar`** se sigue llamando dentro del endpoint para conservar los 403 legibles ("La red pedida no es de su organización"). La RLS queda como segunda barrera, la que importa si la autorización falla.
3. **Caddy:** `handle_path /tiles/*` pasa a reescribir hacia `/api/v1/teselas{path}` y hacer `reverse_proxy` a la API, sin `forward_auth`. Así el frontend no cambia: `AQUALITY_MARTIN_URL: /tiles` [AQUALITY] docker-compose.prod.yml:471, `urlTeselas` [AQUALITY] frontend/aquality-web/src/lib/maplibre/styles.ts:43-51. `[ESTIMACIÓN]`: la sintaxis exacta de Caddy no se ejecutó.
4. **Martin** sale del camino de producción. Sus funciones de la base se reutilizan tal cual. Quitar el servicio o dejarlo solo en desarrollo es parte de un ADR nuevo que reemplaza a `docs/adr/0004-martin-teselas.md` en lo que toca a teselas con datos de organización. Ver `G-E0-43`.
5. **Hagan lo que hagan** (en A, B o mientras tanto), se quita la publicación del puerto en `docker-compose.prod.yml:448-450`.

**Costo medido:** con la red de prueba `cerete` (19 nudos), cada tesela tarda entre 1 y 30 ms en la base [EJECUTADO](evidencia/e0/14_teselas_tiempo.out.txt). **No es representativo** de una red de 5.000 nudos. La medición con carga va a la línea base del servidor (`R-BRE-12`, `G-E0-30`).

### G-E0-23 · E0.4 "Orden registrada", nunca "ejecutado"

**Situación actual:**

- `@router.post(".../aprobar", summary="Aprobar y ejecutar comando SCADA")` [AQUALITY] src/api/routers/scada_control.py:130.
- `return {"mensaje": "Comando aprobado y ejecutado", **orden, "estado": "ejecutado"}` [AQUALITY] src/api/routers/scada_control.py:155.
- `UPDATE comandos_scada SET estado = 'ejecutado', ejecutado_en = NOW()` [AQUALITY] src/api/services/telecontrol.py:168.
- `ESTADOS_FINALES` [AQUALITY] src/api/services/telecontrol.py:25.
- El WebSocket consulta `estado = 'ejecutado'` [AQUALITY] src/api/services/telecontrol.py:227-240.
- El CHECK de estados en el esquema base [AQUALITY] alembic/sql/0001_esquema_base.sql:604.
- README y plan ya dicen "Orden registrada" [AQUALITY] README.md:152, docs/proximos-pasos/PLAN_MAESTRO.md:76 (`R-CON-08`).

**Diseño:**

1. **Migración `0023_orden_registrada`** [EJECUTADO](evidencia/e0/migraciones/0023_orden_registrada.py):
   - cambia el estado `ejecutado` por `orden_registrada` en el CHECK y en los datos;
   - renombra `ejecutado_en` a `registrada_en`;
   - agrega `aprobado_por INTEGER REFERENCES usuarios(id) ON DELETE SET NULL`;
   - el downgrade revierte todo.

   Una fila con `ejecutado` pasa a `orden_registrada` con su fecha. Después el CHECK rechaza `ejecutado`. El downgrade la devuelve a `ejecutado` [EJECUTADO](evidencia/e0/11_datos_orden_registrada.out.txt).
2. **Servicio y router:**
   - `ESTADOS_FINALES` incluye `orden_registrada`;
   - las columnas de `_COLUMNAS` y `_comando()` pasan a `registrada_en` y `aprobado_por`;
   - el WebSocket pasa a `registrada_en`;
   - el registro de log dice "orden %d aprobada y registrada";
   - el `summary` dice "Aprobar y registrar una orden de telecontrol";
   - la respuesta es `{"mensaje": "Orden registrada", …, "estado": "orden_registrada"}`.

   `ComandoResponse` cambia `ejecutado_en` por `registrada_en` y `aprobado_por` [EJECUTADO](evidencia/e0/parches/diff_src.patch).
3. **Prueba de CI que pide el roadmap** ("la respuesta de telecontrol no contiene 'ejecutado'"): una prueba de API que recorre la respuesta de `/aprobar`, `/comandos` y `/comandos/{id}` y comprueba que la subcadena `ejecutad` no aparece en ningún valor ni en ninguna clave `[ESTIMACIÓN]`. La prueba de servicio equivalente ya pasa en el spike [EJECUTADO](evidencia/e0/12_pytest_e0.out.txt).
4. **Frontend:** ver `G-E0-08`.
5. **Pruebas que cambian:**
   - `tests/test_f10a_servicios.py:358-368` (ajustada y aprobada en el spike);
   - `tests/test_semana1_api_datos_reales.py:147-148`, que hace `aprobar` sin cuerpo y espera `"ejecutado"`. Hay que pasar `json={"password": …}` y esperar `"orden_registrada"`. `[NO VERIFICADO]`: esta prueba depende de la simulación WNTR en Celery y en el spike no había worker.

### G-E0-24 · E0.5 Token de GitHub en el historial: **CERRADO**

**Constancia (2026-12-12).** Corrección del usuario, transmitida por el coordinador:

> El token de GitHub que quedó en el historial (R-EST-03.05, E0.5) ya no existe en la cuenta del dueño.

Origen de la brecha:

- archivo `docs/archive/agents/mcp_servers_template.json`;
- commits `b5eee99`, que lo agregó, y `4c576fe`, que lo borró;
- hallazgo de F24c [AQUALITY] docs/proximos-pasos/PLAN_MAESTRO.md:1188.

Si el token no existe, ya no da acceso. El criterio 7 de `R-ETA-00` ("el usuario confirma que el token está revocado") queda cumplido con esta constancia. `R-EST-03.05` cuenta como cerrada para `R-COMP-01`.

- **Trabajo de código:** ninguno.
- **Recomendación residual, opcional; solo si el usuario lo decide:**
  - limpiar el historial con una reescritura (por ejemplo `git filter-repo`) y un *force-push*. Cambia todos los SHA posteriores, incluidos los que cita `PLAN_MAESTRO.md`, y obliga a reclonar;
  - o registrar la huella en `.gitleaksignore` con un comentario que diga que el token no existe, si algún día se analiza el historial completo.

  **Esta guía no hace ninguna de las dos.** El CI actual solo analiza el árbol y los commits de la PR, según el registro de F24c [AQUALITY] docs/proximos-pasos/PLAN_MAESTRO.md:1188, así que no se rompe.

### G-E0-25 · E0.6a `statement_timeout` en el pool

**Situación actual:**

- `crear_engine(DATABASE_URL, pool_size=20, max_overflow=10, …)` sin límite de tiempo [AQUALITY] src/api/core/database.py:54-60.
- `crear_engine` combina los `connect_args` del llamador con el `cursor_factory` [AQUALITY] src/api/core/conexion.py:59.
- `Settings` no tiene ninguna opción de tiempo límite.

**Diseño:**

1. **Variable `DB_STATEMENT_TIMEOUT_MS`:** `database.py` la lee y, si es mayor que 0, pasa `connect_args={"options": f"-c statement_timeout={ms}"}`. El spike comprobó que el límite corta `pg_sleep(3)` a los 1,5 s en los modos sistema y organización, es decir, **después** de `set_config('role','aquality_rls')`. También comprobó que `SET LOCAL statement_timeout = 0` lo anula dentro de una transacción [EJECUTADO](evidencia/e0/08_statement_timeout.out.txt).
2. **No usar `ALTER ROLE aquality_rls SET statement_timeout`.** No se aplica con `SET ROLE` ni con `set_config('role')`. El spike lo comprobó: `timeout=0` con `ALTER ROLE` a 1 s [EJECUTADO](evidencia/e0/08_statement_timeout.out.txt). Ver `G-E0-46`.
3. **Valores por servicio en Compose** `[ESTIMACIÓN]`:
   - API, unos 30 s: hoy `/health` y las teselas por la API son consultas cortas;
   - workers de simulación y calibración, 0 (sin límite) o un valor alto, porque sus tareas ya tienen `time_limit` en Celery [AQUALITY] src/core/celery_app.py:66-67;
   - BI, que ya trae su propio límite de 5 s en `grafana_bi` (`G-E0-28`).

   Cualquier tarea que necesite más que su servicio usa `SET LOCAL`.
4. **Error que ve el cliente:** `QueryCanceled` (SQLSTATE `57014`) [EJECUTADO](evidencia/e0/08_statement_timeout.out.txt). `[ESTIMACIÓN]`: un manejador lo traduce a 503 con "La consulta tardó demasiado"; no se ejecutó.

### G-E0-26 · E0.6b Cuentas de servicio

**Situación actual:**

- La ingesta de telemetría solo acepta una sesión humana: `require_role(["admin","ingeniero"])` [AQUALITY] src/api/routers/telemetria.py:106-122.
- `token_de_request` lee primero la cookie y después el Bearer [AQUALITY] src/api/core/security.py:369-378.
- `usuario_desde_token` fija la RLS de la organización del usuario [AQUALITY] src/api/core/security.py:422.
- El limitador de login está en Redis, con un guion Lua [AQUALITY] src/api/core/sesiones.py:176.
- El `RateLimiter` de `rate_limit.py` guarda los contadores en memoria y solo se usa para `/health` [AQUALITY] src/api/core/rate_limit.py:32.

**Diseño, que es el contrato para E2, E3, E4 y E5 (`G-E0-37`):**

1. **Tabla `cuentas_servicio`** (migración `0024`, `G-E0-34`):
   - se guarda solo el SHA-256 del token;
   - el disparador permite cambiar solo `ultimo_uso_en` y, una vez, la revocación;
   - la tabla tiene RLS por organización.
2. **Token:**
   - se genera como `"aqs_" + secrets.token_urlsafe(32)`;
   - se guarda `hashlib.sha256(token).hexdigest()` y un prefijo visible de 12 caracteres para reconocerlo en los listados;
   - se muestra **una sola vez**, en la respuesta de creación.

   El spike comprobó que la base guarda el hash y no el token [EJECUTADO](evidencia/e0/07_cuentas_servicio_pytest.out.txt).
3. **Autenticación** con `autenticar(token)`:
   - busca por hash en modo sistema, porque todavía no se conoce la organización. Sigue el mismo patrón que `usuario_desde_token`;
   - exige `revocada_en IS NULL`, `expira_en` vigente y la organización activa;
   - anota `ultimo_uso_en` como máximo una vez por minuto;
   - fija `rls.fijar(rls.de_organizacion(org, None))`: modo organización sin usuario, así que la cuenta ve todas las redes de su organización (ver `G-E0-47`).

   La búsqueda es por el hash de un token de 256 bits, con índice único. No hay comparación de secretos en Python que pueda filtrar información por tiempos.
4. **Dependencia `requiere_cuenta_servicio(alcance)`:**
   - es asíncrona, igual que `get_current_user`, para que el `ContextVar` llegue a los endpoints síncronos;
   - responde 401 si la credencial no es válida y 403 si falta el alcance;
   - responde 429 tras 20 fallos por IP en 15 minutos, con el guion `_LUA_FALLO` y la clave `aq:servicio:fallos:ip:{ip}`.

   El spike comprobó el ciclo completo:
   - la cuenta de B lee la red de B como `aquality_rls`;
   - un token inventado da 401;
   - una cuenta sin el alcance da 403;
   - una cuenta revocada da 401;
   - otra organización no ve ni revoca las cuentas;
   - el fallo número 21 da 429 [EJECUTADO](evidencia/e0/07_cuentas_servicio_pytest.out.txt), con el módulo [spike_cuentas_servicio.py](evidencia/e0/scripts/spike_cuentas_servicio.py).
5. **Ingesta de telemetría:** pasa a una dependencia combinada `usuario_o_cuenta(["admin","ingeniero"], "telemetria:escribir")` `[ESTIMACIÓN]`. Si la cabecera es `Authorization: Bearer aqs_…`, usa la cuenta. Si no, usa el camino de usuario de siempre.

   Es necesario porque `token_de_request` + `decode_token` daría 401 con un token `aqs_`, que no es un JWT. Por eso el prefijo se revisa **antes** de intentar el JWT.

   `telemetria_ingesta.ingerir(db, lecturas)` no recibe el usuario [AQUALITY] src/api/routers/telemetria.py:122. `[NO VERIFICADO]`: no se comprobó si alguna tabla de la ingesta exige `app.usuario_id`.
6. **Bitácora:**
   - acciones nuevas `CUENTA_SERVICIO_CREADA`, `CUENTA_SERVICIO_REVOCADA` y `CUENTA_SERVICIO_RECHAZADA`, esta última para el 401 y el 429;
   - un parámetro opcional `organizacion_id` en `bitacora.registrar` [AQUALITY] src/api/core/bitacora.py:82, porque una cuenta no tiene `usuario_id` del que el disparador deduzca la organización;
   - el detalle lleva `cuenta_servicio_id` y nunca el token ni su hash.

   `[ESTIMACIÓN]`: no se ejecutó.
7. **Endpoints de administración:** ver `G-E0-06`. Son solo para el administrador y piden reautenticación para crear y para revocar.

## G-E0-27 · E0.7 Landing: cifras y logos no medidos (inventario)

La landing vive en `frontend/aquality-landing/` (Vite + React). Ningún Compose, CI, Caddyfile ni Makefile la menciona (verificado con `grep`), así que hoy no se despliega desde el repo. Aplico la opción de `R-DEC-10`: corregirla sin ninguna cifra no medida. Todas las rutas son relativas a `frontend/aquality-landing/src/components/`.

| # | `[AQUALITY]` ruta:línea | Qué dice | Problema | Acción |
|---|---|---|---|---|
| L1 | `sections/SocialProofSection.tsx:4-14`, `:37` | "Confían en Aquality Platform" con 9 prestadores (Acueducto de Bogotá, EPM, EMCALI, Triple A, Aguas de Cartagena, EMPAS, Acuavalle, IBAL, Empocaldas) | No hay ningún cliente; el piloto aún no tiene operador (`R-DEC-02`). Uso de marcas ajenas | **Quitar la sección entera** |
| L2 | `sections/SocialProofSection.tsx:46`, `:52` | Los logos se piden en cada visita a `t3.gstatic.com/faviconV2` y, si fallan, a `ui-avatars.com` | Además de lo anterior, filtra a terceros las visitas de la página | Se quita junto con L1 |
| L3 | `sections/AISection.tsx:20-21` | "95 %. Precisión en predicción de caudal" | No medido; N-HiTS está apagado por defecto (roadmap, §Qué es Aquality hoy) | Quitar |
| L4 | `sections/AISection.tsx:24-25` | "< 1hr. Tiempo de detección de anomalías" | No medido | Quitar |
| L5 | `sections/AISection.tsx:13`, `:16` | "La IA que predice lo que aún no pasó", "anticipa roturas … con alta precisión" | Afirmación sin evidencia; la IA está apagada | Reescribir sin promesa de precisión o quitar la sección hasta E1 |
| L6 | `sections/BalanceSection.tsx:18`, `:22`, `:26` | "12.4M m³", "9.1M m³", "IANC 26.6 %" | Cifras de ejemplo que se leen como reales | Rotular "ejemplo ilustrativo" o quitar |
| L7 | `sections/FeatureGridSection.tsx:6` | "predecir la demanda … con alta precisión" | No medido | Quitar "con alta precisión" |
| L8 | `sections/FeatureGridSection.tsx:11` | "calcula el IANC … en segundos" | Sin medición publicada | Quitar "en segundos" o medirlo |
| L9 | `sections/FeatureSplitSection.tsx:7`, `sections/FeatureGridSection.tsx:31` | "validar maniobras críticas en tiempo real", "Opera válvulas y bombas de forma remota" | El telecontrol es un **registro de órdenes** (`R-CON-08`, `G-E0-23`) | Reescribir: "registra órdenes con simulación previa; no actúa sobre equipos" |
| L10 | `sections/FeatureSplitSection.tsx:12` | "con precisión milimétrica en campo" | Sin medición; la calibración solo escala demandas | Quitar |
| L11 | `sections/FeatureSplitSection.tsx:17` | "aísla automáticamente el área" | El producto identifica el área afectada; no actúa | Reescribir |
| L12 | `sections/HeroSection.tsx:25`, `:29` | "Agente de IA para Redes de Acueducto", "La plataforma de IA" | Aún no hay ningún agente (E3 viene después de `R-COMP-01`) | Reescribir sin "agente" hasta E3 |
| L13 | `sections/HeroSection.tsx:42-43` | El botón "Ver Demo" enlaza a `https://qatium.app` | Lleva a otro producto | Quitar o enlazar a una demo propia |
| L14 | `sections/EpanetSection.tsx:9`, `:12` | "Gemelo Digital en Minutos", "viva al instante" | Sin medición | Quitar el tiempo o medir la importación |
| L15 | `sections/SimulationSection.tsx:36` | "aumenta la demanda un 20 %" | Es un ejemplo, no una cifra del producto | Mantener (no afirma resultados) |
| L16 | `layout/Footer.tsx:14`, `:45` | "by The Blue Company", "© … The Blue Company" | El repo firma como "Aquality S.A.S. (en constitución)" | Pregunta al usuario (`G-E0-48`) |
| L17 | `sections/ShowcaseSection.tsx:85-86` | "Falta la imagen …" | Texto de desarrollo visible | Poner la captura o quitar el bloque |

**Criterio de cierre** (`R-ETA-00`, punto 8): la landing no contiene ninguna cifra sin fuente medida. **Comando** `[ESTIMACIÓN]`: un `grep -nE "[0-9]+ ?%|[0-9]+(\.[0-9]+)?M|< ?1 ?hr"` sobre `frontend/aquality-landing/src` que devuelva vacío, más la revisión manual de las filas L5 a L14, porque una afirmación sin número no se encuentra con `grep`. La landing no tiene pruebas en el repo.

## G-E0-28 · E0.8 Vistas BI en Alembic

**Situación actual:**

- `sql/legacy/010_bi_materialized_views.sql` y `011_bi_readonly_user.sql` nunca entraron en la cadena [AQUALITY] src/scripts/esquema_legado.py:35-39.
- `011` crea `grafana_bi` con una **contraseña fija en el archivo** [AQUALITY] sql/legacy/011_bi_readonly_user.sql:5. Ver `G-E0-44`.
- La tarea de refresco existe [AQUALITY] src/api/tasks/bi_refresh_tasks.py:14-41 y es del *beat*, así que corre en modo sistema [AQUALITY] src/core/celery_app.py:235.
- El datasource de Grafana conecta con el usuario `grafana_bi` y la contraseña **principal** `${POSTGRES_PASSWORD}` [AQUALITY] grafana/provisioning/datasources/bi-postgres.yml:9-11.

**Diseño de `0025_vistas_bi`** [EJECUTADO](evidencia/e0/migraciones/0025_vistas_bi.py):

1. **Seis vistas materializadas** con los nombres que ya refresca la tarea:
   - todas con `red_id`, `organizacion_id`, fechas cortadas en `America/Bogota` y el índice único que exige `CONCURRENTLY`;
   - se escriben contra el esquema real: `created_at`, `periodo_ano AS periodo_anio`;
   - **sin** puntaje de riesgo, porque el esquema no lo tiene;
   - el porcentaje de muestras que no cumplen se llama `pct_muestras_no_cumplen` y **no** "IRCA" (`G-E0-44`).
2. **`ALTER FUNCTION presion_minima_red(integer) SET search_path = public, pg_temp`.** Desde PostgreSQL 17, `CREATE` y `REFRESH MATERIALIZED VIEW` evalúan las funciones con un `search_path` seguro. Sin este ajuste la creación falla con `relation "redes" does not exist … during inlining` [EJECUTADO](evidencia/e0/01_upgrade_0020_a_0025.out.txt).
3. **Rol `grafana_bi`:**
   - `NOLOGIN` y sin contraseña en la migración;
   - `ALTER ROLE grafana_bi SET statement_timeout='5s'`;
   - `CONNECT`, `USAGE`, `SELECT` sobre las seis vistas;
   - de `redes`, solo las columnas `id, codigo, nombre, activo, organizacion_id`, con la política `aq_bi_lectura`.
4. **Comprobado:**
   - las seis vistas se refrescan con `CONCURRENTLY`, tanto a mano como con `refrescar_vistas_bi()`;
   - `aquality_rls` **no** puede leerlas;
   - `grafana_bi` lee las vistas y las columnas permitidas de `redes`;
   - `grafana_bi` no puede leer `SELECT * FROM redes`, `usuarios` ni `bitacora_accesos`;
   - `pg_sleep(6)` se corta a los 5 s [EJECUTADO](evidencia/e0/09_vistas_bi.out.txt).
5. **El `init`** pone `LOGIN PASSWORD :p` con la variable `GRAFANA_BI_PASSWORD` si está definida. `ALTER ROLE … PASSWORD :p` con parámetro funciona con `ClientCursor` [EJECUTADO](evidencia/e0/09_vistas_bi.out.txt). El datasource pasa a `${GRAFANA_BI_PASSWORD}`.
6. **Tableros** `[ESTIMACIÓN]`, sin ejecutar Grafana:
   - cambiar los paneles que usan `irca_pct` y `riesgo_alto`;
   - revisar la variable `$__red_id`, que no es una variable integrada de Grafana y parece rota (`G-E0-44`).

**Choque con un invariante de F13** (descubierto en el spike): la prueba `test_las_vistas_usan_los_permisos_de_quien_consulta` exige `security_invoker` también para las vistas materializadas (`relkind 'm'`) [AQUALITY] tests/test_f13_organizaciones.py:344-353. Una vista materializada no admite `security_invoker`. Opciones, a decidir por el coordinador (`G-E0-43`):

- **Opción 1, la ejecutada:** ajustar el invariante a lo que protege, es decir, que ninguna vista materializada sea legible por `aquality_rls`. Pasa [EJECUTADO](evidencia/e0/12_pytest_e0.out.txt).
- **Opción 2:** vistas normales `security_invoker` con políticas para `grafana_bi` sobre las tablas base. Es más costosa por consulta y no cabe en el refresco actual.

## G-E0-29 · E0.9 Verificación de F24d en el PC (la hace el usuario)

Situación: el commit de fusión dice "F11–F24d verificadas en el PC", pero el plan dice "falta la verificación M2 en el PC" [AQUALITY] docs/proximos-pasos/PLAN_MAESTRO.md:199. No hay informe de F24d en `docs/verificaciones/`, que solo tiene `2026-12-12-m2/`, `2026-12-12-m2b/` y `f24c-fps-mapa.md` (`R-EST-04.01`, `R-CON-15`).

**Dónde va el informe:** `docs/verificaciones/<fecha>-m2-f24d/INFORME.md`, con la misma estructura que `docs/verificaciones/2026-12-12-m2b/INFORME.md`:

- equipo;
- tabla "Resultado por punto";
- E2E fallidas, una por una;
- mediciones;
- defectos `D-M2c-n`;
- estado final.

Los registros completos se quedan fuera del repo, como en M2b.

**Lista de verificación**, sacada de "Para la verificación M2 en el PC" [AQUALITY] docs/proximos-pasos/PLAN_MAESTRO.md:1162-1169 y de `f24c-fps-mapa.md`:

| # | Paso | Qué se anota |
|---|---|---|
| V1 | Actualizar a la rama con F24d. El `init` no trae migraciones nuevas y el Compose crea el volumen `cache_cierre` | `rc` del `init` y de `up -d`; todos los servicios `healthy` |
| V2 | `make humo` (`scripts/humo_produccion.sh`, [AQUALITY] Makefile:50-51) | Resultado línea por línea |
| V3 | Recalcular la confianza de la red de unos 5.000 nudos | Etapas `[CONFIANZA] … etapas (s)` del log; tiempo total; que la API responda durante el cálculo (`R-MED-02`) |
| V4 | Cierre en frío después de `up -d`: segundo cierre de la misma red tras recrear el worker | Que reutiliza la base de `cache_cierre`; segundos |
| V5 | PDF del plan de visitas con muchas alertas | Que genera (D-M2b-1) |
| V6 | Auditoría Z1/Z4 mirando la tabla de impacto | Grupos de cruces primero; columnas "Aumento (área nueva)" y "Variación neta" |
| V7 | `frontend/aquality-web/e2e/contenedor.sh` (la suite completa) | ✓/✗ por prueba |
| V8 | `/mapa` con v9 y con la red de 5.000 en Chrome con GPU | `dataset.aqFlujo` y, en modo medición, `dataset.aqFlujoFps` en reposo, con y sin la capa de nudos ([AQUALITY] docs/verificaciones/f24c-fps-mapa.md, "Pendiente en el PC") |
| V9 | Volver a tomar las capturas `04-auditoria` y `02-anadir-red` | Capturas nuevas |
| V10 | El QR de firma leído con un teléfono (`R-EST-04.02`) | Que abre la verificación pública |

El punto 6 de esa lista del plan ("revocar el token de GitHub") **ya no aplica** (`G-E0-24`).

## G-E0-30 · Requisitos que no son código (salidas de `R-ETA-00`)

| # | Requisito | Responsable | Evidencia de cierre |
|---|---|---|---|
| N1 | Servidor con dominio y HTTPS (Caddy), según `R-DEC-05` | Usuario (y operador, si el servidor es suyo) | El dominio responde por HTTPS y `make humo` pasa contra él |
| N2 | Cuentas reales por rol; 0 cuentas de demostración en la organización del piloto | Administrador del piloto (usuario) | Consulta de `usuarios` por organización y rol en el informe |
| N3 | Aval de reglas: el 100 % de las reglas activas avaladas, **incluida `R-67d1dbf676d2`** (`R-EST-04.05`) | Ingeniero competente (firma con reautenticación) | Listado de `avales_reglas` vigentes frente a reglas activas |
| N4 | Red del operador cargada; calibración aprobada **con reautenticación** (E0.1); MAE real sobre los puntos de campo (`R-DEC-07`); nudos en N3 con lecturas reales | Ingeniero del piloto | Informe de calibración con el MAE |
| N5 | Convenio de datos bajo la Ley 1581/2012 y el Decreto 1377/2013: Aquality como **Encargado**, contrato de transmisión (art. 25 del D. 1377) (`R-MER-04.07`) | Usuario y operador (revisión jurídica) | Contrato firmado y archivado **fuera del repositorio** |
| N6 | Acta del operador que acepta el piloto | Operador | Acta firmada fuera del repositorio (`R-COMP-01`) |
| N7 | Línea base en el servidor: cierre, banda de confianza, auditoría, memoria y teselas por la API con carga (`R-BRE-12`) | Usuario e ingeniero | Informe `docs/verificaciones/<fecha>-piloto/` |
| N8 | Verificación de F24d en el PC (`G-E0-29`) | Usuario | Informe de `G-E0-29` |
| N9 | Token de GitHub | — | **Cerrado** con la constancia de `G-E0-24` |

## G-E0-04 · Archivos a crear y a modificar

**Crear:**

- `alembic/versions/0021_bitacora_inmutable.py` (`G-E0-31`);
- `alembic/versions/0022_bitacora_encadenada.py` (`G-E0-32`, opcional);
- `alembic/versions/0023_orden_registrada.py` (`G-E0-33`);
- `alembic/versions/0024_cuentas_servicio.py` (`G-E0-34`);
- `alembic/versions/0025_vistas_bi.py` (`G-E0-35`);
- `src/api/core/cuentas_servicio.py` (base: [spike](evidencia/e0/scripts/spike_cuentas_servicio.py));
- `src/api/schemas/cuentas_servicio.py` y `src/api/routers/cuentas_servicio.py` `[ESTIMACIÓN]`;
- `src/api/routers/teselas.py` (si se elige la opción B de E0.3; base: [spike](evidencia/e0/scripts/test_e0_spike_teselas_api.py)) `[ESTIMACIÓN]`;
- pruebas `tests/test_e0_reautenticacion.py`, `test_e0_bitacora.py`, `test_e0_teselas.py`, `test_e0_cuentas_servicio.py` y `test_e0_telecontrol_texto.py` `[ESTIMACIÓN]`;
- en el frontend, `src/components/auth/CampoReautenticacion.tsx` `[ESTIMACIÓN]`;
- `docs/adr/0018-teselas-por-la-api.md`. Uso el siguiente número libre después de `0017` `[ESTIMACIÓN]`: verificar la numeración al escribirlo;
- `docs/verificaciones/<fecha>-m2-f24d/INFORME.md` (lo escribe el usuario, `G-E0-29`).

**Modificar** (ejecutado en la copia del spike, salvo lo marcado; diff en [diff_src.patch](evidencia/e0/parches/diff_src.patch) y [diff_tests.patch](evidencia/e0/parches/diff_tests.patch)):

- `src/api/services/firma.py`: el argumento `accion`.
- `src/api/schemas/calibracion.py`, `src/api/services/calibracion.py` y `src/api/routers/calibration.py`.
- `src/api/schemas/telecontrol.py`, `src/api/services/telecontrol.py` y `src/api/routers/scada_control.py`.
- `src/api/core/database.py`: `DB_STATEMENT_TIMEOUT_MS` `[ESTIMACIÓN]`.
- `src/api/core/bitacora.py`: las acciones nuevas y el parámetro `organizacion_id` `[ESTIMACIÓN]`.
- `src/api/routers/telemetria.py`: `usuario_o_cuenta` `[ESTIMACIÓN]`.
- `src/api/main.py`: incluir los routers nuevos `[ESTIMACIÓN]`.
- `src/scripts/inicializar_plataforma.py` o `src/scripts/migraciones.py`: la contraseña de `grafana_bi` desde la variable `[ESTIMACIÓN]`. El `REVOKE` sobre `organizaciones` del `init` pasa a ser redundante con `aq_permisos_rls`; se deja por compatibilidad.
- `martin/config.yaml`, `Caddyfile`, `docker-compose.prod.yml`, `docker-compose.yml`: ver `G-E0-10`.
- `grafana/provisioning/datasources/bi-postgres.yml` y los tableros de `grafana/`.
- Frontend (`G-E0-08`): `ValveControl.tsx`, `ControlPanel.tsx`, `useTelecontrol.ts`, `CalibracionPanel.tsx`, `useCalibracion.ts`, y opcionalmente `DocumentosFirma.tsx`, `AvalReglas.tsx` e `ImpactoExistentes.tsx` para usar el componente compartido.
- Pruebas: `tests/test_f10a_servicios.py`, `test_semana2_aprobacion.py`, `test_f06_calibracion.py` y `test_f13_organizaciones.py` (ejecutadas); `test_f07_respaldos.py` y `test_semana1_api_datos_reales.py` `[ESTIMACIÓN]`; la E2E `frontend/aquality-web/e2e/aquality.spec.ts:455-472`, test 15, que necesita llenar la contraseña cuando `E2E_APROBAR_CALIBRACION=1` `[ESTIMACIÓN]`.
- `frontend/aquality-landing/src/components/**` (`G-E0-27`).
- `docs/proximos-pasos/PLAN_MAESTRO.md` (el registro de E0).

## G-E0-05 · Modelo de datos y migraciones

Todo lo de esta sección se ejecutó sobre PostgreSQL 18.6 con PostGIS 3.6.4 [EJECUTADO](evidencia/e0/15_versiones.out.txt). La cadena completa `0020 → 0025 → 0020 → 0025` está en [10](evidencia/e0/10_downgrade_y_upgrade.out.txt). Las migraciones siguen la convención del repo:

- encabezado de copyright;
- docstring con la fase y los `R-…`;
- `from __future__ import annotations`;
- `revision` y `down_revision`;
- SQL a mano con `op.execute`;
- `downgrade` completo.

| ID | Revisión (≤ 32 caracteres) | `down_revision` | Contenido |
|---|---|---|---|
| `G-E0-31` | `0021_bitacora_inmutable` | `0020_presion_baja_alarma` | `aq_permisos_rls`; `aq_otorgar_rls()` con excepciones; disparadores `tr_bitacora_accesos_inmutable` (`BEFORE UPDATE OR DELETE`) y `tr_bitacora_accesos_sin_truncate` |
| `G-E0-32` | `0022_bitacora_encadenada` | `0021_bitacora_inmutable` | `cadena_pos`, `hash_anterior`, `hash_fila`; `aq_hash_bitacora`; `tr_bitacora_accesos_cadena` (`BEFORE INSERT`, `SECURITY DEFINER`); `aq_verificar_bitacora()`; índice `uq_bitacora_accesos_cadena` |
| `G-E0-33` | `0023_orden_registrada` | `0022_bitacora_encadenada` | Estado `orden_registrada` en lugar de `ejecutado` (datos y CHECK); `ejecutado_en` pasa a `registrada_en`; `aprobado_por` |
| `G-E0-34` | `0024_cuentas_servicio` | `0023_orden_registrada` | Tabla `cuentas_servicio` (columnas abajo), RLS `aq_aislamiento`, disparadores `aq_completar_organizacion` y `cuentas_servicio_protegida`, fila en `aq_permisos_rls` con `{SELECT,INSERT,UPDATE}` |
| `G-E0-35` | `0025_vistas_bi` | `0024_cuentas_servicio` | Seis `mv_*`, `grafana_bi`, `search_path` de `presion_minima_red`, política `aq_bi_lectura` |

**Si se descarta `0022`**, la `down_revision` de `0023` pasa a `0021_bitacora_inmutable`.

**`cuentas_servicio`** [EJECUTADO](evidencia/e0/migraciones/0024_cuentas_servicio.py):

| Columna | Tipo | Reglas |
|---|---|---|
| `id` | `SERIAL PK` | |
| `organizacion_id` | `INTEGER NOT NULL FK organizaciones` | La completa `aq_completar_organizacion` desde `creada_por` |
| `nombre` | `VARCHAR(100) NOT NULL` | CHECK: al menos 3 caracteres; índice único parcial `(organizacion_id, lower(btrim(nombre))) WHERE revocada_en IS NULL` |
| `alcances` | `TEXT[] NOT NULL` | CHECK: no vacío y subconjunto de `{telemetria:escribir, herramientas:leer, herramientas:calcular}` |
| `token_sha256` | `CHAR(64) NOT NULL UNIQUE` | CHECK `^[0-9a-f]{64}$` |
| `token_prefijo` | `VARCHAR(12) NOT NULL` | Para reconocer el token en los listados |
| `creada_por` | `INTEGER NOT NULL FK usuarios` | |
| `creada_en` | `TIMESTAMPTZ NOT NULL DEFAULT now()` | |
| `expira_en` | `TIMESTAMPTZ` | Opcional |
| `revocada_en`, `revocada_por`, `motivo_revocacion` | | CHECK `ck_cuentas_servicio_revocada`: o todo nulo, o todo presente con un motivo de al menos 5 caracteres |
| `ultimo_uso_en` | `TIMESTAMPTZ` | Lo actualiza la autenticación |

La tabla tiene:

- índice `idx_cuentas_servicio_organizacion`;
- política `aq_aislamiento TO aquality_rls USING (organizacion_id = (SELECT aq_org_actual()))`;
- disparador `cuentas_servicio_protegida`, que prohíbe el DELETE y deja cambiar solo `ultimo_uso_en` y, una vez, la revocación.

El spike comprobó cada regla [EJECUTADO](evidencia/e0/06_cuentas_servicio_sql.out.txt).

**Defecto encontrado y corregido en el spike:** la primera versión del CHECK de revocación usaba `length(btrim(motivo)) >= 5`. Con un motivo NULL, eso da NULL y el CHECK **pasa**, así que se podía revocar sin motivo. Se corrigió con `coalesce(length(btrim(motivo_revocacion)), 0) >= 5` y el spike lo volvió a comprobar [EJECUTADO](evidencia/e0/06_cuentas_servicio_sql.out.txt). Ver `G-E0-41`.

**`bitacora_accesos` después de `0022`:** las columnas actuales más `cadena_pos BIGINT NOT NULL`, `hash_anterior CHAR(64) NOT NULL` y `hash_fila CHAR(64) NOT NULL`. `aquality_rls` queda solo con `SELECT, INSERT` [EJECUTADO](evidencia/e0/02_bitacora_inmutable_y_cadena.out.txt).

**`comandos_scada` después de `0023`:** `estado` admite `pendiente_simulacion, simulacion_exitosa, simulacion_fallida, pendiente_aprobacion, aprobado, orden_registrada, rechazado, rollback`. Además tiene `registrada_en TIMESTAMPTZ` y `aprobado_por INTEGER FK usuarios ON DELETE SET NULL` [EJECUTADO](evidencia/e0/11_datos_orden_registrada.out.txt).

## G-E0-06 · Contratos de API

**Cambian:**

| Endpoint | Antes | Después |
|---|---|---|
| `POST /api/v1/calibracion/{id}/aprobar` | Cuerpo opcional `AprobarRequest(confirmar_sin_validacion, confirmacion_texto)` | Cuerpo **obligatorio**, con `password: str` (1–200). Sin contraseña: 422. Contraseña incorrecta: 403 "Contraseña incorrecta: no se registró la aprobación de la calibración". 5 fallos en 15 minutos: 429 |
| `POST /api/v1/scada/control/comandos/{id}/aprobar` | Sin cuerpo; responde `"Comando aprobado y ejecutado"`, `"estado": "ejecutado"` | Cuerpo `AprobarComandoRequest(password)`. Responde `{"mensaje": "Orden registrada", "comando_id", "valvula_id", "estado_solicitado", "estado": "orden_registrada"}`. Contraseña incorrecta: 403. Estado incorrecto: 400 `SCADA_INVALID_STATE` |
| `GET /api/v1/scada/control/comandos[/{id}]` | `ejecutado_en` | `registrada_en`, `aprobado_por` |
| WS de telecontrol | `ultimo_comando.ejecutado_en` | `ultimo_comando.registrada_en` |
| `POST /api/v1/telemetria/ingesta` | Solo sesión humana | Sesión humana **o** `Bearer aqs_…` con alcance `telemetria:escribir` `[ESTIMACIÓN]` |

**Nuevos** `[ESTIMACIÓN]`, con esquemas como lista de campos:

| Endpoint | Rol | Entrada | Salida |
|---|---|---|---|
| `POST /api/v1/cuentas-servicio` | `admin` | `nombre` (3–100), `alcances: list[str]` (no vacía, de los tres), `expira_en: datetime \| None`, `password` (reautenticación con `accion="la creación de la cuenta de servicio"`) | 201 `{id, nombre, alcances, token_prefijo, creada_en, expira_en, token}`. **`token` solo aquí**, con `Cache-Control: no-store` |
| `GET /api/v1/cuentas-servicio` | `admin` | — | `[{id, nombre, alcances, token_prefijo, creada_por, creada_en, expira_en, revocada_en, revocada_por, motivo_revocacion, ultimo_uso_en}]`, sin hash. La RLS limita a la organización (comprobado en [07](evidencia/e0/07_cuentas_servicio_pytest.out.txt)) |
| `POST /api/v1/cuentas-servicio/{id}/revocar` | `admin` | `motivo` (5–500), `password` (`accion="la revocación de la cuenta de servicio"`) | `{id, nombre, revocada_en}`; 404 si no existe, si ya está revocada o si es de otra organización |
| `GET /api/v1/teselas/{fuente}/{z}/{x}/{y}` (opción B) | Sesión | `red` o `org`, `v` | MVT; `Cache-Control: private` |

### G-E0-36 · Contrato de reautenticación (para E2, E3 y E5)

**Llamada:** `from api.services.firma import reautenticar` y luego `reautenticar(db, usuario["id"], password, accion="<la acción en femenino o masculino con artículo>")`.

**Comportamiento:**

| Resultado | Respuesta |
|---|---|
| Contraseña correcta | Nada |
| Contraseña incorrecta | `ErrorDeDominio(403, "Contraseña incorrecta: no se registró <accion>")` |
| 5 fallos en 15 minutos | `ErrorDeDominio(429, "Demasiados intentos con contraseña incorrecta: espere 15 minutos")` |

El contador `aq:firma:fallos:{usuario_id}` en Redis es **compartido** por todas las acciones.

**Reglas para quien lo llama:**

1. **El campo:** `password: str = Field(..., min_length=1, max_length=200)` en el esquema de entrada.
2. **El orden:** bloquear la fila y verificar el estado, después reautenticar, después escribir. Si la operación confirma su propia transacción, como `aprobar_calibracion`, reautenticar **antes**.
3. **El router:** captura `ErrorDeDominio`, hace `db.rollback()` y registra la acción con `exito=False`, `estado_http` y `motivo`; luego vuelve a lanzar la excepción.
4. **El 403 no es un 401:** el cliente no debe cerrar la sesión.
5. **Frontend:** `CampoReautenticacion` (`G-E0-08`).

### G-E0-37 · Contrato de cuenta de servicio (para E2, E3, E4 y E5)

**Base:**

- la tabla `cuentas_servicio` de `G-E0-34`;
- el módulo `api.core.cuentas_servicio` con:
  - `PREFIJO_TOKEN = "aqs_"`;
  - `ALCANCES = {"telemetria:escribir", "herramientas:leer", "herramientas:calcular"}`.

**Funciones:**

| Función | Qué hace |
|---|---|
| `generar_token() -> (token, sha256_hex, prefijo12)` | Genera el token y lo que se guarda |
| `crear(db, nombre, alcances, creada_por, expira_en=None) -> dict` | Crea la cuenta en la organización del contexto. Es la única respuesta que trae `token` |
| `listar(db)` | Lista las cuentas de la organización |
| `revocar(db, cuenta_id, revocada_por, motivo)` | Revoca la cuenta |
| `autenticar(token) -> {id, organizacion_id, nombre, alcances}` | Valida el token; 401 si no sirve |
| `requiere_cuenta_servicio(alcance)` | Dependencia asíncrona de FastAPI. Devuelve la cuenta y fija `rls.de_organizacion(cuenta.organizacion_id, None)`, en modo organización y sin usuario. Deja `request.state.cuenta_servicio` |

**Cabecera:** `Authorization: Bearer aqs_<43 caracteres base64url>`.

**Errores:**

| Código | Cuándo |
|---|---|
| 401 | Credencial inválida, revocada, vencida u organización inactiva |
| 403 | Falta el alcance |
| 429 | 20 fallos por IP en 15 minutos |

**Reglas:**

- No hay sesión humana: `app.usuario_id` queda vacío y la cuenta ve todas las redes de su organización.
- Las acciones de `R-AUT-02` que piden una persona **no** se pueden hacer con una cuenta de servicio. Se protegen con `require_role`, que exige una sesión.

[EJECUTADO](evidencia/e0/07_cuentas_servicio_pytest.out.txt).

## G-E0-07 · Tareas Celery y colas

- **No hay tareas nuevas.** E0 no usa la cola `agentes` del contrato; esa cola es de E2 en adelante.
- `api.tasks.bi_refresh_tasks.refrescar_vistas_bi` y `vacuum_analyze_bi` **empiezan a funcionar** con `0025`. Están en la cola general [AQUALITY] src/core/celery_app.py:102-103 y son tareas de sistema [AQUALITY] src/core/celery_app.py:235. El spike comprobó `refrescar_vistas_bi.run()`: las seis vistas responden `OK` [EJECUTADO](evidencia/e0/09_vistas_bi.out.txt).
- La limpieza de órdenes colgadas [AQUALITY] src/api/tasks/mantenimiento_tasks.py:143-156 solo toca `pendiente_simulacion`, así que no la afecta el cambio de estado.
- Los workers pueden fijar su propio `DB_STATEMENT_TIMEOUT_MS` (`G-E0-25`).

## G-E0-08 · Pantallas del frontend

Todo `[ESTIMACIÓN]`, en pseudocódigo. `[NO VERIFICADO]`: Node 22 en la máquina del spike frente a Node ≥24 <25 que pide el repo, así que no se ejecutaron ni Vitest ni `next build`. Todas las rutas son relativas a `frontend/aquality-web/src/`.

1. **`components/auth/CampoReautenticacion.tsx` (componente compartido).**
   - Props: `id`, `accion` (texto de la etiqueta, por ejemplo "aprobar la calibración"), `value`, `onChange`, `error?: string`.
   - Pinta `label` con el texto "Contraseña (reautenticación para {accion})" e `input type="password" autoComplete="current-password"`, con las clases `campo` y `etiqueta` de `features/firma/estilos.ts`.
   - Muestra el `error` del 403 o el 429 debajo, con `role="alert"`.
   - Copia el marcado que hoy está repetido en `features/firma/DocumentosFirma.tsx:40-41`, `features/firma/AvalReglas.tsx:102-103` y `features/auditoria/ImpactoExistentes.tsx:221`.
2. **Calibración:**
   - en `features/calibracion/CalibracionPanel.tsx:164-240` (componente `Aprobacion`), el campo de contraseña va debajo de la frase. El botón "Confirmar" se habilita solo con frase válida (si hace falta) **y** con contraseña no vacía;
   - en `hooks/useCalibracion.ts:216-237`, `useAprobarCalibracion` pasa `{confirmar_sin_validacion, confirmacion_texto, password}`;
   - el 403 deja el panel abierto con el mensaje;
   - `data-testid="calibracion-password"` para la E2E 15.
3. **Telecontrol:**
   - `features/telecontrol/ValveControl.tsx:61-74`: `window.confirm` pasa a un diálogo con el resumen de la orden, el texto de L67 que ya existe ("no actúa sobre equipos físicos") y `CampoReautenticacion`;
   - `ValveControl.tsx:105`: "Estado según la última orden registrada (telecontrol virtual)";
   - `ValveControl.tsx:208`: el botón "Aprobar y registrar orden";
   - `hooks/useTelecontrol.ts:273-289`, `aplicarCambio(dispositivoId, nuevoEstado, password)`: hace post de `{password}` y el toast dice "Orden registrada: …";
   - `hooks/useTelecontrol.ts:19`, comentario; `:78`, `registrada_en`; `:161-176` y `:327-331`, `estado === "orden_registrada"`;
   - `features/telecontrol/ControlPanel.tsx:21`: `orden_registrada: "ORDEN REGISTRADA"`;
   - ninguna cadena visible con "ejecutado". **Comprobación** `[ESTIMACIÓN]`: `grep -rn "ejecutad" src/features/telecontrol src/hooks/useTelecontrol.ts` debe salir vacío.
4. **Administración de cuentas de servicio:**
   - una sección en la pantalla de usuarios que solo ve el administrador: lista, "Crear" con `CampoReautenticacion` y "Revocar" con motivo y `CampoReautenticacion`;
   - el token se muestra **una vez**, en un cuadro de solo lectura con "Copiar" y el aviso "No se volverá a mostrar";
   - el token no se guarda en el estado global ni en `localStorage`.

   Se puede posponer a E4, la primera etapa que usa un conector, si el piloto no tiene conectores. El endpoint basta para crear cuentas con `curl`.

## G-E0-09 · Configuración y variables de entorno (sin secretos)

| Variable | Dónde | Valor por defecto | Para qué |
|---|---|---|---|
| `DB_STATEMENT_TIMEOUT_MS` | API y cada worker | `30000` en la API; `0` en los workers de simulación y calibración `[ESTIMACIÓN]` | `G-E0-25` |
| `GRAFANA_BI_PASSWORD` | `init` y Grafana | Sin valor: `grafana_bi` queda `NOLOGIN` | `G-E0-28` |
| `AQUALITY_MARTIN_URL` | frontend | `/tiles` (no cambia con la opción B) | `G-E0-22` |
| `PUERTO_MARTIN` | Compose de producción | Deja de usarse si se quita la publicación del puerto | `G-E0-22` |

No hay ninguna clave ni contraseña nueva en el repositorio. Los tokens de las cuentas de servicio solo existen en la respuesta de creación y en el sistema del cliente.

## G-E0-10 · Cambios en Compose y en CI

**Compose** `[ESTIMACIÓN]`, no ejecutado:

1. `docker-compose.prod.yml:448-450`: quitar `ports` de `martin`. Se hace en cualquier caso.
2. **Opción B:**
   - el `Caddyfile` envía `/tiles/*` a la API (`G-E0-22`);
   - el servicio `martin` sale de `docker-compose.prod.yml` y del `depends_on` de la línea 510;
   - en `docker-compose.yml` (desarrollo) se puede dejar Martin solo para depurar.
3. `DB_STATEMENT_TIMEOUT_MS` en `api` y en cada `worker-*`.
4. `GRAFANA_BI_PASSWORD` en el servicio `init` y en `grafana`.

**`SI R-DEC-05 = servidor del operador`:** el operador administra el anfitrión. Con la opción B no hay que exponerle ningún puerto de Martin. HTTPS y el dominio dependen de su red (N1), y el convenio (N5) debe cubrir el acceso de Aquality al servidor.

**`SI R-DEC-05 = servidor de Aquality con dominio`:** igual, más el respaldo fuera del servidor. `R-PRI-06` y los secretos se quedan en el anfitrión.

**CI** (`.github/workflows/ci.yml`):

- El trabajo de backend ya corre `python -m scripts.inicializar_plataforma`, `ruff`, `mypy` y `pytest tests/` [AQUALITY] .github/workflows/ci.yml:118-194. Las migraciones nuevas entran por el `init`.
- La comparación de esquemas [AQUALITY] .github/workflows/ci.yml:110 hay que revisarla con `0021`–`0025`. `[NO VERIFICADO]`: no se ejecutó `scripts.comparar_esquemas` en el spike.
- **Prueba nueva barata** `[ESTIMACIÓN]`: que todo `revision` de `alembic/versions/*.py` tenga ≤ 32 caracteres (`G-E0-41`).
- La E2E (`ci.yml:273-281`) corre contra Martin. Con la opción B corre contra las teselas por la API sin cambiar el frontend. La E2E 15 necesita la contraseña solo con `E2E_APROBAR_CALIBRACION=1`.

## G-E0-11 · Seguridad (IEC 62443)

Mapeo orientativo a los requisitos fundamentales de IEC 62443-3-3. El mapeo es mío `[ESTIMACIÓN]`; no cito texto de la norma.

| FR | Cambio de E0 |
|---|---|
| FR1 Control de identificación y autenticación | Reautenticación en las acciones de `R-AUT-02` (E0.1); identidad propia para máquinas (cuentas de servicio, E0.6b), nunca la sesión de una persona |
| FR2 Control de uso | Alcances por cuenta; `require_role` para acciones humanas; administrador solo para administrar cuentas |
| FR3 Integridad del sistema | Bitácora inmutable y encadenada (E0.2); "orden registrada" en lugar de una afirmación falsa (E0.4) |
| FR4 Confidencialidad de los datos | Teselas bajo RLS (E0.3); token guardado como SHA-256; `grafana_bi` sin acceso a `usuarios` ni a `bitacora_accesos` |
| FR5 Flujo de datos restringido | Martin deja de publicar el puerto en el anfitrión; teselas por un solo conducto (Caddy a la API) |
| FR6 Respuesta oportuna a eventos | Bitácora de rechazos (`exito=False`, 429) y `aq_verificar_bitacora()` |
| FR7 Disponibilidad de recursos | `statement_timeout`; límite de fallos por IP para las cuentas |

- **Zonas y conductos:** E0 no conecta nada OT; la telemetría la empuja el operador (E4).
- **Nivel de seguridad objetivo:** lo fija el roadmap en E4 y E5. E0 no lo declara.

## G-E0-12 · Observabilidad

Solo lo que ya existe en el repo:

- **`bitacora_accesos`:** las acciones existentes con `exito=False` y las tres acciones nuevas de cuentas de servicio.
- **Logs de `logging` existentes:** el log de telecontrol cambia de texto [EJECUTADO](evidencia/e0/parches/diff_src.patch).
- **`aq_verificar_bitacora()`:** se puede consultar desde una tarea periódica de sistema, que solo registra el resultado `[ESTIMACIÓN]`. Las alertas de dominio sin destinatario siguen siendo `R-BRE-11`, fuera de E0.

No se agrega ningún stack de métricas ni de trazas.

## G-E0-13 · Plan de pruebas

**Datos:** usuarios y organizaciones sintéticos creados en cada prueba y las redes de ejemplo del repo (`epanet/modelos/*`) que ya usan las pruebas actuales. No hay datos de clientes ni datos derivados de OSM.

| Prueba | Qué verifica | Estado |
|---|---|---|
| `test_semana2_aprobacion::TestReautenticacionE0` | Calibración sin contraseña: 422; contraseña incorrecta: 403 y el modelo activo no cambia | Aprobada en el spike [EJECUTADO](evidencia/e0/12_pytest_e0.out.txt) |
| `test_f10a_servicios::TestServicioTelecontrol` | Contraseña incorrecta: 403, el estado sigue; correcta: `orden_registrada`, `registrada_en`, `aprobado_por` | Aprobada en el spike |
| `test_f06_calibracion`, `test_semana2_aprobacion`, `test_f27_firma`, `test_f13_organizaciones` | Que no hay regresiones | 156 aprobadas y 1 fallida por `/health` 503 sin worker [EJECUTADO](evidencia/e0/12_pytest_e0.out.txt) |
| `test_e0_bitacora` `[ESTIMACIÓN]` | UPDATE y DELETE fallan con `aquality_rls` (permiso) y como dueño (disparador); `TRUNCATE`; el `SET NULL` funciona; `aq_otorgar_rls()` es idempotente; la cadena verifica | SQL ejecutado [EJECUTADO](evidencia/e0/02_bitacora_inmutable_y_cadena.out.txt); falta escribirlo como pytest |
| `test_e0_teselas` `[ESTIMACIÓN]` | Una sesión de A con `?red=` u `?org=` de B: 0 bytes; B ve lo suyo; sin sesión: 401 | Aprobada en el spike [EJECUTADO](evidencia/e0/16_teselas_por_api_pytest.out.txt) |
| `test_e0_cuentas_servicio` | El ciclo de `G-E0-26` | Aprobada en el spike [EJECUTADO](evidencia/e0/07_cuentas_servicio_pytest.out.txt) |
| `test_e0_telecontrol_texto` `[ESTIMACIÓN]` | Ninguna respuesta de telecontrol contiene "ejecutad" | Por escribir |
| `test_e0_revisiones` `[ESTIMACIÓN]` | Revisiones de Alembic de ≤ 32 caracteres | Por escribir |
| BI `[ESTIMACIÓN]` | `REFRESH CONCURRENTLY` de las seis vistas; permisos de `grafana_bi` | SQL ejecutado [EJECUTADO](evidencia/e0/09_vistas_bi.out.txt) |
| `test_f07_respaldos` | Desactivar el disparador en las dos limpiezas | Falla sin el ajuste [EJECUTADO](evidencia/e0/13_pytest_bitacora_sin_ajustar.out.txt) |
| Vitest `[ESTIMACIÓN]` | `CampoReautenticacion`; el diálogo de telecontrol no muestra "ejecutado" | `[NO VERIFICADO]` (Node) |

## G-E0-14 · Criterios "Hecho cuando" y comandos

Comandos que existen en el repo:

- `make test-backend` [AQUALITY] Makefile:20-23, que además comprueba que `red_activa.inp` no cambie;
- `make test-frontend` (Vitest);
- `make lint`;
- `make humo` [AQUALITY] Makefile:50-51;
- `frontend/aquality-web/e2e/contenedor.sh`.

| # | Criterio | Comando |
|---|---|---|
| H1 | Las pruebas de E0.1 a E0.4 pasan | `python -m pytest tests/test_e0_reautenticacion.py tests/test_e0_bitacora.py tests/test_e0_teselas.py tests/test_e0_telecontrol_texto.py -v` y después `make test-backend` |
| H2 | `alembic upgrade head`, `downgrade 0020_presion_baja_alarma` y `upgrade head` sin errores | `alembic downgrade 0020_presion_baja_alarma && alembic upgrade head` (comprobado en [10](evidencia/e0/10_downgrade_y_upgrade.out.txt)) |
| H3 | Lint y tipos | `make lint` |
| H4 | Frontend sin "ejecutado" y con la contraseña | `make test-frontend` y la E2E `frontend/aquality-web/e2e/contenedor.sh` |
| H5 | El dominio responde por HTTPS y el humo pasa en el servidor | `BASE_URL=https://<dominio> make humo` |
| H6 | La landing sin cifras no medidas | Revisión de `G-E0-27` y el `grep` de su criterio |
| H7 | Las demás salidas de `R-ETA-00` | Lista `G-E0-30` cerrada en `docs/verificaciones/<fecha>-piloto/` |

### G-E0-38 · Compuerta `R-COMP-01` (lista de verificación)

| ✓ | Condición (`R-COMP-01`) | Evidencia |
|---|---|---|
| ☐ | Todos los "Hecho cuando" de E0 cumplidos (los 8 de `R-ETA-00`: 1 HTTPS y humo; 2 cuentas reales y 0 de demostración; 3 el 100 % de las reglas avaladas, `R-67d1dbf676d2` incluida; 4 red calibrada con reautenticación y MAE real; 5 contrato de transmisión; 6 pruebas de E0.1–E0.4 en CI; 7 token: **cumplido** con `G-E0-24`; 8 landing) | Informe de verificación de E0 (`docs/verificaciones/<fecha>-piloto/`) |
| ☐ | El operador acepta el piloto por escrito | Acta firmada fuera del repositorio |
| ☐ | El usuario aprueba pasar la compuerta | Mensaje o PR aprobado por el usuario |
| ☐ | Ninguna brecha de `R-EST-03` abierta salvo `.08` y `.09`: `.01` ☐, `.02` ☐, `.03` ☐, `.04` ☐, `.05` ☑ (cerrada, `G-E0-24`), `.06` ☐, `.07` ☐ | Lista en el informe |

Sin la compuerta no se activa en el piloto ninguna función de E1 en adelante (roadmap §9.2).

## G-E0-15 · Riesgos

| Riesgo | Efecto | Mitigación |
|---|---|---|
| Teselas por la API cargan el pool (20 + 10 por proceso) y el *threadpool* | Lentitud del mapa y de la API en paneos rápidos | `Cache-Control: private` con `v` en la URL; `statement_timeout`; medir en la línea base (N7); la opción A queda como alternativa |
| El bloqueo consultivo de la cadena serializa los INSERT de la bitácora | Contención si la bitácora crece mucho (hoy registra acciones humanas, pocas por segundo) `[ESTIMACIÓN]` | Medir en la línea base; si molesta, se puede descartar `0022` sin perder la inmutabilidad (`0021`) |
| Restaurar un respaldo con la bitácora encadenada | `pg_dump` crea los disparadores después de los datos, así que la cadena restaurada debería quedar igual `[NO VERIFICADO]` | Correr `test_f07_respaldos` completo con el cliente `pg_dump` 18 y `aq_verificar_bitacora()` después de restaurar |
| El contador compartido de reautenticación | Un usuario que falla al firmar queda bloqueado también para aprobar | Es intencional (`G-E0-20`); el mensaje 429 es neutro |
| Las vistas BI mezclan organizaciones | Un tablero de Grafana muestra datos de todas | En el piloto de una organización no aplica. En multiorganización, Grafana es solo para administradores de la plataforma, o vistas por organización (`G-E0-47`) |
| Cambiar el estado de telecontrol | Clientes externos que leían `ejecutado` | No hay integraciones externas conocidas; el CHECK impide valores viejos |
| La E2E de calibración con `E2E_APROBAR_CALIBRACION=1` | Falla sin la contraseña | Ajustar `aquality.spec.ts:455-472` |

## G-E0-16 · Orden de commits sugerido

El clon tiene un solo commit visible (`git rev-list --count HEAD` da 1): `docs(horizonte): alinea R-DEC-04 con el veredicto del catálogo`, con un *trailer* `Co-Authored-By`. El registro de PLAN_MAESTRO muestra un commit por defecto. Formato usado: `tipo(ámbito): descripción en español`. `[NO VERIFICADO]`: el resto del historial, porque el clon es superficial.

1. `feat(bitacora): bitácora de accesos inmutable por disparador (E0.2, 0021)`
2. `feat(bitacora): encadenado SHA-256 de la bitácora de accesos (E0.2, 0022)`
3. `fix(pruebas): las limpiezas de la bitácora suspenden el disparador`
4. `feat(firma): reautenticar acepta la acción para el mensaje`
5. `fix(calibracion): aprobar exige reautenticación (E0.1)`
6. `fix(telecontrol): aprobar exige reautenticación y registra la orden, nunca "ejecutado" (E0.1, E0.4, 0023)`
7. `fix(frontend): diálogo de reautenticación y "Orden registrada" en telecontrol y calibración`
8. `feat(teselas): teselas por la API dentro de la RLS de la sesión (E0.3)` y `docs(adr): teselas por la API`
9. `chore(compose): Martin sin puerto publicado; /tiles a la API`
10. `feat(db): statement_timeout por servicio (E0.6)`
11. `feat(cuentas-servicio): cuentas de servicio por organización (E0.6, 0024)`
12. `feat(telemetria): la ingesta acepta cuentas de servicio`
13. `feat(bi): vistas BI y rol grafana_bi en Alembic (E0.8, 0025)`
14. `fix(landing): sin cifras ni logos no medidos (E0.7)`
15. `docs(plan): registro de E0`

## G-E0-17 · Esfuerzo `[ESTIMACIÓN]`

| Trabajo | Semanas-persona |
|---|---|
| E0.1 backend + frontend + pruebas | 0,6 |
| E0.2 (0021 + pruebas) / 0022 opcional | 0,4 / 0,3 |
| E0.3 opción B + ADR + Caddy + pruebas | 0,8 |
| E0.4 | 0,3 |
| E0.5 | 0 (cerrado) |
| E0.6a | 0,2 |
| E0.6b backend + endpoints + pruebas (+ pantalla opcional) | 1,0 (+0,3) |
| E0.7 | 0,2 |
| E0.8 + tableros | 0,6 |
| E0.9 informe (el tiempo del PC es del usuario) | 0,2 |
| CI, integración, revisión | 0,5 |
| **Total** | **unas 5,1 a 5,7** |

Comparación con `R-ETA-07`: el roadmap estima "4–6 de código, más el tiempo del operador" para E0. La estimación de esta guía cae dentro de ese rango. Sin `0022` y sin la pantalla de cuentas baja a unas 4,8.

---

## Hallazgos para 11-HALLAZGOS

### Contradicciones o correcciones al roadmap

- **`G-E0-40` · `R-AUT-02.03` dice "Cumple" para "Avalar o revocar reglas", pero `revocar` no reautentica** [AQUALITY] src/api/services/aval_reglas.py:130; `avalar` sí lo hace (L176). Propuesta: agregarlo en E0 con `accion="la revocación del aval"` (`G-E0-20`).
- **`G-E0-24` · `R-EST-03.05` y E0.5:** el token ya no existe en la cuenta del dueño (corrección del usuario). E0.5 queda **cerrado** sin trabajo. El criterio 7 de `R-ETA-00` se cumple con la constancia. La limpieza del historial es opcional y solo si el usuario la decide. El coordinador corrige el roadmap aparte.
- **`G-E0-43` · Decisiones que tocan ADR del repo, no del roadmap:**
  - la opción B de E0.3 reemplaza a Martin en el camino de las teselas (ADR 0004);
  - las vistas materializadas de BI chocan con el invariante de F13, que exige `security_invoker` en toda vista, materializadas incluidas [AQUALITY] tests/test_f13_organizaciones.py:344-353. En el spike se ajustó la prueba a "ninguna vista materializada legible por `aquality_rls`".

  Las dos necesitan el visto bueno del coordinador y del usuario.
- **`G-E0-45` · La API y Martin conectan como `aquality_app`, que en el contenedor es superusuario con BYPASSRLS** (entorno de `docker-compose*.yml`). La RLS depende de que cada transacción haga `set_config('role')`. El roadmap describe `R-EST-03.04` solo para Martin. Martin además publica `127.0.0.1:3100` [AQUALITY] docker-compose.prod.yml:450, contra lo que dice ADR 0016 [AQUALITY] docs/adr/0016-organizaciones-y-rls.md:79. **Resuelto:** Martin salió en `E0b`, y en `E0c2` la aplicación entra con `aquality_app_login`, sin permisos propios ([ADR 0020](../../adr/0020-usuario-de-la-aplicacion.md)).
- **`G-E0-44` · El BI estaba roto por más motivos de los que dice `R-EST-02.16`:**
  - `010` usa columnas que no existen (`riesgo_score`, `creada_en`);
  - llama "IRCA" a un porcentaje de muestras que no cumplen;
  - `011` tiene una **contraseña fija** [AQUALITY] sql/legacy/011_bi_readonly_user.sql:5;
  - el datasource usa la contraseña **principal** [AQUALITY] grafana/provisioning/datasources/bi-postgres.yml:11;
  - los tableros usan `$__red_id`;
  - y en PostgreSQL 17+ las vistas no se pueden crear sin fijar el `search_path` de `presion_minima_red` [EJECUTADO](evidencia/e0/01_upgrade_0020_a_0025.out.txt).

### Hallazgos técnicos del spike

- **`G-E0-41` · Dos trampas para todas las etapas:**
  1. Los IDs de revisión de Alembic deben tener **≤ 32 caracteres**, porque `alembic_version.version_num` es `varchar(32)`. Uno más largo falla al final del `upgrade` [EJECUTADO](evidencia/e0/01_upgrade_0020_a_0025.out.txt). El más largo del repo ya mide 32 (`0019_impacto_incremental_empalme`). Importa para los migraciones de las demás etapas (`0026` a `0036`, `G-IND-07`).
  2. Un CHECK con `length(btrim(col)) >= N` **pasa con NULL**; hay que usar `coalesce(…, 0)` [EJECUTADO](evidencia/e0/06_cuentas_servicio_sql.out.txt).
- **`G-E0-42` · La cadena de hashes solo detecta alteraciones del dueño del esquema si se ancla fuera de la base.** Recomendación para REG: anclar periódicamente el último `hash_fila`.
- **`G-E0-46` · `ALTER ROLE aquality_rls SET statement_timeout` no tiene efecto con `set_config('role')`** [EJECUTADO](evidencia/e0/08_statement_timeout.out.txt). El límite va por conexión (`options`).
- **`G-E0-47` · Una cuenta de servicio ve todas las redes de su organización** (no hay usuario para `usuarios_redes`). Si un conector debe limitarse a una red, haría falta `cuentas_servicio_redes`, fuera del contrato actual.
- **Pruebas que borran filas de `bitacora_accesos`:** `test_f07_respaldos.py:287` y `:396`, y la limpieza de `test_f10a_servicios.py:84-90`. Con E0.2 tienen que suspender el disparador [EJECUTADO](evidencia/e0/13_pytest_bitacora_sin_ajustar.out.txt).
- **El `RateLimiter` de `rate_limit.py` guarda los contadores en memoria y es por proceso;** solo cubre `/health`. Las cuentas de servicio usan Redis.
- **Entorno:**
  - `requirements-dev.lock` necesita el índice de PyTorch (`torch==2.15.0+cpu`); en el spike se usó `requirements-api.lock` más las herramientas de pruebas;
  - el frontend pide Node ≥24 <25 y la máquina del spike tiene Node 22;
  - `test_f13_organizaciones::TestApi::test_listados_con_la_red_de_b_transversal` falla sin un worker de Celery, porque `/health` responde 503. Pasa lo mismo antes y después de los cambios: es del entorno.
- **Landing:** "Ver Demo" enlaza a otro producto y la sección de clientes pide favicons a terceros en cada visita (`G-E0-27`, L2 y L13).

### Lo que quedó `[NO VERIFICADO]` y qué haría falta

| Qué | Causa | Qué haría falta |
|---|---|---|
| Frontend completo (`G-E0-08`) | Node 22 frente a ≥24 | Node 24 y `make test-frontend` y la E2E |
| Opción A de E0.3 (ticket HMAC) | No se probó por su complejidad | Un spike con pgcrypto si se descarta B |
| Sintaxis de Caddy para `/tiles` a la API | Caddy no se ejecutó | `make compose-config` y una prueba con Caddy |
| Rendimiento de las teselas por la API con redes grandes | Solo se midió la red de 19 nudos [EJECUTADO](evidencia/e0/14_teselas_tiempo.out.txt) | Línea base en el servidor (N7) |
| `test_semana1_api_datos_reales` y `test_f07_respaldos` completos con los ajustes | Necesitan un worker de Celery y el cliente `pg_dump` 18 | CI completo |
| `scripts.comparar_esquemas` con 0021–0025 | No se ejecutó | Correrlo en CI |
| Ingesta de telemetría con una cuenta de servicio | Dependencia combinada no escrita | Prueba de API con `Bearer aqs_` |
| Tableros de Grafana con las columnas nuevas | Grafana no se ejecutó | Levantar Grafana con `GRAFANA_BI_PASSWORD` |
| Estilo completo de los commits | El clon tiene 1 commit | `git log` completo |

### Preguntas

- **Para el usuario:**
  - ¿Teselas por la API (opción B, recomendada), aunque eso reemplace a Martin en producción y requiera un ADR nuevo?
  - ¿Se mantiene la cadena de hashes (`0022`) en E0 o se deja para REG?
  - ¿La landing firma como "The Blue Company" o como "Aquality S.A.S. (en constitución)" (`G-E0-48`)?
  - ¿Se agrega la reautenticación a la revocación de avales (`G-E0-40`)?
- **Para el ingeniero:**
  - ¿Qué umbral define "tubería de riesgo" en BI? Hoy solo se cuentan roturas registradas.
  - ¿El tablero de calidad debe mostrar el IRCA de la Res. 2115 de 2007? Requiere un cálculo propio que E0 no hace.

---

## Versiones usadas

| Paquete | Versión exacta | Licencia | Dónde se verificó la licencia | Fuente de la versión |
|---|---|---|---|---|
| Python | 3.14.6 | PSF-2.0 | `[NO VERIFICADO]` en este spike (dato conocido, no consultado) | `python --version` [EJECUTADO](evidencia/e0/15_versiones.out.txt) |
| alembic | 1.20.1 | MIT | Metadatos del paquete instalado (`importlib.metadata`) [EJECUTADO](evidencia/e0/15_versiones.out.txt) | `requirements-api.lock` |
| SQLAlchemy | 2.1.9 | MIT | Ídem | Ídem |
| psycopg | 3.3.9 | LGPL-3.0-only | Ídem | Ídem |
| FastAPI | 0.165.1 | MIT | Ídem | Ídem |
| Starlette | 1.10.0 | BSD-3-Clause | Ídem | Ídem |
| pydantic | 2.14.4 | MIT | Ídem | Ídem |
| redis (cliente) | 8.2.0 | MIT | Ídem | Ídem |
| celery | 5.7.0 | BSD-3-Clause | Ídem | Ídem |
| pytest | 9.2.0 | MIT | Ídem | Instalado aparte en el venv del spike |
| httpx | 0.29.0 | BSD-3-Clause | Ídem | Ídem |
| PostgreSQL | 18.6 | PostgreSQL License | `[NO VERIFICADO]` en este spike | `select version()` en `postgis/postgis:18-3.6` [EJECUTADO](evidencia/e0/15_versiones.out.txt) |
| PostGIS | 3.6.4 | GPL-2.0-or-later | `[NO VERIFICADO]` en este spike | `postgis_full_version()` [EJECUTADO](evidencia/e0/15_versiones.out.txt) |
| Valkey | 9.0.8 | BSD-3-Clause | `[NO VERIFICADO]` en este spike | `valkey-server --version` en `valkey/valkey:9.0.8-alpine` [EJECUTADO](evidencia/e0/15_versiones.out.txt) |
| Martin | 1.16.1 | MIT o Apache-2.0 | `[NO VERIFICADO]` en este spike | Imagen fijada por SHA en [AQUALITY] docker-compose.prod.yml:440; documentación [DOC: https://raw.githubusercontent.com/maplibre/martin/martin-v1.16.1/docs/content/sources-pg-functions.md, consultado 2026-12-12] |
