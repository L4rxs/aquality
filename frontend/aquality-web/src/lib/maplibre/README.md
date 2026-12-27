# Utilidades de MapLibre

- `styles.ts`: estilos de las capas de la red (teselas MVT que sirve la API): grosor por diámetro, ■/▲ por estado, flujo animado por fases, válvulas y bombas, etiquetas por zoom (F24a). Tokens de mapa compartidos: `MAP_COLORS`, `MAP_FONTS`, `STATUS_SIZE`, `SYMBOL_HALO`.
- `layers.ts`: ranuras de orden (red < resultados < símbolos < herramientas), imágenes SDF base (■, ▲, punto, números, trama de alarma), `useGeoJSONLayer`, `frame` y `frameWhenMarginsSettle`.
- `hydraulicIcons.ts`: iconografía hidráulica propia (unión, tanque, embalse, bomba, hidrante, sensor, medidor, válvulas por tipo, flecha), registrada como SDF y con su gemelo SVG en `components/map/HydraulicIcon.tsx`.
- `baseStyle.ts`: estilos del mapa base y `transformStyle`, que apunta los glifos a `public/map/glyphs` (Atkinson Hyperlegible Next y Mono, OFL) para no depender de CARTO.

El catálogo visual está en `DESIGN.md` (sección de cartografía).
