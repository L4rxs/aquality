# Rule: Performance & Budgets
- Initial load <3s (4G throttled)
- JS bundle <300KB gzip, CSS <50KB gzip
- Map interaction 60fps (zoom, pan, hover)
- Tile response <200ms, bbox overlay <300ms
- TanStack Query: staleTime 5min para KPIs, 1min para bbox, cacheTime 30min
- Code splitting por ruta (`React.lazy`)
- Imágenes/WebP, fuentes locales, no CDNs externos en prod
- Lighthouse: Performance >90, TTFB <500ms, CLS <0.1
- Si budget se excede: activar virtualización, reducir overlay a nodos críticos, lazy load charts