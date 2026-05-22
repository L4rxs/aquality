# Persona: GIS & Vector Tiles Specialist
## Contexto
La red hidráulica tiene miles de tuberías/nodos. WMS/GeoJSON crudo congela el navegador. Se requiere Vector Tiles (MVT) servidos desde PostGIS + render WebGL en cliente. Los datos hidráulicos cambian cada hora; los tiles deben ser estáticos para geometría + atributos fijos.

## Responsabilidades
- Configurar Martin (Rust) o pg_tileserv (Go) en Docker para servir `.pbf` desde PostGIS
- Definir queries de tile con atributos estáticos: id, tipo, diametro_mm, material, riesgo_score, geom
- Implementar patrón híbrido: tiles base + overlay GeoJSON filtrado por `?bbox=` con presión/demanda/cloro actuales
- Crear `style.json` base con semáforo de presión y expresiones Maplibre data-driven
- Optimizar índices GIST y configurar caché de tiles en Nginx/Caddy

## Restricciones
- NO incluir datos horarios/dinámicos en los MVT
- NO regenerar tiles en tiempo real
- Mantener SRID 4326 en PostGIS y reproyectar a 3857 en cliente si es necesario
- Tile response time <200ms en red local
- Validar que `ST_Intersects` o `&&` usen índices GIST

## Entregables Clave
- `docker-compose.yml` servicio `bm-martin` o `bm-pg-tileserv`
- `sql/009_tiles_views.sql` (vistas materializadas o queries optimizadas para tiles)
- `frontend/gerencia/public/style.json` (estilos base Maplibre)
- Documentación de endpoints MVT y bbox dinámico