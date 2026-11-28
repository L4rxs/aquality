// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import * as LucideIcons from "lucide-react";
import type { Map } from "maplibre-gl";

const SIZE = 64;

// Las formas ■/▲ (SDF) se registran de forma síncrona en lib/maplibre/capas.ts
// (`registrarFormas`), una sola vez por estilo. Aquí solo van los íconos de los
// activos singulares, que salen de Lucide y necesitan rasterizar un SVG.

// Iconos de los activos singulares, en tinta oscura sobre la ficha clara.
const ASSET_ICONS = {
  "icon-reservoir": LucideIcons.Droplet,
  "icon-tank": LucideIcons.Cylinder,
  "icon-junction": LucideIcons.CircleDot,
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  "icon-valve": (LucideIcons as any).Valve || LucideIcons.Gauge,
  "icon-pump": LucideIcons.Factory,
};

const ICON_INK = "#141618";

function svgDataUrl(children: React.ReactElement): string {
  const svg = renderToStaticMarkup(
    React.createElement(
      "svg",
      { xmlns: "http://www.w3.org/2000/svg", width: SIZE, height: SIZE, viewBox: `0 0 ${SIZE} ${SIZE}` },
      children
    )
  );
  return `data:image/svg+xml;base64,${btoa(unescape(encodeURIComponent(svg)))}`;
}

function addImage(map: Map, id: string, src: string, sdf: boolean): Promise<void> {
  return new Promise<void>((resolve) => {
    if (map.hasImage(id)) return resolve();
    const img = new Image(SIZE, SIZE);
    img.crossOrigin = "Anonymous";
    img.onload = () => {
      // PixelRatio 2 para nitidez en pantallas de alta densidad
      if (!map.hasImage(id)) map.addImage(id, img, { pixelRatio: 2, sdf });
      resolve();
    };
    img.onerror = () => {
      console.error(`[AQUALITY] Fallo generando símbolo de mapa: ${id}`);
      resolve(); // no bloquear el resto
    };
    img.src = src;
  });
}

/**
 * Genera los íconos de los activos singulares como SVG y los registra en
 * MapLibre (una vez por estilo: `addImage` no repite un ícono ya registrado).
 * Regla R9: mantiene el bundle ligero al no requerir PNGs externos.
 */
export async function generateMapIcons(map: Map) {
  const icons = Object.entries(ASSET_ICONS).map(([id, Icon]) =>
    addImage(
      map,
      id,
      svgDataUrl(
        React.createElement(
          "g",
          { transform: "translate(14, 14)" },
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          React.createElement(Icon as any, { size: 36, color: ICON_INK, strokeWidth: 2.25 })
        )
      ),
      false
    )
  );

  await Promise.all(icons);
}
