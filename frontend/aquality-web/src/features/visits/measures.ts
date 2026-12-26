// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Width of the `/visits` panel (step 0 of F9). It used to be a fixed 1020 px: on a 1366 px laptop
 * the map was left with ~340 px. Now the panel takes at most half of the window (880 px at 1920
 * px), so the map with the numbered points always has at least the other half.
 */
export const VISIT_PANEL_WIDTH = "min(880px, 50vw)";
