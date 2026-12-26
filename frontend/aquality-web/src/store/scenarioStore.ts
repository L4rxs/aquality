// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import { compatStorage } from "@/lib/legacyKeys";
import { migrateScenarioStore, STORE_VERSION } from "@/lib/legacyStores";
import { colombiaToday } from "@/lib/format";
import type { ScenarioResultPoint } from "@/hooks/useSimulation";

type ScenarioState = {
  // Current scenario and its hydraulic simulation results
  activeScenarioId: number | null;
  activeScenarioResults: ScenarioResultPoint[] | null;
  
  // Visibility of the delta layer on the map
  isDeltaActive: boolean;

  // Time variables of the simulation
  simulationDate: string; // YYYY-MM-DD format
  simulationHour: number; // 0 a 24

  // Actions
  setActiveScenarioId: (id: number | null) => void;
  setActiveScenarioResults: (results: ScenarioResultPoint[] | null) => void;
  setDeltaActive: (active: boolean) => void;
  setSimulationDate: (date: string) => void;
  setSimulationHour: (hour: number) => void;
};

// Global Zustand store to coordinate the What-If scenarios (R7). It connects the results of the
// Celery simulator with the delta display on the GIS map
export const useScenarioStore = create<ScenarioState>()(
  persist(
    (set) => ({
      activeScenarioId: null,
      activeScenarioResults: null,
      isDeltaActive: false,
      
      // Default date: today
      simulationDate: colombiaToday(), // Colombia date (YYYY-MM-DD), not UTC nor that of the machine
      simulationHour: 720, // 12:00 PM (in minutes)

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
