// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import type maplibregl from "maplibre-gl";
import { expect, test } from "vitest";
import { markFramed, shouldFlyToNetwork } from "./networkCamera";

const newMap = () => ({}) as maplibregl.Map;

test("vuela una vez por red, no en cada refresco de la lista", () => {
  const map = newMap();
  expect(shouldFlyToNetwork(map, 1, true)).toBe(true);
  expect(shouldFlyToNetwork(map, 1, true)).toBe(false);
  expect(shouldFlyToNetwork(map, 2, true)).toBe(true);
  expect(shouldFlyToNetwork(map, 1, true)).toBe(true);
});

test("espera la configuración de la red y sin red no vuela", () => {
  const map = newMap();
  expect(shouldFlyToNetwork(map, null, false)).toBe(false);
  expect(shouldFlyToNetwork(map, 1, false)).toBe(false);
  expect(shouldFlyToNetwork(map, 1, true)).toBe(true);
});

test("la configuración que llega tarde no deshace un encuadre", () => {
  const map = newMap();
  expect(shouldFlyToNetwork(map, 1, false)).toBe(false);
  markFramed(map);
  expect(shouldFlyToNetwork(map, 1, true)).toBe(false);
  // When the network changes the previous framing no longer counts
  expect(shouldFlyToNetwork(map, 2, true)).toBe(true);
});

test("un encuadre pedido antes del primer vuelo también se respeta", () => {
  const map = newMap();
  markFramed(map);
  expect(shouldFlyToNetwork(map, 1, true)).toBe(false);
});
