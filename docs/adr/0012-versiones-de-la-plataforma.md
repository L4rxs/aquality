# 0012 — Versiones de la plataforma y servicios gestionados equivalentes en AWS y Azure

**Contexto.** Antes de F26 la plataforma tenía piezas sin soporte o muy atrasadas (Node 20,
Grafana 10.2, Martin 0.8.0, Python 3.11, PostgreSQL 15 + PostGIS 3.3, Debian 12) y las
dependencias de Python en rangos sueltos, de modo que dos construcciones de la misma
versión podían llevar librerías distintas. La plataforma se despliega en tres destinos
(servidor propio, AWS y Azure; sección 1.2 del plan): lo que va dentro de nuestras
imágenes puede ir a la última estable, pero lo que en la nube será un servicio gestionado
(PostgreSQL/PostGIS y el broker de Celery) debe existir gestionado en **los dos**
proveedores.

**Decisión.**

| Pieza | Antes | Desde F26 | Dónde |
|---|---|---|---|
| Python | 3.11 (Debian 12) | **3.14** sobre **Debian 13 (trixie)** (`python:3.14-slim-trixie`) | imágenes `api` y `worker-ml`, CI, ruff/mypy (`py314`) |
| Dependencias de Python | rangos en `requirements-*.txt` | rangos solo en los `.txt` (origen); versiones exactas con **huellas SHA-256** en `requirements-api.lock`, `requirements-worker-ml.lock` y `requirements-dev.lock` (`scripts/bloquear_dependencias.sh`, uv) | `pip install --require-hashes --no-deps` |
| WNTR / EPANET | 1.5.0 | 1.5.0 (sin rueda para 3.14: se compila en la etapa de construcción con gcc/g++; EPANET 2.2 viene precompilado en el paquete) | |
| pandas / NumPy | 2.2.3 / 2.4 | 2.3.3 / 2.5 (se evita pandas 3.0 por sus cambios de comportamiento) | |
| Node.js | 20 (CI mezclaba 20 y 22) | **24 LTS** | imágenes del frontend, todos los jobs del CI, `engines` |
| PostgreSQL + PostGIS | 15 + 3.3 | **18 + 3.6** (`postgis/postgis:18-3.6`, fijada por digest) | compose de producción y desarrollo, CI |
| Broker de Celery | `redis:7.2-alpine` | **Valkey 9.0.8** (`valkey/valkey:9.0.8-alpine`, BSD-3) en servidor propio; el CI prueba también **Redis 7.4** | compose, CI (matriz) |
| Martin | 0.8.0 | **1.16.1** (`ghcr.io/maplibre/martin`) | misma configuración `martin/config.yaml` |
| Grafana | 10.2.0 | **12.4.16** | |
| Caddy | 2.8 | **2.11.9** | |
| Uptime Kuma | 1.23.13 | **2.5.13** | |
| Imagen del compose de desarrollo | `gemelo-hidraulico-backend:latest` | `aquality/backend-dev:f26` | |

Todas las imágenes de terceros de los compose quedan fijadas por **etiqueta exacta y
digest**; ninguna usa `latest` (`tests/test_f26_plataforma.py`).

**Servicios gestionados (consultado el 4-dic-2026 en la documentación oficial):**

- **Amazon RDS for PostgreSQL**: PostgreSQL 18 disponible (18.4, 18.6, 18.7) con
  **PostGIS 3.6.3** en la tabla de extensiones por versión menor; PostgreSQL 19 aún sin
  PostGIS.
- **Azure Database for PostgreSQL – Flexible Server**: PostgreSQL 18 en disponibilidad
  general (18.6) con **PostGIS 3.6.4** (página de versiones actualizada el 20-nov-2026;
  extensiones, 13-jul-2026); PostgreSQL 19 en vista previa.
- **Amazon ElastiCache**: Valkey 7.2 a 9.1; Redis OSS solo hasta 7.1.
- **Azure Managed Redis**: Redis 7.4 en disponibilidad general (8.2 en vista previa; página
  del 17-nov-2026). Azure Cache for Redis está en retiro (página del 18-ago-2026): no se usa.

La versión más alta **con PostGIS** común a los dos es **PostgreSQL 18 + PostGIS 3.6**, la
meta del plan. Para el broker no hay una sola versión común (AWS gestiona Valkey; Azure,
Redis), así que el código usa solo comandos del protocolo común y el CI corre la suite
completa con los dos: Valkey 9.0 y Redis 7.4 (la serie gestionada en Azure).

**Fin de soporte** (páginas oficiales de cada proyecto, 4-dic-2026): Python 3.14, octubre de
2030; PostgreSQL 18, noviembre de 2030; Node 24 LTS, abril de 2028; Debian 13, soporte de
seguridad hasta 2028 y LTS hasta 2030. Ninguna pieza queda fuera de soporte.

**Actualización de PostgreSQL 15 → 18.** La imagen 18 guarda los datos en
`/var/lib/postgresql/18/docker` y exige montar `/var/lib/postgresql`; un directorio de
datos de 15 no se abre con 18. Por eso los compose usan un **volumen nuevo**
(`postgres18_data`) y el de 15 (`postgres_data`) queda intacto como vuelta atrás. Los datos
pasan con el respaldo de F7 (`scripts/respaldo.sh` antes de actualizar) y
`scripts/restore.sh` en la versión nueva, que deja Alembic en `head`. Procedimiento en
`docs/operacion/GUIA_BACKUP_RESTORE.md`.

**Consecuencias.**
- Los resultados de simulación no cambian: `scripts/comparar_simulaciones.py` comparó 46
  redes (5 de `epanet/modelos`, 13 sintéticas y 28 públicas del corpus de F25) entre
  Python 3.11 / pandas 2.2.3 / NumPy 2.4 y Python 3.14 / pandas 2.3.3 / NumPy 2.5 con
  tolerancia de 1 mm de presión, 0,001 L/s y 0,001 h de edad: las 46 coinciden con
  diferencia máxima **cero**.
- Subir una dependencia es: cambiar el rango, correr `scripts/bloquear_dependencias.sh`
  y revisar el diff de los `.lock`. Cambiar WNTR exige repetir la comparación.
- Construir las imágenes de Python requiere gcc/g++ en la etapa de construcción (WNTR);
  la imagen final no los lleva.
- Martin 1.x mantiene la configuración y las rutas de las teselas (`/{fuente}/{z}/{x}/{y}`);
  no se publica ninguna tabla fuera de las dos vistas.
- Dependabot o Renovate (F23) mantendrá estas versiones al día.
