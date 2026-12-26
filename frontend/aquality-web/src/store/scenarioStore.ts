// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import { compatStorage } from "@/lib/legacyKeys";
import { migrateScenarioStore, STORE_VERSION } from "@/lib/legacyStores";
import { colombiaToday } from "@/lib/format";
import type { ScenarioResultPoint } from "@/hooks/useSimulation";

type ScenarioState = {
  // Escenario en curso y sus resultados de simulación hidráulica
  activeScenarioId: number | null;
  activeScenarioResults: ScenarioResultPoint[] | null;
  
  // Estado de visibilidad de la capa delta en el mapa
  isDeltaActive: boolean;

  // Variables de tiempo de la simulación
  simulationDate: string; // Formato YYYY-MM-DD
  simulationHour: number; // 0 a 24

  // Acciones
  setActiveScenarioId: (id: number | null) => void;
  setActiveScenarioResults: (results: ScenarioResultPoint[] | null) => void;
  setDeltaActive: (active: boolean) => void;
  setSimulationDate: (date: string) => void;
  setSimulationHour: (hour: number) => void;
};

// Store de Zustand global para coordinar los escenarios What-If (R7)
// Conecta los resultados del simulador Celery con la visualización delta en el mapa GIS
export const useScenarioStore = create<ScenarioState>()(
  persist(
    (set) => ({
      activeScenarioId: null,
      activeScenarioResults: null,
      isDeltaActive: false,
      
      // Fecha por defecto: hoy
      simulationDate: colombiaToday(), // fecha de Colombia (YYYY-MM-DD), no UTC ni la del equipo
      simulationHour: 720, // 12:00 PM (en minutos)

      setActiveScenarioId: (id) => set({ activeScenarioId: id }),
      setActiveScenarioResults: (results) => set({ activeScenarioResults: results }),
      setDeltaActive: (active) => set({ isDeltaActive: active }),
      setSimulationDate: (date) => set({ simulationDate: date }),
      setSimulationHour: (hour) => set({ simulationHour: hour }),
    }),
    {
      name: "aq-scenario-store",
      storage: createJSONStorage(compatStorage(() => sessionStorage)),
      version: STORE_VERSION,
      migrate: (stored) => migrateScenarioStore(stored) as ScenarioState,
    }
  )
);
