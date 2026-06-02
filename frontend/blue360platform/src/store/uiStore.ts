import { create } from "zustand";

type Coordinates = {
  lat: number;
  lon: number;
};

type UIState = {
  // Estado de navegación y Sidebar
  isSidebarExpanded: boolean;
  activeModule: string;
  
  // Estado geográfico del mapa
  cursorCoords: Coordinates | null;
  mapZoom: number;
  activeMunicipioId: number;
  
  // Estado operacional / SCADA
  isBackendConnected: boolean;
  activeAlarmCount: number;

  // Acciones
  setSidebarExpanded: (expanded: boolean) => void;
  setActiveModule: (module: string) => void;
  setCursorCoords: (coords: Coordinates | null) => void;
  setMapZoom: (zoom: number) => void;
  setActiveMunicipioId: (id: number) => void;
  setBackendConnected: (connected: boolean) => void;
  setAlarmCount: (count: number) => void;
};

// Store global para controlar la UI y los metadatos geográficos (R7: Zustand obligatorio)
export const useUIStore = create<UIState>((set) => ({
  isSidebarExpanded: false,
  activeModule: "/mapa",
  cursorCoords: null,
  mapZoom: 13.0,
  activeMunicipioId: 1,
  isBackendConnected: true,
  activeAlarmCount: 0,

  setSidebarExpanded: (expanded) => set({ isSidebarExpanded: expanded }),
  setActiveModule: (module) => set({ activeModule: module }),
  setCursorCoords: (coords) => set({ cursorCoords: coords }),
  setMapZoom: (zoom) => set({ mapZoom: zoom }),
  setActiveMunicipioId: (id) => set({ activeMunicipioId: id }),
  setBackendConnected: (connected) => set({ isBackendConnected: connected }),
  setAlarmCount: (count) => set({ activeAlarmCount: count }),
}));
