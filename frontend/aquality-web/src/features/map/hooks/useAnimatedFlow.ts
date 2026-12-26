// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useEffect } from "react";
import type maplibregl from "maplibre-gl";
import { flowLayers, VELOCITY_CLASSES, DASH_PHASES, flowId, FLOW_OPACITY, type FlowDirection } from "@/lib/maplibre/styles";
import { layersReady, NETWORK_READY_EVENT } from "@/lib/maplibre/layers";

/**
 * F24c (D-M2-12): the flow advances in fixed steps of `FLOW_STEP_MS` (10 per second) and every
 * family changes in the same step. Each class used to change at its own pace (4, 8 and 14 phases/s,
 * out of step) and the whole map was redrawn about 26 times per second, with all its symbols; now
 * 10 at most. The phases per second divide 10.
 */
export const FLOW_STEP_MS = 100;

/** Phases per second of each speed class: the faster the water, the faster the dash. */
export const PHASES_PER_SECOND: Record<number, number> = { 1: 2, 2: 5, 3: 10 };

/** Phase of the dash for an instant (ms), a class and a direction (quantised to `FLOW_STEP_MS`). */
export function phaseIn(ms: number, speedClass: number, direction: FlowDirection): number {
  const n = DASH_PHASES.length;
  const step = Math.floor(ms / FLOW_STEP_MS);
  const i = Math.floor((step * FLOW_STEP_MS * PHASES_PER_SECOND[speedClass]) / 1000) % n;
  return direction === "pos" ? i : (n - i) % n;
}

/**
 * Smoothness watcher (F24a, condition set by the user: animated flow only if it runs at ≥ 60 fps).
 * While animating, it measures the real frames with the map still and the tab visible; if two
 * consecutive 2 s windows fall below `MIN_FPS`, the machine cannot animate and it switches to fixed
 * arrows for the rest of the session.
 */
export const MIN_FPS = 50;
export const FPS_WINDOW_MS = 2000;
export const SLOW_WINDOWS = 2;
const DEGRADED_KEY = "aq-flujo-flechas";

export type FlowStatus = "animado" | "flechas-movimiento-reducido" | "flechas-equipo-lento" | "apagado";

/** Keeps count of the fps windows; `true` when the animation must stop. */
export function createFpsWatcher(
  minimum = MIN_FPS,
  windowMs = FPS_WINDOW_MS,
  slow = SLOW_WINDOWS,
  onMeasure?: (fps: number) => void
) {
  let start = -1;
  let frames = 0;
  let consecutive = 0;
  return {
    /** A frame at the instant `t` (ms). `isValid` = map still and tab visible. */
    frame(t: number, isValid: boolean): boolean {
      if (!isValid) {
        start = -1;
        frames = 0;
        return false;
      }
      if (start < 0) {
        start = t;
        frames = 0;
        return false;
      }
      frames++;
      if (t - start < windowMs) return false;
      const fps = (frames * 1000) / (t - start);
      onMeasure?.(fps);
      consecutive = fps < minimum ? consecutive + 1 : 0;
      start = t;
      frames = 0;
      return consecutive >= slow;
    },
  };
}

function slowDevice(): boolean {
  try {
    return typeof window !== "undefined" && window.sessionStorage.getItem(DEGRADED_KEY) === "1";
  } catch {
    return false;
  }
}

function markSlowDevice(): void {
  try {
    window.sessionStorage.setItem(DEGRADED_KEY, "1");
  } catch {
    // Without sessionStorage: it is measured again on the next load
  }
}

/**
 * F24c (D-M2-12): with `localStorage["aq-flujo-medir"] = "1"` the watcher measures but does not
 * turn off the animation, to measure the fps of the animated flow on a machine (diagnosis; see
 * docs/verificaciones). The fps of the last window stay in `dataset.aqFlowFps`.
 */
function measureOnly(): boolean {
  try {
    return typeof window !== "undefined" && window.localStorage.getItem("aq-flujo-medir") === "1";
  } catch {
    return false;
  }
}

function publishFps(fps: number): void {
  if (typeof document !== "undefined") document.documentElement.dataset.aqFlowFps = fps.toFixed(1);
}

/** State of the flow, in `document.documentElement.dataset.aqFlow` (tests and diagnosis). */
function publishStatus(status: FlowStatus): void {
  if (typeof document !== "undefined") document.documentElement.dataset.aqFlow = status;
}

export function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true;
}

/**
 * Animates the flow of the pipes (F24a). Each family (direction × speed) has one layer per phase of
 * the dash; the loop only turns on the phase that is due and turns off the previous one with
 * `line-opacity`, and only when it changes. It never touches `line-dasharray`: in MapLibre 5 that
 * reprocesses the tiles of the source. `requestAnimationFrame` stops by itself when the tab is
 * hidden.
 *
 * With `prefers-reduced-motion: reduce`, or if the smoothness watcher sees that the machine cannot
 * keep up (see `createFpsWatcher`), it does not animate: it hides the dashes and shows fixed arrows
 * with the same direction. `isActive` (pipe layer visible) turns both off.
 */
export function useAnimatedFlow(map: maplibregl.Map | null, isActive: boolean): void {
  useEffect(() => {
    if (!map) return;
    const query = typeof window !== "undefined" ? window.matchMedia?.("(prefers-reduced-motion: reduce)") : null;
    let frame = 0;
    /** Phase turned on for each family (key `direction-class`). */
    const on = new Map<string, number>();

    const measure = measureOnly();
    const watcher = createFpsWatcher(MIN_FPS, FPS_WINDOW_MS, SLOW_WINDOWS, publishFps);
    const arrows = () => query?.matches === true || (!measure && slowDevice());
    let lastStep = -1;

    const visibility = () => {
      publishStatus(
        !isActive ? "apagado" : query?.matches ? "flechas-movimiento-reducido" : !measure && slowDevice() ? "flechas-equipo-lento" : "animado"
      );
      if (!layersReady(map)) return;
      const reduced = arrows();
      const view = isActive && !reduced ? "visible" : "none";
      for (const c of flowLayers) {
        if (map.getLayer(c.id) && map.getLayoutProperty(c.id, "visibility") !== view) map.setLayoutProperty(c.id, "visibility", view);
      }
      if (map.getLayer("flujo-flechas")) {
        map.setLayoutProperty("flujo-flechas", "visibility", isActive && reduced ? "visible" : "none");
      }
    };

    const animate = (ms: number) => {
      const slow = watcher.frame(ms, document.visibilityState === "visible" && !map.isMoving() && map.areTilesLoaded());
      if (slow && !measure) {
        // The machine cannot sustain the animation: fixed arrows for the rest of the session
        markSlowDevice();
        visibility();
        return;
      }
      frame = requestAnimationFrame(animate);
      // The style is only touched (and the map redrawn) when the step changes
      const step = Math.floor(ms / FLOW_STEP_MS);
      if (step === lastStep) return;
      lastStep = step;
      if (!layersReady(map)) return;
      for (const direction of ["pos", "neg"] as const) {
        for (const { class: speedClass } of VELOCITY_CLASSES) {
          const family = `${direction}-${speedClass}`;
          const phase = phaseIn(ms, speedClass, direction);
          const before = on.get(family);
          if (before === phase) continue;
          const layerId = flowId(direction, speedClass, phase);
          if (!map.getLayer(layerId)) continue;
          // At the start it is not known which phase was left on: they are all turned off
          const turnOff = before == null ? DASH_PHASES.map((_, f) => f).filter((f) => f !== phase) : [before];
          for (const f of turnOff) {
            const id = flowId(direction, speedClass, f);
            if (map.getLayer(id)) map.setPaintProperty(id, "line-opacity", 0);
          }
          map.setPaintProperty(layerId, "line-opacity", FLOW_OPACITY);
          on.set(family, phase);
        }
      }
    };

    const restart = () => {
      cancelAnimationFrame(frame);
      on.clear();
      lastStep = -1;
      visibility();
      if (isActive && !arrows()) frame = requestAnimationFrame(animate);
    };

    restart();
    map.on(NETWORK_READY_EVENT, restart);
    query?.addEventListener?.("change", restart);
    return () => {
      cancelAnimationFrame(frame);
      map.off(NETWORK_READY_EVENT, restart);
      query?.removeEventListener?.("change", restart);
    };
  }, [map, isActive]);
}
