// Store de estado de la interfaz de usuario (R4 — Zustand, no Redux)
// Controla sidebar, panel de propiedades, navegación y municipio activo

import { create } from 'zustand';

export type ActivePage = 'mapa' | 'stumpy' | 'escenarios' | 'telecontrol';

interface UIState {
  // Sidebar colapsable
  sidebarOpen: boolean;
  toggleSidebar: () => void;

  // Panel lateral de propiedades
  propertiesPanelOpen: boolean;
  setPropertiesPanelOpen: (open: boolean) => void;

  // Página/módulo activo en la navegación
  activePage: ActivePage;
  setActivePage: (page: ActivePage) => void;

  // Municipio seleccionado (Cereté = 1 por defecto)
  municipioId: number;
  setMunicipioId: (id: number) => void;
}

export const useUIStore = create<UIState>((set) => ({
  // Sidebar expandido por defecto
  sidebarOpen: true,
  toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),

  // Panel de propiedades cerrado hasta que el usuario seleccione un nodo
  propertiesPanelOpen: false,
  setPropertiesPanelOpen: (open) => set({ propertiesPanelOpen: open }),

  // Página activa: mapa es la vista principal del HMI
  activePage: 'mapa',
  setActivePage: (page) => set({ activePage: page }),

  // Municipio de Cereté por defecto (id=1 tiene datos completos)
  municipioId: 1,
  setMunicipioId: (id) => set({ municipioId: id }),
}));
