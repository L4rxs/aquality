# 0018 — El código nuevo se escribe en inglés

**Estado.** Aceptada (HorizonF1, `E0i1`).

**Contexto.** El código mezcla español e inglés (`RepositorioModelos`, `ModelRepository`,
`useEstadoPresion`). Traducirlo todo de una vez frena las fases y arriesga romper lo que ya
funciona; seguir escribiendo en español aumenta lo que habrá que traducir después.

**Decisión.**

1. Los nombres nuevos (archivos, clases, funciones, tipos, tablas, columnas, rutas y
   parámetros de una API nueva) se escriben en inglés, con los términos de [`GLOSARIO_CODIGO_INGLES.md`](../arquitectura/GLOSARIO_CODIGO_INGLES.md).
2. Los textos que ve el usuario, los mensajes de la API y la documentación siguen en español
   de Colombia. Las tablas, columnas y rutas que ya existen (`alertas.red_id`) se usan como
   están: no se crean alias.
3. El código anterior se traduce una sola vez (`E0i2` a `E0i4`), después de HorizonF4 y
   antes de instalar el primer operador. Mientras tanto no se renombra por partes, salvo que
   un archivo se reescriba completo.

**Cómo se comprueba.** `scripts/guardrails.py` corre en cada commit y en el CI. Un archivo
que no esté en `scripts/guardrails_legacy_spanish.txt` y defina un nombre con un término en
español no pasa. Esa lista contiene los archivos anteriores a esta decisión y solo se reduce.

**Consecuencias.** Durante un tiempo conviven los dos idiomas, pero solo en archivos
distintos. La comprobación mira los nombres definidos, no las variables locales ni los
comentarios, y solo conoce los términos del glosario.
