// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Ancho del panel de `/visitas` (paso 0 de F9). Antes eran 1020 px fijos: en un
 * portátil de 1366 px el mapa quedaba en ~340 px. Ahora el panel ocupa como
 * máximo la mitad de la ventana (880 px a 1920 px), así el mapa con los puntos
 * numerados siempre tiene al menos la otra mitad.
 */
export const ANCHO_PANEL_VISITAS = "min(880px, 50vw)";
