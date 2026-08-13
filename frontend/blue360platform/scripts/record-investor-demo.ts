import { chromium } from '@playwright/test';
import path from 'path';
import fs from 'fs';

(async () => {
  console.log('Iniciando grabación del demo para inversores...');
  
  // Asegurar que exista la carpeta videos
  const videosDir = path.resolve(__dirname, '../videos');
  if (!fs.existsSync(videosDir)) {
    fs.mkdirSync(videosDir, { recursive: true });
  }

  const browser = await chromium.launch({
    headless: true // Corre en background
  });

  // Configurar el contexto para grabar video
  const context = await browser.newContext({
    viewport: { width: 1920, height: 1080 },
    recordVideo: {
      dir: videosDir,
      size: { width: 1920, height: 1080 }
    }
  });

  const page = await context.newPage();
  
  // Helpers
  const pause = async (ms = 4000) => await page.waitForTimeout(ms);
  
  try {
    // 1. Login
    console.log('Navegando a Login...');
    await page.goto('http://localhost:3002/login', { waitUntil: 'domcontentloaded', timeout: 90000 });
    await pause(3000); // Mostrar formulario
    
    console.log('Simulando click en Login...');
    await page.click('button[type="submit"]');
    
    // Esperar a que cargue el Overview (Hub)
    await pause(4000); // Esperar el redirect
    console.log('En el Hub (Overview)...');
    
    // 2. Hub / Overview
    await pause(5000); // Dar tiempo a que el inversor vea las alertas y KPIs
    
    // Función para navegar usando el sidebar y darle realismo
    const navigateTo = async (href: string, logName: string) => {
      console.log(`Navegando a ${logName}...`);
      try {
        await page.click(`a[href="${href}"]`);
        await pause(4500); // Pausa estándar de lectura por vista
      } catch (e) {
        console.log(`Fallback goto para ${logName}...`);
        await page.goto(`http://localhost:3002${href}`, { waitUntil: 'domcontentloaded', timeout: 90000 });
        await pause(4500);
      }
    };

    // 3. Mapa
    await navigateTo('/mapa', 'Mapa');
    
    // 4. Telecontrol
    await navigateTo('/telecontrol', 'Telecontrol');
    
    // 5. Balance
    await navigateTo('/balance', 'Balance');
    
    // 6. Calidad
    await navigateTo('/calidad', 'Calidad');
    
    // 7. Escenarios
    await navigateTo('/escenarios', 'Escenarios');
    
    // 8. Modelos Predictivos
    await navigateTo('/stumpy', 'Stumpy (Anomalías)');
    await navigateTo('/nhits', 'NHits (Demanda)');
    await navigateTo('/watermain', 'Watermain (Roturas)');
    
    // 9. Reportes
    await navigateTo('/reportes', 'Reportes');
    
    console.log('Recorrido finalizado exitosamente.');

  } catch (error) {
    console.error('Error durante la navegación:', error);
  } finally {
    // Cerrar contexto guarda el video
    await context.close();
    await browser.close();
    
    // Renombrar el archivo generado
    const files = fs.readdirSync(videosDir);
    const webmFile = files.find(f => f.endsWith('.webm') && f.length > 20); // El generado tiene un hash largo
    if (webmFile) {
      const oldPath = path.join(videosDir, webmFile);
      const newPath = path.join(videosDir, 'investor-demo.webm');
      if (fs.existsSync(newPath)) fs.unlinkSync(newPath); // Eliminar previo si existe
      fs.renameSync(oldPath, newPath);
      console.log(`Video guardado en: ${newPath}`);
    } else {
      console.log('No se pudo encontrar el archivo de video generado.');
    }
  }
})();
