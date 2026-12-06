// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { randomBytes } from "node:crypto";
import { test, expect, type Browser, type Page } from "@playwright/test";

// ─────────────────────────────────────────────────────────────────────────────
// F27b · gestión de usuarios y revocación del aval contra el backend real (sin mocks):
//   el admin crea un usuario → la persona cambia la contraseña inicial al entrar →
//   el admin lo desactiva (no entra) y lo reactiva (entra) → el ingeniero revoca su
//   aval con motivo y la plataforma vuelve a decir "reglas sin aval profesional".
//
// Cuentas LOCALES de prueba (nunca en el repositorio, solo en variables de entorno):
//   E2E_ADMIN_USER / E2E_ADMIN_PASSWORD  rol admin
//   E2E_ING_USER / E2E_ING_PASSWORD      rol ingeniero con perfil profesional validado
//                                        (lo deja así firma.spec.ts, que corre antes)
// El usuario creado y sus contraseñas son ficticios y aleatorios en cada corrida.
// ─────────────────────────────────────────────────────────────────────────────

const API = process.env.E2E_API_URL ?? "http://localhost:8000";
const ADMIN = { usuario: process.env.E2E_ADMIN_USER ?? "", clave: process.env.E2E_ADMIN_PASSWORD ?? "" };
const ING = { usuario: process.env.E2E_ING_USER ?? "", clave: process.env.E2E_ING_PASSWORD ?? "" };

test.beforeAll(() => {
  if (!ING.usuario || !ING.clave || !ADMIN.usuario || !ADMIN.clave)
    throw new Error("Defina E2E_ADMIN_USER, E2E_ADMIN_PASSWORD, E2E_ING_USER y E2E_ING_PASSWORD (cuentas locales de prueba).");
});

const aleatoria = () => `Fict-${randomBytes(12).toString("base64url")}`;

async function abrirLogin(browser: Browser, destino: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await page.goto(destino);
  await page.waitForURL(/\/login/);
  return page;
}

async function ingresar(page: Page, usuario: string, clave: string) {
  await page.fill("#login-usuario", usuario);
  await page.fill("#login-contrasena", clave);
  await page.click('button[type="submit"]');
}

async function entrar(browser: Browser, cuenta: { usuario: string; clave: string }, destino: string): Promise<Page> {
  const page = await abrirLogin(browser, destino);
  await ingresar(page, cuenta.usuario, cuenta.clave);
  await page.waitForURL(new RegExp(destino.replace("/", "\\/")));
  return page;
}

test("F27b · el admin crea un usuario, la persona cambia la contraseña inicial, el admin lo desactiva y lo reactiva", async ({ browser }) => {
  test.setTimeout(120_000);
  const nuevo = { usuario: `e2e_${Date.now().toString(36)}`, clave: aleatoria() };

  // 1. El admin crea el usuario desde /usuarios (sin SQL).
  const adm = await entrar(browser, ADMIN, "/usuarios");
  const form = adm.getByTestId("crear-usuario");
  await expect(form).toBeVisible();
  await adm.fill("#nu-usuario", nuevo.usuario);
  await adm.fill("#nu-correo", `${nuevo.usuario}@prueba.invalid`);
  await adm.fill("#nu-nombre", "Persona Ficticia E2E");
  await adm.selectOption("#nu-rol", "operador");
  await adm.fill("#nu-clave", nuevo.clave);
  await form.getByRole("button", { name: "Crear usuario" }).click();
  const fila = adm.getByTestId(`usuario-${nuevo.usuario}`);
  await expect(fila.getByTestId("estado-usuario")).toContainText("debe cambiar la contraseña inicial");

  // 2. La persona entra y la plataforma le pide cambiar la contraseña inicial.
  const persona = await abrirLogin(browser, "/overview");
  await ingresar(persona, nuevo.usuario, nuevo.clave);
  await expect(persona.getByTestId("cambio-password-inicial")).toBeVisible();
  const propia = aleatoria();
  await persona.fill("#cpi-actual", nuevo.clave);
  await persona.fill("#cpi-nueva", propia);
  await persona.fill("#cpi-repetida", propia);
  await persona.getByRole("button", { name: "Cambiar contraseña y continuar" }).click();
  await expect(persona.getByTestId("cambio-password-inicial")).toBeHidden();
  const me = await (await persona.request.get(`${API}/api/v1/auth/me`)).json();
  expect(me.debe_cambiar_password).toBe(false);

  // 3. El admin lo desactiva: su sesión se cierra y no puede volver a entrar.
  await adm.reload();
  await fila.getByRole("button", { name: "Desactivar usuario" }).click();
  await expect(fila.getByTestId("estado-usuario")).toContainText("Desactivado");
  expect((await persona.request.get(`${API}/api/v1/auth/me`)).status()).toBe(401);
  const otra = await abrirLogin(browser, "/overview");
  await ingresar(otra, nuevo.usuario, propia);
  await expect(otra.getByRole("alert")).toBeVisible();
  await expect(otra).toHaveURL(/\/login/);

  // 4. Lo reactiva: vuelve a entrar con su contraseña.
  await fila.getByRole("button", { name: "Reactivar usuario" }).click();
  await expect(fila.getByTestId("estado-usuario")).toContainText("Activo");
  const deNuevo = await entrar(browser, { usuario: nuevo.usuario, clave: propia }, "/overview");
  expect((await deNuevo.request.get(`${API}/api/v1/auth/me`)).ok()).toBeTruthy();
});

test("F27b · el ingeniero revoca su aval con motivo y las reglas vuelven a quedar sin aval", async ({ browser }) => {
  test.setTimeout(120_000);
  const ing = await entrar(browser, ING, "/firma");
  const perfil = (await (await ing.request.get(`${API}/api/v1/perfil-profesional`)).json()).perfil;
  test.skip(!perfil?.puede_firmar, "El ingeniero de prueba necesita un perfil validado y vigente (firma.spec.ts lo deja así).");

  // Aval de la versión vigente (si este ingeniero aún no la avaló).
  let estado = await (await ing.request.get(`${API}/api/v1/firmas/reglas/aval`)).json();
  if (!estado.historial.some((h: { reglas_version: string; avala?: boolean; ingeniero_id?: number }) =>
    h.reglas_version === estado.reglas_version && h.avala && h.ingeniero_id === perfil.usuario_id)) {
    const r = await ing.request.post(`${API}/api/v1/firmas/reglas/aval`, {
      data: { reglas_version: estado.reglas_version, password: ING.clave, acepta_declaracion: true },
    });
    expect(r.status(), await r.text()).toBe(200);
    estado = await r.json();
  }
  const aval = estado.historial.find((h: { reglas_version: string; avala?: boolean; ingeniero_id?: number }) =>
    h.reglas_version === estado.reglas_version && h.avala && h.ingeniero_id === perfil.usuario_id);
  expect(aval).toBeTruthy();

  await ing.reload();
  const item = ing.getByTestId(`aval-${aval.id}`);
  await expect(item).toContainText("vigente");
  await item.getByLabel("Motivo de la revocación del aval").fill("Prueba E2E: revisión ficticia de una regla");
  await item.getByRole("button", { name: "Revocar aval" }).click();
  await expect(item).toContainText("revocado: Prueba E2E: revisión ficticia de una regla");
  const despues = await (await ing.request.get(`${API}/api/v1/firmas/reglas/aval`)).json();
  if (!despues.historial.some((h: { reglas_version: string; avala?: boolean }) => h.reglas_version === despues.reglas_version && h.avala))
    await expect(ing.getByTestId("estado-aval-reglas")).toContainText("Reglas sin aval profesional");
});
