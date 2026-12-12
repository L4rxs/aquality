// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Iconografía hidráulica propia (F24a).
 *
 * Una sola definición para el mapa (MapLibre, rasterizada aquí) y para la
 * interfaz (leyenda, paneles: `components/mapa/IconoHidraulico.tsx`). Rejilla
 * de 24 y trazo de 2 con extremos redondos, como lucide, para que conviva con
 * el resto de los íconos de la aplicación.
 *
 * Los símbolos siguen la convención de los planos de acueducto: la válvula es
 * el "corbatín" (dos triángulos enfrentados) y su tipo se marca con un signo
 * encima del vástago; cerrada se dibuja rellena. La bomba es un círculo con el
 * triángulo hacia donde impulsa. Ninguno lleva color: el color solo marca lo
 * anormal (DESIGN.md), y eso lo hacen las formas ■/▲.
 */

export type DefinicionIcono = {
  /** Trazos (stroke) en la rejilla de 24. */
  trazos: string[];
  /** Rellenos (fill) en la rejilla de 24. */
  rellenos?: string[];
  /** Nombre para la leyenda y los lectores de pantalla. */
  nombre: string;
};

// Corbatín de la válvula: eje horizontal (el de la tubería), centro en (12, 15).
const CORBATIN = "M4 10v10l8-5zM20 10v10l-8-5z";
const VASTAGO = "M12 15V7";

export const ICONOS_HIDRAULICOS = {
  union: { nombre: "Unión", trazos: [], rellenos: ["M12 8a4 4 0 1 1 0 8a4 4 0 1 1 0-8z"] },
  tanque: {
    nombre: "Tanque",
    trazos: [
      "M5 6c0-1.1 3.1-2 7-2s7 .9 7 2v12c0 1.1-3.1 2-7 2s-7-.9-7-2z",
      "M5 6c0 1.1 3.1 2 7 2s7-.9 7-2",
      "M5 12.5c0 1.1 3.1 2 7 2s7-.9 7-2",
    ],
  },
  embalse: {
    nombre: "Embalse o captación",
    trazos: ["M3 6l3 13h12l3-13", "M7 11c1.2.8 2.3.8 3.5 0s2.3-.8 3.5 0 2.3.8 3.5 0", "M8 15c1 .7 2 .7 3 0s2-.7 3 0 2 .7 3 0"],
  },
  bomba: {
    nombre: "Bomba",
    trazos: ["M12 4a8 8 0 1 1 0 16a8 8 0 1 1 0-16z"],
    rellenos: ["M9.5 8l7 4-7 4z"],
  },
  hidrante: {
    nombre: "Hidrante",
    trazos: ["M9 7h6", "M10 7V5.5a2 2 0 0 1 4 0V7", "M10 7v13h4V7", "M7 12h3M14 12h3", "M8 20h8"],
  },
  sensor: {
    nombre: "Sensor",
    trazos: ["M12 3l9 9-9 9-9-9z"],
    rellenos: ["M12 10a2 2 0 1 1 0 4a2 2 0 1 1 0-4z"],
  },
  medidor: {
    nombre: "Medidor o macromedidor",
    trazos: ["M12 4a8 8 0 1 1 0 16a8 8 0 1 1 0-16z", "M12 13l3.5-3.5", "M8.5 16.5h7"],
  },
  "valvula-cierre": { nombre: "Válvula de cierre", trazos: [CORBATIN, VASTAGO, "M8.5 7h7"] },
  "valvula-prv": { nombre: "Válvula reductora de presión (PRV)", trazos: [CORBATIN, VASTAGO], rellenos: ["M8.5 3h7L12 7z"] },
  "valvula-psv": { nombre: "Válvula sostenedora de presión (PSV)", trazos: [CORBATIN, VASTAGO], rellenos: ["M8.5 7h7L12 3z"] },
  "valvula-pbv": { nombre: "Válvula de rotura de presión (PBV)", trazos: [CORBATIN, VASTAGO, "M8.5 4h7", "M8.5 7h7"] },
  "valvula-fcv": { nombre: "Válvula de control de caudal (FCV)", trazos: [CORBATIN, VASTAGO, "M8 5h7", "M13 3l2 2-2 2"] },
  "valvula-tcv": { nombre: "Válvula de estrangulamiento (TCV)", trazos: [CORBATIN, VASTAGO, "M7.5 21L16.5 9"] },
  "valvula-gpv": { nombre: "Válvula de propósito general (GPV)", trazos: [CORBATIN, VASTAGO, "M8 7c1.5-4 6.5-4 8 0"] },
  "valvula-generica": { nombre: "Válvula (sin tipo en el modelo)", trazos: [CORBATIN] },
  flecha: { nombre: "Sentido del flujo", trazos: ["M4 12h15", "M13 6l6 6-6 6"] },
} satisfies Record<string, DefinicionIcono>;

export type NombreIcono = keyof typeof ICONOS_HIDRAULICOS;

/** Prefijo de las imágenes en el estilo del mapa. Las cerradas llevan `-cerrada`. */
export const PREFIJO_ICONO = "aqh-";

/**
 * Ícono de válvula según su tipo EPANET (F24a). Interpretación declarada en
 * DESIGN.md: una TCV con consigna 0 (coeficiente de pérdida nulo, compuerta
 * abierta) es la forma habitual de modelar una válvula de aislamiento, y se
 * dibuja como "de cierre"; con consigna mayor, es de estrangulamiento.
 */
export function iconoValvula(tipo: string | null | undefined, consigna: number | null | undefined): NombreIcono {
  switch ((tipo ?? "").toUpperCase()) {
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
      return consigna != null && Number(consigna) > 0 ? "valvula-tcv" : "valvula-cierre";
    default:
      return "valvula-generica";
  }
}

const TAM = 64; // lienzo; con pixelRatio 2 el ícono mide 32 px a tamaño 1
const ESCALA = TAM / 24;

function dibujar(ctx: CanvasRenderingContext2D, def: DefinicionIcono, rellenarCorbatin: boolean, grosor: number): void {
  ctx.save();
  ctx.scale(ESCALA, ESCALA);
  ctx.lineWidth = grosor;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  for (const d of def.trazos) {
    const p = new Path2D(d);
    if (rellenarCorbatin && d === CORBATIN) ctx.fill(p);
    ctx.stroke(p);
  }
  for (const d of def.rellenos ?? []) ctx.fill(new Path2D(d));
  ctx.restore();
}

function imagen(def: DefinicionIcono, cerrada: boolean): { width: number; height: number; data: Uint8Array } | null {
  const lienzo = document.createElement("canvas");
  lienzo.width = TAM;
  lienzo.height = TAM;
  const ctx = lienzo.getContext("2d");
  if (!ctx) return null;
  ctx.fillStyle = "#FFFFFF";
  ctx.strokeStyle = "#FFFFFF";
  dibujar(ctx, def, cerrada, 2.25);
  const datos = ctx.getImageData(0, 0, TAM, TAM);
  return { width: TAM, height: TAM, data: new Uint8Array(datos.data.buffer) };
}

type MapaConImagenes = {
  hasImage: (id: string) => boolean;
  addImage: (id: string, img: { width: number; height: number; data: Uint8Array }, o: { pixelRatio: number; sdf: boolean }) => void;
};

/**
 * Registra todos los íconos como SDF (se colorean desde el estilo, siempre en
 * neutro, con halo del color del fondo para leerse sobre la tubería). Síncrono:
 * se llama en `style.load` junto con las formas ■/▲, así ninguna capa se agrega
 * antes que su ícono. Las válvulas tienen además su variante `-cerrada`.
 */
export function registrarIconosHidraulicos(map: MapaConImagenes): void {
  for (const [nombre, def] of Object.entries(ICONOS_HIDRAULICOS) as Array<[NombreIcono, DefinicionIcono]>) {
    const variantes = nombre.startsWith("valvula") ? [false, true] : [false];
    for (const cerrada of variantes) {
      const id = `${PREFIJO_ICONO}${nombre}${cerrada ? "-cerrada" : ""}`;
      if (map.hasImage(id)) continue;
      const img = imagen(def, cerrada);
      if (img) map.addImage(id, img, { pixelRatio: 2, sdf: true });
    }
  }
}
