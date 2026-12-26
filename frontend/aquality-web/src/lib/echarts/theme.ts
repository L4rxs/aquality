// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { registerTheme } from "echarts/core";

/** Name of the chart theme; it is passed as `theme` to each ECharts chart. */
export const CHART_THEME = "aquality";

/** Font family of the interface, so the charts (canvas) use the same typeface. */
function chartFontFamily(): string {
  if (typeof document === "undefined") return "sans-serif";
  const family = getComputedStyle(document.documentElement).getPropertyValue("--font-atkinson").trim();
  return family ? `${family}, sans-serif` : "sans-serif";
}

let registered = false;

// The theme sets the typeface and some readable minimums. The colours of each series are still
// defined in each chart; moving them to tokens is the pending step for the light theme.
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
