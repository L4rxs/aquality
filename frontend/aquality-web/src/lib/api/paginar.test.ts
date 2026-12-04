// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F25: los listados de la red ya no tienen tope fijo (5 000 nodos, 1 000 válvulas).
import { beforeEach, describe, expect, it, vi } from "vitest";
import { traerTodasLasPaginas } from "./paginar";
import { apiClient } from "@/lib/api/client";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn() } }));
const get = vi.mocked(apiClient.get);

beforeEach(() => get.mockReset());

describe("traerTodasLasPaginas", () => {
  it("sigue el cursor hasta la última página y junta todo", async () => {
    get
      .mockResolvedValueOnce({ data: { features: [1, 2], siguiente: "N2" } })
      .mockResolvedValueOnce({ data: { features: [3, 4], siguiente: "N4" } })
      .mockResolvedValueOnce({ data: { features: [5], siguiente: null } });
    const todo = await traerTodasLasPaginas("/red/nodos", { municipio_id: 7 }, 2);
    expect(todo).toEqual([1, 2, 3, 4, 5]);
    expect(get).toHaveBeenCalledTimes(3);
    expect(get).toHaveBeenNthCalledWith(1, "/red/nodos", { params: { municipio_id: 7, limit: 2 } });
    expect(get).toHaveBeenNthCalledWith(3, "/red/nodos", {
      params: { municipio_id: 7, limit: 2, despues_de: "N4" },
    });
  });

  it("supera los 5 000 elementos del tope anterior", async () => {
    const pagina = (desde: number) => Array.from({ length: 5000 }, (_, i) => desde + i);
    get
      .mockResolvedValueOnce({ data: { features: pagina(0), siguiente: "a" } })
      .mockResolvedValueOnce({ data: { features: pagina(5000), siguiente: null } });
    const todo = await traerTodasLasPaginas("/red/nodos", {});
    expect(todo).toHaveLength(10000);
  });

  it("no se queda en bucle si el cursor no avanza", async () => {
    get.mockResolvedValue({ data: { features: [1], siguiente: "x" } });
    const todo = await traerTodasLasPaginas("/red/tuberias", {}, 1);
    expect(todo).toEqual([1, 1]);
    expect(get).toHaveBeenCalledTimes(2);
  });
});
