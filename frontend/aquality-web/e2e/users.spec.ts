// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { test, expect, type Browser, type Page } from "@playwright/test";
import { API, random, engineerWithValidatedProfile, runSuffix } from "./support/engineer";
import { fillLogin } from "./support/login";

// ─────────────────────────────────────────────────────────────────────────────
// F27b · user management and revocation of the endorsement against the real backend (without
// mocks):
//   the admin creates a user → the person changes the initial password on entry → the admin
//   deactivates them (they cannot log in) and reactivates them (they can) → the engineer revokes
//   their endorsement with a reason and the platform says "reglas sin aval profesional" again.
//
// LOCAL test accounts (never in the repository, only in environment variables):
//   E2E_ADMIN_USER / E2E_ADMIN_PASSWORD  admin role
// Repeatable over the same database (F24b): the endorsement is given and revoked by a fictitious
// engineer created in each run (e2e/support/engineer.ts), so it depends neither on
// signature.spec.ts nor on deleting a revocation (which is immutable). The users created and their
// passwords are fictitious and random in each run.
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
  const account = { user: `e2e_${runSuffix()}`, key: random() };

  // 1. The admin creates the user from /users (without SQL).
  const adm = await enter(browser, ADMIN, "/users");
  const form = adm.getByTestId("crear-usuario");
  await expect(form).toBeVisible();
  await adm.fill("#nu-usuario", account.user);
  await adm.fill("#nu-correo", `${account.user}@prueba.invalid`);
  await adm.fill("#nu-nombre", "Persona Ficticia E2E");
  await adm.selectOption("#nu-rol", "operador");
  await adm.fill("#nu-clave", account.key);
  await form.getByRole("button", { name: "Crear usuario" }).click();
  const row = adm.getByTestId(`usuario-${account.user}`);
  await expect(row.getByTestId("estado-usuario")).toContainText("debe cambiar la contraseña inicial");

  // 2. The person logs in and the platform asks them to change the initial password.
  const person = await openLogin(browser, "/overview");
  await login(person, account.user, account.key);
  await expect(person.getByTestId("cambio-password-inicial")).toBeVisible();
  const own = random();
  await person.fill("#cpi-actual", account.key);
  await person.fill("#cpi-nueva", own);
  await person.fill("#cpi-repetida", own);
  await person.getByRole("button", { name: "Cambiar contraseña y continuar" }).click();
  await expect(person.getByTestId("cambio-password-inicial")).toBeHidden();
  const me = await (await person.request.get(`${API}/api/v1/auth/me`)).json();
  expect(me.must_change_password).toBe(false);

  // 3. The admin deactivates them: their session is closed and they cannot log in again.
  await adm.reload();
  // F24c: it asks for confirmation (it closes their sessions)
  adm.once("dialog", (d) => void d.accept());
  await row.getByRole("button", { name: "Desactivar usuario" }).click();
  await expect(row.getByTestId("estado-usuario")).toContainText("Desactivado");
  expect((await person.request.get(`${API}/api/v1/auth/me`)).status()).toBe(401);
  const other = await openLogin(browser, "/overview");
  await login(other, account.user, own);
  await expect(other.getByRole("alert")).toBeVisible();
  await expect(other).toHaveURL(/\/login/);

  // 4. Reactivated: they log in again with their password.
  await row.getByRole("button", { name: "Reactivar usuario" }).click();
  await expect(row.getByTestId("estado-usuario")).toContainText("Activo");
  const again = await enter(browser, { user: account.user, key: own }, "/overview");
  expect((await again.request.get(`${API}/api/v1/auth/me`)).ok()).toBeTruthy();
});

test("F27b · el ingeniero revoca su aval con motivo y las reglas vuelven a quedar sin aval", async ({ browser }) => {
  test.setTimeout(120_000);
  // Fictitious engineer of this run, with a validated profile: they never endorsed this version.
  const ING = await engineerWithValidatedProfile(ADMIN);
  const ing = await enter(browser, ING, "/signatures");
  const profile = (await (await ing.request.get(`${API}/api/v1/professional-profile`)).json()).profile;
  expect(profile?.can_sign).toBe(true);

  // Endorsement of the current version of the rules.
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
  await item.getByLabel(/Contraseña \(reautenticación/).fill(ING.key);
  await item.getByRole("button", { name: "Revocar aval" }).click();
  await expect(item).toContainText("revocado: Prueba E2E: revisión ficticia de una regla");
  const after = await (await ing.request.get(`${API}/api/v1/signatures/rules/endorsement`)).json();
  if (!after.history.some((h: { rules_version: string; endorses?: boolean }) => h.rules_version === after.rules_version && h.endorses))
    await expect(ing.getByTestId("estado-aval-reglas")).toContainText("Reglas sin aval profesional");
});

test("E0c · el admin crea una clave para otro sistema, la clave envía telemetría y, al revocarla, deja de servir", async ({ browser, playwright }) => {
  test.setTimeout(120_000);
  const name = `Sistema ficticio ${runSuffix()}`;
  const adm = await enter(browser, ADMIN, "/users");
  const section = adm.getByTestId("cuentas-servicio");
  await section.getByLabel("Sistema que va a usar la clave").fill(name);
  await section.getByLabel(/Contraseña/).fill(ADMIN.key);
  await section.getByRole("button", { name: "Crear clave" }).click();

  // Shown once: after closing the notice, and after reloading, it is nowhere on the page.
  const key = await section.getByLabel("Clave", { exact: true }).inputValue();
  expect(key).toMatch(/^aqs_[\w-]{43}$/);
  await expect(section.getByText("No se volverá a mostrar")).toBeVisible();
  await section.getByRole("button", { name: "Ya la guardé" }).click();
  await expect(section.getByLabel("Clave", { exact: true })).toHaveCount(0);
  await adm.reload();
  const row = section.getByRole("listitem").filter({ hasText: name });
  await expect(row).toContainText("Vigente hasta el");
  expect(await adm.content()).not.toContain(key);

  // Without cookies: it can only send telemetry. An empty batch is refused (422), not the key.
  const other = await playwright.request.newContext({ extraHTTPHeaders: { Authorization: `Bearer ${key}` } });
  const send = async () => (await other.post(`${API}/api/v1/telemetry/ingestion`, { data: {} })).status();
  expect(await send()).toBe(422);
  expect((await other.get(`${API}/api/v1/networks`)).status()).toBe(401);

  await row.getByRole("button", { name: `Revocar la clave de ${name}` }).click();
  await row.getByLabel(/Motivo/).fill("Prueba E2E: equipo ficticio retirado");
  await row.getByLabel(/Contraseña/).fill(ADMIN.key);
  await row.getByRole("button", { name: "Revocar definitivamente" }).click();
  await expect(row).toContainText("Prueba E2E: equipo ficticio retirado");
  await expect(row.getByRole("button")).toHaveCount(0);
  expect(await send()).toBe(401);
  await other.dispose();
});
