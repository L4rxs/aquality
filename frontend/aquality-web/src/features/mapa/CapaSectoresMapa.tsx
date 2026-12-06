// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useMapStore } from "@/store/mapStore";
import { useCapaSectores } from "./hooks/useCapaSectores";

/** Sectores de `[TAGS]` de la red elegida en `/mapa` (F24a). Sin red elegida no dibuja nada. */
export default function CapaSectoresMapa() {
  const mapInstance = useMapInstanceStore((s) => s.mapInstance);
  const redId = useMapStore((s) => s.selectedNetworkId);
  const visible = useMapStore((s) => s.activeLayers.includes("sectores"));
  useCapaSectores(mapInstance, redId, visible);
  return null;
}
