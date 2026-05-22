# Guion de Demo: Fase 8C - Dashboards & UX Comercial

## Contexto Comercial (15 minutos)
**Público:** Inversionistas y Gerencia General
**Objetivo:** Demostrar cómo BlueMetrics proporciona un Gemelo Digital en tiempo real y predictivo con una UX premium.

## 1. Intro y Login (2 min)
- **Narrativa:** "Bienvenidos a BlueMetrics. Hoy veremos la vista de Gerencia, diseñada para dar control absoluto sobre la red en tiempo real."
- **Acción:** Mostrar la pantalla de inicio de sesión (simulada) y entrar. Mostrar la fluidez y el diseño limpio de la interfaz.

## 2. Visión Global (KPIs Críticos) (4 min)
- **Narrativa:** "Lo primero que ven los gerentes es el estado de salud de la red sin tener que buscar datos."
- **Acción:** 
  - Mostrar las tarjetas superiores: Presión, Calidad y Alertas.
  - Hover sobre los gráficos interactivos generados por **Recharts**. Mostrar que no hay iframes; es 100% nativo y ultrarrápido.
  - Destacar la métrica de *IANC por Sector*, demostrando cómo identificamos fugas comerciales y técnicas al instante.

## 3. El Gemelo Digital (Mapa en Tiempo Real) (5 min)
- **Narrativa:** "Esta es nuestra joya: el mapa renderizado directamente desde la base de datos usando MapLibre y Vector Tiles de Martin."
- **Acción:**
  - Hacer zoom y pan fluido en la ciudad de Cereté.
  - Destacar que los colores de las tuberías representan el "score de riesgo".
  - Hover sobre una tubería o nodo para ver datos simulados en tiempo real (gracias al hook `useViewportFeatures`).

## 4. Performance y Cierre (4 min)
- **Narrativa:** "Todo esto corre bajo estrictos budgets de rendimiento: carga en menos de 1 segundo, con JavaScript súper optimizado y accesibilidad garantizada."
- **Acción:**
  - Mostrar brevemente el reporte de Lighthouse (>90 en Performance).
  - Hablar del E2E (Playwright) y la cobertura de tests (105 tests pasando), demostrando "Zero Regressions".

---
### Checklist Pre-Demo
- [ ] Backend y frontend corriendo (Docker up).
- [ ] Base de datos con datos de simulación reales.
- [ ] Lighthouse report generado y disponible para revisión.
- [ ] E2E ejecutado previamente.
