# 0004 — Martin para teselas MVT detrás de la sesión

**Estado.** Reemplazada por [0019](0019-teselas-por-la-api.md) (`E0b`).

**Contexto.** El mapa necesita dibujar redes de miles de tramos con fluidez. Martin 0.8
publicaba sin autenticación todas las tablas con geometría.

**Decisión.** Martin sirve teselas vectoriales desde PostGIS, versión fijada por
digest, con `martin/config.yaml` (`auto_publish: false`) que publica solo `mvt_nodos` y
`mvt_tuberias`. En producción Caddy exige una sesión válida (`forward_auth` contra
`/api/v1/auth/sesion`) antes de entregar cualquier tesela.

**Consecuencias.** Las teselas no exponen datos sin sesión. F13 debe actualizar la
configuración de Martin al renombrar `municipio_id` en las vistas.
