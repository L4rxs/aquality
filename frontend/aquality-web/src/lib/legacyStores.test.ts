import { beforeEach, describe, expect, it, vi } from "vitest";
import { migrateMapStore, migrateScenarioStore } from "./legacyStores";

// Lo que un navegador guardó con la versión anterior a E0i4, tal como lo escribía Zustand
const OLD_MAP = {
  state: {
    selectedElement: { id: "T1", type: "tuberia", properties: { id: "T1", tipo: "pipe", diametro_mm: 100, longitud_m: 42, presion_prom: 21 } },
    hoveredElement: null,
    activeLayers: ["nodos", "tuberias", "confianza"],
    baseMap: "satellite",
    selectedNetworkId: 9,
    confianzaNiveles: [1, 3],
    activeNetworkConfig: { id: 9, name: "Red vieja", center: [-75, 8], zoom: 14, teselasVersion: "abc" },
    networkConfigs: { "9": { id: 9, name: "Red vieja", center: [-75, 8], zoom: 14, teselasVersion: "abc" } },
  },
  version: 0,
};
const OLD_SCENARIO = {
  state: {
    activeScenarioId: 5,
    activeScenarioResults: [{ nodo_id: "N1", hora_simulacion: 7, presion_mca: 18.2, presion_delta_mca: -3.1, lat: 8.8, lon: -75.7 }],
    isDeltaActive: true,
    simulationDate: "2026-12-01",
    simulationHour: 420,
  },
  version: 0,
};

describe("datos guardados en el navegador antes de E0i4", () => {
  beforeEach(() => {
    sessionStorage.clear();
    vi.resetModules();
  });

  it("el store del mapa se abre con lo guardado y las claves nuevas", async () => {
    sessionStorage.setItem("aq-map-store", JSON.stringify(OLD_MAP));
    const { useMapStore } = await import("@/store/mapStore");
    const s = useMapStore.getState();
    expect(s.confidenceLevels).toEqual([1, 3]);
    expect(s.selectedNetworkId).toBe(9);
    expect(s.activeLayers).toEqual(["nodos", "tuberias", "confianza"]);
    expect(s.activeNetworkConfig?.tilesVersion).toBe("abc");
    expect(s.networkConfigs[9].tilesVersion).toBe("abc");
    expect(s.selectedElement?.properties).toEqual({ id: "T1", type: "pipe", diameter_mm: 100, length_m: 42, avg_pressure: 21 });
  });

  it("el store de escenarios conserva los resultados que se estaban mirando", async () => {
    sessionStorage.setItem("aq-scenario-store", JSON.stringify(OLD_SCENARIO));
    const { useScenarioStore } = await import("@/store/scenarioStore");
    const s = useScenarioStore.getState();
    expect(s.activeScenarioId).toBe(5);
    expect(s.activeScenarioResults).toEqual([
      { node_id: "N1", simulation_hour: 7, pressure_mwc: 18.2, pressure_delta_mwc: -3.1, lat: 8.8, lon: -75.7 },
    ]);
  });

  it("lo que ya tiene las claves nuevas queda igual, y la nueva manda sobre la vieja", () => {
    const current = { confidenceLevels: [2], selectedNetworkId: 1 };
    expect(migrateMapStore(current)).toEqual(current);
    expect(migrateMapStore({ confianzaNiveles: [0], confidenceLevels: [2] })).toEqual({ confidenceLevels: [2] });
    expect(migrateScenarioStore({ activeScenarioResults: null })).toEqual({ activeScenarioResults: null });
    expect(migrateMapStore(null)).toBeNull();
  });
});
