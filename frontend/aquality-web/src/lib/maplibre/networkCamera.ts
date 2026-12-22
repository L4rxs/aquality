// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import type maplibregl from "maplibre-gl";

/**
 * Who moves the camera. Choosing a network flies to it once; refreshing the network
 * list must not fly again, and it never overrides a framing already requested for that
 * network (a visit plan, a shutdown, an asset). Otherwise the map jumps away from what
 * the user is looking at whenever the list is refetched.
 */
const flights = new WeakMap<maplibregl.Map, { networkId: number | null; flown: boolean }>();
const framed = new WeakSet<maplibregl.Map>();

/** Something specific was framed on this map: the network flight must not undo it. */
export function markFramed(map: maplibregl.Map): void {
  framed.add(map);
}

/** True only when the camera has to fly to `networkId` now. */
export function shouldFlyToNetwork(map: maplibregl.Map, networkId: number | null, hasConfig: boolean): boolean {
  let flight = flights.get(map);
  if (!flight || flight.networkId !== networkId) {
    if (flight) framed.delete(map); // another network: the previous framing no longer applies
    flight = { networkId, flown: false };
    flights.set(map, flight);
  }
  if (networkId === null || !hasConfig || flight.flown || framed.has(map)) return false;
  flight.flown = true;
  return true;
}
