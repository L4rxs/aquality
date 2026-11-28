# 0002 — Alembic como único camino del esquema

**Contexto.** Había migraciones con números repetidos, un orden mantenido a mano en el
compose y en un script, y `schema.sql` en paralelo. Sin migraciones versionadas no se
pueden actualizar instalaciones de clientes en versiones distintas.

**Decisión.** Alembic con SQL escrito a mano (`op.execute(text(...))`, sin ORM ni
autogeneración). La revisión base `0001_esquema_base` equivale exactamente a la cadena
anterior (`sql/legacy/`, congelada). El `init` del compose aplica `upgrade head` en cada
arranque y estampa las bases anteriores a F9. Las revisiones solo avanzan: para volver
atrás se restaura un respaldo.

**Consecuencias.** CI compara una base nueva con `upgrade head` contra la cadena legada
estampada y actualizada (`src/scripts/comparar_esquemas.py`). Cada revisión nueva trae
su test.
