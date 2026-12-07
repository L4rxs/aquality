// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import path from "node:path";
import { test, expect, type Browser, type Page } from "@playwright/test";
import { API, certificadoFicticio, crearIngenieroFicticio, fecha, pngFicticio } from "./apoyo/ingeniero";

// ─────────────────────────────────────────────────────────────────────────────
// F27 · flujo completo de firma contra el backend real (sin mocks):
//   perfil profesional → validación del admin → firma con reautenticación →
//   PDF firmado con QR verificable → intento de modificar rechazado → anular y reemplazar.
//
// Repetible sobre la misma base (F24b): cada corrida crea su propio ingeniero
// ficticio con matrícula única (e2e/apoyo/ingeniero.ts); lo firmado y lo anulado
// quedan como historia inmutable de ese ingeniero, sin limpiar nada.
// Cuenta LOCAL de prueba (nunca en el repositorio, solo en variables de entorno):
//   E2E_ADMIN_USER / E2E_ADMIN_PASSWORD  rol admin (crea al ingeniero y valida su perfil)
// Requiere el worker Celery de la cola auditoria (el dictamen nace "pendiente de firma").
// Todos los datos del perfil son claramente ficticios.
// ─────────────────────────────────────────────────────────────────────────────

const ADMIN = { usuario: process.env.E2E_ADMIN_USER ?? "", clave: process.env.E2E_ADMIN_PASSWORD ?? "" };

test.beforeAll(() => {
  if (!ADMIN.usuario || !ADMIN.clave)
    throw new Error("Defina E2E_ADMIN_USER y E2E_ADMIN_PASSWORD (cuenta admin local de prueba).");
});

async function entrar(browser: Browser, cuenta: { usuario: string; clave: string }, destino: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await page.goto(destino);
  await page.waitForURL(/\/login/);
  await page.fill("#login-usuario", cuenta.usuario);
  await page.fill("#login-contrasena", cuenta.clave);
  await page.click('button[type="submit"]');
  await page.waitForURL(new RegExp(destino.replace("/", "\\/")));
  return page;
}

test("F27 · perfil → validación del admin → firma con reautenticación → PDF con QR → modificación rechazada → anular y reemplazar", async ({ browser }) => {
  test.setTimeout(240_000);

  // 1. Un ingeniero ficticio de esta corrida registra su perfil profesional.
  const ING = await crearIngenieroFicticio(ADMIN);
  const ing = await entrar(browser, ING, "/firma");
  const perfil = ing.getByTestId("perfil-profesional");
  await expect(perfil).toBeVisible();
  await ing.fill("#pp-nombre", ING.nombre);
  await ing.fill("#pp-profesion", "Ingeniera civil (dato de prueba)");
  await ing.fill("#pp-matricula", ING.matricula);
  await ing.fill("#pp-matricula-exp", fecha(-3650));
  await ing.fill("#pp-cert-exp", fecha(-5));
  await ing.fill("#pp-cert-vence", fecha(180));
  await ing.setInputFiles("#pp-certificado", { name: "certificado_ficticio.pdf", mimeType: "application/pdf", buffer: certificadoFicticio() });
  await ing.setInputFiles("#pp-firma", { name: "firma_ficticia.png", mimeType: "image/png", buffer: pngFicticio() });
  await ing.check("#pp-acepto");
  await ing.getByRole("button", { name: "Guardar perfil profesional" }).click();
  await expect(ing.getByTestId("estado-perfil")).toContainText(/pendiente de validación/i);
  const perfilId = (await (await ing.request.get(`${API}/api/v1/perfil-profesional`)).json()).perfil.id as number;

  // 2. El admin valida el perfil (otra persona: nadie valida su propio perfil).
  const adm = await entrar(browser, ADMIN, "/firma");
  const fila = adm.getByTestId(`perfil-${perfilId}`);
  await expect(fila).toBeVisible();
  await fila.getByRole("button", { name: "Validar perfil" }).click();
  await expect(fila).toContainText(/validado/i);

  // 3. Un dictamen de auditoría nace "pendiente de firma".
  const inp = path.join(__dirname, "..", "..", "..", "epanet", "ejemplos", "proyecto_nuevo_epsg9377.inp");
  const crear = await ing.request.post(`${API}/api/v1/auditoria/proyectos`, {
    multipart: {
      nombre: `E2E firma ${Date.now()}`, tipo: "diseno_nuevo", poblacion_diseno: "2900",
      zona: "urbana", tipo_zona: "residencial_unifamiliar",
      file: { name: "proyecto.inp", mimeType: "text/plain", buffer: (await import("node:fs")).readFileSync(inp) },
    },
  });
  expect(crear.status(), await crear.text()).toBe(201);
  const pid = (await crear.json()).id as number;
  const ej = await ing.request.post(`${API}/api/v1/auditoria/proyectos/${pid}/ejecutar`);
  expect(ej.status()).toBe(202);
  const runId = (await ej.json()).run_id as number;
  let docId = 0;
  await expect.poll(async () => {
    const r = await ing.request.get(`${API}/api/v1/auditoria/proyectos/${pid}/auditorias/${runId}`);
    const d = r.ok() ? await r.json() : null;
    docId = d?.firma?.documento_id ?? 0;
    return d?.firma?.estado ?? "";
  }, { timeout: 150_000, intervals: [2_000] }).toBe("pendiente_firma");

  // 4. Firma con declaración y reautenticación (primero, contraseña errada: no firma).
  await ing.reload();
  const doc = ing.getByTestId(`documento-${docId}`);
  await expect(doc.getByTestId("estado-documento")).toContainText("Pendiente de firma");
  await doc.getByRole("checkbox").check();
  await doc.getByLabel(/Contraseña \(reautenticación/).fill("clave-errada-e2e");
  await doc.getByRole("button", { name: "Firmar documento" }).click();
  await expect(doc.getByRole("alert")).toContainText(/Contraseña incorrecta/);
  await doc.getByLabel(/Contraseña \(reautenticación/).fill(ING.clave);
  await doc.getByRole("button", { name: "Firmar documento" }).click();
  await expect(doc.getByTestId("estado-documento")).toContainText("Firmado");
  const huella = (await doc.getByTestId("huella-firma").textContent())!.trim();
  expect(huella).toMatch(/^[0-9a-f]{64}$/);

  // 5. PDF firmado: íntegro, y su QR apunta a la verificación pública con nombre y matrícula.
  const pdf = await ing.request.get(`${API}/api/v1/firmas/${docId}/pdf`);
  expect(pdf.ok()).toBeTruthy();
  expect((await pdf.body()).subarray(0, 5).toString()).toBe("%PDF-");
  const det = await (await ing.request.get(`${API}/api/v1/firmas/${docId}`)).json();
  expect(pdf.headers()["x-content-sha256"]).toBe(det.pdf_firmado_sha256);
  const ver = await (await ing.request.get(`${API}/api/v1/auditoria/verificar/${huella}`)).json();
  expect(ver.valido).toBe(true);
  expect(ver.firmante).toMatchObject({ nombre: ING.nombre, matricula: ING.matricula });

  // 6. Un documento firmado es inmutable.
  const mod = await ing.request.patch(`${API}/api/v1/firmas/${docId}`, { data: { titulo: "Título cambiado tras firmar" } });
  expect(mod.status()).toBe(409);

  // 7. Anular con motivo y reemplazar: el reemplazo nace pendiente de firma.
  await doc.getByLabel("Motivo de la anulación").fill("Prueba E2E: corrección ficticia del dictamen");
  await doc.getByRole("button", { name: "Anular y reemplazar" }).click();
  await expect(doc.getByTestId("estado-documento")).toContainText("Anulado");
  const anulado = await (await ing.request.get(`${API}/api/v1/firmas/${docId}`)).json();
  const reemplazo = ing.getByTestId(`documento-${anulado.reemplazado_por}`);
  await expect(reemplazo.getByTestId("estado-documento")).toContainText("Pendiente de firma");
  await expect(reemplazo).toContainText(`Reemplaza al documento n.º ${docId}`);
  const verAnulado = await (await ing.request.get(`${API}/api/v1/auditoria/verificar/${huella}`)).json();
  expect(verAnulado.valido).toBe(false);
});
