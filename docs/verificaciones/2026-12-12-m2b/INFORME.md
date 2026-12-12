# Reverificación en el PC de F24c, previa a M2 — informe (M2b)

PC: Windows 11, 8 GB; WSL2 Ubuntu (5 GB de RAM, 4 GB de swap); Docker Desktop. Pila de producción `aquality-f12`
(`docker-compose.prod.yml`, sin grafana ni uptime-kuma). Rama `verificacion/pc-m2b` desde `origin/fase/F24c-correcciones-m2`
(`71ef8ea`). Notas, registros y salidas completas fuera del repositorio, en `~/aquality-verificacion/m2b/`.

## Resultado por punto

| # | Punto | Resultado | Evidencia |
|---|---|---|---|
| 1 | Actualizar F24b → F24c | **OK**, con D-M2b-1 en el humo | Init: `0018 → 0019 → 0020` al primer intento, `rc=0`. Primer `up -d`: `rc=0` en 142 s, todo `healthy` y caddy arrancado sin repetir nada (D-M2-2 corregido; la api no regenera la caché de Matplotlib). Conteos iguales salvo Alembic y `resultados_simulacion` (simulaciones periódicas de beat). Huellas de las 20 corridas y los 24 documentos (3 firmados) idénticos. Humo 13 ✓ / 1 ✗ (PDF del plan de visita → D-M2b-1). logs/init_f24c.log, up_f24c.log, estado_*.txt, huellas_*.txt, firmados_*.txt, humo_f24c.log |
| 1b | `e2e/contenedor.sh` | **Ya no falla ninguna E2E por el login.** Suite completa: 30 ✓ / 9 ✗ / 2 sin correr (18,7 min). Repetidas una por una: 1 defecto real de la aplicación (D-M2b-1), 1 defecto de la prueba (D-M2b-5), 1 inestable (10), 6 por el entorno del PC o de la prueba (3, 18d, 16, telemetría y las 2 visuales); 19c y 19d pasan | Pasan axe en claro y la 18d, que en M2 fallaban por el login. Clasificación de cada una en «E2E: las que fallaron, una por una». logs/e2e_corrida1_limpio.log, e2e_una_*.log, e2e_una_resumen.log |
| 2 | Las cinco auditorías de Altos de las Acacias | **OK: los 5 veredictos coinciden con lo esperado** (con D-M2b-3) | Ver tabla. EMP_TQ_Z1 y EMP_1_N00882 salen en `frontera_proyecto`, no como usuarios. Versión de reglas `R-67d1dbf676d2` **sin aval** (no se avaló) |
| 2b | Excepción justificada (Z4 con refuerzo) | **OK** | La emitió la ingeniera ficticia `ing_e2e_m2` (perfil 4, PRUEBA-M2-0001) con texto marcado "[PRUEBA M2b — TEXTO FICTICIO…]". Queda en la bitácora (`auditoria_excepcion_justificada`, con nombre, matrícula, justificación y mitigación), y el dictamen nuevo muestra el veredicto automático RECHAZADO y la excepción. Ver abajo |
| 3 | Cierre P00001, red 10 (4.981 nudos) | **En frío 20,8 s → D-M2b-6 (BAJA)**; con la base ya guardada 17,3 s; segunda vez 7,9 / 13,4 s | Ver mediciones. logs/cierres.log |
| 4 | fps en Chrome de Windows, v9 | **OK** (D-M2-12 corregido en este equipo) | Lectura del usuario tras un minuto, con el modo de medición: `dataset.aqFlujoFps = 58.0`, `dataset.aqFlujo = "animado"`. Antes de F24c este mismo equipo daba `flechas-equipo-lento`. Referencia en WSL sin GPU: `animado` a 3,4–8,9 fps. logs/fps_wsl_red14.log |
| 5 | Login `/login?next=/mapa` | **OK** (D-M2-3 y D-M2-4 corregidos), con D-M2b-7 | 10/10 en contexto limpio: usuario vacío, `data-hidratado="true"` al ver el formulario (0,25–0,98 s), escritura a 15 ms por tecla sin esperar, 5 + 32 caracteres intactos, entra a `/mapa` a la primera. logs/login_m2b_clic.log |
| 6 | Captura `04-auditoria` | **OK** | Z1 diseño (proyecto 62) con "▲ Con observaciones" y la sección "Impacto sobre usuarios existentes"; tema oscuro, 1440×900 a 2× (2880×1800), WebP Q85, atribución "© OpenStreetMap contributors © CARTO" visible y sin tapar. Reemplaza `docs/assets/capturas/04-auditoria.webp` |

## Auditorías (punto 2)

Originales con válvulas de `~/aquality-redes/proyectos/altos_acacias/` (SHA-256 iguales a los de F11), sobre la red 9
(cerete_demo_v10, 4.981 nudos), con los mismos datos declarados, empalmes y demanda reemplazada que en M2. Reglas
`R-67d1dbf676d2` (versión nueva de 0019, **sin aval**). Hora de máxima demanda: 17 h. Usuarios existentes: 4.975; déficit
preexistente (bajo 15 mca sin el proyecto): 4.004 usuarios, el 82,54 % del área.

| Variante | pid | Esperado | Obtenido | Qué lo causa | Usuarios existentes que cruzan un límite (caída) | Frontera |
|---|---|---|---|---|---|---|
| Z1 diseño | 62 | Con observaciones | **APROBADO CON OBSERVACIONES** ✓ | 0 incumplimientos; QMH del proyecto: mínimo 17,78 mca. 845 caídas significativas sin quedar bajo 10 mca | 15 mca: 71 (0,02–0,99 m) · 12 mca: 30 (0,02–0,85 m) · 10 mca: 7 (0,02 m, despreciable → no rechaza) | EMP_1_N01228 17,95 · EMP_2_N00748 18,11 mca |
| Z1 con errores | 63 | Rechazado | **RECHAZADO** ✓ | Art. 63 D_MIN: AA_PA02 de 50 mm < 75 mm (incumplimiento del propio proyecto). El impacto es el mismo que en el diseño | Igual que Z1 diseño | Igual que Z1 diseño |
| Z1 con refuerzo | 64 | Con observaciones | **APROBADO CON OBSERVACIONES** ✓ | 0 incumplimientos; QMH mínimo 17,92 mca | 15: 64 (0,08–0,89 m) · 12: 50 (0,08–0,76 m) · 10: 21 (0,07–0,08 m, menor → no rechaza) | **EMP_TQ_Z1 3,11 mca: frontera, ya no se evalúa como usuario** (en M2 rechazaba) |
| Z4 hipotética | 65 | Rechazado | **RECHAZADO** ✓ | Art. 61 en el propio proyecto: 30 nudos, mínimo 3,98 mca, 100 % del área bajo 10 mca (incumplimiento, sin excepción posible) | 12: 63 (0,00–0,27 m) · 10: 2 (0,04 m) | **EMP_1_N00882 4,48 mca: frontera** |
| Z4 con refuerzo | 66 | Rechazado salvo excepción | **RECHAZADO** ✓, `excepcion_posible=true` | El proyecto cumple (QMH mínimo 17,05 mca), pero lleva a 93 usuarios existentes bajo el límite absoluto de 10 mca con caídas ≥ 0,10 m (P_MIN_DIN_MAS_12500 en el empalme) | 15: 8 (0,32–0,34 m) · 12: 111 (0,30–0,33 m) · **10: 93 (0,27–0,31 m; 69 "requiere revisión", 24 significativas), mínimo B 9,70 mca** | **EMP_1_N00882 8,93 mca: frontera, ya no se evalúa como usuario** (en M2 rechazaba) |

Los cruces salen de los hallazgos (uno por usuario) y de las bandas de área; la lista `usuarios` del resultado está
recortada (ver D-M2b-3). Tiempos de las auditorías: 64–74 s. Detalle: `auditorias/resumen_m2b.txt`, `cruces_10_m2b.txt` y
`*.resultado.json`.

## E2E: las que fallaron, una por una

Suite completa (punto 1): la cuenta "de ingeniero" (`E2E_USER`) fue el admin, porque la contraseña de la ingeniera ficticia
no estaba disponible. En las repeticiones, ya con la contraseña restablecida, `E2E_USER` es `ing_e2e_m2` (rol ingeniero),
como está previsto, y cada prueba corre sola en su propia ejecución del contenedor (`--retries 0`).
Script: `~/aquality-verificacion/m2b/e2e_una_por_una.sh`.

| E2E | Suite completa | Sola | Clasificación | Causa |
|---|---|---|---|---|
| 17. visita de campo → PDF | ✗ (espera la descarga 180 s) | ✗ igual | **Defecto real → D-M2b-1 (MEDIA)** | `POST /visitas/planes/{45,48}/pdf` → 500 por `reportlab LayoutError`: el plan incluye `BQ_20_DE_JULIO` con 38 motivos y la fila no cabe en una página |
| 19b. flujo animado o flechas; con movimiento reducido, flechas | ✗ `aqFlujo` undefined (rama normal) | ✗ ×2 (una vez en la rama normal y otra en la de movimiento reducido) | **Defecto de la prueba → D-M2b-5 (BAJA)** | La prueba lee `dataset.aqFlujo` en cuanto llega la tesela, sin esperarlo. A mano, la aplicación es correcta: con `reduce` publica `flechas-movimiento-reducido` antes de 5 s; sin él, `animado` y luego `flechas-equipo-lento` (logs/flujo_reducido_m2b.log). En un equipo lento la prueba llega antes de que el mapa monte el efecto |
| 10. añadir red | ✗ `estado-carga` no aparece en 10 s | ✗ (la fuente `nodos` no apunta a la red nueva en 30 s), luego ✓ (38,9 s) | **Inestable (equipo lento)** | En la suite, `POST …/confirmar` tardó 18,8 s (ver D-M2b-4); sola, la primera vez la fuente del mapa tardó más de 30 s y la segunda pasó. La red se creó bien todas las veces |
| 3. telecontrol → simulación previa | ✗ sin resultado | ✓ ×2 | **Entorno del PC (carga) → ver D-M2b-4** | `POST /scada/control/valvula/BOMBA_PTAP` tardó 45,8 s en la api mientras `recalcular_confianza_task` se colgaba hasta su límite de 300 s |
| 18d. /visitas | ✗ "Buscando qué medir…" > 10 s | ✓ ×2 | **Entorno del PC (carga)** | Misma ventana de carga; la api responde las sugerencias en 0,15 s cuando está tranquila |
| 16. /docs con rol ingeniero → 403 | ✗ 200 | ✓ (4,4 s) | **Entorno de la prueba** | En la suite la "cuenta de ingeniero" era el admin |
| Telemetría (F24b) | ✗ | ✗ | **Entorno del PC (datos)** | La prueba exige la telemetría de prueba (`scripts.sembrar_telemetria_prueba --red 1`), que se borró en M2 a propósito; la pantalla dice bien "Sin datos de sensores". No se volvió a sembrar |
| Regresión visual · oscuro y claro (telemetría) | ✗ ×2 | ✗ ×2 (5 % de píxeles distintos) | **Entorno del PC (datos)** | La referencia tiene las 6 tarjetas de sensores y aquí sale "Sin datos de sensores"; el resto de la pantalla coincide |
| 19c. leyenda automática | no corrió (serie tras 19b) | ✓ (16,2 s) | — | Se saltó porque falló la 19b en su grupo en serie |
| 19d. atribución del mapa base | no corrió (serie tras 19b) | ✓ (7,9 s) | — | Ídem |

**Excepción justificada en Z4 con refuerzo (proyecto 66, corrida 66):**
- Cuenta: la contraseña de `ing_e2e_m2` (ficticia) se perdió al reiniciar el PC (vivía en `/dev/shm`). Con la autorización expresa del usuario, el admin la restableció por `POST /usuarios/3/password` y la cuenta la cambió por `POST /auth/cambiar-password`. La nueva solo está en `/dev/shm`.
- `POST /auditoria/proyectos/66/auditorias/66/excepcion` → 200: emitida a las 17:50:03 UTC por "Ingeniera Ficticia M2 (dato de prueba)", matrícula PRUEBA-M2-0001, sobre un veredicto automático RECHAZADO, citando a los 93 usuarios existentes. Justificación y mitigación con el prefijo "[PRUEBA M2b — TEXTO FICTICIO…]".
- Corrida: `veredicto_automatico = RECHAZADO` se conserva; `veredicto = APROBADO_CON_OBSERVACIONES` con la excepción, como dice el ADR 0017.
- Bitácora: 400 `usuario_password_restablecida` (admin, usuario:3) · 402 `cambio_password` (ing_e2e_m2) · **403 `auditoria_excepcion_justificada`** (ing_e2e_m2, auditoria:66, con nombre, matrícula, justificación y mitigación). La 398 es un `login_fallido` de ing_e2e_m2 de un primer intento con la sesión del admin caducada, cuando aún no se había restablecido nada.
- Dictamen: nuevo PDF y nueva huella (PDF `c5acf27b…` → `89e9e422…`, huella `80ec1db3…` → `929bfad6…`; el documento 68, sin firmar, apunta al nuevo). El texto dice "Veredicto global APROBADO CON OBSERVACIONES · Veredicto automático RECHAZADO · Excepción justificada · Emitida por Ingeniera Ficticia M2 (dato de prueba) … matrícula PRUEBA-M2-0001 el 2026-12-12 17:50 UTC", lista a los usuarios afectados, transcribe la justificación y la mitigación de prueba y mantiene "REGLAS SIN AVAL PROFESIONAL". Antes decía "Veredicto global RECHAZADO". No se firmó ni se avaló nada.

## Mediciones

| Medición | M2b | M2 |
|---|---|---|
| Cierre P00001, red 10, en frío (workers reiniciados, simulación base por calcular) | **20,8 s** en pantalla · tarea 18,03 s | 35,4 s (28,7 s) |
| Desglose de esa tarea (`segundos_tarea`) | copia del modelo 1,35 · cola y arranque 0,38 · motor 16,47 (lectura y aislamiento 2,82 · base 9,17 · cierre 4,40) · ubicación 0,20 | — |
| Mismo cierre, segunda vez | **7,9 s** · tarea 8,29 s (base reutilizada; motor 8,23: lectura 1,23 · cierre 6,90) | 15,1 s |
| Cierre en frío otra vez (workers reiniciados, base ya guardada) | **17,3 s** · tarea 14,13 s (copia 1,09 · cola 0,38 · motor 12,87 · ubicación 0,17) | — |
| Segunda vez de esa corrida | 13,4 s · tarea 13,98 s (cierre 11,42) | — |
| Precalentamiento del worker al arrancar | importar 4,02 s · epanet 0,03 s; sano en 33 s | — |
| Primer `up -d` tras actualizar | 142 s, `rc=0`, todos sanos | falló (D-M2-2) |
| Build api / frontend | 37 s / 81 s (con caché) | 2 min 48 s / 2 min 50 s |
| Auditorías de Acacias | 64–74 s cada una | 61–78 s |
| fps en /mapa, v9, Chrome de Windows (modo medición, 1 min) | **58,0 fps, `animado`** | `flechas-equipo-lento` |

RAM disponible mínima en WSL: 729 MB (cierre en frío). El vigía de 450 MB no se activó.

## Defectos

| Id | Gravedad | Resumen |
|---|---|---|
| D-M2b-1 | MEDIA | El PDF del plan de visita responde 500 (`reportlab LayoutError`) cuando un punto tiene muchos motivos. En el plan 44 (humo), `BQ_20_DE_JULIO` tiene 38 motivos "Alerta vigente de desviacion_telemetria…" (alertas que dejó la telemetría de prueba de M2); la fila mide 738 pt y el marco de la página, 504 pt. Rompe el paso 6b del humo y la E2E 17. `visitas_pdf.py` no cambió en F24c: el defecto ya existía y lo destapan los datos |
| D-M2b-2 | BAJA | Los motivos del plan de visita siguen mostrando el código `desviacion_telemetria` en lugar del nombre para personas (resto de D-M2-11), y hay un motivo por cada alerta (38 líneas iguales salvo el número) |
| D-M2b-3 | MEDIA | La lista `usuarios` del impacto (y la tabla de `/auditoria`, que la pinta tal cual) se recorta a 500, ordenada por caída: los cruces con caída pequeña quedan fuera. En Z1 diseño no aparecen los 7 usuarios que bajan de 10 mca ni los 30 que bajan de 12 (en Z1 con refuerzo, 21 y 50), contra el ADR 0017 ("un umbral de variación nunca oculta un cruce de límite"). Están en los hallazgos y en los conteos de las bandas. Además, la columna "Aumento" de la banda de 10 mca dice −0,27 % (neto) aunque el proyecto lleva a 7 usuarios bajo ese límite. El veredicto no cambia |
| D-M2b-4 | MEDIA | `recalcular_confianza_task` superó el límite duro de 300 s en una red de ~5.000 nudos y el worker-sim lo mató (SIGKILL) a las 16:31:29 UTC, poco después de arrancar (la siguiente, de la red 12, tardó 190,6 s). En esa misma ventana la api tardó 18,8 s en `POST /redes/importaciones/…/confirmar` y 45,8 s en `POST /scada/control/valvula/BOMBA_PTAP` (el worker la resolvió en 0,5 s), y fallaron por tiempo las E2E 3, 10 y 18d, que solas pasan. Relación probable, no demostrada (no se tomaron bloqueos de PostgreSQL en ese momento) |
| D-M2b-5 | BAJA | Defecto de la prueba, no de la aplicación: la E2E 19b (`cartografia-mapa.spec.ts:187`) lee `dataset.aqFlujo` sin esperarlo y en este PC falla 3/3 (`undefined`, una vez en cada rama). A mano el valor es correcto antes de 5 s, también con movimiento reducido. Al fallar, el grupo en serie salta la 19c y la 19d, que solas pasan |
| D-M2b-6 | BAJA | Cierre en frío de P00001 en la red de 4.981 nudos, con los workers recién reiniciados y la simulación base por calcular: **20,8 s** en pantalla, apenas sobre la meta de 20 s. Tarea 18,03 s = copia del modelo 1,35 + cola y arranque 0,38 + motor 16,47 (lectura y aislamiento 2,82 · simulación base 9,17 · cierre 4,40) + ubicación 0,20; el resto (~2,8 s) es la petición, el sondeo de `/tareas` y el dibujo. Con la base ya guardada: 17,3 s (tarea 14,13 s). Segunda vez: 7,9 s y 13,4 s. En M2: 35,4 s |
| D-M2b-7 | BAJA | Login con teclado: el botón "Mostrar" está antes del campo de contraseña, así que usuario + Tab + contraseña escribe la contraseña en el botón y no entra. Ya existía (F10a); con clic en cada campo, 10/10 |

**Del entorno, no de la aplicación:**
- Al arrancar Docker Desktop, caddy y martin quedaron en `Exited (127)`: el montaje de un archivo desde WSL (`Caddyfile`, `config.yaml`) falló porque WSL no estaba listo. El `up -d` de la actualización los recreó.
- E2E 16, telemetría y visual ×2: ver «E2E: las que fallaron, una por una».
- `worker-general` registra que no existen las vistas `mv_kpis_diarios_por_red`, `mv_ianc_por_sector_diario`, `mv_calidad_agua_resumen` y `mv_alertas_por_tipo_semana` (no hay ninguna vista materializada). Las tareas BI no cambiaron en F24c. Queda como observación.
- La suite E2E contra una instalación real deja datos: los usuarios `e2e_*` 7, 8 y 9, las redes 15, 16 y 17 ("E2E F25…"), los planes 44, 45 y 48 abiertos (el PDF falló antes de cerrarlos) y, en el historial de avales, un aval de una ingeniera ficticia sobre `R-67d1dbf676d2` revocado a los 3 s. Esa versión sigue **sin aval**.

## Estado final

- **Pila `aquality-f12` (F24c, imágenes 10.0.0, Alembic `0020_presion_baja_alarma`):** sanos postgres, redis, almacen, api, los cuatro workers, beat, frontend-hub, martin y caddy (https://localhost). Detenidos: grafana y uptime-kuma (a propósito) y el init (terminado).
- **Imágenes:** `aquality/api` y `aquality/frontend` nuevas en 10.0.0. Las anteriores, etiquetadas `f24b-fdb6daf` (api 5bb70d042f90, frontend 717f429c9eb5); se conservan f11-d6b4538 y f8-401fc24. No se borró ninguna.
- **Respaldo:** `~/aquality-respaldos-m2b/aquality_20261212T161615Z.tar.age` (24 MB; sha256 `2b3671d1…a09592d` verificado; dentro, `SHA256SUMS` OK y los conteos del manifiesto iguales a los de la base) y copia, con la clave age de prueba, en `%USERPROFILE%\aquality-respaldos\`. Se conservan todos los anteriores. Se usó una carpeta nueva para que la retención del script no tocara otras.
- **Datos nuevos de la prueba:** proyectos 62–66 (auditorías M2b) con sus dictámenes 64–68 sin firmar; excepción justificada de prueba en la corrida 66; contraseña de la cuenta ficticia `ing_e2e_m2` restablecida (la nueva solo en `/dev/shm`, se borra al reiniciar); lo que dejó la E2E (ver arriba). No se firmó ni se avaló nada.
- **Pendiente fuera de esta verificación:** revocar en GitHub el token que aparece en el historial (punto 7 de la lista de F24c).
