// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Tokens de movimiento para framer-motion (F24b). Son los mismos valores que
 * `--duration-*` y `--ease-out-expo` de `globals.css` (DESIGN.md, "Motion"):
 * framer-motion no lee variables CSS. Con "reducir movimiento", `MotionProvider`
 * (`reducedMotion="user"`) deja solo los cambios de opacidad.
 */
export const DURATION = { fast: 0.1, normal: 0.15, slow: 0.3 } as const;

export const EXPO_OUT_CURVE = [0.16, 1, 0.3, 1] as const;

export const MOTION = {
  /** Hover y pulsación. */
  fast: { duration: DURATION.fast, ease: "easeOut" },
  /** Cambios de color y de estado. */
  normal: { duration: DURATION.normal, ease: EXPO_OUT_CURVE },
  /** Entrada de paneles, despliegues y pantallas. */
  panel: { duration: DURATION.slow, ease: EXPO_OUT_CURVE },
} as const;
