// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import path from "node:path";
import { test, expect, type Page } from "@playwright/test";
import { enterAt } from "./support/login";
import { emptyBaseMap } from "./support/screens";

// E0i4: a tile attribute with the wrong name leaves the map empty without any error. This test
// loads a small network with a pressure-reducing valve and an isolation valve, and checks that the
// map really draws its nodes, its pipes and its valves, with the attributes the style reads.

const USER = process.env.E2E_USER ?? "";
const PASS = process.env.E2E_PASSWORD ?? "";
const MODEL = path.resolve(__dirname, "fixtures/network_with_valves_9377.inp");

type MapWindow = {
  __aqMap: {
    jumpTo: (o: object) => void;
    getStyle: () => { layers: Array<{ id: string; layout?: { visibility?: string } }> };
    querySourceFeatures: (source: string, o: { sourceLayer: string }) => Array<{ properties: Record<string, unknown> }>;
    queryRenderedFeatures: (o: { layers: string[] }) => Array<{ properties: Record<string, unknown> }>;
  };
};

/** Ids of the features a layer draws on screen now. */
const drawnIds = (page: Page, layer: string) =>
  page.evaluate(
    (l) => [
      ...new Set(
        (window as unknown as MapWindow).__aqMap.queryRenderedFeatures({ layers: [l] }).map((f) => String(f.properties.id))
      ),
    ].sort(),
    layer
  );

test("21. el mapa dibuja los nodos, las tuberías y las válvulas de la red", async ({ page }) => {
  test.setTimeout(180_000);
  const name = `E2E válvulas ${Date.now()}`;
  await emptyBaseMap(page);
  await enterAt(page, USER, PASS, "/add-network");
  await page.getByTestId("archivo-inp").setInputFiles(MODEL);
  await expect(page.getByTestId("informe-previo")).toBeVisible({ timeout: 30_000 });
  await page.fill("#nombreRed", name);
  await page.fill("#poblacion", "1000");
  await page.getByLabel("Red de demostración (no es el modelo del operador)").check();
  await page.getByRole("button", { name: "Confirmar y crear la red" }).click();
  await page.waitForURL(/\/map(?![a-z])/, { timeout: 150_000 });
  await page.waitForFunction(() => {
    const map = (window as unknown as MapWindow).__aqMap;
    return !!map?.getStyle().layers.some((l) => l.id === "valvulas-cierre");
  });
  // The flight to the network may end after the jump, so each attempt puts the camera at the valves again
  const drawn = async (layer: string, zoom = 16) => {
    await page.evaluate((z) =>
      (window as unknown as MapWindow).__aqMap.jumpTo({ center: [-75.79, 8.885], zoom: z, pitch: 0, bearing: 0 }), zoom
    );
    await page.waitForTimeout(1500);
    return drawnIds(page, layer);
  };
  await expect.poll(() => drawn("valvulas-regulacion"), { timeout: 40_000 }).toEqual(["V1"]);
  await expect.poll(() => drawn("nodos-junction-layer")).toEqual(expect.arrayContaining(["J1", "J2", "J3", "J4"]));
  await expect.poll(() => drawn("tuberias-core-layer")).toEqual(expect.arrayContaining(["T1", "T2", "T3"]));

  // Isolation valves only from zoom 17, which the map must be able to reach
  expect(await drawn("valvulas-cierre")).toEqual([]);
  await expect.poll(() => drawn("valvulas-cierre", 17), { timeout: 40_000 }).toEqual(["V2"]);

  const valves = await page.evaluate(() =>
    (window as unknown as MapWindow).__aqMap
      .querySourceFeatures("tuberias", { sourceLayer: "mvt_pipes" })
      .filter((f) => f.properties.type === "valve")
      .map((f) => `${f.properties.id} ${f.properties.valve_type}`)
  );
  expect([...new Set(valves)].sort()).toEqual(["V1 PRV", "V2 TCV"]);
});
