// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useEffect } from "react";
import type maplibregl from "maplibre-gl";
import { capasFlujo, CLASES_VELOCIDAD, FASES_RAYA, idFlujo, OPACIDAD_FLUJO, type SentidoFlujo } from "@/lib/maplibre/styles";
import { capasListas, EVENTO_RED_LISTA } from "@/lib/maplibre/layers";

/**
 * F24c (D-M2-12): el flujo avanza a pasos fijos de `PASO_FLUJO_MS` (10 por segundo) y todas
 * las familias cambian en el mismo paso. Antes cada clase cambiaba a su ritmo (4, 8 y 14
 * fases/s, desfasadas) y el mapa se volvía a dibujar entero unas 26 veces por segundo, con
 * todos sus símbolos; ahora como mucho 10. Las fases por segundo dividen a 10.
 */
export const PASO_FLUJO_MS = 100;

/** Fases por segundo de cada clase de velocidad: más rápido el agua, más rápida la raya. */
export const FASES_POR_SEGUNDO: Record<number, number> = { 1: 2, 2: 5, 3: 10 };

/** Fase de la raya para un instante (ms), una clase y un sentido (cuantizado a `PASO_FLUJO_MS`). */
export function faseEn(ms: number, clase: number, sentido: SentidoFlujo): number {
  const n = FASES_RAYA.length;
  const paso = Math.floor(ms / PASO_FLUJO_MS);
  const i = Math.floor((paso * PASO_FLUJO_MS * FASES_POR_SEGUNDO[clase]) / 1000) % n;
  return sentido === "pos" ? i : (n - i) % n;
}

/**
 * Vigilante de fluidez (F24a, condición del usuario: el flujo animado solo si va
 * a ≥ 60 fps). Mientras anima, mide los cuadros reales con el mapa quieto y la
 * pestaña visible; si dos ventanas seguidas de 2 s quedan bajo `FPS_MINIMO`, el
 * equipo no da para animar y se pasa a flechas fijas el resto de la sesión.
 */
export const FPS_MINIMO = 50;
export const VENTANA_FPS_MS = 2000;
export const VENTANAS_LENTAS = 2;
const CLAVE_DEGRADADO = "aq-flujo-flechas";

export type EstadoFlujo = "animado" | "flechas-movimiento-reducido" | "flechas-equipo-lento" | "apagado";

/** Lleva la cuenta de las ventanas de fps; `true` cuando hay que dejar de animar. */
export function crearVigilanteFps(
  minimo = FPS_MINIMO,
  ventanaMs = VENTANA_FPS_MS,
  lentas = VENTANAS_LENTAS,
  alMedir?: (fps: number) => void
) {
  let inicio = -1;
  let cuadros = 0;
  let seguidas = 0;
  return {
    /** Un cuadro en el instante `t` (ms). `valido` = mapa quieto y pestaña visible. */
    cuadro(t: number, valido: boolean): boolean {
      if (!valido) {
        inicio = -1;
        cuadros = 0;
        return false;
      }
      if (inicio < 0) {
        inicio = t;
        cuadros = 0;
        return false;
      }
      cuadros++;
      if (t - inicio < ventanaMs) return false;
      const fps = (cuadros * 1000) / (t - inicio);
      alMedir?.(fps);
      seguidas = fps < minimo ? seguidas + 1 : 0;
      inicio = t;
      cuadros = 0;
      return seguidas >= lentas;
    },
  };
}

function equipoLento(): boolean {
  try {
    return typeof window !== "undefined" && window.sessionStorage.getItem(CLAVE_DEGRADADO) === "1";
  } catch {
    return false;
  }
}

function marcarEquipoLento(): void {
  try {
    window.sessionStorage.setItem(CLAVE_DEGRADADO, "1");
  } catch {
    // Sin sessionStorage: se vuelve a medir en la próxima carga
  }
}

/**
 * F24c (D-M2-12): con `localStorage["aq-flujo-medir"] = "1"` el vigilante mide pero no apaga
 * la animación, para medir los fps del flujo animado en un equipo (diagnóstico; ver
 * docs/verificaciones). Los fps de la última ventana quedan en `dataset.aqFlujoFps`.
 */
function soloMedir(): boolean {
  try {
    return typeof window !== "undefined" && window.localStorage.getItem("aq-flujo-medir") === "1";
  } catch {
    return false;
  }
}

function publicarFps(fps: number): void {
  if (typeof document !== "undefined") document.documentElement.dataset.aqFlujoFps = fps.toFixed(1);
}

/** Estado del flujo, en `document.documentElement.dataset.aqFlujo` (pruebas y diagnóstico). */
function publicarEstado(estado: EstadoFlujo): void {
  if (typeof document !== "undefined") document.documentElement.dataset.aqFlujo = estado;
}

export function prefiereMovimientoReducido(): boolean {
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
export function useFlujoAnimado(map: maplibregl.Map | null, activo: boolean): void {
  useEffect(() => {
    if (!map) return;
    const consulta = typeof window !== "undefined" ? window.matchMedia?.("(prefers-reduced-motion: reduce)") : null;
    let cuadro = 0;
    /** Fase encendida de cada familia (clave `sentido-clase`). */
    const encendida = new Map<string, number>();

    const medir = soloMedir();
    const vigilante = crearVigilanteFps(FPS_MINIMO, VENTANA_FPS_MS, VENTANAS_LENTAS, publicarFps);
    const flechas = () => consulta?.matches === true || (!medir && equipoLento());
    let ultimoPaso = -1;

    const visibilidad = () => {
      publicarEstado(
        !activo ? "apagado" : consulta?.matches ? "flechas-movimiento-reducido" : !medir && equipoLento() ? "flechas-equipo-lento" : "animado"
      );
      if (!capasListas(map)) return;
      const reducido = flechas();
      const ver = activo && !reducido ? "visible" : "none";
      for (const c of capasFlujo) {
        if (map.getLayer(c.id) && map.getLayoutProperty(c.id, "visibility") !== ver) map.setLayoutProperty(c.id, "visibility", ver);
      }
      if (map.getLayer("flujo-flechas")) {
        map.setLayoutProperty("flujo-flechas", "visibility", activo && reducido ? "visible" : "none");
      }
    };

    const animar = (ms: number) => {
      const lento = vigilante.cuadro(ms, document.visibilityState === "visible" && !map.isMoving() && map.areTilesLoaded());
      if (lento && !medir) {
        // El equipo no sostiene la animación: flechas fijas el resto de la sesión
        marcarEquipoLento();
        visibilidad();
        return;
      }
      cuadro = requestAnimationFrame(animar);
      // Solo se toca el estilo (y el mapa se redibuja) cuando cambia el paso
      const paso = Math.floor(ms / PASO_FLUJO_MS);
      if (paso === ultimoPaso) return;
      ultimoPaso = paso;
      if (!capasListas(map)) return;
      for (const sentido of ["pos", "neg"] as const) {
        for (const { clase } of CLASES_VELOCIDAD) {
          const familia = `${sentido}-${clase}`;
          const fase = faseEn(ms, clase, sentido);
          const antes = encendida.get(familia);
          if (antes === fase) continue;
          const nueva = idFlujo(sentido, clase, fase);
          if (!map.getLayer(nueva)) continue;
          // Al empezar no se sabe qué fase quedó encendida: se apagan todas
          const apagar = antes == null ? FASES_RAYA.map((_, f) => f).filter((f) => f !== fase) : [antes];
          for (const f of apagar) {
            const id = idFlujo(sentido, clase, f);
            if (map.getLayer(id)) map.setPaintProperty(id, "line-opacity", 0);
          }
          map.setPaintProperty(nueva, "line-opacity", OPACIDAD_FLUJO);
          encendida.set(familia, fase);
        }
      }
    };

    const reiniciar = () => {
      cancelAnimationFrame(cuadro);
      encendida.clear();
      ultimoPaso = -1;
      visibilidad();
      if (activo && !flechas()) cuadro = requestAnimationFrame(animar);
    };

    reiniciar();
    map.on(EVENTO_RED_LISTA, reiniciar);
    consulta?.addEventListener?.("change", reiniciar);
    return () => {
      cancelAnimationFrame(cuadro);
      map.off(EVENTO_RED_LISTA, reiniciar);
      consulta?.removeEventListener?.("change", reiniciar);
    };
  }, [map, activo]);
}
