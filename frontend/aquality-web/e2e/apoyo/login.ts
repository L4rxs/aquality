// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { expect, type Page } from "@playwright/test";

// F24c (D-M2-3): un solo ayudante para entrar. Espera la URL de /login y el formulario
// hidratado (`form[data-hidratado="true"]`) antes de escribir, y comprueba que lo escrito
// sigue ahí antes de enviar: en un PC lento, escribir apenas aparecía #login-usuario
// perdía la contraseña con la navegación o la hidratación siguientes.

/** Espera a que /login esté listo para escribir. */
export async function esperarFormularioLogin(page: Page, timeout = 30_000) {
  await page.waitForURL(/\/login/, { timeout });
  await page.locator('form[data-hidratado="true"]').waitFor({ timeout });
}

/** Escribe usuario y contraseña en el login ya abierto y envía. */
export async function llenarLogin(page: Page, usuario: string, clave: string) {
  await esperarFormularioLogin(page);
  await page.fill("#login-usuario", usuario);
  await page.fill("#login-contrasena", clave);
  await expect(page.locator("#login-usuario")).toHaveValue(usuario);
  await expect(page.locator("#login-contrasena")).toHaveValue(clave);
  await page.click('button[type="submit"]');
}

/** Abre `destino` sin sesión, entra y espera volver a `destino`. */
export async function entrarEn(page: Page, usuario: string, clave: string, destino = "/overview") {
  await page.goto(destino);
  await llenarLogin(page, usuario, clave);
  await page.waitForURL(new RegExp(destino.replace("/", "\\/")), { timeout: 60_000 });
}
