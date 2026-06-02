import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";

type ElementType = "nodo" | "tuberia";

export type MapElement = {
  id: string;
  type: ElementType;
  properties: any;
};

type BaseMapType = "dark" | "satellite";

type MapState = {
  // Elemento seleccionado (nodo o tubería) y sus propiedades
  selectedElement: MapElement | null;
  
  // Elemento sobre el que está el cursor
  hoveredElement: MapElement | null;
  
  // Capas espaciales activas en el mapa
  activeLayers: string[];
  
  // Estilo del mapa base
  baseMap: BaseMapType;
  
  // ID de la red seleccionada (null = todas)
  selectedNetworkId: number | null;
  
  // Acciones de actualización de estado
  selectElement: (elem: MapElement | null) => void;
  setHoveredElement: (elem: MapElement | null) => void;
  toggleLayer: (layerId: string) => void;
  setBaseMap: (map: BaseMapType) => void;
  setNetworkId: (id: number | null) => void;
};

// Store de Zustand para la gestión de capas y selección del mapa (R7: Zustand obligatorio)
// Persiste en sessionStorage para mantener el contexto del operador al recargar la página
export const useMapStore = create<MapState>()(
  persist(
    (set) => ({
      selectedElement: null,
      hoveredElement: null,
      activeLayers: ["nodos", "tuberias"],
      baseMap: "dark",
      selectedNetworkId: null,

      selectElement: (elem) => set({ selectedElement: elem }),
      setHoveredElement: (elem) => set({ hoveredElement: elem }),
      toggleLayer: (layerId) =>
        set((state) => ({
          activeLayers: state.activeLayers.includes(layerId)
            ? state.activeLayers.filter((l) => l !== layerId)
            : [...state.activeLayers, layerId],
        })),
      setBaseMap: (map) => set({ baseMap: map }),
      setNetworkId: (id) => set({ selectedNetworkId: id }),
    }),
    {
      name: "blue360-map-store",
      storage: createJSONStorage(() => sessionStorage),
    }
  )
);
