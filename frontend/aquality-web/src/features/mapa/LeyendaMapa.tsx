// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useMemo, useState } from "react";
import type maplibregl from "maplibre-gl";
import { ChevronDown, ChevronUp } from "lucide-react";
import IconoHidraulico from "@/components/mapa/IconoHidraulico";
import { agruparLeyenda, entradasLeyenda, type EntidadVisible, type EntradaLeyenda, type GrupoLeyenda } from "./leyenda";
import { capasFlujo, type UmbralesPresion } from "@/lib/maplibre/styles";

/** Capas que la leyenda explica. */
const CAPAS_LEYENDA = [
  "tuberias-core-layer",
  // Solo la fase 0 de cada familia: todas tienen las mismas entidades
  ...capasFlujo.filter((c) => c.id.endsWith("-f0")).map((c) => c.id),
  "flujo-flechas",
  "valvulas-regulacion",
  "valvulas-cierre",
  "bombas-icono-layer",
  "nodos-icon-layer",
  "nodos-junction-layer",
  "contingency-nodes",
  "flow-zones-names",
];

/** Límite de entidades que se leen para la leyenda (basta una muestra; acota el costo con redes grandes). */
const MAX_ENTIDADES = 4000;

function leerVisibles(map: maplibregl.Map): EntidadVisible[] {
  const capas = CAPAS_LEYENDA.filter((c) => map.getLayer(c));
  if (capas.length === 0) return [];
  const feats = map.queryRenderedFeatures({ layers: capas });
  const out: EntidadVisible[] = [];
  for (const f of feats.slice(0, MAX_ENTIDADES)) {
    const layout = (f.layer as { layout?: Record<string, unknown> }).layout;
    const img = layout?.["icon-image"];
    out.push({
      capa: f.layer.id,
      propiedades: f.properties ?? {},
      imagen: typeof img === "string" ? img : (img as { name?: string } | undefined)?.name ?? null,
    });
  }
  return out;
}

function Muestra({ e }: { e: EntradaLeyenda }) {
  if (e.tipo === "icono") {
    if (e.ficha) {
      return (
        <span className="grid h-5 w-5 place-items-center rounded-[4px] bg-data-alt text-surface-base">
          <IconoHidraulico nombre={e.icono} size={15} />
        </span>
      );
    }
    return <IconoHidraulico nombre={e.icono} cerrada={e.cerrada} size={20} className="text-fg" />;
  }
  if (e.tipo === "estado") {
    if (e.estado === "alarma") return <span aria-hidden className="block h-3 w-3 bg-status-alarm" />;
    if (e.estado === "advertencia") {
      return (
        <svg aria-hidden width="14" height="13" viewBox="0 0 14 13" className="text-status-warning">
          <path d="M7 0l7 13H0z" fill="currentColor" />
        </svg>
      );
    }
    return <span aria-hidden className="block h-2 w-2 rounded-full bg-fg-subtle" />;
  }
  if (e.tipo === "flujo") {
    if (e.clase === 0) return <IconoHidraulico nombre="flecha" size={20} className="text-fg-muted" />;
    // Raya: más corta y apretada cuanto más rápida (sugiere el ritmo; el movimiento está en el mapa)
    const raya = e.clase === 1 ? "6 4" : e.clase === 2 ? "4 3" : "2.5 2";
    return (
      <svg aria-hidden width="22" height="10" viewBox="0 0 22 10" className="text-fg-muted">
        <path d="M1 5h20" stroke="currentColor" strokeWidth="2.5" strokeDasharray={raya} />
      </svg>
    );
  }
  // Tubería: tres grosores, uno fino o interrumpido
  return (
    <svg aria-hidden width="22" height="14" viewBox="0 0 22 14" className="text-fg-subtle">
      {e.variante === "diametro" && (
        <>
          <path d="M1 3h20" stroke="currentColor" strokeWidth="1" />
          <path d="M1 7h20" stroke="currentColor" strokeWidth="2" />
          <path d="M1 11.5h20" stroke="currentColor" strokeWidth="3.5" />
        </>
      )}
      {e.variante === "sin-diametro" && <path d="M1 7h20" stroke="currentColor" strokeWidth="1" />}
      {e.variante === "cerrada" && <path d="M1 7h20" stroke="currentColor" strokeWidth="3" strokeDasharray="3 3" />}
    </svg>
  );
}

/**
 * Leyenda automática (F24a): explica solo los símbolos que se ven en pantalla,
 * con cada familia de varias entradas plegada en una línea (máximo 8 líneas).
 * Se recalcula al terminar un movimiento o al llegar teselas (con espera), no en cada cuadro.
 */
export default function LeyendaMapa({ map, umbrales }: { map: maplibregl.Map | null; umbrales?: UmbralesPresion }) {
  const [entradas, setEntradas] = useState<EntradaLeyenda[]>([]);
  const [abierta, setAbierta] = useState(true);
  const [desplegados, setDesplegados] = useState<Set<GrupoLeyenda>>(() => new Set());
  const lineas = useMemo(() => agruparLeyenda(entradas), [entradas]);
  const alternarGrupo = (g: GrupoLeyenda) =>
    setDesplegados((prev) => {
      const sig = new Set(prev);
      if (sig.has(g)) sig.delete(g);
      else sig.add(g);
      return sig;
    });

  useEffect(() => {
    if (!map) return;
    let espera: ReturnType<typeof setTimeout> | null = null;
    let final: ReturnType<typeof setTimeout> | null = null;
    // Una sola espera pendiente a la vez (no se reinicia): con eventos seguidos
    // la leyenda se recalcula como mucho cada 300 ms, nunca se queda sin recalcular
    let vacias = 0;
    let reintento: ReturnType<typeof setTimeout> | null = null;
    const reintentar = () => {
      // Una sola cadena de reintentos: cada cálculo anula el reintento pendiente
      if (reintento) clearTimeout(reintento);
      reintento = setTimeout(calcular, 500);
    };
    const calcular = () => {
      if (reintento) clearTimeout(reintento);
      reintento = null;
      try {
        const nuevas = entradasLeyenda(leerVisibles(map), umbrales);
        // Vacía mientras las teselas se recargan (cambio de capas o de red): se
        // conserva la leyenda anterior y se vuelve a mirar; vacía de verdad tras 10 intentos
        if (nuevas.length === 0 && vacias < 10) {
          vacias++;
          reintentar();
          return;
        }
        vacias = 0;
        setEntradas(nuevas);
      } catch {
        // El estilo se está reemplazando (cambio de mapa base): se vuelve a mirar
        if (vacias++ < 10) reintentar();
      }
    };
    const recalcular = () => {
      // Y una última vez cuando los eventos se calman (símbolos ya colocados)
      if (final) clearTimeout(final);
      final = setTimeout(calcular, 800);
      if (espera) return;
      espera = setTimeout(() => {
        espera = null;
        calcular();
      }, 300);
    };
    // No sirve `idle`: con el flujo animado el mapa repinta siempre y nunca queda quieto
    const alCargar = (e: maplibregl.MapDataEvent) => {
      // Solo fuentes: cada paso del flujo animado emite un evento de estilo
      if (e.dataType === "source") recalcular();
    };
    recalcular();
    map.on("moveend", recalcular);
    map.on("data", alCargar);
    return () => {
      if (espera) clearTimeout(espera);
      if (final) clearTimeout(final);
      if (reintento) clearTimeout(reintento);
      map.off("moveend", recalcular);
      map.off("data", alCargar);
    };
  }, [map, umbrales]);

  if (!map || entradas.length === 0) return null;

  return (
    <section
      aria-label="Leyenda del mapa"
      data-testid="leyenda-mapa"
      className="absolute right-3 bottom-[124px] z-10 w-[300px] max-w-[calc(100%-24px)] rounded-lg border border-line bg-surface-card text-[13px] text-fg-muted"
    >
      <button
        type="button"
        onClick={() => setAbierta((v) => !v)}
        aria-expanded={abierta}
        className="flex min-h-11 w-full items-center justify-between gap-3 px-3 text-left text-[14px] font-semibold text-fg focus-visible:outline-2 focus-visible:outline-steel"
      >
        Leyenda
        {abierta ? <ChevronDown size={16} aria-hidden /> : <ChevronUp size={16} aria-hidden />}
      </button>
      {abierta && (
        <ul className="max-h-[42vh] space-y-1.5 overflow-y-auto px-3 pb-3">
          {lineas.map((l) =>
            l.tipo === "entrada" ? (
              <li key={l.entrada.clave} className="flex items-center gap-2.5">
                <span className="grid w-6 shrink-0 place-items-center">
                  <Muestra e={l.entrada} />
                </span>
                <span>{l.entrada.texto}</span>
              </li>
            ) : (
              <li key={l.grupo}>
                <button
                  type="button"
                  onClick={() => alternarGrupo(l.grupo)}
                  aria-expanded={desplegados.has(l.grupo)}
                  className="flex min-h-11 w-full items-center gap-2.5 text-left focus-visible:outline-2 focus-visible:outline-steel"
                >
                  <span className="grid w-6 shrink-0 place-items-center">
                    <Muestra e={l.muestra} />
                  </span>
                  <span className="flex-1">{l.texto}</span>
                  {desplegados.has(l.grupo) ? <ChevronUp size={14} aria-hidden /> : <ChevronDown size={14} aria-hidden />}
                </button>
                {desplegados.has(l.grupo) && (
                  <ul className="mt-1 space-y-1.5 border-l border-line pl-3">
                    {l.hijos.map((h) => (
                      <li key={h.clave} className="flex items-center gap-2.5">
                        <span className="grid w-6 shrink-0 place-items-center">
                          <Muestra e={h} />
                        </span>
                        <span>{h.corto ?? h.texto}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            )
          )}
        </ul>
      )}
    </section>
  );
}
