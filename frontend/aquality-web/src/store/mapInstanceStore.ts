// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { create } from "zustand";
import maplibregl from "maplibre-gl";

type MapInstanceState = {
  // Active MapLibre GL JS instance in the client (not serialisable, not persisted)
  mapInstance: maplibregl.Map | null;
  setMapInstance: (map: maplibregl.Map | null) => void;
};

// Zustand store used only to keep and share the active MapLibre GL instance. It lets other modules
// (e.g. the STUMPY dashboard) tell the map to flyTo or highlight nodes.
export const useMapInstanceStore = create<MapInstanceState>((set) => ({
  mapInstance: null,
  setMapInstance: (map) => set({ mapInstance: map }),
}));
