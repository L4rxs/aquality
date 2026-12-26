// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { expect, type Page } from "@playwright/test";

// F24c (D-M2-3): a single helper to log in. It waits for the /login URL and the hydrated form
// (`form[data-hydrated="true"]`) before typing, and checks that what was typed is still there
// before submitting: on a slow PC, typing as soon as #login-usuario appeared lost the password with
// the next navigation or hydration.

/** Waits for /login to be ready for typing. */
export async function waitLoginForm(page: Page, timeout = 30_000) {
  await page.waitForURL(/\/login/, { timeout });
  await page.locator('form[data-hydrated="true"]').waitFor({ timeout });
}

/** Types username and password in the already open login and submits. */
export async function fillLogin(page: Page, user: string, key: string) {
  await waitLoginForm(page);
  await page.fill("#login-usuario", user);
  await page.fill("#login-contrasena", key);
  await expect(page.locator("#login-usuario")).toHaveValue(user);
  await expect(page.locator("#login-contrasena")).toHaveValue(key);
  await page.click('button[type="submit"]');
}

/** Opens `destination` without a session, logs in and waits to come back to `destination`. */
export async function enterAt(page: Page, user: string, key: string, destination = "/overview") {
  await page.goto(destination);
  await fillLogin(page, user, key);
  await page.waitForURL(new RegExp(destination.replace("/", "\\/")), { timeout: 60_000 });
}
