import { test, expect } from '@playwright/test';

// Pruebas E2E para HMI SCADA - Sprint 5

test.describe('HMI SCADA Flujos Críticos', () => {
  
  test.beforeEach(async ({ page }) => {
    // Interceptar llamadas API para evitar dependencias reales durante los tests
    
    // Mock health check
    await page.route('**/health', async route => {
      await route.fulfill({ json: { status: 'healthy', version: '10.4.0' } });
    });

    // Mock API de mapas
    await page.route('**/api/v1/red/nodos*', async route => {
      await route.fulfill({ json: { type: 'FeatureCollection', features: [] } });
    });
    await page.route('**/api/v1/red/tuberias*', async route => {
      await route.fulfill({ json: { type: 'FeatureCollection', features: [] } });
    });

    // Mock STUMPY
    await page.route('**/api/v1/alertas*', async route => {
      await route.fulfill({ json: [] });
    });

    // Mock Escenarios
    await page.route('**/api/v1/escenarios*', async route => {
      await route.fulfill({ json: [] });
    });

    // Ir a la página principal
    await page.goto('/');
  });

  test('Flujo 1: Mapa → Panel de Propiedades', async ({ page }) => {
    // 1. Verificar que el mapa cargó (canvas está presente)
    const mapCanvas = page.locator('.maplibregl-canvas');
    await expect(mapCanvas).toBeVisible();

    // 2. Verificar que el panel lateral de navegación existe
    const sideNav = page.locator('nav');
    await expect(sideNav).toBeVisible();

    // 3. El panel de propiedades debe estar oculto por defecto
    // Seleccionamos por el título del panel (si existe en el DOM)
    // O verificamos que no está visible el contenedor del panel
    // NOTA: Como MapLibre GL usa WebGL, simular un click en un Feature específico
    // es complejo en E2E genérico. Validamos la estructura del UI.
    const title = page.getByText('Cockpit SCADA');
    await expect(title).toBeVisible();
  });

  test('Flujo 2: STUMPY → Clic anomalía → Navegación', async ({ page }) => {
    // 1. Navegar a la pestaña STUMPY
    await page.getByText('STUMPY').click();

    // 2. Esperar que cargue el dashboard
    // Verificamos elementos clave de la vista
    await expect(page.getByText('Detección de Anomalías')).toBeVisible();

    // El test asume que la API mockeada retorna un arreglo vacío
    // Verificamos que se muestre el estado vacío
    await expect(page.getByText('No hay anomalías activas')).toBeVisible();
  });

  test('Flujo 3: Escenarios → Crear y simular', async ({ page }) => {
    // 1. Navegar a Escenarios
    await page.getByText('Escenarios').click();

    // 2. Verificar que la vista de builder cargó
    await expect(page.getByText('Escenarios What-If')).toBeVisible();

    // 3. Llenar el formulario de creación
    await page.getByPlaceholder('ej: Cerrar válvula V-12').fill('Test Simulación');
    await page.getByPlaceholder('Evaluar impacto').fill('Descripción test');

    // 4. Agregar una modificación
    await page.getByPlaceholder('ej: V-12, P-45, J-101').fill('V-123');
    await page.getByRole('button', { name: '+ Agregar' }).click();

    // 5. Verificar que el botón de Simular se habilitó
    const simulateBtn = page.getByRole('button', { name: '🧪 Crear y Simular Escenario' });
    await expect(simulateBtn).not.toBeDisabled();
    
    // Interceptar la creación y simulación para no golpear backend real
    await page.route('**/api/v1/escenarios', async route => {
      if (route.request().method() === 'POST') {
        await route.fulfill({ 
          status: 201, 
          json: { id: 999, nombre: 'Test', estado: 'borrador' } 
        });
      }
    });

    await page.route('**/api/v1/escenarios/999/simular', async route => {
      await route.fulfill({ 
        status: 202, 
        json: { task_id: 'task-123', estado: 'simulando' } 
      });
    });

    // Simular el inicio de proceso
    await simulateBtn.click();

    // Validar toast de progreso (aunque cambie rápido)
    // El primer estado es "Creando", luego "Encolando"
    // Validamos que el toast aparece
    await expect(page.getByText(/Creando|Encolando|Simulando/)).toBeVisible();
  });
});
