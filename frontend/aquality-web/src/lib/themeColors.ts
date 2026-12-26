// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useState } from "react";

/**
 * Colores del tema activo para librerías que dibujan en canvas (ECharts) y no
 * entienden variables CSS. Se leen de los tokens de `globals.css`, así que
 * siguen al tema claro u oscuro sin valores hex en los componentes (F24b).
 */
export type ThemeColors = {
  fg: string;
  fgMuted: string;
  fgSubtle: string;
  line: string;
  lineStrong: string;
  surfaceBase: string;
  surfaceCard: string;
  surfaceRaised: string;
  dataAlt: string;
  alarm: string;
  warning: string;
  steel: string;
};

const TOKENS: Record<keyof ThemeColors, string> = {
  fg: "--fg",
  fgMuted: "--fg-muted",
  fgSubtle: "--fg-subtle",
  line: "--line",
  lineStrong: "--line-strong",
  surfaceBase: "--surface-base",
  surfaceCard: "--surface-card",
  surfaceRaised: "--surface-raised",
  dataAlt: "--data-alt",
  alarm: "--status-alarm",
  warning: "--status-warning",
  steel: "--steel",
};

// Valores del tema oscuro (por defecto) para el render del servidor.
const DARK: ThemeColors = {
  fg: "#E8EAEC",
  fgMuted: "#A8AFB7",
  fgSubtle: "#868E97",
  line: "#2E3338",
  lineStrong: "#3D434A",
  surfaceBase: "#141618",
  surfaceCard: "#1B1E21",
  surfaceRaised: "#23272B",
  dataAlt: "#C6CBD1",
  alarm: "#FF4D4D",
  warning: "#F2B233",
  steel: "#8FB8DE",
};

export function readThemeColors(): ThemeColors {
  if (typeof window === "undefined") return DARK;
  const style = getComputedStyle(document.documentElement);
  const output = { ...DARK };
  for (const [key, variable] of Object.entries(TOKENS) as [keyof ThemeColors, string][]) {
    const value = style.getPropertyValue(variable).trim();
    if (value) output[key] = value;
  }
  return output;
}

/** Colores del tema, actualizados cuando cambia la clase `light`/`dark` del documento. */
export function useThemeColors(): ThemeColors {
  const [colors, setColors] = useState<ThemeColors>(DARK);
  useEffect(() => {
    const update = () => setColors(readThemeColors());
    update();
    const observer = new MutationObserver(update);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    return () => observer.disconnect();
  }, []);
  return colors;
}
