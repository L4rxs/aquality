// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import { compatStorage } from "@/lib/legacyKeys";
import { migrateMapStore, STORE_VERSION } from "@/lib/legacyStores";

type ElementType = "nodo" | "tuberia";

export type MapElement = {
  id: string;
  type: ElementType;
  /** Attributes of the tile or of the API; whoever reads them checks their type. */
  properties: Record<string, unknown>;
};

type BaseMapType = "dark" | "satellite";

export type NetworkConfig = {
  id: number;
  name: string;
  center: [number, number];
  zoom: number;
  /** Version of the tiles of the network (it changes on import; step 0A of F27). */
  tilesVersion?: string;
};

type MapState = {
  // Selected element (node or pipe) and its properties
  selectedElement: MapElement | null;
  
  // Element under the cursor
  hoveredElement: MapElement | null;
  
  // Spatial layers active on the map
  activeLayers: string[];
  
  // Style of the base map
  baseMap: BaseMapType;
  
  // Id of the selected network (null = all)
  selectedNetworkId: number | null;
  
  // Configuration of the active network from the backend
  activeNetworkConfig: NetworkConfig | null;
  
  // Registry of known configs (offline seed + networks of the backend)
  networkConfigs: Record<number, NetworkConfig>;

  // State update actions
  selectElement: (elem: MapElement | null) => void;
  setHoveredElement: (elem: MapElement | null) => void;
  toggleLayer: (layerId: string) => void;
  setBaseMap: (map: BaseMapType) => void;
  setNetworkId: (id: number | null) => void;
  // Week 2: confidence levels visible in the "confianza" layer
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

// Zustand store for the management of layers and selection of the map (R7: Zustand mandatory). It
// persists in sessionStorage to keep the operator's context when the page reloads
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
          // If the selected network now has a config, activate it (centring of the map)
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
