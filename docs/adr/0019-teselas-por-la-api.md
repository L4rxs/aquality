# 0019 — Las teselas del mapa las sirve la API

**Estado.** Aceptada (HorizonF9, `E0b`; decisión `G-HAL-04` #1, opción B). Reemplaza a
[0004](0004-martin-teselas.md) y al apartado de Martin de [0016](0016-organizaciones-y-rls.md).

**Contexto.** Martin se conectaba con el dueño de la base, que se salta la RLS. Entre un usuario y
las teselas de otra organización había una sola barrera: la pregunta de Caddy a la API
(`forward_auth`). Si esa comprobación fallaba, o alguien alcanzaba el puerto de Martin en el
servidor, salían los datos de todas las organizaciones.

**Decisión.**

1. `GET /api/v1/tiles/{source}/{z}/{x}/{y}` entrega la tesela. Solo existen dos fuentes,
   `mvt_network_nodes` y `mvt_network_pipes`; `z` va de 0 a 22, y `x` e `y` dentro de su nivel.
2. Dos barreras independientes, probadas por separado (`tests/test_e0b_tiles.py`):
   - la **autorización** responde 403 si la red o la organización pedida no es del usuario;
   - la **RLS** de la sesión filtra las filas. Sin la primera barrera, la tesela sale vacía.
3. El navegador sigue pidiendo `/tiles/…`: Caddy lo envía a la ruta de la API. `martinUrl` y
   `AQUALITY_MARTIN_URL` conservan su nombre para no cambiar la configuración instalada.
4. Martin sale del compose de producción **y del de desarrollo**: con dos formas de servir teselas,
   las pruebas revisarían una y los usuarios usarían la otra.
5. `Cache-Control: private, no-cache` con `ETag`. El navegador puede guardar la tesela, pero pregunta
   antes de mostrarla. Quien abre otra sesión en el mismo equipo recibe 401 o 403, no lo guardado.
6. Cada proceso de la API atiende como máximo 8 teselas a la vez. Las demás esperan sin ocupar
   conexión a la base, y el resto del *pool* (20 + 10) queda para las otras pantallas.

**Alternativa descartada.** Martin con un rol sin `BYPASSRLS` y un tiquete firmado por petición:
dos sistemas de permisos que mantener iguales, y un secreto más.

**Consecuencias.**

- Un servicio, un puerto y una imagen menos.
- Las teselas usan procesador y conexiones de la API. Las mediciones, antes y después, están en el
  [informe de E0b](../verificaciones/2026-12-27-e0b-teselas-y-endurecimiento.md).
- Una fuente nueva se agrega a `FUNCTIONS` en `src/api/services/tiles.py`, y su función SQL debe ser
  `SECURITY INVOKER`: con `SECURITY DEFINER` se perdería la segunda barrera.
