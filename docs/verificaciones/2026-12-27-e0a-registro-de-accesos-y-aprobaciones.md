# E0a · Registro de accesos, contraseña al aprobar y "Orden registrada"

Fecha: 27 de diciembre de 2026. Rama `HorizonF8`. Banco de pruebas en la nube: 4 CPU y 15 GB, Python 3.14, PostgreSQL 18, Valkey 9, Node 24. Datos de prueba.

- **Registro de accesos:** la base rechaza modificar, borrar o vaciar `access_logs`. Cada fila queda enlazada con la anterior por una huella y `aq_verify_access_logs()` dice en qué fila se rompe la cadena.
- **Contraseña:** la piden aprobar una calibración, aprobar una orden de telecontrol y revocar un aval, con el mismo contador de fallos de la firma.
- **Telecontrol:** una orden aprobada queda como "Orden registrada", con quién la aprobó. No se escribe en ningún equipo.

Cómo actualizar y qué se pierde al volver atrás: [`GUIA_ACTUALIZACION.md`](../operacion/GUIA_ACTUALIZACION.md), sección 7.

## Resultados

| Comprobación | Resultado |
| --- | --- |
| `ruff check`, `ruff format --check`, `mypy` (180 archivos), `guardrails.py` | Sin errores |
| Pruebas del servidor, con un worker real | 1.459 en total: 1.457 correctas y 2 omitidas, las mismas de antes. Una se omite por no tener `gitleaks` en el entorno; con él instalado, pasa (al empezar: 1.418 correctas y 2 omitidas) |
| `npm run lint`, `npm run build`, Vitest | Sin errores; 180 de 180 |
| Pruebas en navegador con `e2e/contenedor.sh --trace off`, con la E2E 15 | 48 de 48, con las capturas sin regenerar; las de flujos y usuarios, otra vez sobre la misma base: 20 de 20 |
| Migraciones: subir, bajar a `0020c_mvt_english` y volver a subir, con 100.000 filas | Al bajar, el esquema queda idéntico al original; al volver a subir solo cambia el orden interno de las columnas |
| `python -m scripts.compare_schemas` | Idénticos |
| Secretos en los commits (`gitleaks` 8.30.1) | Ninguno |
| SHA-256 de cada `red_activa.inp` | Iguales |

**La E2E 15 necesitó una corrida aparte.** Con la telemetría de prueba, la calibración sale rechazada por su criterio y la prueba termina bien sin llegar a aprobar, también con `E2E_APROBAR_CALIBRACION=1`. En una base nueva sin esa telemetría sí aprobó: la clave errada se rechazó, la correcta aprobó y las dos quedaron en el registro.

## La cadena

| Lo que se hizo como dueño de la base, saltándose el disparador | ¿Se detecta? |
| --- | --- |
| Cambiar una fila, borrar una del medio o borrar la última | Sí, con `aq_verify_access_logs()` |
| Cambiar una fila y recalcular su propia huella | Sí, en la fila siguiente o contra la última huella guardada |
| Recalcular la cadena entera | **Solo** al comparar con el manifiesto de un respaldo anterior |

La cadena detecta cambios, no los impide. Las filas anteriores a `0022` quedan enlazadas desde la actualización: no hay forma de saber si alguien las cambió antes.

## Inicios de sesión simultáneos

La cadena pone en fila las escrituras del registro. API con 2 procesos, 200 inicios de sesión por medición:

| Simultáneos | Antes: mediana / p95 | Después: mediana / p95 | Espera más larga por un bloqueo |
| --- | --- | --- | --- |
| 10 | 748 / 924 ms | 763 / 920 ms | Ninguna observada |
| 40 | 3.011 / 3.637 ms | 2.866 / 3.340 ms | 12 ms |

Ningún interbloqueo. El tiempo lo pone la verificación de la contraseña, no el registro. Si una transacción abierta retiene la cadena, la escritura espera 5 segundos como máximo, la petición sigue y **esa entrada no queda en `access_logs`**: el fallo queda en el log de la API.

## Respaldo y restauración, con el Compose de producción

1. Se instaló la versión anterior, pasó el humo, se agregaron dos órdenes de telecontrol y se hizo un respaldo cifrado.
2. **Respaldo anterior a E0a** en un entorno limpio con la versión nueva: se restauró, migró a `0023` y pasó el humo. Las 7 filas del registro quedaron con el mismo contenido y encadenadas; la orden `ejecutado` quedó como `orden_registrada`.
3. **Actualización en sitio** de la instalación anterior: igual resultado.
4. **Respaldo nuevo**, restaurado en sitio: la cadena quedó completa y coincide con el manifiesto. Después se alteró una fila y `verificar` señaló su posición.

Diferencias con la instalación real: la imagen de la API se construyó sin `apt` (Debian está bloqueado aquí), la de la interfaz con los archivos ya compilados y Martin 1.16.1 con el binario oficial de GitHub. El CI construye las imágenes normales.

## Errores anteriores que se encontraron

- **La lista de órdenes de telecontrol salía siempre vacía desde E0i4**, y con ella el botón de revertir. La interfaz leía la respuesta vieja de la API. Corregido, con prueba.
- **La confirmación de una orden podía nombrar otra válvula** si se seleccionaba una distinta después de simular. Corregido.
- **El detalle de una restauración salía con claves en español** en `/api/v1/auth/access-logs`, también desde E0i4. Corregido, con prueba.

## Para tener en cuenta

- Las órdenes aprobadas antes de E0a no dicen quién las aprobó en `approved_by`; el registro de accesos sí.
- Una organización con filas en el registro no se puede borrar. Ya era así por su llave foránea.
