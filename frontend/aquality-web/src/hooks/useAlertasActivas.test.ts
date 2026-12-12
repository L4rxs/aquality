// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { describe, expect, it } from "vitest";
import { agruparAlertas, severidadDe, type AlertaActiva } from "./useAlertasActivas";

const alerta = (p: Partial<AlertaActiva>): AlertaActiva => ({
  id: Math.random(),
  nodo_id: "N1",
  tipo: "presion_baja",
  severidad: "critical",
  origen: "simulacion",
  descripcion: "",
  creada_en: "2026-12-01T10:00:00Z",
  lat: null,
  lon: null,
  ...p,
});

describe("agruparAlertas (F24b)", () => {
  it("agrupa por severidad, tipo y origen; los críticos y los más numerosos primero", () => {
    const grupos = agruparAlertas([
      alerta({ severidad: "warning", tipo: "presion_alta", nodo_id: "A" }),
      alerta({ nodo_id: "B" }),
      alerta({ nodo_id: "C" }),
      alerta({ nodo_id: "C" }),
      alerta({ origen: "telemetria", nodo_id: "D" }),
    ]);
    expect(grupos.map((g) => [g.severidad, g.tipo, g.origen, g.alertas.length])).toEqual([
      ["critical", "presion_baja", "simulacion", 3],
      ["critical", "presion_baja", "telemetria", 1],
      ["warning", "presion_alta", "simulacion", 1],
    ]);
    // Nudos sin repetir
    expect(grupos[0].nodos).toEqual(["B", "C"]);
  });

  it("guarda la alerta más reciente del grupo", () => {
    const [g] = agruparAlertas([alerta({ creada_en: "2026-12-01T10:00:00Z" }), alerta({ creada_en: "2026-12-02T08:00:00Z" })]);
    expect(g.ultima).toBe("2026-12-02T08:00:00Z");
  });

  it("F24c (D-M2-9): suma los nudos de las alertas agrupadas de la simulación", () => {
    const [g] = agruparAlertas([alerta({ nodo_id: null, nodos_afectados: 4096 })]);
    expect(g.alertas.length).toBe(1);
    expect(g.nodosAfectados).toBe(4096);
    const [sin] = agruparAlertas([alerta({ origen: "telemetria" })]);
    expect(sin.nodosAfectados).toBeNull();
  });

  it("F24c (D-M2-9): presión baja de la simulación es siempre alarma", () => {
    expect(severidadDe("warning", "presion_baja", "simulacion")).toBe("critical");
    expect(severidadDe("warning", "presion_alta", "simulacion")).toBe("warning");
    expect(severidadDe("warning", "presion_baja", "telemetria")).toBe("warning");
  });
});

describe("nombreTipoAlerta (F24c, D-M2-11)", () => {
  it("nunca muestra el código interno", async () => {
    const { nombreTipoAlerta } = await import("./useAlertasActivas");
    expect(nombreTipoAlerta("desviacion_telemetria")).toBe("Desviación entre telemetría y modelo");
    expect(nombreTipoAlerta("tipo_nuevo_x")).toBe("Tipo nuevo x");
  });
});
