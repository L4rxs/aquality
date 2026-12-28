// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type maplibregl from "maplibre-gl";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/lib/api/client";
import { createWrapper } from "@/test/utilities";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useMapStore } from "@/store/mapStore";
import { useScenarioStore } from "@/store/scenarioStore";
import ComparisonView from "./ComparisonView";
import DeltaLayer from "./DeltaLayer";
import ScenarioBuilder from "./ScenarioBuilder";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() } }));
vi.mock("echarts-for-react/lib/core", () => ({ default: () => null })); // jsdom has no canvas
const get = vi.mocked(apiClient.get);

const NETWORKS = [
  { id: 1, code: "red-a", name: "Red A", total_nodes: 3 },
  { id: 2, code: "red-b", name: "Red B", total_nodes: 5 },
];
/** Scenario 7, of network A, finished. */
const SCENARIO = {
  id: 7, name: "Cierre en A", status: "completado", network_code: "red-a", result_notes: null,
  results: [{ node_id: "A-1", hour: 6, modified_pressure_mwc: 9, pressure_delta_mwc: -6, lat: 8.88, lon: -75.79 }],
  results_summary: { total_nodes: 3, improved_nodes_green: 0, mild_nodes_yellow: 2, critical_nodes_red: 1, mean_delta_mwc: -2 },
};

/** The part of the map DeltaLayer uses: which sources and layers there are. */
function fakeMap() {
  const sources = new Map<string, unknown>();
  const layers = new Map<string, { visibility?: string }>();
  return {
    style: {}, sources, layers,
    getSource: (id: string) => sources.get(id),
    addSource: (id: string, s: { data: unknown }) => sources.set(id, { ...s, setData: vi.fn() }),
    removeSource: (id: string) => sources.delete(id),
    getLayer: (id: string) => layers.get(id),
    addLayer: (l: { id: string }) => layers.set(l.id, {}),
    removeLayer: (id: string) => layers.delete(id),
    setLayoutProperty: (id: string, _: string, value: string) => layers.set(id, { visibility: value }),
    on: vi.fn(), off: vi.fn(), flyTo: vi.fn(), easeTo: vi.fn(),
  };
}

// jsdom does not measure
vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });

let map: ReturnType<typeof fakeMap>;
const goTo = (id: number | null) => act(() => useMapStore.getState().setNetworkId(id));
const panel = () => screen.queryByText("Comparación de presiones");

beforeEach(() => {
  map = fakeMap();
  get.mockImplementation(async (url: string) => {
    if (url.startsWith("/networks")) return { data: NETWORKS };
    if (url === "/scenarios/7") return { data: SCENARIO };
    return { data: [] };
  });
  useMapInstanceStore.setState({ mapInstance: map as unknown as maplibregl.Map });
  useMapStore.setState({ selectedNetworkId: 1, activeLayers: ["nodos", "delta"], selectedElement: null });
  useScenarioStore.setState({ activeScenarioId: 7, activeScenarioResults: null, isDeltaActive: true });
});

async function open() {
  const { Wrapper } = createWrapper();
  render(<Wrapper><DeltaLayer /><ScenarioBuilder /><ComparisonView /></Wrapper>);
  await waitFor(() => expect(panel()).not.toBeNull());
  await waitFor(() => expect(map.layers.get("delta-nodos-circle")).toEqual({ visibility: "visible" }));
}

describe("al cambiar de red en Escenarios", () => {
  it("la capa de diferencia de presión y su panel no muestran el escenario de la otra red", async () => {
    await open();
    goTo(2);
    await waitFor(() => expect(panel()).toBeNull());
    expect([...map.layers.keys()]).toEqual([]);
    expect([...map.sources.keys()]).toEqual([]);
    // Neither does the builder: it is ready for a scenario of network B
    expect(screen.queryByText(/Escenario ID: #7/)).toBeNull();
    expect(screen.queryByTestId("create-scenario-btn")).not.toBeNull();
  });

  it("vuelven a verse al regresar a la red del escenario", async () => {
    await open();
    goTo(2);
    await waitFor(() => expect(panel()).toBeNull());
    goTo(1);
    await waitFor(() => expect(panel()).not.toBeNull());
    expect(map.layers.get("delta-nodos-circle")).toEqual({ visibility: "visible" });
  });

  it("al abrir la página en otra red tampoco aparece lo que quedó guardado", async () => {
    useMapStore.setState({ selectedNetworkId: 2 });
    useScenarioStore.setState({
      activeScenarioResults: [{
        node_id: "A-1", simulation_hour: 6, pressure_mwc: 9, pressure_delta_mwc: -6, lat: 8.88, lon: -75.79,
        node_type: null, elevation: null, base_demand: null,
      }],
    });
    const { Wrapper } = createWrapper();
    render(<Wrapper><DeltaLayer /><ScenarioBuilder /><ComparisonView /></Wrapper>);
    await waitFor(() => expect(get).toHaveBeenCalledWith("/scenarios/7"));
    await act(async () => { await new Promise((r) => setTimeout(r, 50)); });
    expect(panel()).toBeNull();
    expect(map.layers.size).toBe(0);
  });

  it("\"Nuevo escenario\" sigue limpiando todo en su propia red", async () => {
    await open();
    fireEvent.click(screen.getByRole("button", { name: "Nuevo escenario" }));
    await waitFor(() => expect(panel()).toBeNull());
    expect(map.layers.size).toBe(0);
  });
});
