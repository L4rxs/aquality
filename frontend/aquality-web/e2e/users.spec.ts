// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { test, expect, type Browser, type Page } from "@playwright/test";
import { API, random, engineerWithValidatedProfile, runSuffix } from "./support/engineer";
import { fillLogin } from "./support/login";

// ─────────────────────────────────────────────────────────────────────────────
// F27b · gestión de usuarios y revocación del aval contra el backend real (sin mocks):
//   el admin crea un usuario → la persona cambia la contraseña inicial al entrar →
//   el admin lo desactiva (no entra) y lo reactiva (entra) → el ingeniero revoca su
//   aval con motivo y la plataforma vuelve a decir "reglas sin aval profesional".
//
// Cuentas LOCALES de prueba (nunca en el repositorio, solo en variables de entorno):
//   E2E_ADMIN_USER / E2E_ADMIN_PASSWORD  rol admin
// Repetible sobre la misma base (F24b): el aval lo da y lo revoca un ingeniero ficticio
// creado en cada corrida (e2e/support/engineer.ts), así que no depende de signature.spec.ts
// ni de borrar una revocación (que es inmutable).
// Los usuarios creados y sus contraseñas son ficticios y aleatorios en cada corrida.
// ─────────────────────────────────────────────────────────────────────────────

const ADMIN = { user: process.env.E2E_ADMIN_USER ?? "", key: process.env.E2E_ADMIN_PASSWORD ?? "" };

test.beforeAll(() => {
  if (!ADMIN.user || !ADMIN.key)
    throw new Error("Defina E2E_ADMIN_USER y E2E_ADMIN_PASSWORD (cuenta admin local de prueba).");
});

async function openLogin(browser: Browser, destination: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await page.goto(destination);
  await page.waitForURL(/\/login/);
  return page;
}

async function login(page: Page, user: string, key: string) {
  await fillLogin(page, user, key);
}

async function enter(browser: Browser, account: { user: string; key: string }, destination: string): Promise<Page> {
  const page = await openLogin(browser, destination);
  await login(page, account.user, account.key);
  await page.waitForURL(new RegExp(destination.replace("/", "\\/")));
  return page;
}

test("F27b · el admin crea un usuario, la persona cambia la contraseña inicial, el admin lo desactiva y lo reactiva", async ({ browser }) => {
  test.setTimeout(120_000);
  const newItem = { user: `e2e_${runSuffix()}`, key: random() };

  // 1. El admin crea el usuario desde /users (sin SQL).
  const adm = await enter(browser, ADMIN, "/users");
  const form = adm.getByTestId("crear-usuario");
  await expect(form).toBeVisible();
  await adm.fill("#nu-usuario", newItem.user);
  await adm.fill("#nu-correo", `${newItem.user}@prueba.invalid`);
  await adm.fill("#nu-nombre", "Persona Ficticia E2E");
  await adm.selectOption("#nu-rol", "operador");
  await adm.fill("#nu-clave", newItem.key);
  await form.getByRole("button", { name: "Crear usuario" }).click();
  const row = adm.getByTestId(`usuario-${newItem.user}`);
  await expect(row.getByTestId("estado-usuario")).toContainText("debe cambiar la contraseña inicial");

  // 2. La persona entra y la plataforma le pide cambiar la contraseña inicial.
  const person = await openLogin(browser, "/overview");
  await login(person, newItem.user, newItem.key);
  await expect(person.getByTestId("cambio-password-inicial")).toBeVisible();
  const own = random();
  await person.fill("#cpi-actual", newItem.key);
  await person.fill("#cpi-nueva", own);
  await person.fill("#cpi-repetida", own);
  await person.getByRole("button", { name: "Cambiar contraseña y continuar" }).click();
  await expect(person.getByTestId("cambio-password-inicial")).toBeHidden();
  const me = await (await person.request.get(`${API}/api/v1/auth/me`)).json();
  expect(me.must_change_password).toBe(false);

  // 3. El admin lo desactiva: su sesión se cierra y no puede volver a entrar.
  await adm.reload();
  // F24c: pide confirmación (cierra sus sesiones)
  adm.once("dialog", (d) => void d.accept());
  await row.getByRole("button", { name: "Desactivar usuario" }).click();
  await expect(row.getByTestId("estado-usuario")).toContainText("Desactivado");
  expect((await person.request.get(`${API}/api/v1/auth/me`)).status()).toBe(401);
  const other = await openLogin(browser, "/overview");
  await login(other, newItem.user, own);
  await expect(other.getByRole("alert")).toBeVisible();
  await expect(other).toHaveURL(/\/login/);

  // 4. Lo reactiva: vuelve a entrar con su contraseña.
  await row.getByRole("button", { name: "Reactivar usuario" }).click();
  await expect(row.getByTestId("estado-usuario")).toContainText("Activo");
  const again = await enter(browser, { user: newItem.user, key: own }, "/overview");
  expect((await again.request.get(`${API}/api/v1/auth/me`)).ok()).toBeTruthy();
});

test("F27b · el ingeniero revoca su aval con motivo y las reglas vuelven a quedar sin aval", async ({ browser }) => {
  test.setTimeout(120_000);
  // Ingeniero ficticio de esta corrida, con perfil validado: nunca avaló esta versión.
  const ING = await engineerWithValidatedProfile(ADMIN);
  const ing = await enter(browser, ING, "/signatures");
  const profile = (await (await ing.request.get(`${API}/api/v1/professional-profile`)).json()).profile;
  expect(profile?.can_sign).toBe(true);

  // Aval de la versión vigente de las reglas.
  const isCurrent = await (await ing.request.get(`${API}/api/v1/signatures/rules/endorsement`)).json();
  const r = await ing.request.post(`${API}/api/v1/signatures/rules/endorsement`, {
    data: { rules_version: isCurrent.rules_version, password: ING.key, accepts_statement: true },
  });
  expect(r.status(), await r.text()).toBe(200);
  const status = await r.json();
  const endorsement = status.history.find((h: { rules_version: string; endorses?: boolean; engineer_id?: number }) =>
    h.rules_version === status.rules_version && h.endorses && h.engineer_id === ING.id);
  expect(endorsement).toBeTruthy();

  await ing.reload();
  const item = ing.getByTestId(`aval-${endorsement.id}`);
  await expect(item).toContainText("vigente");
  await item.getByLabel("Motivo de la revocación del aval").fill("Prueba E2E: revisión ficticia de una regla");
  await item.getByRole("button", { name: "Revocar aval" }).click();
  await expect(item).toContainText("revocado: Prueba E2E: revisión ficticia de una regla");
  const after = await (await ing.request.get(`${API}/api/v1/signatures/rules/endorsement`)).json();
  if (!after.history.some((h: { rules_version: string; endorses?: boolean }) => h.rules_version === after.rules_version && h.endorses))
    await expect(ing.getByTestId("estado-aval-reglas")).toContainText("Reglas sin aval profesional");
});
