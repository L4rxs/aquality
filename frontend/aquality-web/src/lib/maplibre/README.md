# Utilidades de MapLibre

- `styles.ts`: estilos de las capas de la red (teselas MVT de Martin): grosor por diámetro, ■/▲ por estado, flujo animado por fases, válvulas y bombas, etiquetas por zoom (F24a). Tokens de mapa compartidos: `MAP_COLORS`, `FUENTES_MAPA`, `TAMANO_ESTADO`, `HALO_SIMBOLO`.
- `capas.ts`: ranuras de orden (red < resultados < símbolos < herramientas), imágenes SDF base (■, ▲, punto, números, trama de alarma), `useCapaGeoJSON`, `encuadrar` y `encuadrarTrasMargenes`.
- `iconosHidraulicos.ts`: iconografía hidráulica propia (unión, tanque, embalse, bomba, hidrante, sensor, medidor, válvulas por tipo, flecha), registrada como SDF y con su gemelo SVG en `components/mapa/IconoHidraulico.tsx`.
- `estiloBase.ts`: estilos del mapa base y `transformarEstilo`, que apunta los glifos a `public/mapa/glifos` (Atkinson Hyperlegible Next y Mono, OFL) para no depender de CARTO.

El catálogo visual está en `DESIGN.md` (sección de cartografía).
