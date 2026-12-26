// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Tokens de movimiento para framer-motion (F24b). Son los mismos valores que
 * `--duration-*` y `--ease-out-expo` de `globals.css` (DESIGN.md, "Motion"):
 * framer-motion no lee variables CSS. Con "reducir movimiento", `MotionProvider`
 * (`reducedMotion="user"`) deja solo los cambios de opacidad.
 */
export const DURACION = { rapida: 0.1, normal: 0.15, lenta: 0.3 } as const;

export const CURVA_SALIDA_EXPO = [0.16, 1, 0.3, 1] as const;

export const MOVIMIENTO = {
  /** Hover y pulsación. */
  rapido: { duration: DURACION.rapida, ease: "easeOut" },
  /** Cambios de color y de estado. */
  normal: { duration: DURACION.normal, ease: CURVA_SALIDA_EXPO },
  /** Entrada de paneles, despliegues y pantallas. */
  panel: { duration: DURACION.lenta, ease: CURVA_SALIDA_EXPO },
} as const;
