# E1b · Posibles fugas por caudal nocturno y por diferencia con el modelo

Fecha: 29 de diciembre de 2026. Rama `HorizonF14`. Banco de pruebas en la nube: 4 CPU y 15 GB, Python 3.14, PostgreSQL 18, Valkey 9, Node 24. **Todas las series son sintéticas:** no hay telemetría real de un operador.

- **Caudal mínimo nocturno:** la menor media horaria entre las 2 y las 5 a. m., hora de Colombia. Una noche con menos de 2 horas medidas queda «Sin datos» con el motivo.
- **Diferencia con el modelo:** medido y simulado de la misma hora y el mismo punto, promediados por día. Solo días con sus 24 horas y desde el último cambio del modelo.
- **Límite de decisión:** CUSUM unilateral sobre la línea base (mediana y 1,4826·MAD). `k`, `h`, la ventana y las horas mínimas salen de `audit_rules`.

Cómo actualizar: [`GUIA_ACTUALIZACION.md`](../operacion/GUIA_ACTUALIZACION.md), sección 12. Migración `0027_leak_detection`.

## Qué tan bien detecta

500 semillas (1 a 500), con el código del producto y los valores iniciales de las reglas (`k = 0,5`, `h = 5`). Serie de la guía: 40 L/s de media, ruido del 4 % en la medición y del 3 % en el modelo. Cada semilla se evalúa dos veces: 365 días sin fuga y con una fuga de 2 L/s que empieza 30 días después de la línea base.

| | Caudal nocturno | Diferencia con el modelo |
| --- | --- | --- |
| Fuga detectada dentro del plazo pedido | 95,4 % (477 de 500) en 25 días o menos | 92,0 % (460 de 500) en 5 días o menos |
| Demora: mediana / percentil 95 | 9 / 23 días | 1 / 2 días |
| Ya estaba en alarma antes de la fuga | — | 8,0 % (40 de 500) |
| **Con alguna falsa alarma en 365 días sin fuga** | **0,2 % (1 de 500)** | **46,8 % (234 de 500)** |

**El criterio «0 falsas alarmas en 365 noches» se cumple en el caudal nocturno en 499 de 500 semillas, y no se cumple en la diferencia con el modelo.** No se ajustaron los umbrales para que pasara. La causa: con `h = 5`, un CUSUM sobre datos sin fuga se dispara por azar cada varios cientos de días, y el error de la línea base lo adelanta.

Las pruebas del repositorio usan la semilla 1, fijada antes de medir. El resto de semillas se corre con el mismo generador (`tests/detection_data.py`).

### Por qué la línea base tiene 56 días y no 28

La guía proponía 28. Con las mismas semillas:

| Línea base | Falsa alarma, noche | Detectada ≤ 25 días | Falsa alarma, modelo | Detectada ≤ 5 días |
| --- | --- | --- | --- | --- |
| 28 días | 2,8 % | 90,0 % | 47,0 % | 84,0 % |
| **56 días** | **0,2 %** | **95,4 %** | **46,8 %** | **92,0 %** |

El costo es esperar ocho semanas, en vez de cuatro, para la primera evaluación. La línea base son los primeros 56 días con dato y queda fija: nunca incluye los días que se evalúan ni aprende la fuga como normal.

### Para el ingeniero: qué pasa si cambia `CUSUM_H`

| `h` | Falsa alarma, noche | Detectada ≤ 25 días | Falsa alarma, modelo | Detectada ≤ 5 días |
| --- | --- | --- | --- | --- |
| 5 (inicial) | 0,2 % | 95,4 % | 46,8 % | 92,0 % |
| 6 | 0 % | 88,6 % | 32,0 % | 95,6 % |
| 8 | 0 % | 67,4 % | 13,4 % | 98,4 % |
| 10 | 0 % | 43,8 % | 7,0 % | 100 % |
| 12 | 0 % | 22,6 % | 3,6 % | 100 % |

**Un solo `CUSUM_H` no sirve bien a los dos métodos.** Recomendación: que la diferencia con el modelo tenga su propio límite, entre 10 y 12, y el caudal nocturno conserve 5. Exige una regla más y la decisión del ingeniero; por eso no se hizo aquí. Las series reales tendrán otro ruido: hay que repetir la medición con datos del piloto.

## Decisiones

| Decisión | Por qué |
| --- | --- |
| Una alerta está abierta hasta que alguien la atiende | Al atenderla deja de estar vigente y el CUSUM vuelve a cero; si la fuga sigue, abre otra. Un índice único impide dos abiertas aun con ejecuciones simultáneas |
| El caudal solo se compara con el modelo en las fuentes | El modelo no guarda el caudal por hora de los demás puntos. Esos sensores sí tienen caudal nocturno |
| La diferencia con el modelo empieza de nuevo cuando cambia el modelo | Un modelo nuevo la mueve sin que haya fuga |
| Las evaluaciones guardan la versión de cada regla | Se puede explicar una alerta aunque la regla cambie después |
| Las alertas nuevas no suman en los avisos del menú | Todavía no tienen pantalla (E1c). Se ven en el centro de alertas, el mapa y la planeación de visitas |

## Resultados

| Comprobación | Resultado |
| --- | --- |
| `ruff check`, `ruff format --check`, `mypy` (201 archivos), `guardrails.py` | Sin errores |
| Pruebas del servidor, con un worker real, entrando como `aquality_app_login`, en tres partes paralelas con su propia base | 1.938 correctas y 2 omitidas, las mismas de antes (antes de E1b: 1.890). Una falló en la primera pasada: comparaba un respaldo antiguo fila por fila y no esperaba las cinco reglas nuevas. Se corrigió y ahora exige que sobren exactamente esas cinco |
| Orden de las pruebas: la condición de `test_f09_step0.py` revisada después de cada archivo | Siempre se cumple |
| Dos ejecuciones seguidas y dos simultáneas de la detección | Una sola noche y una sola alerta |
| Migración: subir, bajar y subir con alertas y órdenes de campo ya creadas | Correcto; permisos iguales tras `aq_grant_rls()` |
| `compare_schemas`: base nueva frente a la cadena anterior | Idénticas |
| `npm run lint`, `npm run build`, Vitest | Sin errores; 200 de 200 |
| Pruebas en navegador, `e2e/contenedor.sh --trace off` | 51 de 51, sin regenerar capturas |
| `red_activa.inp`, `sql/legacy/` y `0001_esquema_base.sql` | Sin cambios |

El tamaño de la imagen `api` lo mide el CI en cada PR; esta fase no agrega librerías.

## Defectos encontrados

- **`tests/test_f09_step0.py` dependía del orden.** `tests/test_e0c2_app_role.py` corre la simulación de la hora, que desactiva las alertas del arranque y reescribe sus resultados; al limpiar borraba las nuevas sin devolver las anteriores. Hasta que otra prueba volvía a simular no quedaba ninguna alerta activa. Ahora esa limpieza deja las alertas y los resultados como estaban. La prueba de `f09` no se tocó.
- **La diferencia con el modelo da demasiadas falsas alarmas con `h = 5`** (arriba).

## Lo que no se hizo ni se probó

- **Rótulo de datos de demostración en Grafana.** No es un cambio pequeño: el usuario de los reportes no puede leer `networks.is_demo`. Hace falta otra migración que reescriba `aq_grant_bi()`, y cambiar los cinco tableros y sus pruebas. Mientras tanto, los tableros siguen sin avisar.
- **Datos reales y BattLeDIM.** No hay telemetría de un operador y el banco público no se descargó.
- **Fugas pequeñas o lentas, cambios de demanda por temporada y sensores que se descalibran:** pueden dar alarmas sin fuga o tapar una.
