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

/** Familia de la entrada: las de una misma familia se pliegan en una línea si son varias. */
export type GrupoLeyenda = "fuentes" | "elementos" | "valvulas" | "tuberias" | "flujo";

type Base = {
  clave: string;
  texto: string;
  grupo?: GrupoLeyenda;
  /** Texto dentro de su grupo desplegado, si el título del grupo ya dice el resto. */
  corto?: string;
};

export type EntradaLeyenda =
  | (Base & { tipo: "icono"; icono: NombreIcono; cerrada?: boolean; ficha?: boolean })
  | (Base & { tipo: "tuberia"; variante: "diametro" | "sin-diametro" | "cerrada" })
  | (Base & { tipo: "flujo"; clase: number })
  | (Base & { tipo: "estado"; estado: "alarma" | "advertencia" | "normal" });

export type LineaLeyenda =
  | { tipo: "entrada"; entrada: EntradaLeyenda }
  | { tipo: "grupo"; grupo: GrupoLeyenda; texto: string; muestra: EntradaLeyenda; hijos: EntradaLeyenda[] };

export const TITULO_GRUPO: Record<GrupoLeyenda, string> = {
  fuentes: "Fuentes y bombeo",
  elementos: "Elementos de la red",
  valvulas: "Válvulas",
  tuberias: "Tuberías",
  flujo: "Sentido del caudal (última simulación)",
};

/** Máximo de líneas de la leyenda plegada: 3 estados y 5 familias. */
export const MAX_LINEAS_LEYENDA = 8;

/**
 * Pliega cada familia con más de una entrada en una sola línea desplegable
 * (en el orden de su primera entrada). Así la leyenda no pasa de 8 líneas.
 */
export function agruparLeyenda(entradas: EntradaLeyenda[]): LineaLeyenda[] {
  const porGrupo = new Map<GrupoLeyenda, EntradaLeyenda[]>();
  for (const e of entradas) if (e.grupo) porGrupo.set(e.grupo, [...(porGrupo.get(e.grupo) ?? []), e]);
  const out: LineaLeyenda[] = [];
  const hecho = new Set<GrupoLeyenda>();
  for (const e of entradas) {
    const hijos = e.grupo ? porGrupo.get(e.grupo)! : null;
    if (!e.grupo || !hijos || hijos.length === 1) {
      out.push({ tipo: "entrada", entrada: e });
    } else if (!hecho.has(e.grupo)) {
      hecho.add(e.grupo);
      out.push({ tipo: "grupo", grupo: e.grupo, texto: `${TITULO_GRUPO[e.grupo]} (${hijos.length})`, muestra: hijos[0], hijos });
    }
  }
  return out;
}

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
  let outOfService = false;
  let lowPressure = false;
  let zoneLoss = false;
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
    } else if (e.capa.startsWith("valvulas-")) {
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
    } else if (e.capa === "contingency-nodes") {
      if (e.imagen === "square-sdf") outOfService = true;
      else lowPressure = true;
    } else if (e.capa === "flow-zones-names") {
      if (p.warning === true) zoneLoss = true;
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
  if (outOfService) out.push({ clave: "contingency-out", tipo: "estado", estado: "alarma", texto: "Sin agua por la falla simulada" });
  if (lowPressure) out.push({ clave: "contingency-low", tipo: "estado", estado: "advertencia", texto: "Presión baja por la falla simulada" });
  if (zoneLoss) out.push({ clave: "flow-zone-loss", tipo: "estado", estado: "advertencia", texto: "Tramo con pérdida o por revisar" });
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
    if (activos.has(a)) out.push({ clave: a, grupo: "fuentes", tipo: "icono", icono: a, ficha: true, texto: a === "embalse" ? "Embalse o captación" : a === "tanque" ? "Tanque" : "Bomba (apunta hacia donde impulsa)" });
  }
  for (const a of ["hidrante", "sensor", "medidor"] as NombreIcono[]) {
    if (activos.has(a)) out.push({ clave: a, grupo: "elementos", tipo: "icono", icono: a, texto: a === "hidrante" ? "Hidrante" : a === "sensor" ? "Sensor" : "Medidor" });
  }
  for (const icono of ORDEN_VALVULAS) {
    const v = valvulas.get(icono);
    if (!v) continue;
    if (v.abierta) out.push({ clave: icono, grupo: "valvulas", tipo: "icono", icono, texto: NOMBRE_VALVULA[icono] });
    if (v.cerrada) out.push({ clave: `${icono}-cerrada`, grupo: "valvulas", tipo: "icono", icono, cerrada: true, texto: `${NOMBRE_VALVULA[icono]}, cerrada` });
  }
  if (dmin <= dmax) {
    const rango = dmin === dmax ? `Ø ${mm(dmin)} mm` : `Ø ${mm(dmin)} a ${mm(dmax)} mm`;
    out.push({ clave: "tuberia", grupo: "tuberias", tipo: "tuberia", variante: "diametro", texto: `Tubería, grosor según diámetro (${rango})`, corto: `Grosor según diámetro (${rango})` });
  }
  if (sinDiametro) out.push({ clave: "tuberia-sin", grupo: "tuberias", tipo: "tuberia", variante: "sin-diametro", texto: "Tubería sin diámetro en el modelo", corto: "Sin diámetro en el modelo" });
  if (cerrada) out.push({ clave: "tuberia-cerrada", grupo: "tuberias", tipo: "tuberia", variante: "cerrada", texto: "Tubería cerrada en el modelo", corto: "Cerrada en el modelo" });
  // Flujo: una entrada por clase de velocidad visible (raya más rápida a más velocidad);
  // con movimiento reducido (clase 0), flechas fijas
  if (clasesFlujo.has(0)) {
    out.push({ clave: "flujo-0", grupo: "flujo", tipo: "flujo", clase: 0, texto: "Flecha: sentido del caudal medio de la última simulación", corto: "Flecha fija" });
  }
  for (const c of CLASES_VELOCIDAD) {
    if (!clasesFlujo.has(c.clase)) continue;
    const ritmo = c.clase === 1 ? "lenta" : c.clase === 2 ? "media" : "rápida";
    out.push({
      clave: `flujo-${c.clase}`,
      grupo: "flujo",
      tipo: "flujo",
      clase: c.clase,
      texto: `Sentido del caudal medio de la última simulación (raya ${ritmo}: ${c.etiqueta})`,
      corto: `Raya ${ritmo}: ${c.etiqueta}`,
    });
  }
  return out;
}
