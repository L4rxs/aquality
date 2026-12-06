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
 * Con `prefers-reduced-motion: reduce` no anima: oculta las rayas y muestra
 * flechas fijas con el mismo sentido. `activo` (capa de tuberías visible)
 * apaga ambas cosas.
 */
export function useFlujoAnimado(map: maplibregl.Map | null, activo: boolean): void {
  useEffect(() => {
    if (!map) return;
    const consulta = typeof window !== "undefined" ? window.matchMedia?.("(prefers-reduced-motion: reduce)") : null;
    let cuadro = 0;
    /** Fase encendida de cada familia (clave `sentido-clase`). */
    const encendida = new Map<string, number>();

    const visibilidad = () => {
      if (!capasListas(map)) return;
      const reducido = consulta?.matches === true;
      const ver = activo && !reducido ? "visible" : "none";
      for (const c of capasFlujo) {
        if (map.getLayer(c.id) && map.getLayoutProperty(c.id, "visibility") !== ver) map.setLayoutProperty(c.id, "visibility", ver);
      }
      if (map.getLayer("flujo-flechas")) {
        map.setLayoutProperty("flujo-flechas", "visibility", activo && reducido ? "visible" : "none");
      }
    };

    const animar = (ms: number) => {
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
      if (activo && consulta?.matches !== true) cuadro = requestAnimationFrame(animar);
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
