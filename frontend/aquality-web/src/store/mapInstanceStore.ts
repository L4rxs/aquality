// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { create } from "zustand";
import maplibregl from "maplibre-gl";

type MapInstanceState = {
  // Instancia activa de MapLibre GL JS en el cliente (no serializable, no persistida)
  mapInstance: maplibregl.Map | null;
  setMapInstance: (map: maplibregl.Map | null) => void;
};

// Store de Zustand exclusivo para almacenar y compartir la instancia activa de MapLibre GL
// Permite a otros módulos (ej. Dashboard STUMPY) ordenar al mapa hacer flyTo o resaltar nodos.
export const useMapInstanceStore = create<MapInstanceState>((set) => ({
  mapInstance: null,
  setMapInstance: (map) => set({ mapInstance: map }),
}));
