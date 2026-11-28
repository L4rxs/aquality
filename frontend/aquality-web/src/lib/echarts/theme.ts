// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { registerTheme } from "echarts/core";

/** Nombre del tema de gráficas; se pasa como `theme` a cada gráfica de ECharts. */
export const CHART_THEME = "aquality";

/** Familia tipográfica de la interfaz, para que las gráficas (canvas) usen la misma letra. */
function chartFontFamily(): string {
  if (typeof document === "undefined") return "sans-serif";
  const family = getComputedStyle(document.documentElement).getPropertyValue("--font-atkinson").trim();
  return family ? `${family}, sans-serif` : "sans-serif";
}

let registered = false;

// El tema fija la letra y unos mínimos legibles. Los colores de cada serie siguen
// definidos en cada gráfica; su migración a tokens es el paso pendiente para el tema claro.
function ensureChartTheme() {
  if (registered || typeof document === "undefined") return;
  registerTheme(CHART_THEME, {
    backgroundColor: "transparent",
    textStyle: { fontFamily: chartFontFamily(), fontSize: 12 },
    title: { textStyle: { fontSize: 14, fontWeight: 700 } },
    legend: { textStyle: { fontSize: 12 } },
    tooltip: { textStyle: { fontSize: 13 } },
  });
  registered = true;
}

ensureChartTheme();
