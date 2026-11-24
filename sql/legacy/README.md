# sql/legacy — cadena SQL anterior a Alembic (congelada)

Hasta F9 el esquema de Aquality se creaba aplicando estos archivos a mano, en
el orden de `src/scripts/esquema_legado.py` (`ORDEN_SQL`): el servicio `init`
de producción los registraba en la tabla `migraciones_sql` y el compose de
desarrollo los montaba en `docker-entrypoint-initdb.d`.

**Desde F9 el único camino para crear o actualizar el esquema es Alembic**
(`alembic/versions/`). La revisión base `0001_esquema_base` es exactamente el
resultado de esta cadena (de `schema.sql` a `027_planes_visita.sql`), con sus
vistas, funciones, triggers, índices y datos semilla. Lo comprueban
`tests/test_f09_alembic.py` y el paso de CI "Comparación de esquemas"
(`python -m scripts.comparar_esquemas`).

## No editar ni agregar archivos aquí

Toda migración nueva es una revisión de Alembic (regla de la sección 1.1 del
plan maestro). Estos archivos solo se usan para:

1. **Completar y estampar una base anterior a F9.** El `init` reconoce una base
   sin `alembic_version`: si tiene el registro `migraciones_sql`, aplica los
   archivos que le falten; luego la estampa en `0001_esquema_base` y la lleva a
   `head`. Así se restaura en una instalación con F9 un respaldo hecho antes de
   F9 (ver `docs/GUIA_BACKUP_RESTORE.md`).
2. **Ser la referencia** de la comparación de esquemas.
3. **Regenerar o auditar** la revisión base (`src/scripts/generar_base_alembic.py`).

## Archivos que nunca estuvieron en la cadena

Estaban en `sql/` antes de F9 y no se aplicaban en ninguna instalación, así que
no forman parte del esquema actual ni de la revisión base:

| Archivo | Por qué |
|---|---|
| `006_fix_nodos_scope_por_municipio.sql` | La llave compuesta `(municipio_id, id)` de `nodos` ya está en `schema.sql`. |
| `010_bi_materialized_views.sql` | Vistas materializadas de BI con errores previos (nunca se montó). |
| `011_bi_readonly_user.sql` | Crea un rol `grafana_bi` con contraseña fija; no debe aplicarse. |

Los números repetidos que sí están en la cadena (`005_balance_calidad_reportes`
y `005_ensure_municipios_grafana`, `010_reportes_inmutables`, `011_tiles_views`)
quedaron dentro de la revisión base en el orden de `ORDEN_SQL`.
