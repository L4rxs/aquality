// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Motion tokens for framer-motion (F24b). They are the same values as `--duration-*` and
 * `--ease-out-expo` of `globals.css` (DESIGN.md, "Motion"): framer-motion does not read CSS
 * variables. With "reduce motion", `MotionProvider` (`reducedMotion="user"`) leaves only the
 * opacity changes.
 */
export const DURATION = { fast: 0.1, normal: 0.15, slow: 0.3 } as const;

export const EXPO_OUT_CURVE = [0.16, 1, 0.3, 1] as const;

export const MOTION = {
  /** Hover and press. */
  fast: { duration: DURATION.fast, ease: "easeOut" },
  /** Colour and state changes. */
  normal: { duration: DURATION.normal, ease: EXPO_OUT_CURVE },
  /** Entry of panels, unfoldings and screens. */
  panel: { duration: DURATION.slow, ease: EXPO_OUT_CURVE },
} as const;
