import { test, expect } from "@playwright/test";

// ──────────────────────────────────────────────────────────────────────
// SUITE DE TESTS E2E — GEMELO DIGITAL BLUE360 (R21, R23)
// ──────────────────────────────────────────────────────────────────────

test.describe("Blue360 Platform E2E Critical Flows", () => {

  // Flujo 1: Carga del mapa y cockpit
  test("flujo 1: mapa → nodo → propiedades", async ({ page }) => {
    await page.goto("http://localhost:3002/mapa?test=true");
    
    // Verificar que los componentes de la Shell SCADA y el mapa base GIS sean visibles
    await expect(page.locator(".maplibregl-canvas")).toBeVisible();
    await expect(page.locator('[data-testid="app-sidebar"]')).toBeVisible();
    await expect(page.locator('[data-testid="status-bar"]')).toBeVisible();
    
    // Dar un tiempo de 3 segundos para que MapLibre inicialice y asiente capas
    await page.waitForTimeout(3000);
    
    // Simular un clic geográfico en el canvas del mapa interactivo
    await page.click(".maplibregl-canvas", { position: { x: 400, y: 300 } });
    
    // Verificar que el PropertiesPanel lateral reactivo aparezca con atributos
    await expect(page.locator('[data-testid="properties-panel"]')).toBeVisible();
  });

  // Flujo 2: Navegación STUMPY
  test("flujo 2: STUMPY → clic anomalía → mapa centra", async ({ page }) => {
    await page.goto("http://localhost:3002/stumpy?test=true");
    
    // Verificar que la tabla de anomalías virtualizada sea visible
    await expect(page.locator('[data-testid="anomaly-table"]')).toBeVisible();
    
    // ESPERA DINÁMICA: Esperar a que la consulta asíncrona pueble al menos la primera fila
    const firstAnomalyRow = page.locator('[data-testid="anomaly-row-0"]');
    await firstAnomalyRow.waitFor({ state: "visible", timeout: 20000 });
    
    // Hacer clic en la primera fila de anomalías detectadas
    await firstAnomalyRow.click();
    
    // Esperar el vuelo geográfico flyTo y verificar que se abra el panel lateral
    await page.waitForTimeout(1800);
    await expect(page.locator('[data-testid="properties-panel"]')).toBeVisible();
  });

  // Flujo 3: Crear escenario what-if
  test("flujo 3: crear escenario → simular → resultados", async ({ page }) => {
    await page.goto("http://localhost:3002/escenarios?test=true");
    
    // Seleccionar el tipo de modificación hidráulica en el selector nativo
    await page.selectOption('[data-testid="modification-type"]', "VALVE_STATUS");
    
    // Rellenar el identificador del activo a operar
    await page.fill('[data-testid="element-id"]', "V-08");
    
    // Agregar la modificación al borrador local
    await page.click("button:has-text('Agregar Modificación')");
    
    // Registrar el escenario en borrador inmutable
    await page.click('[data-testid="create-scenario-btn"]');
    
    // Configurar el handler de confirmación nativa ANTES de lanzar la simulación asíncrona (R16)
    page.on("dialog", async (dialog) => {
      console.log(`[BLUE360] Aceptando diálogo de simulación: "${dialog.message()}"`);
      await dialog.accept();
    });
    
    // Gatillar simulación en Celery
    await page.click('[data-testid="simulate-btn"]');
    
    // Validar el stepper de estados esperando el estatus "completado" del worker Celery (R12)
    await expect(page.locator('[data-testid="scenario-status"]')).toContainText("completado", { timeout: 35000 });
  });

  // Flujo 4: Análisis de cierre
  test("flujo 4: watermain → seleccionar tubería → análisis", async ({ page }) => {
    await page.goto("http://localhost:3002/watermain?test=true");
    
    // Seleccionar tubería de mantenimiento en el selector nativo
    await page.selectOption('[data-testid="shutdown-selector"]', "P-142");
    
    // Validar que el análisis local resuelva las válvulas y nodos de suspensión de servicio
    await expect(page.locator('[data-testid="isolation-valves"]')).toBeVisible();
    await expect(page.locator('[data-testid="affected-nodes"]')).toBeVisible();
  });

  // Flujo 5: Tele-control virtual
  test("flujo 5: telecontrol → seleccionar válvula → simular → confirmar", async ({ page }) => {
    await page.goto("http://localhost:3002/telecontrol?test=true");
    
    // ESPERA DINÁMICA: Esperar a que los dispositivos se carguen en la lista
    const firstDeviceRow = page.locator('[data-testid="device-row-0"]');
    await firstDeviceRow.waitFor({ state: "visible", timeout: 20000 });
    
    // Seleccionar el primer elemento en la bitácora de telemetría de activos
    await firstDeviceRow.click();
    
    // Verificar que el widget ValveControl individual aparezca
    await expect(page.locator('[data-testid="valve-control"]')).toBeVisible();
    
    // Configurar el handler de confirmación nativa ANTES de conmutar la válvula (R16)
    page.on("dialog", async (dialog) => {
      console.log(`[BLUE360] Aceptando diálogo de maniobra telecontrol: "${dialog.message()}"`);
      await dialog.accept();
    });
    
    // Togglear el switch de estado propuesto para gatillar simulación previa automática
    await page.click('[data-testid="valve-toggle"]');
    
    // Verificar que los deltas y resultados de la simulación sean visibles
    await expect(page.locator('[data-testid="simulation-results"]')).toBeVisible();
  });

});
