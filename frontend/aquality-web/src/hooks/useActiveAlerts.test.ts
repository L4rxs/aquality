// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { describe, expect, it } from "vitest";
import { groupAlerts, severityOf, type ActiveAlert } from "./useActiveAlerts";

const alert = (p: Partial<ActiveAlert>): ActiveAlert => ({
  id: Math.random(),
  node_id: "N1",
  type: "presion_baja",
  severity: "critical",
  origin: "simulacion",
  description: "",
  created_at: "2026-12-01T10:00:00Z",
  lat: null,
  lon: null,
  ...p,
});

describe("groupAlerts (F24b)", () => {
  it("agrupa por severidad, tipo y origen; los críticos y los más numerosos primero", () => {
    const groups = groupAlerts([
      alert({ severity: "warning", type: "presion_alta", node_id: "A" }),
      alert({ node_id: "B" }),
      alert({ node_id: "C" }),
      alert({ node_id: "C" }),
      alert({ origin: "telemetria", node_id: "D" }),
    ]);
    expect(groups.map((g) => [g.severity, g.type, g.origin, g.alerts.length])).toEqual([
      ["critical", "presion_baja", "simulacion", 3],
      ["critical", "presion_baja", "telemetria", 1],
      ["warning", "presion_alta", "simulacion", 1],
    ]);
    // Nodes without repetition
    expect(groups[0].nodes).toEqual(["B", "C"]);
  });

  it("guarda la alerta más reciente del grupo", () => {
    const [g] = groupAlerts([alert({ created_at: "2026-12-01T10:00:00Z" }), alert({ created_at: "2026-12-02T08:00:00Z" })]);
    expect(g.lastOne).toBe("2026-12-02T08:00:00Z");
  });

  it("F24c (D-M2-9): suma los nudos de las alertas agrupadas de la simulación", () => {
    const [g] = groupAlerts([alert({ node_id: null, affected_nodes: 4096 })]);
    expect(g.alerts.length).toBe(1);
    expect(g.affectedNodes).toBe(4096);
    const [without] = groupAlerts([alert({ origin: "telemetria" })]);
    expect(without.affectedNodes).toBeNull();
  });

  it("F24c (D-M2-9): presión baja de la simulación es siempre alarma", () => {
    expect(severityOf("warning", "presion_baja", "simulacion")).toBe("critical");
    expect(severityOf("warning", "presion_alta", "simulacion")).toBe("warning");
    expect(severityOf("warning", "presion_baja", "telemetria")).toBe("warning");
  });
});

describe("alertTypeName (F24c, D-M2-11)", () => {
  it("nunca muestra el código interno", async () => {
    const { alertTypeName } = await import("./useActiveAlerts");
    expect(alertTypeName("desviacion_telemetria")).toBe("Desviación entre telemetría y modelo");
    // E1b: "posible fuga" o "caudal nocturno alto", nunca una fuga confirmada
    expect(alertTypeName("caudal_nocturno_alto")).toBe("Caudal nocturno alto");
    expect(alertTypeName("residuo_persistente")).toBe("Posible fuga por diferencia con el modelo");
    expect(alertTypeName("tipo_nuevo_x")).toBe("Tipo nuevo x");
  });
});
