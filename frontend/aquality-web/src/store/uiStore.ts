// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { create } from "zustand";

type Coordinates = {
  lat: number;
  lon: number;
};

export type MapFocusTarget = {
  center: [number, number];
  zoom: number;
};

export type MapTool = "select" | "measure";

type UIState = {
  // Navigation and sidebar state
  isSidebarExpanded: boolean;
  activeModule: string;
  
  // Geographic state of the map
  cursorCoords: Coordinates | null;
  mapZoom: number;
  activeNetworkId: number;
  
  // Operational / SCADA state
  isBackendConnected: boolean;
  activeAlarmCount: number;

  // Pending flight target of the map (e.g. "Ir al activo" from the hub)
  mapFocusTarget: MapFocusTarget | null;

  // Actions
  setSidebarExpanded: (expanded: boolean) => void;
  setActiveModule: (module: string) => void;
  setCursorCoords: (coords: Coordinates | null) => void;
  setMapZoom: (zoom: number) => void;
  setActiveNetworkId: (id: number) => void;
  setBackendConnected: (connected: boolean) => void;
  setAlarmCount: (count: number) => void;
  setMapFocusTarget: (target: MapFocusTarget | null) => void;

  // Active map tool: select assets or measure distances
  activeTool: MapTool;
  setActiveTool: (tool: MapTool) => void;
};

// Global store to control the UI and the geographic metadata (R7: Zustand mandatory)
export const useUIStore = create<UIState>((set) => ({
  isSidebarExpanded: false,
  activeModule: "/map",
  cursorCoords: null,
  mapZoom: 13.0,
  activeNetworkId: 1,
  isBackendConnected: true,
  activeAlarmCount: 0,
  mapFocusTarget: null,

  setSidebarExpanded: (expanded) => set({ isSidebarExpanded: expanded }),
  setActiveModule: (module) => set({ activeModule: module }),
  setCursorCoords: (coords) => set({ cursorCoords: coords }),
  setMapZoom: (zoom) => set({ mapZoom: zoom }),
  setActiveNetworkId: (id) => set({ activeNetworkId: id }),
  setBackendConnected: (connected) => set({ isBackendConnected: connected }),
  setAlarmCount: (count) => set({ activeAlarmCount: count }),
  setMapFocusTarget: (target) => set({ mapFocusTarget: target }),

  activeTool: "select",
  setActiveTool: (tool) => set({ activeTool: tool }),
}));
