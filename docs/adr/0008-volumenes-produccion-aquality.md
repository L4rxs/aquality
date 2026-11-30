# 0008 — Volúmenes de producción con el prefijo `aquality_`

**Contexto.** En F10a la marca única pasó a ser Aquality y los nombres explícitos del
compose de desarrollo tomaron el prefijo corto `aq_` (contenedores `aq_*`, red `aq_red`).
En el compose de producción los volúmenes no tienen nombre explícito: Docker Compose los
nombra `<proyecto>_<volumen>`, y el proyecto se llama `aquality` (`name: aquality` en
`docker-compose.prod.yml`). Por eso los volúmenes de producción son `aquality_postgres_data`,
`aquality_epanet_modelos`, `aquality_epanet_calibrados`, `aquality_epanet_auditoria`,
`aquality_reportes_pdf`, etc. Cambiarlos a `aq_*` obligaría a copiar los datos de cada
volumen en toda instalación existente (base, modelos, candidatos, dictámenes y reportes),
con riesgo de perder documentos ya emitidos.

**Decisión (del usuario, 28-nov-2026).** Los volúmenes de producción se quedan como
`aquality_*` y **no se migran a `aq_*`**. El proyecto de compose de producción sigue siendo
`aquality`. El prefijo `aq_` queda solo para nombres explícitos del compose de desarrollo.

**Consecuencias.**
- Ninguna instalación necesita migrar volúmenes; respaldos (F7), `restore.sh`,
  `scripts/humo_produccion.sh` y la guía de respaldos siguen apuntando a `aquality_*`.
- No se renombra `name: aquality` del compose de producción ni se fijan nombres `aq_*` en
  sus volúmenes: hacerlo crearía volúmenes vacíos junto a los existentes.
- El paquete de instalación de F20 y el despliegue en nube de F21 usan los mismos nombres.
