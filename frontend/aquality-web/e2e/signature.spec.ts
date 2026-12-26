// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import path from "node:path";
import { test, expect, type Browser, type Page } from "@playwright/test";
import { API, fakeCertificate, createFakeEngineer, date, fakePng } from "./support/engineer";
import { fillLogin } from "./support/login";

// ─────────────────────────────────────────────────────────────────────────────
// F27 · flujo completo de firma contra el backend real (sin mocks):
//   perfil profesional → validación del admin → firma con reautenticación →
//   PDF firmado con QR verificable → intento de modificar rechazado → anular y reemplazar.
//
// Repetible sobre la misma base (F24b): cada corrida crea su propio ingeniero
// ficticio con matrícula única (e2e/support/engineer.ts); lo firmado y lo anulado
// quedan como historia inmutable de ese ingeniero, sin limpiar nada.
// Cuenta LOCAL de prueba (nunca en el repositorio, solo en variables de entorno):
//   E2E_ADMIN_USER / E2E_ADMIN_PASSWORD  rol admin (crea al ingeniero y valida su perfil)
// Requiere el worker Celery de la cola auditoria (el dictamen nace "pendiente de firma").
// Todos los datos del perfil son claramente ficticios.
// ─────────────────────────────────────────────────────────────────────────────

const ADMIN = { user: process.env.E2E_ADMIN_USER ?? "", key: process.env.E2E_ADMIN_PASSWORD ?? "" };

test.beforeAll(() => {
  if (!ADMIN.user || !ADMIN.key)
    throw new Error("Defina E2E_ADMIN_USER y E2E_ADMIN_PASSWORD (cuenta admin local de prueba).");
});

async function enter(browser: Browser, account: { user: string; key: string }, destination: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await page.goto(destination);
  await fillLogin(page, account.user, account.key);
  await page.waitForURL(new RegExp(destination.replace("/", "\\/")));
  return page;
}

test("F27 · perfil → validación del admin → firma con reautenticación → PDF con QR → modificación rechazada → anular y reemplazar", async ({ browser }) => {
  test.setTimeout(240_000);

  // 1. Un ingeniero ficticio de esta corrida registra su perfil profesional.
  const ING = await createFakeEngineer(ADMIN);
  const ing = await enter(browser, ING, "/signatures");
  const profile = ing.getByTestId("perfil-profesional");
  await expect(profile).toBeVisible();
  await ing.fill("#pp-nombre", ING.name);
  await ing.fill("#pp-profesion", "Ingeniera civil (dato de prueba)");
  await ing.fill("#pp-matricula", ING.license_number);
  await ing.fill("#pp-matricula-exp", date(-3650));
  await ing.fill("#pp-cert-exp", date(-5));
  await ing.fill("#pp-cert-vence", date(180));
  await ing.setInputFiles("#pp-certificado", { name: "certificado_ficticio.pdf", mimeType: "application/pdf", buffer: fakeCertificate() });
  await ing.setInputFiles("#pp-firma", { name: "firma_ficticia.png", mimeType: "image/png", buffer: fakePng() });
  await ing.check("#pp-acepto");
  await ing.getByRole("button", { name: "Guardar perfil profesional" }).click();
  await expect(ing.getByTestId("estado-perfil")).toContainText(/pendiente de validación/i);
  const profileId = (await (await ing.request.get(`${API}/api/v1/professional-profile`)).json()).profile.id as number;

  // 2. El admin valida el perfil (otra persona: nadie valida su propio perfil).
  const adm = await enter(browser, ADMIN, "/signatures");
  const row = adm.getByTestId(`perfil-${profileId}`);
  await expect(row).toBeVisible();
  await row.getByRole("button", { name: "Validar perfil" }).click();
  await expect(row).toContainText(/validado/i);

  // 3. Un dictamen de auditoría nace "pendiente de firma".
  const inp = path.join(__dirname, "..", "..", "..", "epanet", "ejemplos", "proyecto_nuevo_epsg9377.inp");
  const create = await ing.request.post(`${API}/api/v1/audits/projects`, {
    multipart: {
      name: `E2E firma ${Date.now()}`, type: "diseno_nuevo", design_population: "2900",
      zone: "urbana", zone_type: "residencial_unifamiliar",
      file: { name: "proyecto.inp", mimeType: "text/plain", buffer: (await import("node:fs")).readFileSync(inp) },
    },
  });
  expect(create.status(), await create.text()).toBe(201);
  const pid = (await create.json()).id as number;
  const example = await ing.request.post(`${API}/api/v1/audits/projects/${pid}/execute`);
  expect(example.status()).toBe(202);
  const runId = (await example.json()).run_id as number;
  let docId = 0;
  await expect.poll(async () => {
    const r = await ing.request.get(`${API}/api/v1/audits/projects/${pid}/runs/${runId}`);
    const d = r.ok() ? await r.json() : null;
    docId = d?.signature?.document_id ?? 0;
    return d?.signature?.status ?? "";
  }, { timeout: 150_000, intervals: [2_000] }).toBe("pendiente_firma");

  // 4. Firma con declaración y reautenticación (primero, contraseña errada: no firma).
  await ing.reload();
  const doc = ing.getByTestId(`documento-${docId}`);
  await expect(doc.getByTestId("estado-documento")).toContainText("Pendiente de firma");
  await doc.getByRole("checkbox").check();
  await doc.getByLabel(/Contraseña \(reautenticación/).fill("clave-errada-e2e");
  await doc.getByRole("button", { name: "Firmar documento" }).click();
  await expect(doc.getByRole("alert")).toContainText(/Contraseña incorrecta/);
  await doc.getByLabel(/Contraseña \(reautenticación/).fill(ING.key);
  await doc.getByRole("button", { name: "Firmar documento" }).click();
  await expect(doc.getByTestId("estado-documento")).toContainText("Firmado");
  const fingerprint = (await doc.getByTestId("huella-firma").textContent())!.trim();
  expect(fingerprint).toMatch(/^[0-9a-f]{64}$/);

  // 5. PDF firmado: íntegro, y su QR apunta a la verificación pública con nombre y matrícula.
  const pdf = await ing.request.get(`${API}/api/v1/signatures/${docId}/pdf`);
  expect(pdf.ok()).toBeTruthy();
  expect((await pdf.body()).subarray(0, 5).toString()).toBe("%PDF-");
  const det = await (await ing.request.get(`${API}/api/v1/signatures/${docId}`)).json();
  expect(pdf.headers()["x-content-sha256"]).toBe(det.signed_pdf_sha256);
  const view = await (await ing.request.get(`${API}/api/v1/audits/verify/${fingerprint}`)).json();
  expect(view.is_valid).toBe(true);
  expect(view.signer).toMatchObject({ name: ING.name, license_number: ING.license_number });

  // 6. Un documento firmado es inmutable.
  const mod = await ing.request.patch(`${API}/api/v1/signatures/${docId}`, { data: { title: "Título cambiado tras firmar" } });
  expect(mod.status()).toBe(409);

  // 7. Anular con motivo y reemplazar: el reemplazo nace pendiente de firma.
  await doc.getByLabel("Motivo de la anulación").fill("Prueba E2E: corrección ficticia del dictamen");
  await doc.getByRole("button", { name: "Anular y reemplazar" }).click();
  await expect(doc.getByTestId("estado-documento")).toContainText("Anulado");
  const voided = await (await ing.request.get(`${API}/api/v1/signatures/${docId}`)).json();
  const replacement = ing.getByTestId(`documento-${voided.replaced_by_id}`);
  await expect(replacement.getByTestId("estado-documento")).toContainText("Pendiente de firma");
  await expect(replacement).toContainText(`Reemplaza al documento n.º ${docId}`);
  const viewVoided = await (await ing.request.get(`${API}/api/v1/audits/verify/${fingerprint}`)).json();
  expect(viewVoided.is_valid).toBe(false);
});
