// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Step 0A of F27: the preliminary report of "Añadir red" is asynchronous. The screen follows the
// progress per stage, tolerates transient errors and shows the reason when the file cannot be read.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FailedAnalysis, initialDecision, waitReport, type PreliminaryReport } from "./useNetworkImport";
import { apiClient } from "@/lib/api/client";
import { errorHttp } from "@/test/utilities";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));
const get = vi.mocked(apiClient.get);

const report = { suggested_name: "Red", coordinates: { status: "detectado", detected_crs: "EPSG:9377" } };

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  get.mockReset();
});
afterEach(() => vi.useRealTimers());

describe("waitReport", () => {
  it("avisa cada etapa y devuelve el informe cuando el análisis termina", async () => {
    get
      .mockResolvedValueOnce({ data: { id: "a", status: "analizando", report: null, progress: { stage: "lectura", percentage: 5, message: "Leyendo" } } })
      .mockResolvedValueOnce({ data: { id: "a", status: "analizando", report: null, progress: { stage: "simulacion", percentage: 45, message: "Simulando" } } })
      .mockResolvedValue({ data: { id: "a", status: "pendiente", report, progress: { stage: "listo", percentage: 100, message: "Listo" } } });
    const stages: string[] = [];
    const imp = await waitReport("a", (p) => stages.push(p.stage), 10);
    expect(stages).toEqual(["lectura", "simulacion", "listo"]);
    expect(imp.report.suggested_name).toBe("Red");
  });

  it("un 502 pasajero no corta la espera", async () => {
    get
      .mockRejectedValueOnce(errorHttp(502))
      .mockResolvedValue({ data: { id: "a", status: "pendiente", report, progress: null } });
    await expect(waitReport("a", () => {}, 10)).resolves.toMatchObject({ status: "pendiente" });
  });

  it("un archivo ilegible termina con el motivo del servidor", async () => {
    get.mockResolvedValue({
      data: { id: "a", status: "error", report: null, error: "El archivo no tiene tuberías", error_detail: { http_status: 422 } },
    });
    const err = await waitReport("a", () => {}, 10).catch((e) => e);
    expect(err).toBeInstanceOf(FailedAnalysis);
    expect(err.message).toMatch(/tuberías/);
    expect(err.detail).toEqual({ http_status: 422 });
  });
});

describe("casilla de red de demostración (paso 0A de F27)", () => {
  it("se propone marcada si el título dice demostración; si no, desmarcada", () => {
    const base = { ...report, coordinates: { ...report.coordinates } } as unknown as PreliminaryReport;
    expect(initialDecision({ ...base, suggest_demo: true }).isDemo).toBe(true);
    expect(initialDecision({ ...base, suggest_demo: false }).isDemo).toBe(false);
    expect(initialDecision(base).isDemo).toBe(false);
  });
});
