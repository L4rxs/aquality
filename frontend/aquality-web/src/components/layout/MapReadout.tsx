// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import { usePathname } from "next/navigation";
import { useUIStore } from "@/store/uiStore";

/** Zoom from which the tiles bring every pipe (mvt_network_* functions of the database). */
export const ALL_PIPES_ZOOM = 13;

// Readout of the cursor position and the zoom, anchored to the bottom corner of the map. In the map
// view it sits above the timeline.
export default function MapReadout() {
  const pathname = usePathname();
  const cursorCoords = useUIStore((s) => s.cursorCoords);
  const mapZoom = useUIStore((s) => s.mapZoom);

  const onMap = pathname === "/map";

  return (
    <div
      className={`pointer-events-none absolute left-1/2 z-[5] flex -translate-x-1/2 items-center gap-3 rounded bg-surface-card px-2 py-1 font-mono text-xs text-fg-muted tabular-nums select-none ${
        onMap ? "bottom-[104px]" : "bottom-2"
      }`}
    >
      <span>
        {cursorCoords
          ? `${cursorCoords.lat.toFixed(5)}, ${cursorCoords.lon.toFixed(5)}`
          : "Cursor fuera del mapa"}
      </span>
      <span className="text-fg-subtle">zoom {mapZoom.toFixed(1)}</span>
      {/* F27b: below z13 the tiles only bring the trunk mains; it is stated so a network of small
          pipes does not look empty (in /watermain they are all drawn). */}
      {mapZoom < ALL_PIPES_ZOOM && pathname !== "/watermain" && (
        <span data-testid="aviso-troncales">solo troncales: acerque a {ALL_PIPES_ZOOM} para ver todas las tuberías</span>
      )}
    </div>
  );
}
