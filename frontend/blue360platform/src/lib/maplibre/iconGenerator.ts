import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import * as LucideIcons from "lucide-react";
import type { Map } from "maplibre-gl";

const SIZE = 64;

// Formas base del mapa, en blanco puro para colorearlas desde el estilo (SDF).
// El estado se codifica con forma además de color:
//   punto = normal, triángulo = advertencia, cuadrado = alarma, ficha = activo singular.
const SHAPES: Record<string, React.ReactElement> = {
  "dot-sdf": React.createElement("circle", { cx: 32, cy: 32, r: 20, fill: "#FFFFFF" }),
  "square-sdf": React.createElement("rect", { x: 9, y: 9, width: 46, height: 46, fill: "#FFFFFF" }),
  "triangle-sdf": React.createElement("polygon", { points: "32,6 60,56 4,56", fill: "#FFFFFF" }),
  "asset-sdf": React.createElement("rect", { x: 5, y: 5, width: 54, height: 54, rx: 10, fill: "#FFFFFF" }),
};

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
      console.error(`[BLUE360] Fallo generando símbolo de mapa: ${id}`);
      resolve(); // no bloquear el resto
    };
    img.src = src;
  });
}

/**
 * Genera los símbolos del mapa como SVG y los registra en MapLibre.
 * Regla R9: mantiene el bundle ligero al no requerir PNGs externos.
 */
export async function generateMapIcons(map: Map) {
  const shapes = Object.entries(SHAPES).map(([id, shape]) => addImage(map, id, svgDataUrl(shape), true));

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

  await Promise.all([...shapes, ...icons]);
}
