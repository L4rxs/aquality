// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Leyenda automática del mapa (F24a): qué símbolos hay en pantalla.
 *
 * Recibe las entidades que MapLibre dibuja ahora (`queryRenderedFeatures`) y
 * devuelve las entradas de la leyenda, en un orden fijo. Solo aparece lo que se
 * ve: si en pantalla no hay válvulas, la leyenda no las explica.
 */
import { iconoValvula, type NombreIcono } from "@/lib/maplibre/iconosHidraulicos";
import { CLASES_VELOCIDAD, CAUDAL_MINIMO_FLUJO } from "@/lib/maplibre/styles";

export type EntidadVisible = {
  /** Id de la capa de MapLibre que la dibuja. */
  capa: string;
  propiedades: Record<string, unknown>;
  /** Imagen evaluada del símbolo, si la capa es de símbolos (■/▲ incluidos). */
  imagen?: string | null;
};

export type EntradaLeyenda =
  | { clave: string; tipo: "icono"; icono: NombreIcono; cerrada?: boolean; texto: string; ficha?: boolean }
  | { clave: string; tipo: "tuberia"; texto: string; variante: "diametro" | "sin-diametro" | "cerrada" }
  | { clave: string; tipo: "flujo"; texto: string }
  | { clave: string; tipo: "estado"; estado: "alarma" | "advertencia" | "normal"; texto: string };

const num = (v: unknown): number | null => {
  const n = typeof v === "number" ? v : typeof v === "string" && v.trim() !== "" ? Number(v) : NaN;
  return Number.isFinite(n) ? n : null;
};

const ORDEN_VALVULAS: NombreIcono[] = [
  "valvula-cierre",
  "valvula-prv",
  "valvula-psv",
  "valvula-pbv",
  "valvula-fcv",
  "valvula-tcv",
  "valvula-gpv",
  "valvula-generica",
];

const NOMBRE_VALVULA: Record<string, string> = {
  "valvula-cierre": "Válvula de cierre",
  "valvula-prv": "Reductora de presión (PRV)",
  "valvula-psv": "Sostenedora de presión (PSV)",
  "valvula-pbv": "Rotura de presión (PBV)",
  "valvula-fcv": "Control de caudal (FCV)",
  "valvula-tcv": "Estrangulamiento (TCV)",
  "valvula-gpv": "Propósito general (GPV)",
  "valvula-generica": "Válvula sin tipo en el modelo",
};

/** Formato es-CO sin decimales para diámetros. */
const mm = (v: number) => new Intl.NumberFormat("es-CO", { maximumFractionDigits: 0 }).format(v);

export function entradasLeyenda(entidades: EntidadVisible[], umbrales?: { minima: number | null; maxima: number | null }): EntradaLeyenda[] {
  let dmin = Infinity;
  let dmax = -Infinity;
  let sinDiametro = false;
  let cerrada = false;
  let hayUnion = false;
  let alarma = false;
  let advertencia = false;
  const clasesFlujo = new Set<number>();
  const valvulas = new Map<NombreIcono, { abierta: boolean; cerrada: boolean }>();
  const activos = new Set<NombreIcono>();

  for (const e of entidades) {
    const p = e.propiedades;
    const tipo = String(p.tipo ?? "").toLowerCase();
    if (e.capa === "tuberias-core-layer" && tipo !== "valve") {
      const d = num(p.diametro_mm);
      if (d != null && d > 0) {
        dmin = Math.min(dmin, d);
        dmax = Math.max(dmax, d);
      } else sinDiametro = true;
      if (p.estado_inicial === "cerrada" && tipo === "pipe") cerrada = true;
    } else if (e.capa.startsWith("flujo-") && e.capa !== "flujo-flechas") {
      const q = num(p.caudal_lps);
      const v = num(p.velocidad_ms) ?? 0;
      if (q != null && Math.abs(q) > CAUDAL_MINIMO_FLUJO) {
        const c = CLASES_VELOCIDAD.find((k) => v >= k.desde && v < k.hasta);
        if (c) clasesFlujo.add(c.clase);
      }
    } else if (e.capa === "flujo-flechas") {
      clasesFlujo.add(0);
    } else if (e.capa === "valvulas-layer") {
      const icono = iconoValvula(p.tipo_valvula as string | null, num(p.consigna));
      const v = valvulas.get(icono) ?? { abierta: false, cerrada: false };
      if (p.estado_inicial === "cerrada") v.cerrada = true;
      else v.abierta = true;
      valvulas.set(icono, v);
    } else if (e.capa === "bombas-icono-layer") {
      activos.add("bomba");
    } else if (e.capa === "nodos-icon-layer") {
      if (tipo === "tank") activos.add("tanque");
      if (tipo === "reservoir") activos.add("embalse");
    } else if (e.capa === "nodos-junction-layer") {
      const img = e.imagen ?? "";
      if (img === "square-sdf") alarma = true;
      else if (img === "triangle-sdf") advertencia = true;
      else if (p.elemento === "hidrante") activos.add("hidrante");
      else if (p.elemento === "sensor") activos.add("sensor");
      else if (p.elemento === "medidor") activos.add("medidor");
      else hayUnion = true;
    }
  }

  const out: EntradaLeyenda[] = [];
  if (alarma) {
    const t = umbrales?.minima != null ? `Presión bajo ${String(umbrales.minima).replace(".", ",")} mca o anomalía crítica` : "Alarma";
    out.push({ clave: "alarma", tipo: "estado", estado: "alarma", texto: t });
  }
  if (advertencia) {
    const t = umbrales?.maxima != null ? `Presión sobre ${String(umbrales.maxima).replace(".", ",")} mca o advertencia` : "Advertencia";
    out.push({ clave: "advertencia", tipo: "estado", estado: "advertencia", texto: t });
  }
  if (hayUnion) out.push({ clave: "union", tipo: "estado", estado: "normal", texto: "Unión en rango" });
  for (const a of ["tanque", "embalse", "bomba"] as NombreIcono[]) {
    if (activos.has(a)) out.push({ clave: a, tipo: "icono", icono: a, ficha: true, texto: a === "embalse" ? "Embalse o captación" : a === "tanque" ? "Tanque" : "Bomba (apunta hacia donde impulsa)" });
  }
  for (const a of ["hidrante", "sensor", "medidor"] as NombreIcono[]) {
    if (activos.has(a)) out.push({ clave: a, tipo: "icono", icono: a, texto: a === "hidrante" ? "Hidrante" : a === "sensor" ? "Sensor" : "Medidor" });
  }
  for (const icono of ORDEN_VALVULAS) {
    const v = valvulas.get(icono);
    if (!v) continue;
    if (v.abierta) out.push({ clave: icono, tipo: "icono", icono, texto: NOMBRE_VALVULA[icono] });
    if (v.cerrada) out.push({ clave: `${icono}-cerrada`, tipo: "icono", icono, cerrada: true, texto: `${NOMBRE_VALVULA[icono]}, cerrada` });
  }
  if (dmin <= dmax) {
    const rango = dmin === dmax ? `Ø ${mm(dmin)} mm` : `Ø ${mm(dmin)} a ${mm(dmax)} mm`;
    out.push({ clave: "tuberia", tipo: "tuberia", variante: "diametro", texto: `Tubería, grosor según diámetro (${rango})` });
  }
  if (sinDiametro) out.push({ clave: "tuberia-sin", tipo: "tuberia", variante: "sin-diametro", texto: "Tubería sin diámetro en el modelo" });
  if (cerrada) out.push({ clave: "tuberia-cerrada", tipo: "tuberia", variante: "cerrada", texto: "Tubería cerrada en el modelo" });
  if (clasesFlujo.size > 0) {
    const velocidades = CLASES_VELOCIDAD.filter((c) => clasesFlujo.has(c.clase)).map((c) => c.etiqueta);
    const detalle = velocidades.length > 0 ? `; más rápido a más velocidad (${velocidades.join(", ")})` : "";
    out.push({ clave: "flujo", tipo: "flujo", texto: `Sentido del caudal medio de la última simulación${detalle}` });
  }
  return out;
}
