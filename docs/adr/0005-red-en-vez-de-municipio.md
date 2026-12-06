# 0005 — `red` en vez de `municipio` en el dominio

**Contexto.** El modelo de datos nació con `municipios` y `municipio_id`, pero un
municipio puede tener varias redes y un operador varias redes en varios municipios. Hay
además nombres en inglés y spanglish (`network_id`, tablas `audit_*`).

**Decisión.** Nombres en español en el dominio: `municipios` → `redes`, `municipio_id` →
`red_id`, `audit_*` → `auditoria_*`. El renombre se hace una sola vez, en F13, con
Alembic. Antes de F13, todo lo nuevo usa `red` y lo existente se deja como está.

**Consecuencias.** Hasta F13 conviven `red_id` (código nuevo, p. ej. visitas) y
`municipio_id` (heredado), y algunos endpoints aceptan los dos.

**Aplicación (F13).** Revisión `0015_renombre_red`: tablas, columnas, vistas, restricciones,
índices, secuencias y funciones de teselas renombradas en una sola migración reversible (cada
cambio queda registrado en `aq_renombres_f13` para deshacerlo exacto). No se crearon vistas de
compatibilidad con los nombres viejos: el renombre entra completo en la misma versión que el
código. Quedan como alias obsoletos durante una versión, con las cabeceras `Deprecation: true`
y `Link: <…>; rel="successor-version"` (`api.core.compat`): la ruta `/api/v1/municipios/…`, los
parámetros `municipio_id`, `municipio_codigo` y `municipio`, el campo de formulario
`target_municipio_id` de la auditoría y la variable de entorno `MUNICIPIOS`. Los campos de las
respuestas JSON cambian sin alias (el frontend cambia en la misma versión). Los datos guardados
(JSON de documentos firmados, informes) no se reescriben: conservan sus claves, y el contenido
firmado del dictamen sigue usando la clave `target_municipio_id` para que la misma auditoría dé
el mismo SHA-256.
