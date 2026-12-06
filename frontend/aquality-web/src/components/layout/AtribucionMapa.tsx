// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import { usePathname } from "next/navigation";
import { useMapStore } from "@/store/mapStore";

/** Atribución que exigen las licencias del mapa base (ODbL de OpenStreetMap, CARTO y Esri). */
export const ATRIBUCION: Record<"dark" | "satellite", { texto: string; href: string }[]> = {
  dark: [
    { texto: "© OpenStreetMap contributors", href: "https://www.openstreetmap.org/copyright" },
    { texto: "© CARTO", href: "https://carto.com/attributions" },
  ],
  satellite: [{ texto: "Tiles © Esri", href: "https://www.esri.com/" }],
};

/**
 * F27b: la atribución del mapa base se ve siempre. El control propio de MapLibre
 * vive debajo de la capa de paneles (la línea de tiempo de /mapa lo tapaba); esta
 * va en la capa superior, por encima del inspector, y sube sobre la línea de tiempo.
 */
export default function AtribucionMapa() {
  const pathname = usePathname();
  const baseMap = useMapStore((s) => s.baseMap);
  const enMapa = pathname === "/mapa";
  const partes = ATRIBUCION[baseMap === "satellite" ? "satellite" : "dark"];
  return (
    <div
      data-testid="atribucion-mapa"
      className={`absolute right-0 z-50 rounded-tl bg-surface-card/90 px-2 py-0.5 text-[11px] text-fg-muted ${
        enMapa ? "bottom-24" : "bottom-0"
      }`}
    >
      {partes.map((p, i) => (
        <React.Fragment key={p.href}>
          {i > 0 && " "}
          <a href={p.href} target="_blank" rel="noopener noreferrer" className="underline-offset-2 hover:underline">{p.texto}</a>
        </React.Fragment>
      ))}
    </div>
  );
}
