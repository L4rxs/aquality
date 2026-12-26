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

**Cómo se comprueba.** Desde E0i4 no queda ningún archivo exento. Las tres comprobaciones
toman los términos del glosario:

- `scripts/guardrails.py`, en cada commit y en el CI: nombres de archivos, funciones,
  clases y tipos.
- `tests/test_english_code_standard.py`: variables locales, rutas, parámetros, esquemas y
  alias de SQL. Además, toda respuesta JSON que recibe la suite de pruebas se revisa clave
  por clave (`tests/english_api.py`).
- `src/test/englishIdentifiers.test.ts` (Vitest): todos los identificadores, archivos y
  carpetas del frontend.

Las excepciones están escritas en esos archivos, cada una con su razón.

**Consecuencias.** Un término en español que no esté en el glosario no se detecta: al
encontrar uno, se agrega. Los comentarios no se comprueban. Los valores guardados y el JSON
ya guardado en la base siguen en español; el JSON se traduce al responder, solo en
`src/api/core/stored_json.py` (`docs/arquitectura/CORRESPONDENCIA_API_E0i4.md`).
