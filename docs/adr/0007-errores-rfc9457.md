# 0007 — Errores de la API en formato RFC 9457

**Contexto.** Cada endpoint devolvía errores con una forma distinta: `detail` como
texto, como lista (validación) o como diccionario con `error_code`, y algunos mensajes
en inglés.

**Decisión.** Todo error de la API es `application/problem+json` (RFC 9457): `type`,
`title` en español, `status` (el mismo código HTTP de antes), `detail` siempre texto en
español e `instance`. Los datos extra van como miembros de extensión (`errores` en un
422, `error_code`, `diagnostico`). Un 500 no controlado no envía la traza. Implementado
en `src/api/core/problemas.py`.

**Consecuencias.** El frontend lee siempre `detail`. Cambió el contrato de los errores
de escenarios (el `error_code` dejó de estar dentro de `detail`), única excepción
permitida por el plan.
