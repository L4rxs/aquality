// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Automatic map legend (F24a): which symbols are on screen.
 *
 * It receives the features MapLibre is drawing now (`queryRenderedFeatures`) and returns the
 * entries of the legend, in a fixed order. Only what is seen appears: if there are no valves on
 * screen, the legend does not explain them.
 */
import { valveIcon, type IconName } from "@/lib/maplibre/hydraulicIcons";
import { VELOCITY_CLASSES, COMPUTED_FLOW_MIN } from "@/lib/maplibre/styles";

export type VisibleEntity = {
  /** Id of the MapLibre layer that draws it. */
  layer: string;
  properties: Record<string, unknown>;
  /** Evaluated image of the symbol, if the layer is a symbol one (■/▲ included). */
  image?: string | null;
};

/** Family of the entry: those of the same family fold into one line if there are several. */
export type LegendGroup = "fuentes" | "elementos" | "valvulas" | "tuberias" | "flujo";

type Base = {
  key: string;
  text: string;
  group?: LegendGroup;
  /** Text inside its unfolded group, if the title of the group already says the rest. */
  short?: string;
};

export type LegendEntry =
  | (Base & { type: "icono"; icon: IconName; closed?: boolean; card?: boolean })
  | (Base & { type: "tuberia"; variant: "diametro" | "sin-diametro" | "cerrada" })
  | (Base & { type: "flujo"; class: number })
  | (Base & { type: "estado"; status: "alarma" | "advertencia" | "normal" });

export type LegendLine =
  | { type: "entrada"; input: LegendEntry }
  | { type: "grupo"; group: LegendGroup; text: string; sample: LegendEntry; children: LegendEntry[] };

export const GROUP_TITLE: Record<LegendGroup, string> = {
  fuentes: "Fuentes y bombeo",
  elementos: "Elementos de la red",
  valvulas: "Válvulas",
  tuberias: "Tuberías",
  flujo: "Sentido del caudal (última simulación)",
};

/** Maximum number of lines of the folded legend: 3 states and 5 families. */
export const MAX_LEGEND_LINES = 8;

/**
 * Folds each family with more than one entry into a single unfoldable line (in the order of its
 * first entry). This way the legend does not exceed 8 lines.
 */
export function groupLegend(inputs: LegendEntry[]): LegendLine[] {
  const byGroup = new Map<LegendGroup, LegendEntry[]>();
  for (const e of inputs) if (e.group) byGroup.set(e.group, [...(byGroup.get(e.group) ?? []), e]);
  const out: LegendLine[] = [];
  const done = new Set<LegendGroup>();
  for (const e of inputs) {
    const children = e.group ? byGroup.get(e.group)! : null;
    if (!e.group || !children || children.length === 1) {
      out.push({ type: "entrada", input: e });
    } else if (!done.has(e.group)) {
      done.add(e.group);
      out.push({ type: "grupo", group: e.group, text: `${GROUP_TITLE[e.group]} (${children.length})`, sample: children[0], children });
    }
  }
  return out;
}

const num = (v: unknown): number | null => {
  const n = typeof v === "number" ? v : typeof v === "string" && v.trim() !== "" ? Number(v) : NaN;
  return Number.isFinite(n) ? n : null;
};

const VALVE_ORDER: IconName[] = [
  "valvula-cierre",
  "valvula-prv",
  "valvula-psv",
  "valvula-pbv",
  "valvula-fcv",
  "valvula-tcv",
  "valvula-gpv",
  "valvula-generica",
];

const VALVE_NAME: Record<string, string> = {
  "valvula-cierre": "Válvula de cierre",
  "valvula-prv": "Reductora de presión (PRV)",
  "valvula-psv": "Sostenedora de presión (PSV)",
  "valvula-pbv": "Rotura de presión (PBV)",
  "valvula-fcv": "Control de caudal (FCV)",
  "valvula-tcv": "Estrangulamiento (TCV)",
  "valvula-gpv": "Propósito general (GPV)",
  "valvula-generica": "Válvula sin tipo en el modelo",
};

/** es-CO format without decimals for diameters. */
const mm = (v: number) => new Intl.NumberFormat("es-CO", { maximumFractionDigits: 0 }).format(v);

export function legendEntries(entities: VisibleEntity[], thresholds?: { minimum: number | null; maximum: number | null }): LegendEntry[] {
  let dmin = Infinity;
  let dmax = -Infinity;
  let noDiameter = false;
  let closed = false;
  let hasUnion = false;
  let alarm = false;
  let warning = false;
  let outOfService = false;
  let lowPressure = false;
  let zoneLoss = false;
  const flowClasses = new Set<number>();
  const valves = new Map<IconName, { open: boolean; closed: boolean }>();
  const active = new Set<IconName>();

  for (const e of entities) {
    const p = e.properties;
    const type = String(p.type ?? "").toLowerCase();
    if (e.layer === "tuberias-core-layer" && type !== "valve") {
      const d = num(p.diameter_mm);
      if (d != null && d > 0) {
        dmin = Math.min(dmin, d);
        dmax = Math.max(dmax, d);
      } else noDiameter = true;
      if (p.initial_status === "cerrada" && type === "pipe") closed = true;
    } else if (e.layer.startsWith("flujo-") && e.layer !== "flujo-flechas") {
      const q = num(p.flow_lps);
      const v = num(p.velocity_ms) ?? 0;
      if (q != null && Math.abs(q) > COMPUTED_FLOW_MIN) {
        const c = VELOCITY_CLASSES.find((k) => v >= k.from && v < k.to);
        if (c) flowClasses.add(c.class);
      }
    } else if (e.layer === "flujo-flechas") {
      flowClasses.add(0);
    } else if (e.layer.startsWith("valvulas-")) {
      const icon = valveIcon(p.valve_type as string | null, num(p.setpoint));
      const v = valves.get(icon) ?? { open: false, closed: false };
      if (p.initial_status === "cerrada") v.closed = true;
      else v.open = true;
      valves.set(icon, v);
    } else if (e.layer === "bombas-icono-layer") {
      active.add("bomba");
    } else if (e.layer === "nodos-icon-layer") {
      if (type === "tank") active.add("tanque");
      if (type === "reservoir") active.add("embalse");
    } else if (e.layer === "contingency-nodes") {
      if (e.image === "square-sdf") outOfService = true;
      else lowPressure = true;
    } else if (e.layer === "flow-zones-names") {
      if (p.warning === true) zoneLoss = true;
    } else if (e.layer === "nodos-junction-layer") {
      const img = e.image ?? "";
      if (img === "square-sdf") alarm = true;
      else if (img === "triangle-sdf") warning = true;
      else if (p.element === "hidrante") active.add("hidrante");
      else if (p.element === "sensor") active.add("sensor");
      else if (p.element === "medidor") active.add("medidor");
      else hasUnion = true;
    }
  }

  const out: LegendEntry[] = [];
  if (outOfService) out.push({ key: "contingency-out", type: "estado", status: "alarma", text: "Sin agua por la falla simulada" });
  if (lowPressure) out.push({ key: "contingency-low", type: "estado", status: "advertencia", text: "Presión baja por la falla simulada" });
  if (zoneLoss) out.push({ key: "flow-zone-loss", type: "estado", status: "advertencia", text: "Tramo con pérdida o por revisar" });
  if (alarm) {
    const t = thresholds?.minimum != null ? `Presión bajo ${String(thresholds.minimum).replace(".", ",")} mca o anomalía crítica` : "Alarma";
    out.push({ key: "alarma", type: "estado", status: "alarma", text: t });
  }
  if (warning) {
    const t = thresholds?.maximum != null ? `Presión sobre ${String(thresholds.maximum).replace(".", ",")} mca o advertencia` : "Advertencia";
    out.push({ key: "advertencia", type: "estado", status: "advertencia", text: t });
  }
  if (hasUnion) out.push({ key: "union", type: "estado", status: "normal", text: "Unión en rango" });
  for (const a of ["tanque", "embalse", "bomba"] as IconName[]) {
    if (active.has(a)) out.push({ key: a, group: "fuentes", type: "icono", icon: a, card: true, text: a === "embalse" ? "Embalse o captación" : a === "tanque" ? "Tanque" : "Bomba (apunta hacia donde impulsa)" });
  }
  for (const a of ["hidrante", "sensor", "medidor"] as IconName[]) {
    if (active.has(a)) out.push({ key: a, group: "elementos", type: "icono", icon: a, text: a === "hidrante" ? "Hidrante" : a === "sensor" ? "Sensor" : "Medidor" });
  }
  for (const icon of VALVE_ORDER) {
    const v = valves.get(icon);
    if (!v) continue;
    if (v.open) out.push({ key: icon, group: "valvulas", type: "icono", icon, text: VALVE_NAME[icon] });
    if (v.closed) out.push({ key: `${icon}-cerrada`, group: "valvulas", type: "icono", icon, closed: true, text: `${VALVE_NAME[icon]}, cerrada` });
  }
  if (dmin <= dmax) {
    const range = dmin === dmax ? `Ø ${mm(dmin)} mm` : `Ø ${mm(dmin)} a ${mm(dmax)} mm`;
    out.push({ key: "tuberia", group: "tuberias", type: "tuberia", variant: "diametro", text: `Tubería, grosor según diámetro (${range})`, short: `Grosor según diámetro (${range})` });
  }
  if (noDiameter) out.push({ key: "tuberia-sin", group: "tuberias", type: "tuberia", variant: "sin-diametro", text: "Tubería sin diámetro en el modelo", short: "Sin diámetro en el modelo" });
  if (closed) out.push({ key: "tuberia-cerrada", group: "tuberias", type: "tuberia", variant: "cerrada", text: "Tubería cerrada en el modelo", short: "Cerrada en el modelo" });
  // Flow: one entry per visible speed class (faster dash at higher speed); with reduced motion
  // (class 0), fixed arrows
  if (flowClasses.has(0)) {
    out.push({ key: "flujo-0", group: "flujo", type: "flujo", class: 0, text: "Flecha: sentido del caudal medio de la última simulación", short: "Flecha fija" });
  }
  for (const c of VELOCITY_CLASSES) {
    if (!flowClasses.has(c.class)) continue;
    const rate = c.class === 1 ? "lenta" : c.class === 2 ? "media" : "rápida";
    out.push({
      key: `flujo-${c.class}`,
      group: "flujo",
      type: "flujo",
      class: c.class,
      text: `Sentido del caudal medio de la última simulación (raya ${rate}: ${c.tag})`,
      short: `Raya ${rate}: ${c.tag}`,
    });
  }
  return out;
}
