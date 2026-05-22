# Rule: Arquitectura Fase 8
- Patrón híbrido obligatorio: MVT (geometría + atributos estáticos) + GeoJSON viewport (datos hidráulicos horarios)
- NO regenerar tiles en tiempo real. NO incluir presión/demanda en MVT.
- Frontend: React 18 + Vite 5 + TypeScript strict + TanStack Query 5
- Mapas: Maplibre GL JS 4+. Cero Leaflet para vista principal.
- Gráficos: Recharts/Nivo nativos. Cero iframes Grafana.
- Auth: JWT en cookie httpOnly; Secure; SameSite=Lax. Refresh en memoria.
- Backend: ajustes mínimos (bbox, kpis/resumen, cookies). Cero cambios en lógica hidráulica o Celery.
- Infra: Martin/pg_tileserv para tiles. Caddy para HTTPS. Nginx solo estáticos.
- Zero regressions F1-F7.5 es requisito de merge.