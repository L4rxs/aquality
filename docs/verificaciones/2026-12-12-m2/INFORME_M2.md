# Verificación en el PC previa a M2 — informe

PC: Windows 11, 8 GB; WSL2 Ubuntu (5 GB de RAM y 4 GB de swap); Docker Desktop. Pila de producción `aquality-f12` (docker-compose.prod.yml).
**La actualización real fue F11 → F24b** (imágenes 10.0.0; migraciones de 0012 a 0018). Rama `verificacion/pc-m2`.

## Resultado por punto
| # | Punto | Resultado | Evidencia |
|---|---|---|---|
| 1 | Actualizar con datos (0017 y 0018) | **OK con D-M2-1 y D-M2-2** | Antes = después: 6 redes, 10.039 nodos, 11.470 tuberías, 16 proyectos, 12 firmados, 1 aval, 6 reportes, 8 planes / 38 puntos, 2 calibraciones, 6 versiones de modelo (mismo SHA); 11 huellas idénticas, 11 dictámenes `valido`, firmados 2, 3 y 8 con el mismo SHA-256. Humo 15/15. E2E 29 ✓ / 9 ✗ / 3 sin correr; repetidas una a una: pasan anadir-red, 19a, axe oscuro, visual oscuro y claro y telecontrol; fallan por D-M2-3 la 18d, la de telemetría y axe claro. logs/estado_*.txt, humo_f24b.log, e2e_*.log |
| 2 | QR de un dictamen firmado | **OK** (la prueba desde el teléfono queda **pendiente hasta tener dominio real**) | Documento 52 firmado por la ingeniera ficticia ing_e2e_m2 (PRUEBA-M2-0001); huella …b5a1d3; verificación pública `valido=true`, `reglas_avaladas=false`; el teléfono leyó la URL de localhost. dictamen_52_firmado.pdf |
| 3 | Altos de las Acacias con válvulas sobre cerete_demo_v10 | **FALLA (3 de 5)** | Las 5 variantes salieron rechazadas; se esperaba viable en Z1 diseño, Z1 con refuerzo y Z4 con refuerzo. Causas: D-M2-5 y D-M2-6. R-8dbc89de5348 sigue sin aval. auditorias/ |
| 4 | Flujo a 60 fps | **FALLA → D-M2-12 (MEDIA)** | Chrome de Windows, /mapa con la red v9 tras un minuto: `dataset.aqFlujo = "flechas-equipo-lento"` (lectura del usuario): el mapa no llega a 50 fps con el flujo animado y se degrada a flechas fijas. Referencia en WSL sin GPU: "animado" a 4–8 fps → `flechas-equipo-lento` a los 40 s; con flechas fijas 52–61 fps; heap estable en unos 21,5 MB. logs/flujo_wsl.json |
| 5 | Capturas del README | **OK** | 8 WebP de 2880×1800 (DPR 2, oscuro), red de demostración rotulada y atribución "© OpenStreetMap contributors © CARTO" visible en todas (en 06 queda atenuada bajo el lanzador abierto). Las de la barra superior (barra-01…04) se dejaron en local para tu revisión. capturas/webp/ |
| 6 | Video | **Grabado, no subido** (22,5 MB > 15 MB). Sin MP4 | `~/aquality-verificacion/m2/video/aquality-demo-m2.webm` y `%USERPROFILE%\aquality-verificacion-m2\video\aquality-demo-m2.webm`: 22.491.803 bytes, 3 min 20 s, 1920×1080 VP8, 10 escenas con rótulos. El guion del repositorio falla al entrar (D-M2-4: escribe "adminadmin"); se grabó con una copia local no versionada (video/guion-local/). El MP4 no se hizo: no hay ffmpeg con libx264 y la descarga de una imagen de ffmpeg de terceros quedó bloqueada |
| 7 | Grafana sin override | **OK** | Compose de producción solo: grafana 12.4.16 sobre `aquality-f12_grafana12_data`, sano en 35 s, `/api/health` → database ok, paneles provisionados, 121 MiB. Dos `level=error` inocuos (faltan las carpetas opcionales provisioning/plugins y provisioning/alerting). Se volvió a detener para ahorrar RAM. logs/grafana_prod_solo.log |
| 8 | Mediciones | **Cierre: FALLA (D-M2-7); importación: OK** | Ver tabla |

## Mediciones (punto 8)
| Medición | Ahora (M2) | Antes |
|---|---|---|
| Cierre P00001, red 10 (v10, 4.981 nudos), en frío | **35,4 s** (worker 28,7 s) | 15,4 s |
| Mismo cierre, segunda vez | **15,1 s** (worker 14,5 s) | 10,9 s |
| Cierre P00001, red 9 (v10), en frío / segunda vez | 45,7 s (worker 40,0 s; primera lectura del modelo 26,6 s) / 4,5 s (*) | — |
| Cierre P00001, red sintética de 5.000 nudos (4.806), frío / segunda vez | 27,2 s / 13,8 s (worker 11,9 / 6,4 s) | — |
| Cierre P_MATRIZ_02, v9 (1.592 nudos), frío / segunda vez | 11,6 s / 8,7 s (worker 3,4 / 7,4 s) | 84 s en F8 |
| Añadir red, sintética de 5.000 nudos (483 KB) | informe previo 31,7 s · confirmar → "Red lista" 27 s → /mapa 34,2 s → red dibujada 38,3 s (**≈ 70 s en total**) | 75 s |
| Añadir red, el .inp más grande: cerete_demo_v10 (936 KB, 4.981 nudos) | informe 48,7 s · "Red lista" 64 s → /mapa 68,0 s → dibujada 70,2 s (≈ 119 s) | — |
| Añadir red, v9 (1.592 nudos) | informe 14,1 s · /mapa 49,5 s | — |
| Reabrir una auditoría (proyecto 54, hallazgos dibujados) | 6 s | — |
(*) Resultado mostrado antes de que terminara la tarea del worker; por confirmar (D-M2-7).

Memoria: RAM disponible en WSL mínima 905 MB (durante la importación de v10); el vigía de 450 MB nunca se activó. Picos de los
contenedores durante las importaciones: api 611 MiB, postgres 433 MiB, worker-sim 397 MiB, worker-general 251 MiB. Navegador:
heap JS de 65 MB tras importar 5.000 nudos y de 93 MB con v10; RSS de Chromium en /mapa de 438 a 869 MB (punto 4). Al cerrar:
api 622 MiB, worker-sim 430, worker-sim-interactivo 434, postgres 430; RAM disponible 1,56 GB; swap usada 1,8 GB.
logs/stats_*.log, logs/stats_final.txt.

## Revisión transversal
- **Barra superior y lanzador:** selector de red con la insignia "Demostración", pastilla del módulo, reloj y contador de alarmas ■. El lanzador agrupa en Operación, Campo, Modelo, Gestión y Administración; Ctrl+K, flechas y Esc funcionan; el foco se ve; al elegir Telemetría la pastilla cambia. Sin defectos.
- **Telemetría:** 6 sensores con banda, tendencia y "sin conexión" (con datos de prueba). En la red 9: "Sin datos de sensores". **Balance:** IANC con su banda y tendencia y el aviso "estimación desde la simulación". **Calidad:** cloro y edad por nudo, con el aviso "simulación, no laboratorio". **/overview:** ver D-M2-9 y D-M2-11.
- **Avisos de confirmación:** aparecen en telecontrol (R16, con nodos afectados y riesgo), "Simular escenario" y "Generar enlace nuevo". Aprobar una calibración pide una frase; firmar y avalar, la contraseña; anular, un motivo. No piden confirmación "Desactivar usuario" (que también cierra las sesiones) ni "Quitar punto" de un plan (observación).
- **Severidad de "Presión baja":** ▲ en /overview y ■ en el mapa para la misma condición → **D-M2-9**.

## Defectos
| Id | Gravedad | Resumen |
|---|---|---|
| D-M2-1 | ALTA | La migración 0016 falla con nombres de red de más de 96 caracteres (varchar(100) más " (n)"); se resolvió acortando el nombre de la red 10 con un UPDATE aprobado |
| D-M2-2 | MEDIA | La api tarda 3 min 20 s (caché de Matplotlib) y supera su healthcheck; el primer `up -d` deja Caddy en "Created" |
| D-M2-3 | MEDIA | Los ayudantes de la E2E pierden la contraseña por la hidratación y la doble navegación de /login (a una persona no le pasa, 10/10) |
| D-M2-4 | MEDIA | El login trae "admin" ya escrito; también rompe el guion del video |
| D-M2-5 | ALTA | Art. 61 en el empalme: la tolerancia de 0 % bajo 10 mca en la hora pésima rechaza por 1–2 cm |
| D-M2-6 | ALTA | EMP_TQ_Z1 y EMP_1_N00882 se evalúan como nudos del proyecto (sigue D-F11-10) |
| D-M2-7 | MEDIA | El cierre en 4.981 nudos vuelve a pasar de 20 s (35–46 s en frío); la fase de cierre es más lenta cuando reutiliza la base |
| D-M2-8 | BAJA | Informe previo: la línea "Sistema detectado: EPSG:9377" sale dos veces |
| D-M2-9 | MEDIA | "Presión baja": ▲ en /overview y ■ en el mapa; "× 1" frente a 4.096 nodos |
| D-M2-10 | BAJA | Comando de telecontrol 1 atascado en "SIMULANDO" (pendiente_simulacion) desde la E2E, sin expiración |
| D-M2-11 | BAJA | /overview muestra el código "desviacion_telemetria" y dice "sin telemetría" mientras hay lecturas (de prueba) |
| D-M2-12 | MEDIA | En este PC el mapa no llega a 50 fps con el flujo animado (`flechas-equipo-lento` en Chrome de Windows, v9). Antes de decidir hay que medir si sin animación tampoco llega (rendimiento general del mapa con miles de símbolos de alarma) |
El detalle, con pasos y evidencia, está en DEFECTOS.md.

## Estado final
- **Pila aquality-f12 (F24b, 10.0.0, Alembic 0018):** arriba y sanos postgres, redis, almacen, api, worker-general, worker-sim, worker-sim-interactivo, worker-auditoria, beat, frontend-hub, martin y caddy (https://localhost). Detenidos: grafana (a propósito, verificado sano), uptime-kuma, el perfil ml y el init (terminado).
- **Datos nuevos de la prueba:** redes 12 (sintética de 5.000), 13 (v10, medición) y 14 (v9, medición), todas marcadas como demostración; proyectos 53–58 (auditorías M2); documento 52 firmado; cuenta ing_e2e_m2 y perfil 4 (ficticios). **Telemetría de prueba borrada:** 1.680 filas y 0 filas con muestras = -1 (telemetria_promedios vacía).
- **Volúmenes:** aquality-f12_* (13), aquality-f4_* (11) y aquality_* (11) sin tocar.
- **Respaldos:** nuevo `~/aquality-respaldos-m2/aquality_20261212T005955Z.tar.age` (9,4 MB, sha256 verificado), con copia en `%USERPROFILE%\aquality-respaldos\`. Los anteriores se conservan: prueba-f11 (2), prueba-f8, prueba-f4 (2) y prueba.
- **Imágenes:** aquality/api y aquality/frontend en 10.0.0, f11-d6b4538 y f8-401fc24 (para volver atrás); worker-ml 10.0.0; grafana 12.4.16; playwright v1.60.0-noble; capturas-herr:local. No se borró ninguna.
- **Limpieza:** se quitó el worktree temporal ~/aquality-wt-f11 (su .env, borrado con shred). env.antes_F8.bak y env.antes_F11.bak se compararon con el .env actual (POSTGRES_* y todos los secretos iguales; solo difieren 6 parámetros no secretos agregados después; la clave de age no está en los .env) y se borraron con shred. Quedan fuera de git los node_modules del frontend y el archivo de entorno de las E2E en /dev/shm (se borra al reiniciar).
- **Commits:** `5fcb2bf` docs: capturas M2 con el mapa base real (tema oscuro, 2880×1800, WebP); este informe va en el commit siguiente de la misma rama, en `verificacion/pc-m2`, con push a origin. Solo 8 WebP en docs/assets/capturas/; sin cambios de código ni del README.
