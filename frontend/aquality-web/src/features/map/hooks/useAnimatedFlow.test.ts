// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F24a: el flujo animado avanza por fases de opacidad y cede a flechas si el equipo no llega.
import { describe, expect, it } from "vitest";
import { capasFlujo, CLASES_VELOCIDAD, FASES_RAYA, idFlujo } from "@/lib/maplibre/styles";
import { crearVigilanteFps, faseEn, FASES_POR_SEGUNDO, PASO_FLUJO_MS } from "./useAnimatedFlow";

describe("fases de la raya", () => {
  it("todas tienen el mismo periodo (6 anchos) y la raya avanza de 1 en 1", () => {
    for (const f of FASES_RAYA) expect(f.reduce((a, b) => a + b, 0)).toBe(6);
    // Celdas (de 1 ancho) que pinta cada fase: la raya de 3 avanza una celda por fase
    const celdas = (f: number[]) => {
      const out: number[] = [];
      let x = 0;
      f.forEach((largo, i) => {
        if (i % 2 === 0) for (let k = 0; k < largo; k++) out.push(x + k);
        x += largo;
      });
      return out.sort((p, q) => p - q);
    };
    FASES_RAYA.forEach((f, i) => expect(celdas(f)).toEqual([i, i + 1, i + 2].map((c) => c % 6).sort((p, q) => p - q)));
  });

  it("una capa por sentido, clase y fase; las de una familia comparten filtro y layout", () => {
    expect(capasFlujo).toHaveLength(2 * CLASES_VELOCIDAD.length * FASES_RAYA.length);
    const familia = capasFlujo.filter((c) => c.id.startsWith("flujo-pos-2-"));
    const clave = (c: (typeof capasFlujo)[number]) => JSON.stringify([(c as { filter?: unknown }).filter, c.layout, c.minzoom]);
    expect(new Set(familia.map(clave)).size).toBe(1);
    expect(idFlujo("neg", 3, 5)).toBe("flujo-neg-3-f5");
  });

  it("caudal positivo recorre las fases hacia arriba y el negativo hacia abajo", () => {
    const paso = 1000 / FASES_POR_SEGUNDO[1];
    expect([0, 1, 2].map((i) => faseEn(i * paso + 1, 1, "pos"))).toEqual([0, 1, 2]);
    expect([0, 1, 2].map((i) => faseEn(i * paso + 1, 1, "neg"))).toEqual([0, 5, 4]);
  });

  it("F24c (D-M2-12): todas las clases cambian en el mismo paso, como mucho 10 por segundo", () => {
    const cambios = new Set<number>();
    for (let ms = 0; ms < 1000; ms += 1) {
      for (const clase of [1, 2, 3]) if (faseEn(ms, clase, "pos") !== faseEn(ms + 1, clase, "pos")) cambios.add(ms + 1);
    }
    expect(cambios.size).toBeLessThanOrEqual(1000 / PASO_FLUJO_MS);
    for (const ms of cambios) expect(ms % PASO_FLUJO_MS).toBe(0);
    for (const f of Object.values(FASES_POR_SEGUNDO)) expect((1000 / PASO_FLUJO_MS) % f).toBe(0);
  });

  it("el vigilante informa los fps de cada ventana", () => {
    const medidas: number[] = [];
    const v = crearVigilanteFps(50, 2000, 2, (f) => medidas.push(f));
    for (let t = 0; t <= 4100; t += 1000 / 30) v.cuadro(t, true);
    expect(medidas.length).toBe(2);
    expect(medidas[0]).toBeCloseTo(30, 0);
  });

  it("más velocidad, más fases por segundo", () => {
    expect(FASES_POR_SEGUNDO[1]).toBeLessThan(FASES_POR_SEGUNDO[2]);
    expect(FASES_POR_SEGUNDO[2]).toBeLessThan(FASES_POR_SEGUNDO[3]);
  });
});

describe("vigilante de fluidez", () => {
  const correr = (fps: number, segundos: number, vigilante = crearVigilanteFps(), valido = true) => {
    let t = 0;
    let cortar = false;
    for (let i = 0; i < fps * segundos && !cortar; i++) {
      t += 1000 / fps;
      cortar = vigilante.cuadro(t, valido);
    }
    return cortar;
  };

  it("a 60 fps sigue animando", () => {
    expect(correr(60, 10)).toBe(false);
  });

  it("a 20 fps pasa a flechas tras dos ventanas lentas", () => {
    expect(correr(20, 3)).toBe(false);
    expect(correr(20, 5)).toBe(true);
  });

  it("no cuenta cuadros con el mapa en movimiento o la pestaña oculta", () => {
    expect(correr(10, 20, crearVigilanteFps(), false)).toBe(false);
  });
});
