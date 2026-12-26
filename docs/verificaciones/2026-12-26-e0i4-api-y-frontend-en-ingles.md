# E0i4 · API, teselas y frontend en inglés

Fecha: 26 de diciembre de 2026. Rama `HorizonF7`. Banco de pruebas en la nube: 4 CPU y 15 GB, Python 3.14, PostgreSQL 18, Valkey 9, Node 24. Datos de prueba.

Las rutas, los parámetros, los JSON, los mensajes, las teselas y todo el código del frontend pasan al inglés. Lo que ve el usuario sigue en español. Los nombres viejos y nuevos están en [`CORRESPONDENCIA_API_E0i4.md`](../arquitectura/CORRESPONDENCIA_API_E0i4.md).

**Al actualizar una instalación, todo cambia en el mismo paso** y los programas propios que llamen a la API con nombres viejos dejan de funcionar: [`GUIA_ACTUALIZACION.md`](../operacion/GUIA_ACTUALIZACION.md), sección 6.

## Resultados

| Comprobación | Resultado |
| --- | --- |
| `ruff check`, `ruff format --check`, `mypy` (177 archivos), `guardrails.py`, `pre-commit --all-files` | Sin errores |
| Pruebas del servidor, con un worker real | 1.420: 1.419 correctas y 1 omitida, que ya se omitía antes (al empezar eran 1.380 con 2 omitidas) |
| `npm run lint`, `npm run build`, Vitest | Sin errores; 170 de 170 |
| Pruebas en navegador con `e2e/contenedor.sh --trace off` | 48 de 48 (al empezar eran 43), con las capturas visuales sin regenerar |
| `any` en `frontend/aquality-web/src` | De 66 a 0, antes de tocar el JSON |
| `openapi.json` viejo contra nuevo, aplicando la tabla | Ninguna diferencia sin explicar |
| API vieja y nueva sobre **la misma base**, respuesta por respuesta | 566 peticiones `GET` con dos roles; las diferencias se explican abajo |
| Migración `0020c`: subir, bajar, subir, bajar, subir | Las funciones quedan idénticas cada vez |
| `python -m scripts.compare_schemas` | Idénticos |
| Humo de producción con Compose | Correcto en la versión anterior, en la actualizada y en la restaurada |
| Respaldo **anterior a E0i4** restaurado en un entorno limpio y en sitio | Verificado las dos veces |
| Secretos (`gitleaks` 8.30.1), en el árbol y en los commits | Ninguno |
| Finales de línea del frontend | 19 archivos CRLF antes y 19 después |
| SHA-256 de cada `red_activa.inp` | Iguales |

## Lo que no se podía romper

Con la versión anterior en el Compose de producción se crearon dos documentos firmados (uno anulado), un plan con su enlace, un escenario, un cierre, mediciones, una calibración e importaciones. Después se actualizó.

- **Documentos firmados:** las filas de documentos, auditorías, perfiles y enlaces quedaron idénticas (mismo md5). Los PDF conservan su SHA-256.
- **QR ya impresos:** `/api/v1/auditoria/verificar/{huella}` responde exactamente lo mismo que antes, con sus claves en español. Los documentos nuevos imprimen esa misma dirección. `/api/v1/audits/verify/{fingerprint}` es la que usa la plataforma.
- **Enlaces de visita:** una dirección vieja `/visita#t=…`, abierta en un navegador, llega a `/visit#t=…` con el mismo token y muestra el plan.
- **Marcadores:** cada página vieja redirige a la nueva, con sus parámetros.
- **JSON guardado:** conserva sus claves. Lo traduce al responder `src/api/core/stored_json.py`, el único lugar que lo hace. Hay pruebas con filas viejas y nuevas.
- **Navegador:** `src/lib/legacyStores.ts` lee las claves anteriores de `localStorage`.
- **CSV y *data logger*:** aceptan los encabezados de siempre.

## La guardia

Tres barreras que leen el mismo glosario. Cada una tiene una prueba que demuestra que falla con un nombre en español:

1. `scripts/guardrails.py`: archivos, funciones, clases y tipos de Python.
2. `tests/test_english_code_standard.py`: rutas, parámetros, esquemas, nombres citados en las descripciones de OpenAPI, alias de SQL, claves y teselas. Además, `tests/conftest.py` revisa **cada respuesta JSON** que recibe cualquier prueba.
3. `frontend/aquality-web/src/test/englishIdentifiers.test.ts`: identificadores, archivos y carpetas del frontend.

Las excepciones están escritas una por una, con su motivo.

## Decisiones

- **Sin alias de las rutas viejas**, salvo la impresa en los QR. Mantener dos API iguales duplica las pruebas y nunca se retira.
- **La dirección impresa conserva también sus claves.** Alguien pudo escribir un programa que la lee.
- **La traducción se hace al responder y no con una migración.** Un `UPDATE` tocaría filas firmadas y rompería huellas.
- **Los identificadores de `modules/attention` siguen a la carpeta de su página** (`mapa` → `map`).

## Diferencias explicadas entre la API vieja y la nueva

- `reemplazado_por` es `replaced_by` cuando es un documento y `replaced_by_id` cuando es un número.
- El modelo activo de `calibrations/versions` es `active_model`; el de cada versión, `is_active`.
- `GET /networks/{id}` entrega ahora `created_at`; antes llegaba siempre vacío porque la consulta y el esquema usaban nombres distintos.
- Los mensajes de error que citan un parámetro o una ruta citan el nombre nuevo.
- `target_municipio_id`, alias obsoleto, se retiró de dos formularios.

## Errores encontrados

De esta fase, corregidos antes del PR:

- **Motivos vacíos en el plan de visita.** El enlace mostraba los motivos en blanco y el PDF habría dicho "Agregado a mano" en puntos sugeridos. El servidor releía con la clave vieja algo ya traducido. Ninguna prueba lo detectaba; apareció al comparar las dos API sobre la misma base. Ahora hay pruebas para los dos casos.
- **Historial de simulaciones** con sus parámetros guardados sin traducir. Corregido, con prueba.
- **Pruebas que ya no probaban nada:** buscaban con `not in` nombres viejos del frontend. Ahora buscan los actuales.
- **`scripts/measure_import.py`** leía una clave y unas capas que ya no existen.

Anteriores a esta fase:

- **`restore.sh` avisaba de un fallo que no existía.** Si se firmaba un documento después del último arranque, terminaba en error por `sistema/migracion-volumenes.json`, una marca de trabajo del `init`. Con la versión anterior pasa igual. Corregido, con prueba: los demás objetos se siguen comparando.
- **Las válvulas de cierre nunca se ven en el mapa. Sin corregir en esta fase; corregido después en `HorizonF7b`: el mapa llega al 18.** El mapa llega hasta el acercamiento 16 y esas válvulas, los diámetros y los nombres de los nudos se dibujan desde el 17. Corregirlo cambia lo que ve el usuario. Las válvulas reguladoras (PRV, TCV) sí se ven.

## Lo que se dejó como estaba

- Valores guardados, variables de entorno, servicios del Compose, nombres de los `.sh`, opciones de comandos, claves de Redis, prefijos del almacén y manifiesto del respaldo.
- *(Corregido después en `HorizonF7b`.)* Dos textos dicen `/campo` (el PDF de visita y su página). La dirección sigue sirviendo porque redirige a `/field`.
- *(Corregido después en `HorizonF7b`.)* La interfaz muestra `auditoria_reglas`, el nombre viejo de una tabla, en la leyenda de confianza y en el cierre de tuberías.
- El comentario de las funciones de teselas en la base aún dice `?red=`; el parámetro es `network`.

## Lo que no se probó

- La imagen `worker-ml`: aquí no se puede descargar PyTorch. La construye el CI. Las tareas de IA sí se probaron con un worker en la cola `ml`.
- La imagen oficial de Martin: aquí corrió el mismo programa (1.16.1) en una imagen propia.
- La etapa de compilación de la imagen `api` usó `python:3.14-trixie` en lugar de instalar gcc con apt, bloqueado aquí. La imagen final es la misma.
- `test_voided_opinion_is_not_a_reason` se omite, igual que antes, si la base de prueba no tiene un perfil profesional.
- Una instalación real con datos de un cliente.
