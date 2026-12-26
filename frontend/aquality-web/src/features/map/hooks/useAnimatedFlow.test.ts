// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F24a: the animated flow advances by opacity phases and gives way to arrows if the machine cannot
// keep up.
import { describe, expect, it } from "vitest";
import { flowLayers, VELOCITY_CLASSES, DASH_PHASES, flowId } from "@/lib/maplibre/styles";
import { createFpsWatcher, phaseIn, PHASES_PER_SECOND, FLOW_STEP_MS } from "./useAnimatedFlow";

describe("fases de la raya", () => {
  it("todas tienen el mismo periodo (6 anchos) y la raya avanza de 1 en 1", () => {
    for (const f of DASH_PHASES) expect(f.reduce((a, b) => a + b, 0)).toBe(6);
    // Cells (1 wide) painted by each phase: the dash of 3 advances one cell per phase
    const cells = (f: number[]) => {
      const out: number[] = [];
      let x = 0;
      f.forEach((length, i) => {
        if (i % 2 === 0) for (let k = 0; k < length; k++) out.push(x + k);
        x += length;
      });
      return out.sort((p, q) => p - q);
    };
    DASH_PHASES.forEach((f, i) => expect(cells(f)).toEqual([i, i + 1, i + 2].map((c) => c % 6).sort((p, q) => p - q)));
  });

  it("una capa por sentido, clase y fase; las de una familia comparten filtro y layout", () => {
    expect(flowLayers).toHaveLength(2 * VELOCITY_CLASSES.length * DASH_PHASES.length);
    const family = flowLayers.filter((c) => c.id.startsWith("flujo-pos-2-"));
    const key = (c: (typeof flowLayers)[number]) => JSON.stringify([(c as { filter?: unknown }).filter, c.layout, c.minzoom]);
    expect(new Set(family.map(key)).size).toBe(1);
    expect(flowId("neg", 3, 5)).toBe("flujo-neg-3-f5");
  });

  it("caudal positivo recorre las fases hacia arriba y el negativo hacia abajo", () => {
    const step = 1000 / PHASES_PER_SECOND[1];
    expect([0, 1, 2].map((i) => phaseIn(i * step + 1, 1, "pos"))).toEqual([0, 1, 2]);
    expect([0, 1, 2].map((i) => phaseIn(i * step + 1, 1, "neg"))).toEqual([0, 5, 4]);
  });

  it("F24c (D-M2-12): todas las clases cambian en el mismo paso, como mucho 10 por segundo", () => {
    const changes = new Set<number>();
    for (let ms = 0; ms < 1000; ms += 1) {
      for (const speedClass of [1, 2, 3]) if (phaseIn(ms, speedClass, "pos") !== phaseIn(ms + 1, speedClass, "pos")) changes.add(ms + 1);
    }
    expect(changes.size).toBeLessThanOrEqual(1000 / FLOW_STEP_MS);
    for (const ms of changes) expect(ms % FLOW_STEP_MS).toBe(0);
    for (const f of Object.values(PHASES_PER_SECOND)) expect((1000 / FLOW_STEP_MS) % f).toBe(0);
  });

  it("el vigilante informa los fps de cada ventana", () => {
    const measurements: number[] = [];
    const v = createFpsWatcher(50, 2000, 2, (f) => measurements.push(f));
    for (let t = 0; t <= 4100; t += 1000 / 30) v.frame(t, true);
    expect(measurements.length).toBe(2);
    expect(measurements[0]).toBeCloseTo(30, 0);
  });

  it("más velocidad, más fases por segundo", () => {
    expect(PHASES_PER_SECOND[1]).toBeLessThan(PHASES_PER_SECOND[2]);
    expect(PHASES_PER_SECOND[2]).toBeLessThan(PHASES_PER_SECOND[3]);
  });
});

describe("vigilante de fluidez", () => {
  const run = (fps: number, seconds: number, watcher = createFpsWatcher(), isValid = true) => {
    let t = 0;
    let cut = false;
    for (let i = 0; i < fps * seconds && !cut; i++) {
      t += 1000 / fps;
      cut = watcher.frame(t, isValid);
    }
    return cut;
  };

  it("a 60 fps sigue animando", () => {
    expect(run(60, 10)).toBe(false);
  });

  it("a 20 fps pasa a flechas tras dos ventanas lentas", () => {
    expect(run(20, 3)).toBe(false);
    expect(run(20, 5)).toBe(true);
  });

  it("no cuenta cuadros con el mapa en movimiento o la pestaña oculta", () => {
    expect(run(10, 20, createFpsWatcher(), false)).toBe(false);
  });
});
