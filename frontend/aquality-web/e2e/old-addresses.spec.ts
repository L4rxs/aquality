// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { test, expect, type Page } from "@playwright/test";
import { enterAt } from "./support/login";
import { emptyBaseMap } from "./support/screens";

// E0i4: the addresses that had a Spanish name until this phase. Printed QR codes, links given to
// field crews and bookmarks cannot be changed, so the old address has to keep working.

const API = process.env.E2E_API_URL ?? "http://localhost:8000";
const USER = process.env.E2E_USER ?? "";
const PASS = process.env.E2E_PASSWORD ?? "";

const PAGES: Record<string, string> = {
  "/accesos": "/access-logs",
  "/anadir-red": "/add-network",
  "/auditoria": "/audits",
  "/balance": "/water-balance",
  "/calibracion": "/calibrations",
  "/calidad": "/quality",
  "/campo": "/field",
  "/escenarios": "/scenarios",
  "/firma": "/signatures",
  "/mapa": "/map",
  "/reportes": "/reports",
  "/telecontrol": "/remote-control",
  "/telemetria": "/telemetry",
  "/usuarios": "/users",
  "/visita": "/visit",
  "/visitas": "/visits",
};

type Plan = { id: number; name: string; points: Array<{ node_id: string }> };

async function post<T>(page: Page, path: string, data: unknown): Promise<T> {
  const res = await page.request.post(`${API}/api/v1${path}`, { data });
  expect(res.ok(), `POST ${path} → ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()) as T;
}

test.beforeAll(() => {
  if (!USER || !PASS) throw new Error("Defina E2E_USER y E2E_PASSWORD (usuario admin/ingeniero real).");
});

test("20a. cada página con dirección vieja lleva a la nueva y conserva los parámetros", async ({ request }) => {
  for (const [old, page] of Object.entries(PAGES)) {
    const res = await request.get(`${old}?red=1&nodo=N%201`, { maxRedirects: 0 });
    expect(res.status(), old).toBe(308);
    expect(res.headers()["location"], old).toBe(`${page}?red=1&nodo=N%201`);
    expect((await request.get(page)).status(), page).toBe(200);
  }
});

test("20b. un enlace /visita#t=… ya entregado abre el plan sin perder el token", async ({ page, browser }) => {
  await emptyBaseMap(page);
  await enterAt(page, USER, PASS, "/visits");
  const networks = (await (await page.request.get(`${API}/api/v1/networks/`)).json()) as Array<{ id: number; code: string }>;
  const network = networks.find((n) => n.code === "cerete") ?? networks[0];
  const nodes = (await (await page.request.get(`${API}/api/v1/network-elements/nodes?network_id=${network.id}`)).json()) as {
    features: Array<{ properties: { id: string; node_type?: string } }>;
  };
  const plan = await post<Plan>(page, "/visits/plans", {
    network_id: network.id,
    name: `E2E dirección vieja ${Date.now()}`,
    visit_date: new Date(Date.now() + 86_400_000).toISOString(),
    nodes: nodes.features.slice(0, 2).map((f) => f.properties.id),
  });
  const link = await post<{ url: string }>(page, `/visits/plans/${plan.id}/links`, { days: 1 });
  const token = new URL(link.url).hash;
  expect(token).toMatch(/^#t=[\w-]{40,}$/);

  const anonymous = await browser.newContext();
  const phone = await anonymous.newPage();
  const sent: string[] = [];
  phone.on("request", (r) => sent.push(r.url()));
  await phone.goto(`/visita${token}`);
  await expect(phone.getByTestId("visita-publica")).toContainText(plan.name);
  expect(new URL(phone.url()).pathname).toBe("/visit");
  // The token only travels in the body of the request: never in an address the server logs
  expect(sent.filter((u) => u.split("#")[0].includes(token.slice(3)))).toEqual([]);
  await anonymous.close();
  await post(page, `/visits/plans/${plan.id}/close`, { confirm_pending: true });
});

test("20c. un marcador viejo de /campo abre la misma red y el mismo nodo", async ({ page }) => {
  await emptyBaseMap(page);
  await enterAt(page, USER, PASS, "/field");
  const networks = (await (await page.request.get(`${API}/api/v1/networks/`)).json()) as Array<{ id: number; name: string }>;
  const network = networks[networks.length - 1];
  const nodes = (await (await page.request.get(`${API}/api/v1/network-elements/nodes?network_id=${network.id}`)).json()) as {
    features: Array<{ properties: { id: string } }>;
  };
  const node = nodes.features[0].properties.id;
  await page.goto(`/campo?red=${network.id}&nodo=${encodeURIComponent(node)}`);
  await expect(page).toHaveURL(/\/field\?red=/);
  await expect(page.getByRole("combobox", { name: "Nodo", exact: true })).toHaveValue(node);
});

test("20d. la dirección impresa en los QR responde sin sesión, como la nueva", async ({ playwright }) => {
  const anonymous = await playwright.request.newContext();
  const fingerprint = "0".repeat(64);
  const printed = await anonymous.get(`${API}/api/v1/auditoria/verificar/${fingerprint}`);
  const current = await anonymous.get(`${API}/api/v1/audits/verify/${fingerprint}`);
  expect(printed.status()).toBe(current.status());
  expect(printed.status()).not.toBe(401);
  await anonymous.dispose();
});
