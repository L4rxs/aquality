// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useMapStore } from "@/store/mapStore";
import { useSectorsLayer } from "./hooks/useSectorsLayer";

/**
 * `[TAGS]` sectors of the chosen network in `/map` (F24a). Without a chosen network it draws
 * nothing.
 */
export default function SectorMapLayer() {
  const mapInstance = useMapInstanceStore((s) => s.mapInstance);
  const networkId = useMapStore((s) => s.selectedNetworkId);
  const visible = useMapStore((s) => s.activeLayers.includes("sectores"));
  useSectorsLayer(mapInstance, networkId, visible);
  return null;
}
