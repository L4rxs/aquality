// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import { compatStorage } from "@/lib/legacyKeys";
import { migrateMapStore, STORE_VERSION } from "@/lib/legacyStores";

type ElementType = "nodo" | "tuberia";

export type MapElement = {
  id: string;
  type: ElementType;
  /** Atributos de la tesela o de la API; quien los lee comprueba su tipo. */
  properties: Record<string, unknown>;
};

type BaseMapType = "dark" | "satellite";

export type NetworkConfig = {
  id: number;
  name: string;
  center: [number, number];
  zoom: number;
  /** Versión de las teselas de la red (cambia al importar; paso 0A de F27). */
  tilesVersion?: string;
};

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
  
  // Configuración de la red activa proveniente del backend
  activeNetworkConfig: NetworkConfig | null;
  
  // Registro de configs conocidas (semilla offline + redes del backend)
  networkConfigs: Record<number, NetworkConfig>;

  // Acciones de actualización de estado
  selectElement: (elem: MapElement | null) => void;
  setHoveredElement: (elem: MapElement | null) => void;
  toggleLayer: (layerId: string) => void;
  setBaseMap: (map: BaseMapType) => void;
  setNetworkId: (id: number | null) => void;
  // Semana 2: niveles de confianza visibles en la capa "confianza"
  confidenceLevels: number[];
  toggleConfidenceLevel: (level: number) => void;
  setActiveNetworkConfig: (config: NetworkConfig | null) => void;
  registerNetworkConfigs: (configs: NetworkConfig[]) => void;
};

const NETWORK_CONFIGS: Record<number, NetworkConfig> = {
  1: { id: 1, name: "Cereté", center: [-75.7924, 8.8842], zoom: 15.0 },
  2: { id: 2, name: "Ciénaga de Oro", center: [-75.6214, 8.8756], zoom: 14.0 },
  3: { id: 3, name: "Sahagún", center: [-75.4497, 8.9463], zoom: 13.5 },
  4: { id: 4, name: "San Carlos", center: [-75.7831, 8.7997], zoom: 14.0 },
};

// Store de Zustand para la gestión de capas y selección del mapa (R7: Zustand obligatorio)
// Persiste en sessionStorage para mantener el contexto del operador al recargar la página
export const useMapStore = create<MapState>()(
  persist(
    (set, get) => ({
      selectedElement: null,
      hoveredElement: null,
      activeLayers: ["nodos", "tuberias", "sectores"],
      baseMap: "dark",
      selectedNetworkId: null,
      confidenceLevels: [0, 1, 2, 3],
      toggleConfidenceLevel: (level) =>
        set((state) => ({
          confidenceLevels: state.confidenceLevels.includes(level)
            ? state.confidenceLevels.filter((n) => n !== level)
            : [...state.confidenceLevels, level].sort(),
        })),
      activeNetworkConfig: null,
      networkConfigs: { ...NETWORK_CONFIGS },

      selectElement: (elem) => set({ selectedElement: elem }),
      setHoveredElement: (elem) => set({ hoveredElement: elem }),
      toggleLayer: (layerId) =>
        set((state) => ({
          activeLayers: state.activeLayers.includes(layerId)
            ? state.activeLayers.filter((l) => l !== layerId)
            : [...state.activeLayers, layerId],
        })),
      setBaseMap: (map) => set({ baseMap: map }),
      setNetworkId: (id) => {
        const config = id ? get().networkConfigs[id] || null : null;
        set({ selectedNetworkId: id, activeNetworkConfig: config });
      },
      setActiveNetworkConfig: (config) => set({ activeNetworkConfig: config }),
      registerNetworkConfigs: (configs) =>
        set((state) => {
          const merged = { ...state.networkConfigs };
          for (const c of configs) merged[c.id] = c;
          // Si la red seleccionada ahora tiene config, activarla (centrado del mapa)
          const sel = state.selectedNetworkId;
          const active =
            sel != null && merged[sel] ? merged[sel] : state.activeNetworkConfig;
          return { networkConfigs: merged, activeNetworkConfig: active };
        }),
    }),
    {
      name: "aq-map-store",
      storage: createJSONStorage(compatStorage(() => sessionStorage)),
      version: STORE_VERSION,
      migrate: (stored) => migrateMapStore(stored) as MapState,
    }
  )
);
