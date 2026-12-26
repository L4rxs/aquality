// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import { usePathname } from "next/navigation";
import { useUIStore } from "@/store/uiStore";

/** Zoom desde el que las teselas traen todas las tuberías (funciones mvt_network_* de la base). */
export const ALL_PIPES_ZOOM = 13;

// Lectura de posición del cursor y zoom, anclada a la esquina inferior del mapa.
// En la vista de mapa se sitúa sobre la línea de tiempo.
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
      {/* F27b: por debajo de la z13 las teselas traen solo las troncales; se dice para que
          una red de tuberías pequeñas no parezca vacía (en /watermain se dibujan todas). */}
      {mapZoom < ALL_PIPES_ZOOM && pathname !== "/watermain" && (
        <span data-testid="aviso-troncales">solo troncales: acerque a {ALL_PIPES_ZOOM} para ver todas las tuberías</span>
      )}
    </div>
  );
}
