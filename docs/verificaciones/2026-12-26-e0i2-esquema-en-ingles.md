# E0i2 · Esquema de la base de datos en inglés

Fecha: 26 de diciembre de 2026. Rama `HorizonF5`. Banco de pruebas en la nube: 4 CPU y 15 GB, PostgreSQL 18. Datos de prueba.

La revisión `0020b_english_schema` cambia de nombre las tablas, columnas, vistas, funciones, disparadores, políticas, índices y restricciones según [`GLOSARIO_ESQUEMA_INGLES.md`](../arquitectura/GLOSARIO_ESQUEMA_INGLES.md). No copia ni modifica filas. Las rutas, los JSON y las pantallas no cambian: cada consulta devuelve la columna con su nombre anterior (`name AS nombre`) hasta `E0i4`.

## Resultados

| Comprobación | Resultado |
| --- | --- |
| Cambios de nombre registrados en `aq_schema_renames_0020b` | 1.532 |
| Tiempo en la base de pruebas | 1,2 s de ida y 0,6 s de vuelta |
| Diferencias de esquema después de ir y volver a `0020a` | 0 |
| Contenido de cada tabla, antes y después, en ambos sentidos | Igual |
| SHA-256 y huella de un documento firmado | Iguales; la verificación pública lo reconoce |
| Bajar hasta `0014_gestion_usuarios` y volver a subir | Sin errores |
| `comparar_esquemas` (cadena anterior a Alembic contra base nueva) | Idénticos |
| Respaldo tomado antes del cambio, restaurado con el código nuevo | Mismas filas; los números de dictamen no se repiten; los firmados se siguen verificando |
| Los 17 disparadores que buscan la organización en la tabla padre | Probados uno por uno con dos organizaciones |
| Pruebas del servidor | 1.359 de 1.359 |
| Pruebas de la interfaz | 163 de 163 |
| Pruebas en navegador, sin cambiar la interfaz | 43 de 43 |

## Errores que habrían pasado sin aviso

- **Respaldos.** El respaldo preguntaba si existía `documentos_firmados`. Con el nombre nuevo la respuesta era "no existe" y habría dejado de verificar los firmados sin decirlo. Ahora la consulta es directa: si falta la tabla, falla.
- **Restauración.** `restore.sh` cerraba las tareas abiertas antes de actualizar la base. Con un respaldo anterior al cambio habría fallado a mitad de camino. Ahora actualiza primero.
- **Consultas con `SELECT *`.** Habrían cambiado las claves con las que se calcula la huella de una firma. Se reemplazaron por listas explícitas en `src/api/core/column_lists.py`.

## Al instalarla

- El código y la base cambian juntos: el servicio `init` migra antes de que arranquen la API y los procesos de cálculo. Haga un respaldo antes, como en cualquier actualización.
- Para volver a la versión anterior, primero baje la base con el código nuevo (`alembic downgrade 0020a_flow_zones`) y después cambie el código.
- Una consulta propia guardada fuera del repositorio, por ejemplo en Grafana, debe pasar a los nombres nuevos.

## Lo que no se probó

- `scripts/restore.sh` completo sobre el compose de producción. Se probó cada paso que depende de los nombres (volcado, restauración, migración, secuencias y firmados), pero no el script de punta a punta.
- El tiempo de la migración en una base grande. No depende del número de filas, sí del número de particiones.
- Los tableros `bi/` de Grafana: consultan vistas que todavía no existen (nacen en `E0c`).
