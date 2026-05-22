# Workflow: Fase 8A — Infraestructura Visual & Vector Tiles
## Pasos
1. Agregar servicio `bm-martin` a `docker-compose.yml` (imagen `maplibre/martin:latest` o `urbica/martin`)
2. Configurar conexión a PostGIS: `DATABASE_URL=postgresql://bmuser:pass@postgres:5432/bluemetrics`
3. Crear vista/query para tiles: `nodos` y `tuberias` con atributos estáticos + `geom`
4. Levantar `bm-mapa-gerencia` (Nginx Alpine) apuntando a `frontend/gerencia/dist`
5. Configurar Caddy dev (contenedor o mkcert) para `app.local → :8085`, `api.local → :8000`
6. Validar endpoints: `http://localhost:8085/tiles/tuberias/{z}/{x}/{y}.pbf`
7. Configurar cache headers en Nginx para `.pbf` y assets estáticos

## Validación
- `curl -I http://localhost:8085/tiles/tuberias/12/2000/1500.pbf` → 200, content-type `application/vnd.mapbox-vector-tile`
- `docker compose ps` → todos healthy
- `mkcert` instalado y navegadores confían en `app.local`

## Archivos Clave
- `docker-compose.yml` (sección martin + nginx + caddy dev)
- `sql/009_tiles_views.sql`
- `frontend/gerencia/nginx.conf`
- `scripts/setup-https-dev.sh`