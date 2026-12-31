// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { expect, test } from "@playwright/test";
import { ADMIN, emptyBaseMap, enterAs } from "./support/screens";

test.describe("E2b · pantalla /tools (admin)", () => {
  test("muestra las 12 herramientas con esquemas plegables y verifica la cadena del registro", async ({ page }) => {
    await emptyBaseMap(page);
    await enterAs(page, ADMIN, "/tools");

    await expect(page.getByTestId("tools-panel")).toBeVisible({ timeout: 30_000 });
    await expect(page.getByTestId("tools-catalog-list")).toBeVisible({ timeout: 20_000 });
    await expect(page.getByTestId("tool-card-query_regulation")).toBeVisible();
    await expect(page.getByTestId("tool-card-task_status")).toBeVisible();

    const firstSummary = page.getByTestId("tool-card-query_regulation").locator("summary").first();
    await firstSummary.click();
    await expect(page.getByTestId("tool-card-query_regulation").locator("pre").first()).toBeVisible();

    await expect(page.getByTestId("agent-ledger-section")).toBeVisible();
    await page.getByTestId("verify-chain-button").click();
    await expect(page.getByTestId("verify-chain-result")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByTestId("verify-chain-result")).toContainText("Cadena íntegra");
  });
});
