# 0005 — `red` en vez de `municipio` en el dominio

**Contexto.** El modelo de datos nació con `municipios` y `municipio_id`, pero un
municipio puede tener varias redes y un operador varias redes en varios municipios. Hay
además nombres en inglés y spanglish (`network_id`, tablas `audit_*`).

**Decisión.** Nombres en español en el dominio: `municipios` → `redes`, `municipio_id` →
`red_id`, `audit_*` → `auditoria_*`. El renombre se hace una sola vez, en F13, con
Alembic. Antes de F13, todo lo nuevo usa `red` y lo existente se deja como está.

**Consecuencias.** Hasta F13 conviven `red_id` (código nuevo, p. ej. visitas) y
`municipio_id` (heredado), y algunos endpoints aceptan los dos.
