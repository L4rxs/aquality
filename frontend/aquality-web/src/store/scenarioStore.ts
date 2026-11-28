// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import { almacenCompat } from "@/lib/clavesAntiguas";
import { hoyColombia } from "@/lib/format";

type ScenarioState = {
  // Escenario en curso y sus resultados de simulación hidráulica
  activeScenarioId: number | null;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  activeScenarioResults: any[] | null;
  
  // Estado de visibilidad de la capa delta en el mapa
  isDeltaActive: boolean;

  // Variables de tiempo de la simulación
  simulationDate: string; // Formato YYYY-MM-DD
  simulationHour: number; // 0 a 24

  // Acciones
  setActiveScenarioId: (id: number | null) => void;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  setActiveScenarioResults: (results: any[] | null) => void;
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
      simulationDate: hoyColombia(), // fecha de Colombia (YYYY-MM-DD), no UTC ni la del equipo
      simulationHour: 720, // 12:00 PM (en minutos)

      setActiveScenarioId: (id) => set({ activeScenarioId: id }),
      setActiveScenarioResults: (results) => set({ activeScenarioResults: results }),
      setDeltaActive: (active) => set({ isDeltaActive: active }),
      setSimulationDate: (date) => set({ simulationDate: date }),
      setSimulationHour: (hour) => set({ simulationHour: hour }),
    }),
    {
      name: "aq-scenario-store",
      storage: createJSONStorage(almacenCompat(() => sessionStorage)),
    }
  )
);
