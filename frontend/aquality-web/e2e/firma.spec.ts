// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import path from "node:path";
import zlib from "node:zlib";
import { test, expect, type Browser, type Page } from "@playwright/test";

// ─────────────────────────────────────────────────────────────────────────────
// F27 · flujo completo de firma contra el backend real (sin mocks):
//   perfil profesional → validación del admin → firma con reautenticación →
//   PDF firmado con QR verificable → intento de modificar rechazado → anular y reemplazar.
//
// Cuentas LOCALES de prueba (nunca en el repositorio, solo en variables de entorno):
//   E2E_ING_USER / E2E_ING_PASSWORD      rol ingeniero (firma)
//   E2E_ADMIN_USER / E2E_ADMIN_PASSWORD  rol admin (valida el perfil; no puede ser la misma persona)
// Requiere el worker Celery de la cola auditoria (el dictamen nace "pendiente de firma").
// Todos los datos del perfil son claramente ficticios.
// ─────────────────────────────────────────────────────────────────────────────

const API = process.env.E2E_API_URL ?? "http://localhost:8000";
const ING = { usuario: process.env.E2E_ING_USER ?? "", clave: process.env.E2E_ING_PASSWORD ?? "" };
const ADMIN = { usuario: process.env.E2E_ADMIN_USER ?? "", clave: process.env.E2E_ADMIN_PASSWORD ?? "" };

test.beforeAll(() => {
  if (!ING.usuario || !ING.clave || !ADMIN.usuario || !ADMIN.clave)
    throw new Error("Defina E2E_ING_USER, E2E_ING_PASSWORD, E2E_ADMIN_USER y E2E_ADMIN_PASSWORD (cuentas locales de prueba).");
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

/** PNG válido de 2×2 px (firma escaneada ficticia). */
function pngFicticio(): Buffer {
  const crc = (b: Buffer) => {
    let c = ~0;
    for (const x of b) { c ^= x; for (let k = 0; k < 8; k++) c = (c >>> 1) ^ (0xedb88320 & -(c & 1)); }
    return ~c >>> 0;
  };
  const bloque = (tipo: string, datos: Buffer) => {
    const t = Buffer.concat([Buffer.from(tipo), datos]);
    const len = Buffer.alloc(4); len.writeUInt32BE(datos.length);
    const c = Buffer.alloc(4); c.writeUInt32BE(crc(t));
    return Buffer.concat([len, t, c]);
  };
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(2, 0); ihdr.writeUInt32BE(2, 4); ihdr[8] = 8; ihdr[9] = 0;
  const filas = Buffer.from([0, 0, 255, 0, 255, 0]);
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    bloque("IHDR", ihdr), bloque("IDAT", zlib.deflateSync(filas)), bloque("IEND", Buffer.alloc(0)),
  ]);
}

const fecha = (dias: number) => new Date(Date.now() + dias * 86_400_000).toISOString().slice(0, 10);

test("F27 · perfil → validación del admin → firma con reautenticación → PDF con QR → modificación rechazada → anular y reemplazar", async ({ browser }) => {
  test.setTimeout(240_000);

  // 1. El ingeniero registra su perfil profesional (datos ficticios).
  const ing = await entrar(browser, ING, "/firma");
  const perfil = ing.getByTestId("perfil-profesional");
  await expect(perfil).toBeVisible();
  await ing.fill("#pp-nombre", "Ingeniera Ficticia E2E");
  await ing.fill("#pp-profesion", "Ingeniera civil (dato de prueba)");
  await ing.fill("#pp-matricula", "PRUEBA-E2E-FICT");
  await ing.fill("#pp-matricula-exp", fecha(-3650));
  await ing.fill("#pp-cert-exp", fecha(-5));
  await ing.fill("#pp-cert-vence", fecha(180));
  await ing.setInputFiles("#pp-certificado", { name: "certificado_ficticio.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4\n% certificado FICTICIO\n%%EOF\n") });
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
  expect(ver.firmante).toMatchObject({ nombre: "Ingeniera Ficticia E2E", matricula: "PRUEBA-E2E-FICT" });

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
