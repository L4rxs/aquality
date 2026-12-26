// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F25: the listings of the network no longer have a fixed cap (5 000 nodes, 1 000 valves).
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fetchAllPages } from "./paginate";
import { apiClient } from "@/lib/api/client";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn() } }));
const get = vi.mocked(apiClient.get);

beforeEach(() => get.mockReset());

describe("fetchAllPages", () => {
  it("sigue el cursor hasta la última página y junta todo", async () => {
    get
      .mockResolvedValueOnce({ data: { features: [1, 2], next: "N2" } })
      .mockResolvedValueOnce({ data: { features: [3, 4], next: "N4" } })
      .mockResolvedValueOnce({ data: { features: [5], next: null } });
    const everything = await fetchAllPages("/network-elements/nodes", { network_id: 7 }, 2);
    expect(everything).toEqual([1, 2, 3, 4, 5]);
    expect(get).toHaveBeenCalledTimes(3);
    expect(get).toHaveBeenNthCalledWith(1, "/network-elements/nodes", { params: { network_id: 7, limit: 2 } });
    expect(get).toHaveBeenNthCalledWith(3, "/network-elements/nodes", {
      params: { network_id: 7, limit: 2, after: "N4" },
    });
  });

  it("supera los 5 000 elementos del tope anterior", async () => {
    const page = (since: number) => Array.from({ length: 5000 }, (_, i) => since + i);
    get
      .mockResolvedValueOnce({ data: { features: page(0), next: "a" } })
      .mockResolvedValueOnce({ data: { features: page(5000), next: null } });
    const everything = await fetchAllPages("/network-elements/nodes", {});
    expect(everything).toHaveLength(10000);
  });

  it("no se queda en bucle si el cursor no avanza", async () => {
    get.mockResolvedValue({ data: { features: [1], next: "x" } });
    const everything = await fetchAllPages("/network-elements/pipes", {}, 1);
    expect(everything).toEqual([1, 1]);
    expect(get).toHaveBeenCalledTimes(2);
  });
});
