// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useState } from "react";
import type maplibregl from "maplibre-gl";
import { ChevronDown, ChevronUp } from "lucide-react";
import IconoHidraulico from "@/components/mapa/IconoHidraulico";
import { entradasLeyenda, type EntidadVisible, type EntradaLeyenda } from "./leyenda";
import { capasFlujo, type UmbralesPresion } from "@/lib/maplibre/styles";

/** Capas que la leyenda explica. */
const CAPAS_LEYENDA = [
  "tuberias-core-layer",
  // Solo la fase 0 de cada familia: todas tienen las mismas entidades
  ...capasFlujo.filter((c) => c.id.endsWith("-f0")).map((c) => c.id),
  "flujo-flechas",
  "valvulas-layer",
  "bombas-icono-layer",
  "nodos-icon-layer",
  "nodos-junction-layer",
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
  if (e.tipo === "flujo") return <IconoHidraulico nombre="flecha" size={20} className="text-data-alt" />;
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
 * Leyenda automática (F24a): explica solo los símbolos que se ven en pantalla.
 * Se recalcula al terminar un movimiento o al llegar teselas (con espera), no en cada cuadro.
 */
export default function LeyendaMapa({ map, umbrales }: { map: maplibregl.Map | null; umbrales?: UmbralesPresion }) {
  const [entradas, setEntradas] = useState<EntradaLeyenda[]>([]);
  const [abierta, setAbierta] = useState(true);

  useEffect(() => {
    if (!map) return;
    let espera: ReturnType<typeof setTimeout> | null = null;
    let final: ReturnType<typeof setTimeout> | null = null;
    // Una sola espera pendiente a la vez (no se reinicia): con eventos seguidos
    // la leyenda se recalcula como mucho cada 300 ms, nunca se queda sin recalcular
    const calcular = () => {
      try {
        setEntradas(entradasLeyenda(leerVisibles(map), umbrales));
      } catch {
        // El estilo se está reemplazando (cambio de mapa base): el siguiente evento recalcula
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
        <ul className="max-h-[30vh] space-y-1.5 overflow-y-auto px-3 pb-3">
          {entradas.map((e) => (
            <li key={e.clave} className="flex items-center gap-2.5">
              <span className="grid w-6 shrink-0 place-items-center">
                <Muestra e={e} />
              </span>
              <span>{e.texto}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
