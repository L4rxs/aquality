# E0b · Teselas por la API, límite de tiempo y endurecimiento del despliegue

Fecha: 27 de diciembre de 2026. Rama `HorizonF9`. Banco de pruebas en la nube: 4 CPU y 15 GB, Python 3.14, PostgreSQL 18, Valkey 9, Caddy 2.11, Node 24. Datos de prueba.

- **Teselas:** las entrega la API, con autorización y RLS. Martin ya no existe ([ADR 0019](../adr/0019-teselas-por-la-api.md)).
- **Límite de tiempo:** una consulta de la API de más de 30 s se corta y responde 503 con un mensaje en español.
- **Valkey** exige contraseña y **la API** solo cree la IP que le informa Caddy.

Cómo actualizar: [`GUIA_ACTUALIZACION.md`](../operacion/GUIA_ACTUALIZACION.md), sección 8. Sin migraciones.

## Resultados

| Comprobación | Resultado |
| --- | --- |
| `ruff check`, `ruff format --check`, `mypy` (181 archivos), `guardrails.py` | Sin errores |
| Pruebas del servidor, con un worker real | 1.528 correctas y 1 omitida, por no tener `gitleaks` en la ruta; con él, pasa |
| `npm run lint`, `npm run build`, Vitest | Sin errores; 182 de 182 |
| Pruebas en navegador, `e2e/contenedor.sh --trace off`, dos veces seguidas sobre la misma base | 49 de 49 en cada una, sin regenerar capturas. Las teselas, por la API |
| Compose de producción: arranque, humo, respaldo, simulacro y restauración en sitio | Correcto |
| Secretos en los cambios (`gitleaks` 8.30.1) | Ninguno |
| SHA-256 de cada `red_activa.inp` | Iguales |

## Aislamiento de las teselas

| Situación | Resultado |
| --- | --- |
| Sin sesión | 401 |
| Red u organización ajena, con la autorización activa | 403 |
| Lo mismo, con la autorización desactivada en la prueba | 200 con 0 bytes: la RLS no deja pasar filas |
| Usuario limitado a algunas redes: una fuera de su lista, u `org` completa | 403; sin la autorización, 0 bytes o solo sus redes |
| Fuente que no está en la lista | 403 |
| `z` mayor que 22, o `x`/`y` fuera del nivel | 422 |
| Otra persona abre sesión en el mismo navegador | La tesela guardada no se muestra: el navegador pregunta y recibe 401 o 403 |

## Moverse rápido por el mapa, antes y después

Red BWSN2: 12.527 nodos y 14.831 tuberías, la más grande disponible. Compose de producción, por Caddy con HTTP/2. Cada usuario simulado salta de zona y de zoom sin pausa durante 10 a 12 s, bastante más que una persona. El programa que mide comparte las 4 CPU con la plataforma. *En transacción* es el máximo de conexiones ocupadas a la vez. La última columna es la mediana de cinco consultas de otras pantallas durante la carga (en reposo, de 10 a 30 ms).

| Usuarios | Versión | Teselas/s | Tesela: mediana / p95 | En transacción | Otras pantallas |
| --- | --- | --- | --- | --- | --- |
| 1 | Antes | 84 | 77 / 119 ms | 28 | 11 a 26 ms |
| 1 | Después | 83 | 160 / 319 ms | 6 | 11 a 29 ms |
| 3 | Antes | **La API se bloquea** | — | 60 de 60 | Sin respuesta (25 s) |
| 3 | Después | 189 | 334 / 757 ms | 6 | 174 a 279 ms |
| 5 | Antes | **La API se bloquea** | — | 60 de 60 | Sin respuesta (25 s) |
| 5 | Después | 194 | 829 / 1.734 ms | 11 | 329 a 459 ms |
| 10 | Después | 25 útiles; el resto, cancelado al moverse | 2.043 / 8.523 ms | 11 | 416 a 520 ms |

- **La versión anterior tenía un bloqueo grave que nadie había visto.** Cada tesela pedía permiso a la API sin límite de cuántas a la vez. Las peticiones que esperaban una conexión ocupaban todos los hilos, y las que ya tenían conexión se quedaban sin hilo para terminar. Con 3 usuarios, `/health` dejó de responder. Con 5 no se recuperó en 3 minutos, hasta reiniciar.
- **Con un solo usuario, cada tesela tarda ahora el doble** (160 ms contra 77), porque pasan de 8 en 8 por proceso.
- **Con varios usuarios las otras pantallas sí se vuelven más lentas**, sin fallar: el límite es el procesador, no las conexiones.
- Se probó también con 4 teselas a la vez. Las otras pantallas mejoraron (99 a 290 ms con 5 usuarios), pero las teselas tardaron 50 % más. Se dejó en 8 (`MAX_CONCURRENT_TILES`).

## Actualización, respaldo y restauración, con el Compose de producción

1. Se instaló la versión anterior, sin contraseña de Valkey, y se dejaron 4 tareas en espera (3 reportes y 1 simulación).
2. **Compose nuevo sin `REDIS_PASSWORD`:** se detiene con el mensaje que dice qué agregar. Los contenedores siguieron arriba y las tareas en su cola.
3. **Con la contraseña y los pasos de la guía:** en servicio a los 44 s. Las 4 tareas se ejecutaron, la sesión abierta siguió sirviendo y el contenedor de Martin desapareció.
4. Humo correcto; respaldo cifrado; simulacro de restauración en un entorno limpio; restauración en sitio. Los documentos coincidieron con su SHA-256.
5. **Volver a la versión anterior** sobre los mismos datos: el humo pasó.

La contraseña de Valkey no aparece en los registros de ningún servicio ni en los argumentos de los procesos. Quien tenga acceso a Docker en el servidor sí puede verla en las variables del contenedor, igual que la de la base.

**IP falsificada.** Con `X-Forwarded-For`, `X-Real-IP` y `Forwarded` falsos, por Caddy y por el puerto de la API, `access_logs` guardó la dirección real de la conexión.

## Operaciones de más de 30 segundos

Lo pesado (importar, simular, calibrar, auditar, generar reportes) ya se encola: la API responde 202 y trabaja un *worker*, sin límite. Lo que corre dentro del contenedor de la API pero no la sirve (respaldo, restauración, migraciones) tampoco lo tiene. No se encontró ninguna consulta legítima de la API cerca de los 30 s: en las dos corridas completas en navegador, con redes pequeñas, ninguna pasó de 2 s. El límite es por consulta, no por petición.

## Diferencias con la instalación real

- La imagen de la API se construyó sobre una base equivalente a la oficial, con los certificados de este entorno, y PyTorch de PyPI. La de la interfaz, también con base local.
- Para medir el "antes" se usó Martin 1.16.1 con el binario oficial de GitHub, no su imagen.
- El CI construye las imágenes normales.

## Lo que queda

- El riesgo de agotar conexiones por hilos sigue existiendo para otras rutas si llegan más de 40 peticiones lentas a la vez. Ya no lo provoca el mapa.
- La actualización con Caddy instalado en el servidor (`install-caddy.sh`) no se probó; sí que la API ve ese tráfico como la puerta de enlace que dice la guía.
- `/api/v1/auth/session` ya no la llama nadie en el repositorio. Se conservó por si algún cliente la usa.
- La API entra a la base con el dueño y cambia de rol en cada transacción. Separar los dos usuarios está aprobado y va en `E0c`.
