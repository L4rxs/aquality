// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useMemo, useState } from "react";
import type maplibregl from "maplibre-gl";
import { ChevronDown, ChevronUp } from "lucide-react";
import HydraulicIcon from "@/components/map/HydraulicIcon";
import { groupLegend, legendEntries, type VisibleEntity, type LegendEntry, type LegendGroup } from "./legend";
import { flowLayers, type PressureThresholds } from "@/lib/maplibre/styles";

/** Layers the legend explains. */
const LEGEND_LAYERS = [
  "tuberias-core-layer",
  // Only phase 0 of each family: they all have the same features
  ...flowLayers.filter((c) => c.id.endsWith("-f0")).map((c) => c.id),
  "flujo-flechas",
  "valvulas-regulacion",
  "valvulas-cierre",
  "bombas-icono-layer",
  "nodos-icon-layer",
  "nodos-junction-layer",
  "contingency-nodes",
  "flow-zones-names",
];

/**
 * Limit of features read for the legend (a sample is enough; it bounds the cost with large
 * networks).
 */
const MAX_ENTITIES = 4000;

function readVisible(map: maplibregl.Map): VisibleEntity[] {
  const layers = LEGEND_LAYERS.filter((c) => map.getLayer(c));
  if (layers.length === 0) return [];
  const feats = map.queryRenderedFeatures({ layers: layers });
  const out: VisibleEntity[] = [];
  for (const f of feats.slice(0, MAX_ENTITIES)) {
    const layout = (f.layer as { layout?: Record<string, unknown> }).layout;
    const img = layout?.["icon-image"];
    out.push({
      layer: f.layer.id,
      properties: f.properties ?? {},
      image: typeof img === "string" ? img : (img as { name?: string } | undefined)?.name ?? null,
    });
  }
  return out;
}

function Sample({ e }: { e: LegendEntry }) {
  if (e.type === "icono") {
    if (e.card) {
      return (
        <span className="grid h-5 w-5 place-items-center rounded-[4px] bg-data-alt text-surface-base">
          <HydraulicIcon name={e.icon} size={15} />
        </span>
      );
    }
    return <HydraulicIcon name={e.icon} closed={e.closed} size={20} className="text-fg" />;
  }
  if (e.type === "estado") {
    if (e.status === "alarma") return <span aria-hidden className="block h-3 w-3 bg-status-alarm" />;
    if (e.status === "advertencia") {
      return (
        <svg aria-hidden width="14" height="13" viewBox="0 0 14 13" className="text-status-warning">
          <path d="M7 0l7 13H0z" fill="currentColor" />
        </svg>
      );
    }
    return <span aria-hidden className="block h-2 w-2 rounded-full bg-fg-subtle" />;
  }
  if (e.type === "flujo") {
    if (e.class === 0) return <HydraulicIcon name="flecha" size={20} className="text-fg-muted" />;
    // Dash: shorter and tighter the faster it is (it suggests the pace; the motion is on the map)
    const dash = e.class === 1 ? "6 4" : e.class === 2 ? "4 3" : "2.5 2";
    return (
      <svg aria-hidden width="22" height="10" viewBox="0 0 22 10" className="text-fg-muted">
        <path d="M1 5h20" stroke="currentColor" strokeWidth="2.5" strokeDasharray={dash} />
      </svg>
    );
  }
  // Pipe: three widths, a thin one or a broken one
  return (
    <svg aria-hidden width="22" height="14" viewBox="0 0 22 14" className="text-fg-subtle">
      {e.variant === "diametro" && (
        <>
          <path d="M1 3h20" stroke="currentColor" strokeWidth="1" />
          <path d="M1 7h20" stroke="currentColor" strokeWidth="2" />
          <path d="M1 11.5h20" stroke="currentColor" strokeWidth="3.5" />
        </>
      )}
      {e.variant === "sin-diametro" && <path d="M1 7h20" stroke="currentColor" strokeWidth="1" />}
      {e.variant === "cerrada" && <path d="M1 7h20" stroke="currentColor" strokeWidth="3" strokeDasharray="3 3" />}
    </svg>
  );
}

/**
 * Automatic legend (F24a): it only explains the symbols seen on screen, with each family of several
 * entries folded into one line (8 lines at most). It is recalculated when a movement ends or when
 * tiles arrive (with a delay), not on every frame.
 */
export default function MapLegend({ map, thresholds }: { map: maplibregl.Map | null; thresholds?: PressureThresholds }) {
  const [inputs, setInputs] = useState<LegendEntry[]>([]);
  const [open, setOpen] = useState(true);
  const [expanded, setExpanded] = useState<Set<LegendGroup>>(() => new Set());
  const lines = useMemo(() => groupLegend(inputs), [inputs]);
  const toggleGroup = (g: LegendGroup) =>
    setExpanded((prev) => {
      const sig = new Set(prev);
      if (sig.has(g)) sig.delete(g);
      else sig.add(g);
      return sig;
    });

  useEffect(() => {
    if (!map) return;
    let wait: ReturnType<typeof setTimeout> | null = null;
    let final: ReturnType<typeof setTimeout> | null = null;
    // A single pending wait at a time (it is not restarted): with consecutive events the legend is
    // recalculated at most every 300 ms, it is never left without recalculating
    let empty = 0;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    const scheduleRetry = () => {
      // A single chain of retries: each calculation cancels the pending retry
      if (retryTimer) clearTimeout(retryTimer);
      retryTimer = setTimeout(compute, 500);
    };
    const compute = () => {
      if (retryTimer) clearTimeout(retryTimer);
      retryTimer = null;
      try {
        const newItems = legendEntries(readVisible(map), thresholds);
        // Empty while the tiles reload (change of layers or network): the previous legend is kept
        // and it looks again; really empty after 10 attempts
        if (newItems.length === 0 && empty < 10) {
          empty++;
          scheduleRetry();
          return;
        }
        empty = 0;
        setInputs(newItems);
      } catch {
        // The style is being replaced (change of base map): it looks again
        if (empty++ < 10) scheduleRetry();
      }
    };
    const recompute = () => {
      // And one last time when the events calm down (symbols already placed)
      if (final) clearTimeout(final);
      final = setTimeout(compute, 800);
      if (wait) return;
      wait = setTimeout(() => {
        wait = null;
        compute();
      }, 300);
    };
    // `idle` does not work: with the animated flow the map always repaints and is never still
    const onLoad = (e: maplibregl.MapDataEvent) => {
      // Sources only: each step of the animated flow emits a style event
      if (e.dataType === "source") recompute();
    };
    recompute();
    map.on("moveend", recompute);
    map.on("data", onLoad);
    return () => {
      if (wait) clearTimeout(wait);
      if (final) clearTimeout(final);
      if (retryTimer) clearTimeout(retryTimer);
      map.off("moveend", recompute);
      map.off("data", onLoad);
    };
  }, [map, thresholds]);

  if (!map || inputs.length === 0) return null;

  return (
    <section
      aria-label="Leyenda del mapa"
      data-testid="leyenda-mapa"
      className="absolute right-3 bottom-[124px] z-10 w-[300px] max-w-[calc(100%-24px)] rounded-lg border border-line bg-surface-card text-[13px] text-fg-muted"
    >
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex min-h-11 w-full items-center justify-between gap-3 px-3 text-left text-[14px] font-semibold text-fg focus-visible:outline-2 focus-visible:outline-steel"
      >
        Leyenda
        {open ? <ChevronDown size={16} aria-hidden /> : <ChevronUp size={16} aria-hidden />}
      </button>
      {open && (
        <ul className="max-h-[42vh] space-y-1.5 overflow-y-auto px-3 pb-3">
          {lines.map((l) =>
            l.type === "entrada" ? (
              <li key={l.input.key} className="flex items-center gap-2.5">
                <span className="grid w-6 shrink-0 place-items-center">
                  <Sample e={l.input} />
                </span>
                <span>{l.input.text}</span>
              </li>
            ) : (
              <li key={l.group}>
                <button
                  type="button"
                  onClick={() => toggleGroup(l.group)}
                  aria-expanded={expanded.has(l.group)}
                  className="flex min-h-11 w-full items-center gap-2.5 text-left focus-visible:outline-2 focus-visible:outline-steel"
                >
                  <span className="grid w-6 shrink-0 place-items-center">
                    <Sample e={l.sample} />
                  </span>
                  <span className="flex-1">{l.text}</span>
                  {expanded.has(l.group) ? <ChevronUp size={14} aria-hidden /> : <ChevronDown size={14} aria-hidden />}
                </button>
                {expanded.has(l.group) && (
                  <ul className="mt-1 space-y-1.5 border-l border-line pl-3">
                    {l.children.map((h) => (
                      <li key={h.key} className="flex items-center gap-2.5">
                        <span className="grid w-6 shrink-0 place-items-center">
                          <Sample e={h} />
                        </span>
                        <span>{h.short ?? h.text}</span>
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
