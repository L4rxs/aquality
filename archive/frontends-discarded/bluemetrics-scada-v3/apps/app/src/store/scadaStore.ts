// Store del dominio SCADA: red hidráulica, selección y estado de carga (R4)
// El nodo seleccionado se filtra del GeoJSON en frontend (NO existe endpoint /nodos/{id})

import { create } from 'zustand';
import { fetchNodos, fetchTuberias } from 'src/lib-v2/api/endpoints';
import type {
  NodoFeatureCollection,
  NodoFeature,
  TuberiaFeatureCollection,
} from 'src/types/hydraulic';

interface ScadaState {
  // Datos de la red hidráulica (GeoJSON cargado desde la API)
  nodos: NodoFeatureCollection | null;
  tuberias: TuberiaFeatureCollection | null;

  // Selección actual del operador
  selectedNodeId: string | null;

  // Estado de carga
  loading: boolean;
  error: string | null;

  // Acciones
  getSelectedNode: () => NodoFeature | null;
  loadRedHidraulica: (municipioId: number) => Promise<void>;
  selectNode: (nodeId: string | null) => void;
  clearSelection: () => void;
}

export const useScadaStore = create<ScadaState>((set, get) => ({
  nodos: null,
  tuberias: null,
  selectedNodeId: null,
  loading: false,
  error: null,

  // Filtra el nodo seleccionado desde el FeatureCollection ya cargado en memoria
  // Esto evita un request adicional al backend (Observación 1 del arquitecto)
  getSelectedNode: (): NodoFeature | null => {
    const { nodos, selectedNodeId } = get();
    if (!nodos || !selectedNodeId) return null;
    return (
      nodos.features.find((f) => f.properties.id === selectedNodeId) ?? null
    );
  },

  // Carga nodos y tuberías del municipio en paralelo desde la API
  loadRedHidraulica: async (municipioId: number) => {
    set({ loading: true, error: null });
    try {
      const [nodos, tuberias] = await Promise.all([
        fetchNodos(municipioId),
        fetchTuberias(municipioId),
      ]);
      set({ nodos, tuberias, loading: false });
      console.log(
        '[SCADA] Red hidráulica cargada:',
        nodos.features.length,
        'nodos,',
        tuberias.features.length,
        'tuberías'
      );
    } catch (error) {
      const message =
        error instanceof Error ? error.message : 'Error desconocido';
      console.error('[SCADA] Error cargando red hidráulica:', message);
      set({ loading: false, error: message });
    }
  },

  // Selecciona un nodo por su ID (filtra del GeoJSON cargado en frontend)
  selectNode: (nodeId: string | null) => {
    set({ selectedNodeId: nodeId });
    if (nodeId) {
      console.log('[SCADA] Nodo seleccionado:', nodeId);
    }
  },

  // Limpia la selección actual del operador
  clearSelection: () => {
    set({ selectedNodeId: null });
  },
}));
