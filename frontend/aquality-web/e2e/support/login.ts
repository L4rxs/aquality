// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { expect, type Page } from "@playwright/test";

// F24c (D-M2-3): un solo ayudante para entrar. Espera la URL de /login y el formulario
// hidratado (`form[data-hydrated="true"]`) antes de escribir, y comprueba que lo escrito
// sigue ahí antes de enviar: en un PC lento, escribir apenas aparecía #login-usuario
// perdía la contraseña con la navegación o la hidratación siguientes.

/** Espera a que /login esté listo para escribir. */
export async function waitLoginForm(page: Page, timeout = 30_000) {
  await page.waitForURL(/\/login/, { timeout });
  await page.locator('form[data-hydrated="true"]').waitFor({ timeout });
}

/** Escribe usuario y contraseña en el login ya abierto y envía. */
export async function fillLogin(page: Page, user: string, key: string) {
  await waitLoginForm(page);
  await page.fill("#login-usuario", user);
  await page.fill("#login-contrasena", key);
  await expect(page.locator("#login-usuario")).toHaveValue(user);
  await expect(page.locator("#login-contrasena")).toHaveValue(key);
  await page.click('button[type="submit"]');
}

/** Abre `destino` sin sesión, entra y espera volver a `destino`. */
export async function enterAt(page: Page, user: string, key: string, destination = "/overview") {
  await page.goto(destination);
  await fillLogin(page, user, key);
  await page.waitForURL(new RegExp(destination.replace("/", "\\/")), { timeout: 60_000 });
}
