// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useId, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";

type ModulePanelProps = {
  title: string;
  children: React.ReactNode;
  onClose?: () => void;
  /** Desired width in px. Data-heavy panels ask for ~1020 and form a split view with the map. */
  width?: string | number;
  /** Gap from the left edge, for a second panel next to the first. */
  offsetLeft?: number;
  className?: string;
  /** Accepted for compatibility with the previous floating panel; no longer used. */
  height?: string | number;
  initialPosition?: { x: number; y: number };
};

// Right edge (px) of each open panel. The map gives way to the largest one.
const rightEdges = new Map<string, number>();

function applyMapPadding(map: maplibregl.Map | null) {
  if (!map) return;
  const left = rightEdges.size > 0 ? Math.max(...rightEdges.values()) : 0;
  map.easeTo({ padding: { left }, duration: 300 });
}

/**
 * Module panel docked to the left edge, under the top bar. It replaces the floating panels: it does
 * not cover the map, it goes with it. The map shifts so the network stays visible to the right of
 * the panel.
 */
/**
 * Publishes in `--ancho-panel-modulo` how much the panel covers on the left, so what is centred
 * over the map (the loading screen) stays in the visible part.
 */
function usePublishPanelWidth(width: string | null) {
  useEffect(() => {
    if (!width) return;
    const root = document.documentElement;
    root.style.setProperty("--ancho-panel-modulo", width);
    return () => {
      if (root.style.getPropertyValue("--ancho-panel-modulo") === width) root.style.removeProperty("--ancho-panel-modulo");
    };
  }, [width]);
}

export default function ModulePanel({
  title,
  children,
  onClose,
  width = 360,
  offsetLeft = 0,
  className = "",
}: ModulePanelProps) {
  const id = useId();
  const ref = useRef<HTMLElement>(null);
  const mapInstance = useMapInstanceStore((s) => s.mapInstance);
  const [open, setOpen] = useState(true);

  // Never wider than the window minus the space for the map and the inspector
  const cssWidth =
    typeof width === "number" ? `min(${width}px, calc(100vw - ${offsetLeft + 360}px))` : width;
  usePublishPanelWidth(open ? `calc(${offsetLeft}px + ${cssWidth})` : null);

  useEffect(() => {
    const el = ref.current;
    if (!open || !el) {
      rightEdges.delete(id);
      applyMapPadding(mapInstance);
      return;
    }
    const update = () => {
      rightEdges.set(id, offsetLeft + el.offsetWidth);
      applyMapPadding(mapInstance);
    };
    update();
    const observer = new ResizeObserver(update);
    observer.observe(el);
    return () => {
      observer.disconnect();
      rightEdges.delete(id);
      applyMapPadding(mapInstance);
    };
  }, [open, id, offsetLeft, mapInstance]);

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label={`Mostrar el panel: ${title}`}
        className="absolute left-0 z-30 flex h-11 max-w-[280px] items-center gap-2 rounded-r-md border border-l-0 border-line bg-surface-card pr-2 pl-3 text-[15px] font-semibold text-fg"
        style={{ top: offsetLeft > 0 ? 124 : 72 }}
      >
        <span className="truncate">{title}</span>
        <ChevronRight className="h-4 w-4 shrink-0 text-fg-muted" aria-hidden />
      </button>
    );
  }

  return (
    <aside
      ref={ref}
      aria-label={title}
      className={`entrada-suave absolute top-14 bottom-0 z-30 flex flex-col max-md:!left-0 max-md:!w-full border-r border-line bg-surface-card text-fg ${className}`}
      style={{ left: offsetLeft, width: cssWidth }}
    >
      <header className="flex shrink-0 items-center justify-between gap-2 border-b border-line py-1.5 pr-1.5 pl-4 select-none">
        <h2 className="truncate text-[17px] font-bold">{title}</h2>
        <div className="flex shrink-0 items-center">
          <button
            type="button"
            onClick={() => setOpen(false)}
            aria-label="Ocultar el panel"
            title="Ocultar el panel"
            className="grid h-11 w-11 place-items-center rounded-md text-fg-muted transition-colors hover:bg-surface-raised hover:text-fg"
          >
            <ChevronLeft className="h-4 w-4" aria-hidden />
          </button>
          {onClose && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Cerrar"
              title="Cerrar"
              className="grid h-11 w-11 place-items-center rounded-md text-fg-muted transition-colors hover:bg-surface-raised hover:text-fg"
            >
              <X className="h-4 w-4" aria-hidden />
            </button>
          )}
        </div>
      </header>
      <div className="min-h-0 flex-1 overflow-auto p-4">{children}</div>
    </aside>
  );
}

/** Loading placeholder with the shape of the panel that is about to appear. */
export function ModulePanelSkeleton({ width = 360, offsetLeft = 0 }: { width?: number | string; offsetLeft?: number }) {
  const cssWidth = typeof width === "number" ? `min(${width}px, calc(100vw - ${offsetLeft + 360}px))` : width;
  usePublishPanelWidth(`calc(${offsetLeft}px + ${cssWidth})`);
  return (
    <div
      aria-busy="true"
      aria-label="Cargando el módulo"
      className="absolute top-14 bottom-0 z-30 flex flex-col gap-4 max-md:!left-0 max-md:!w-full border-r border-line bg-surface-card p-4"
      style={{
        left: offsetLeft,
        width: cssWidth,
      }}
    >
      <div className="esqueleto h-7 w-2/5 rounded" />
      <div className="grid grid-cols-3 gap-3">
        <div className="esqueleto h-24 rounded-lg" />
        <div className="esqueleto h-24 rounded-lg" />
        <div className="esqueleto h-24 rounded-lg" />
      </div>
      <div className="esqueleto min-h-0 flex-1 rounded-lg" />
    </div>
  );
}

/** Error or empty state with the shape of the panel, with an action to get out of it. */
export function ModulePanelMessage({
  title,
  message,
  actionLabel,
  onAction,
  width = 360,
}: {
  title: string;
  message: string;
  actionLabel?: string;
  onAction?: () => void;
  width?: number;
}) {
  usePublishPanelWidth(`min(${width}px, calc(100vw - 360px))`);
  return (
    <div
      role="alert"
      className="entrada-suave absolute top-14 bottom-0 left-0 z-30 flex flex-col items-start gap-2 max-md:!w-full border-r border-line bg-surface-card p-6 text-fg"
      style={{ width: `min(${width}px, calc(100vw - 360px))` }}
    >
      <h2 className="text-lg font-bold">{title}</h2>
      <p className="max-w-[60ch] text-fg-muted">{message}</p>
      {actionLabel && onAction && (
        <button
          type="button"
          onClick={onAction}
          className="mt-3 h-11 rounded-md bg-fg px-4 font-bold text-surface-base transition-colors hover:bg-fg/90"
        >
          {actionLabel}
        </button>
      )}
    </div>
  );
}
