# 0013 — Particionado mensual nativo y simulación incremental

**Contexto.** `resultados_simulacion` crece con cada red y cada hora (con 30 redes se
superan los mil millones de filas al año) y cada simulación horaria reescribía la ventana
de 24 h completa: 24 veces más escrituras de las necesarias, con dos restricciones únicas
idénticas que duplicaban el mantenimiento de índices (hallazgo de F10b). `telemetria_raw`
y `mediciones_campo` son también series de tiempo. La plataforma se instala en tres
destinos con el mismo código (servidor propio, AWS y Azure; sección 1.2 del plan), así
que la solución no puede depender de extensiones que un PostgreSQL gestionado no ofrezca
o que exijan otra pieza (`pg_partman` necesita `pg_cron` o un proceso externo para el
mantenimiento; TimescaleDB no está en Azure Flexible Server y tiene licencia propia: F19).

**Decisión.**

- **Particionado nativo de PostgreSQL por rango mensual**, con SQL propio y PL/pgSQL
  (disponibles en RDS y en Azure Flexible Server), sin `pg_partman` ni `pg_cron`:
  `resultados_simulacion` y `telemetria_raw` por `timestamp`, `mediciones_campo` por
  `fecha_hora`. Una partición por mes con límites en UTC (`<tabla>_pAAAAMM`) y una
  **partición por defecto** (`<tabla>_pdefecto`) como red de seguridad: ninguna inserción
  falla por falta de partición.
- La revisión de Alembic `0005_particionado_mensual` convierte las tablas **con sus
  datos** (renombrar, crear la particionada con `LIKE`, crear las particiones, copiar,
  comprobar conteo e `id` máximo, recrear restricciones, índices, claves foráneas, vistas
  dependientes, comentarios y permisos, conservar la secuencia y borrar la original) en la
  misma transacción del `init`. La clave primaria pasa a `(id, columna de partición)`,
  como exige PostgreSQL; ninguna tabla referencia esos `id`.
- **Mantenimiento** con las funciones `aq_asegurar_particion_mes` (crea el mes; si la
  partición por defecto tiene filas de ese mes, las mueve antes de adjuntarla) y
  `aq_retener_particiones` (borra particiones completas), que llaman la tarea diaria
  `api.tasks.particiones_tasks.mantener_particiones` (beat, 2:20, cola `general`) y el
  `init`. Configuración por variables de entorno: `PARTICIONES_MESES_ADELANTE` (3) y
  `RETENCION_*_MESES` (0 = sin límite; por defecto solo la telemetría cruda tiene 1 mes,
  coherente con su limpieza de 7 días).
- **Índices:** queda una sola única en `resultados_simulacion`
  (`uq_resultados_municipio_nodo_ts`, la del `ON CONFLICT`) y sale
  `idx_resultados_municipio` (la única empieza por `municipio_id`). En
  `resultados_simulacion` se **conserva el B-tree por tiempo**: `MAX(timestamp)` (`/health`,
  balance, mapa) lo resuelve en 0,4 ms frente a 274 ms con solo BRIN (7,2 millones de filas
  sintéticas, ver el plan); un BRIN adicional no aporta porque sus consultas por rango
  filtran también por red. En `telemetria_raw`, cuyas consultas son solo por rango de
  tiempo sobre datos que llegan en orden, el B-tree por tiempo se **reemplaza por un BRIN**
  (≈240 kB frente a ≈12 MB por mes de B-tree).
- **Simulación incremental:** la ventana de 24 h se sigue simulando entera (para alinear
  la hora del reloj con la del patrón), pero solo se escriben las horas que no están
  guardadas para la red. Si la huella SHA-256 del `.inp` difiere de la de la última
  simulación (guardada en `simulaciones.parametros.modelo_sha256`), se reescribe la
  ventana completa. El `ON CONFLICT DO UPDATE` actualiza todas las columnas que escribe,
  también `calidad` y `edad_agua`.

**Consecuencias.**

- Escritura horaria 24 veces menor (v9: 38 208 → 1 592 filas, guardado 1,42 s → 0,05 s;
  BWSN2: 300 648 → 12 527 filas, 10,5 s → 0,38 s) y consultas de series que leen solo las
  particiones de su rango (`EXPLAIN`).
- Un valor guardado para una hora es el de la primera simulación que la calculó con ese
  modelo; antes lo sobrescribía la última. `GET /simulations/{id}/resultados` devuelve las
  filas que escribió esa simulación (en la corrida horaria, la hora nueva).
- Borrar historia es una decisión explícita (retención por tabla); por defecto no se borra
  nada de `resultados_simulacion` ni de `mediciones_campo`.
- Las revisiones solo avanzan: volver atrás es restaurar un respaldo anterior (F7). Un
  respaldo anterior a F8 se restaura y el `init` aplica la 0005 sobre él.
- Si en el futuro la telemetría a 1–5 minutos lo exige, F19 evalúa TimescaleDB sobre esta
  base.
