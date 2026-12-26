// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Our own hydraulic iconography (F24a).
 *
 * A single definition for the map (MapLibre, rasterised here) and for the interface (legend,
 * panels: `components/map/HydraulicIcon.tsx`). Grid of 24 and stroke of 2 with round caps, like
 * lucide, so it lives well with the rest of the icons of the application.
 *
 * The symbols follow the convention of water supply drawings: the valve is the "bow tie" (two
 * facing triangles) and its type is marked with a sign above the stem; closed, it is drawn filled.
 * The pump is a circle with the triangle pointing where it pumps. None carries colour: colour only
 * marks the abnormal (DESIGN.md), and that is done by the ■/▲ shapes.
 */

export type IconDefinition = {
  /** Strokes in the grid of 24. */
  strokes: string[];
  /** Fills in the grid of 24. */
  fills?: string[];
  /** Name for the legend and the screen readers. */
  name: string;
};

// Bow tie of the valve: horizontal axis (that of the pipe), centre at (12, 15).
const BOWTIE = "M4 10v10l8-5zM20 10v10l-8-5z";
const STEM = "M12 15V7";

export const HYDRAULIC_ICONS = {
  union: { name: "Unión", strokes: [], fills: ["M12 8a4 4 0 1 1 0 8a4 4 0 1 1 0-8z"] },
  tanque: {
    name: "Tanque",
    strokes: [
      "M5 6c0-1.1 3.1-2 7-2s7 .9 7 2v12c0 1.1-3.1 2-7 2s-7-.9-7-2z",
      "M5 6c0 1.1 3.1 2 7 2s7-.9 7-2",
      "M5 12.5c0 1.1 3.1 2 7 2s7-.9 7-2",
    ],
  },
  embalse: {
    name: "Embalse o captación",
    strokes: ["M3 6l3 13h12l3-13", "M7 11c1.2.8 2.3.8 3.5 0s2.3-.8 3.5 0 2.3.8 3.5 0", "M8 15c1 .7 2 .7 3 0s2-.7 3 0 2 .7 3 0"],
  },
  bomba: {
    name: "Bomba",
    strokes: ["M12 4a8 8 0 1 1 0 16a8 8 0 1 1 0-16z"],
    fills: ["M9.5 8l7 4-7 4z"],
  },
  hidrante: {
    name: "Hidrante",
    strokes: ["M9 7h6", "M10 7V5.5a2 2 0 0 1 4 0V7", "M10 7v13h4V7", "M7 12h3M14 12h3", "M8 20h8"],
  },
  sensor: {
    name: "Sensor",
    strokes: ["M12 3l9 9-9 9-9-9z"],
    fills: ["M12 10a2 2 0 1 1 0 4a2 2 0 1 1 0-4z"],
  },
  medidor: {
    name: "Medidor o macromedidor",
    strokes: ["M12 4a8 8 0 1 1 0 16a8 8 0 1 1 0-16z", "M12 13l3.5-3.5", "M8.5 16.5h7"],
  },
  "valvula-cierre": { name: "Válvula de cierre", strokes: [BOWTIE, STEM, "M8.5 7h7"] },
  "valvula-prv": { name: "Válvula reductora de presión (PRV)", strokes: [BOWTIE, STEM], fills: ["M8.5 3h7L12 7z"] },
  "valvula-psv": { name: "Válvula sostenedora de presión (PSV)", strokes: [BOWTIE, STEM], fills: ["M8.5 7h7L12 3z"] },
  "valvula-pbv": { name: "Válvula de rotura de presión (PBV)", strokes: [BOWTIE, STEM, "M8.5 4h7", "M8.5 7h7"] },
  "valvula-fcv": { name: "Válvula de control de caudal (FCV)", strokes: [BOWTIE, STEM, "M8 5h7", "M13 3l2 2-2 2"] },
  "valvula-tcv": { name: "Válvula de estrangulamiento (TCV)", strokes: [BOWTIE, STEM, "M7.5 21L16.5 9"] },
  "valvula-gpv": { name: "Válvula de propósito general (GPV)", strokes: [BOWTIE, STEM, "M8 7c1.5-4 6.5-4 8 0"] },
  "valvula-generica": { name: "Válvula (sin tipo en el modelo)", strokes: [BOWTIE] },
  flecha: { name: "Sentido del flujo", strokes: ["M4 12h15", "M13 6l6 6-6 6"] },
} satisfies Record<string, IconDefinition>;

export type IconName = keyof typeof HYDRAULIC_ICONS;

/** Prefix of the images in the map style. The closed ones carry `-cerrada`. */
export const ICON_PREFIX = "aqh-";

/**
 * Valve icon according to its EPANET type (F24a). Interpretation declared in DESIGN.md: a TCV with
 * setpoint 0 (zero loss coefficient, open gate) is the usual way to model an isolation valve, and
 * it is drawn as a shut-off one; with a larger setpoint, it is a throttling one.
 */
export function valveIcon(type: string | null | undefined, setpoint: number | null | undefined): IconName {
  switch ((type ?? "").toUpperCase()) {
    case "PRV":
      return "valvula-prv";
    case "PSV":
      return "valvula-psv";
    case "PBV":
      return "valvula-pbv";
    case "FCV":
      return "valvula-fcv";
    case "GPV":
      return "valvula-gpv";
    case "TCV":
      return setpoint != null && Number(setpoint) > 0 ? "valvula-tcv" : "valvula-cierre";
    default:
      return "valvula-generica";
  }
}

const SIZE = 64; // canvas; with pixelRatio 2 the icon measures 32 px at size 1
const SCALE = SIZE / 24;

function draw(ctx: CanvasRenderingContext2D, def: IconDefinition, fillBowtie: boolean, width: number): void {
  ctx.save();
  ctx.scale(SCALE, SCALE);
  ctx.lineWidth = width;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  for (const d of def.strokes) {
    const p = new Path2D(d);
    if (fillBowtie && d === BOWTIE) ctx.fill(p);
    ctx.stroke(p);
  }
  for (const d of def.fills ?? []) ctx.fill(new Path2D(d));
  ctx.restore();
}

function image(def: IconDefinition, closed: boolean): { width: number; height: number; data: Uint8Array } | null {
  const canvas = document.createElement("canvas");
  canvas.width = SIZE;
  canvas.height = SIZE;
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  ctx.fillStyle = "#FFFFFF";
  ctx.strokeStyle = "#FFFFFF";
  draw(ctx, def, closed, 2.25);
  const data = ctx.getImageData(0, 0, SIZE, SIZE);
  return { width: SIZE, height: SIZE, data: new Uint8Array(data.data.buffer) };
}

type MapWithImages = {
  hasImage: (id: string) => boolean;
  addImage: (id: string, img: { width: number; height: number; data: Uint8Array }, o: { pixelRatio: number; sdf: boolean }) => void;
};

/**
 * Registers every icon as SDF (coloured from the style, always neutral, with a halo in the
 * background colour so it reads over the pipe). Synchronous: it is called in `style.load` together
 * with the ■/▲ shapes, so no layer is added before its icon. Valves also have their `-cerrada`
 * variant.
 */
export function registerHydraulicIcons(map: MapWithImages): void {
  for (const [name, def] of Object.entries(HYDRAULIC_ICONS) as Array<[IconName, IconDefinition]>) {
    const variants = name.startsWith("valvula") ? [false, true] : [false];
    for (const closed of variants) {
      const id = `${ICON_PREFIX}${name}${closed ? "-cerrada" : ""}`;
      if (map.hasImage(id)) continue;
      const img = image(def, closed);
      if (img) map.addImage(id, img, { pixelRatio: 2, sdf: true });
    }
  }
}
