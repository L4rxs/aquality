// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { renderHook } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";

const networks = vi.hoisted(() => ({ data: undefined as { id: number }[] | undefined }));
vi.mock("@/hooks/useNetworks", () => ({ useNetworks: () => networks }));
import { useMapStore } from "@/store/mapStore";
import { useActiveNetworkId } from "./useActiveNetworkId";

beforeEach(() => {
  useMapStore.setState({ selectedNetworkId: null });
  networks.data = undefined;
});

const active = () => renderHook(() => useActiveNetworkId()).result.current;

test("no supone ninguna red mientras carga la lista o si no hay redes", () => {
  expect(active()).toBeNull();
  networks.data = [];
  expect(active()).toBeNull();
});

test("sin selección usa la primera red de la organización, no la 1", () => {
  networks.data = [{ id: 42 }, { id: 43 }];
  expect(active()).toBe(42);
});

test("la red elegida manda", () => {
  networks.data = [{ id: 42 }, { id: 43 }];
  useMapStore.setState({ selectedNetworkId: 43 });
  expect(active()).toBe(43);
});
