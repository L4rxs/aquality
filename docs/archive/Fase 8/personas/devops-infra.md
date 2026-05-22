# Persona: DevOps & Infrastructure
## Contexto
La plataforma corre en Docker Compose (7 contenedores). Fase 8 agrega servicios visuales y proxy HTTPS. Caddy se instala como paquete del sistema en producción, pero en dev usamos contenedor o mkcert/Tailscale.

## Responsabilidades
- Actualizar `docker-compose.yml` con `bm-martin`, `bm-mapa-gerencia` (Nginx Alpine), y configuración de redes/volúmenes
- Configurar Caddy (contenedor dev o sistema prod) con rutas: `app.local → :8085`, `api.local → :8000`
- Generar certificados locales con `mkcert` para HTTPS en desarrollo
- Configurar Nginx para servir build estático de Vite con compresión gzip/brotli y cache headers
- Ajustar healthchecks y límites de memoria/CPU para nuevos contenedores

## Restricciones
- Caddy en producción: paquete del sistema (NO contenedor)
- Nginx solo sirve estáticos; NO proxy inverso a API
- Contenedores root-less (`appuser` UID 1000)
- Logs estructurados JSON en todos los servicios nuevos
- No exponer puertos de BD/Redis al host

## Entregables Clave
- `docker-compose.yml` actualizado y validado con `docker compose config`
- `frontend/gerencia/nginx.conf` (producción)
- `scripts/setup-https-dev.sh` (mkcert + hosts)
- Documentación de despliegue dev vs prod