// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useEffect } from "react";
import type maplibregl from "maplibre-gl";
import { flowLayers, VELOCITY_CLASSES, DASH_PHASES, flowId, FLOW_OPACITY, type FlowDirection } from "@/lib/maplibre/styles";
import { layersReady, NETWORK_READY_EVENT } from "@/lib/maplibre/layers";

/**
 * F24c (D-M2-12): el flujo avanza a pasos fijos de `PASO_FLUJO_MS` (10 por segundo) y todas
 * las familias cambian en el mismo paso. Antes cada clase cambiaba a su ritmo (4, 8 y 14
 * fases/s, desfasadas) y el mapa se volvía a dibujar entero unas 26 veces por segundo, con
 * todos sus símbolos; ahora como mucho 10. Las fases por segundo dividen a 10.
 */
export const FLOW_STEP_MS = 100;

/** Fases por segundo de cada clase de velocidad: más rápido el agua, más rápida la raya. */
export const PHASES_PER_SECOND: Record<number, number> = { 1: 2, 2: 5, 3: 10 };

/** Fase de la raya para un instante (ms), una clase y un sentido (cuantizado a `PASO_FLUJO_MS`). */
export function phaseIn(ms: number, speedClass: number, direction: FlowDirection): number {
  const n = DASH_PHASES.length;
  const step = Math.floor(ms / FLOW_STEP_MS);
  const i = Math.floor((step * FLOW_STEP_MS * PHASES_PER_SECOND[speedClass]) / 1000) % n;
  return direction === "pos" ? i : (n - i) % n;
}

/**
 * Vigilante de fluidez (F24a, condición del usuario: el flujo animado solo si va
 * a ≥ 60 fps). Mientras anima, mide los cuadros reales con el mapa quieto y la
 * pestaña visible; si dos ventanas seguidas de 2 s quedan bajo `FPS_MINIMO`, el
 * equipo no da para animar y se pasa a flechas fijas el resto de la sesión.
 */
export const MIN_FPS = 50;
export const FPS_WINDOW_MS = 2000;
export const SLOW_WINDOWS = 2;
const DEGRADED_KEY = "aq-flujo-flechas";

export type FlowStatus = "animado" | "flechas-movimiento-reducido" | "flechas-equipo-lento" | "apagado";

/** Lleva la cuenta de las ventanas de fps; `true` cuando hay que dejar de animar. */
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
    /** Un cuadro en el instante `t` (ms). `valido` = mapa quieto y pestaña visible. */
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
    // Sin sessionStorage: se vuelve a medir en la próxima carga
  }
}

/**
 * F24c (D-M2-12): con `localStorage["aq-flujo-medir"] = "1"` el vigilante mide pero no apaga
 * la animación, para medir los fps del flujo animado en un equipo (diagnóstico; ver
 * docs/verificaciones). Los fps de la última ventana quedan en `dataset.aqFlowFps`.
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

/** Estado del flujo, en `document.documentElement.dataset.aqFlow` (pruebas y diagnóstico). */
function publishStatus(status: FlowStatus): void {
  if (typeof document !== "undefined") document.documentElement.dataset.aqFlow = status;
}

export function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true;
}

/**
 * Anima el flujo de las tuberías (F24a). Cada familia (sentido × velocidad)
 * tiene una capa por fase de la raya; el bucle solo enciende la fase que toca
 * y apaga la anterior con `line-opacity`, y solo cuando cambia. Nunca toca
 * `line-dasharray`: en MapLibre 5 eso reprocesa las teselas de la fuente.
 * `requestAnimationFrame` se detiene solo con la pestaña oculta.
 *
 * Con `prefers-reduced-motion: reduce`, o si el vigilante de fluidez ve que el
 * equipo no llega (ver `crearVigilanteFps`), no anima: oculta las rayas y
 * muestra flechas fijas con el mismo sentido. `activo` (capa de tuberías
 * visible) apaga ambas cosas.
 */
export function useAnimatedFlow(map: maplibregl.Map | null, isActive: boolean): void {
  useEffect(() => {
    if (!map) return;
    const query = typeof window !== "undefined" ? window.matchMedia?.("(prefers-reduced-motion: reduce)") : null;
    let frame = 0;
    /** Fase encendida de cada familia (clave `sentido-clase`). */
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
        // El equipo no sostiene la animación: flechas fijas el resto de la sesión
        markSlowDevice();
        visibility();
        return;
      }
      frame = requestAnimationFrame(animate);
      // Solo se toca el estilo (y el mapa se redibuja) cuando cambia el paso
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
          const newOne = flowId(direction, speedClass, phase);
          if (!map.getLayer(newOne)) continue;
          // Al empezar no se sabe qué fase quedó encendida: se apagan todas
          const turnOff = before == null ? DASH_PHASES.map((_, f) => f).filter((f) => f !== phase) : [before];
          for (const f of turnOff) {
            const id = flowId(direction, speedClass, f);
            if (map.getLayer(id)) map.setPaintProperty(id, "line-opacity", 0);
          }
          map.setPaintProperty(newOne, "line-opacity", FLOW_OPACITY);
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
