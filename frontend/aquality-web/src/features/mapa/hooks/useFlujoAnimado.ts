// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useEffect } from "react";
import type maplibregl from "maplibre-gl";
import { capasFlujo, CLASES_VELOCIDAD, FASES_RAYA, idFlujo, OPACIDAD_FLUJO, type SentidoFlujo } from "@/lib/maplibre/styles";
import { capasListas, EVENTO_RED_LISTA } from "@/lib/maplibre/capas";

/** Fases por segundo de cada clase de velocidad: más rápido el agua, más rápida la raya. */
export const FASES_POR_SEGUNDO: Record<number, number> = { 1: 4, 2: 8, 3: 14 };

/** Fase de la raya para un instante (ms), una clase y un sentido. */
export function faseEn(ms: number, clase: number, sentido: SentidoFlujo): number {
  const n = FASES_RAYA.length;
  const i = Math.floor((ms / 1000) * FASES_POR_SEGUNDO[clase]) % n;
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
export function crearVigilanteFps(minimo = FPS_MINIMO, ventanaMs = VENTANA_FPS_MS, lentas = VENTANAS_LENTAS) {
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

    const vigilante = crearVigilanteFps();
    const flechas = () => consulta?.matches === true || equipoLento();

    const visibilidad = () => {
      publicarEstado(!activo ? "apagado" : consulta?.matches ? "flechas-movimiento-reducido" : equipoLento() ? "flechas-equipo-lento" : "animado");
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
      if (vigilante.cuadro(ms, document.visibilityState === "visible" && !map.isMoving() && map.areTilesLoaded())) {
        // El equipo no sostiene la animación: flechas fijas el resto de la sesión
        marcarEquipoLento();
        visibilidad();
        return;
      }
      cuadro = requestAnimationFrame(animar);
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
