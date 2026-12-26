// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import path from "node:path";
import { test, expect, type Browser, type Page } from "@playwright/test";
import { API, fakeCertificate, createFakeEngineer, date, fakePng } from "./support/engineer";
import { fillLogin } from "./support/login";

// ─────────────────────────────────────────────────────────────────────────────
// F27 · full signature flow against the real backend (without mocks):
//   professional profile → admin validation → signature with reauthentication → signed PDF with a
//   verifiable QR → attempt to modify rejected → void and replace.
//
// Repeatable over the same database (F24b): each run creates its own fictitious engineer with a
// unique licence (e2e/support/engineer.ts); what was signed and voided stays as immutable history
// of that engineer, without cleaning anything.
// LOCAL test account (never in the repository, only in environment variables):
//   E2E_ADMIN_USER / E2E_ADMIN_PASSWORD  admin role (creates the engineer and validates the
//   profile)
// It requires the Celery worker of the audit queue (the opinion is born "pendiente de firma"). All
// the data of the profile is clearly fictitious.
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

  // 1. A fictitious engineer of this run registers their professional profile.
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

  // 2. The admin validates the profile (another person: nobody validates their own profile).
  const adm = await enter(browser, ADMIN, "/signatures");
  const row = adm.getByTestId(`perfil-${profileId}`);
  await expect(row).toBeVisible();
  await row.getByRole("button", { name: "Validar perfil" }).click();
  await expect(row).toContainText(/validado/i);

  // 3. An audit opinion is born "pendiente de firma".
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

  // 4. Signature with statement and reauthentication (first, a wrong password: it does not sign).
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

  // 5. Signed PDF: intact, and its QR points to the public verification with name and licence.
  const pdf = await ing.request.get(`${API}/api/v1/signatures/${docId}/pdf`);
  expect(pdf.ok()).toBeTruthy();
  expect((await pdf.body()).subarray(0, 5).toString()).toBe("%PDF-");
  const det = await (await ing.request.get(`${API}/api/v1/signatures/${docId}`)).json();
  expect(pdf.headers()["x-content-sha256"]).toBe(det.signed_pdf_sha256);
  const view = await (await ing.request.get(`${API}/api/v1/audits/verify/${fingerprint}`)).json();
  // The address printed in the QR codes keeps its path and its keys (E0i4), and says the same
  const printed = await (await ing.request.get(`${API}/api/v1/auditoria/verificar/${fingerprint}`)).json();
  expect(printed).toMatchObject({
    valido: view.is_valid,
    estado: view.status,
    huella_firma: view.signature_hash,
    pdf_sha256: view.pdf_sha256,
    firmante: { nombre: view.signer.name, matricula: view.signer.license_number },
  });
  expect(view.is_valid).toBe(true);
  expect(view.signer).toMatchObject({ name: ING.name, license_number: ING.license_number });

  // 6. A signed document is immutable.
  const mod = await ing.request.patch(`${API}/api/v1/signatures/${docId}`, { data: { title: "Título cambiado tras firmar" } });
  expect(mod.status()).toBe(409);

  // 7. Void with a reason and replace: the replacement is born pending signature.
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
