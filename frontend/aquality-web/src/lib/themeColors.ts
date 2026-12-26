// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useState } from "react";

/**
 * Colours of the active theme for libraries that draw on canvas (ECharts) and do not understand CSS
 * variables. They are read from the tokens of `globals.css`, so they follow the light or dark theme
 * without hex values in the components (F24b).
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

// Values of the dark theme (the default) for the server render.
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

/** Colours of the theme, updated when the `light`/`dark` class of the document changes. */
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
