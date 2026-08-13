import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { Droplet, Cylinder, CircleDot, Factory } from "lucide-react";
import type { Map } from "maplibre-gl";

// Nota: Lucide-react no tiene un ícono literal "Valve", usaremos uno similar o crearemos el render
// Utilizaremos un icono de cruz / reloj o algo representativo (Gauge) para válvulas si Valve no existe.
// Para no romper si 'Valve' falla de importar, comprobaremos en el archivo de import.
// (De hecho, Lucide tiene `Settings2`, `Gauge`, o `RotateCcw` como aproximaciones de válvula.
// Usaremos "Tornado" o "Timer" o "Crosshair" si Valve falla. Sin embargo, lucide-react (v0.x) puede no tener Valve.
// En v0.292+ hay `Valve`. Importamos dinámicamente o usamos un proxy.
// Importaré los fijos y un fallback para la válvula:
import * as LucideIcons from "lucide-react";

// Símbolos requeridos por R13:
// - reservoir: Droplet (cyan #06B6D4)
// - tank: Cylinder (violet #8B5CF6)
// - junction: CircleDot (emerald #10B981)
// - valve: Valve o CircleSlash/Settings2 (amber #F59E0B)
// - pump: Factory (blue #3B82F6)

const ICONS = {
  "icon-reservoir": { icon: LucideIcons.Droplet, color: "#06B6D4" },
  "icon-tank": { icon: LucideIcons.Cylinder, color: "#8B5CF6" },
  "icon-junction": { icon: LucideIcons.CircleDot, color: "#10B981" },
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  "icon-valve": { icon: (LucideIcons as any).Valve || LucideIcons.Gauge, color: "#F59E0B" },
  "icon-pump": { icon: LucideIcons.Factory, color: "#3B82F6" },
};

/**
 * Genera íconos de Lucide como SVG y los inyecta dinámicamente en MapLibre como imágenes para usar en capas tipo 'symbol'
 * Regla R9: Mantiene el bundle ligero al no requerir PNGs externos.
 */
export async function generateMapIcons(map: Map) {
  const size = 64;

  // 1. Generar Hexágono base como SDF (Signed Distance Field)
  if (!map.hasImage("hexagon-sdf")) {
    const hexSvg = renderToStaticMarkup(
      React.createElement(
        "svg",
        { xmlns: "http://www.w3.org/2000/svg", width: size, height: size, viewBox: `0 0 ${size} ${size}` },
        React.createElement("polygon", {
          points: "32,2 58,17 58,47 32,62 6,47 6,17",
          fill: "#FFFFFF" // Blanco puro para SDF
        })
      )
    );
    const hexImg = new Image(size, size);
    hexImg.crossOrigin = "Anonymous";
    await new Promise<void>((resolve) => {
      hexImg.onload = () => {
        if (!map.hasImage("hexagon-sdf")) {
          map.addImage("hexagon-sdf", hexImg, { pixelRatio: 2, sdf: true });
        }
        resolve();
      };
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      hexImg.onerror = resolve as any;
      hexImg.src = `data:image/svg+xml;base64,${btoa(unescape(encodeURIComponent(hexSvg)))}`;
    });
  }

  // 2. Generar iconos de Lucide (Sin fondo, en blanco puro)
  const promises = Object.entries(ICONS).map(async ([id, config]) => {
    if (map.hasImage(id)) return;

    const svgString = renderToStaticMarkup(
      React.createElement(
        "svg",
        { xmlns: "http://www.w3.org/2000/svg", width: size, height: size, viewBox: `0 0 ${size} ${size}` },
        React.createElement(
          "g",
          { transform: "translate(12, 12)" }, 
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          React.createElement(config.icon as any, {
            size: 40,
            color: "#FFFFFF", // Icono interno siempre blanco
            strokeWidth: 2,
          })
        )
      )
    );

    const img = new Image(size, size);
    img.crossOrigin = "Anonymous";
    
    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    await new Promise<void>((resolve, reject) => {
      img.onload = () => {
        if (!map.hasImage(id)) {
          // PixelRatio 2 para retina (nitidez máxima)
          map.addImage(id, img, { pixelRatio: 2 });
        }
        resolve();
      };
      img.onerror = () => {
        console.error(`[BLUE360] Fallo generando ícono: ${id}`);
        resolve(); // resolve para no bloquear el resto
      };
      
      // Inyectar el SVG codificado en base64 para evitar problemas con carácteres especiales
      const encodedSvg = btoa(unescape(encodeURIComponent(svgString)));
      img.src = `data:image/svg+xml;base64,${encodedSvg}`;
    });
  });

  await Promise.all(promises);
  console.log("[BLUE360] Símbolos de mapa generados (Lucide → Canvas).");
}
