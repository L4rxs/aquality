// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Paso 0A de F27: el informe previo de "Añadir red" es asíncrono. La pantalla
// sigue el progreso por etapa, tolera errores transitorios y muestra el motivo
// cuando el archivo no se puede leer.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AnalisisFallido, decisionInicial, esperarInforme, type InformePrevio } from "./useImportacionRed";
import { apiClient } from "@/lib/api/client";
import { errorHttp } from "@/test/utilidades";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));
const get = vi.mocked(apiClient.get);

const informe = { nombre_sugerido: "Red", coordenadas: { estado: "detectado", crs_detectado: "EPSG:9377" } };

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  get.mockReset();
});
afterEach(() => vi.useRealTimers());

describe("esperarInforme", () => {
  it("avisa cada etapa y devuelve el informe cuando el análisis termina", async () => {
    get
      .mockResolvedValueOnce({ data: { id: "a", estado: "analizando", informe: null, progreso: { etapa: "lectura", porcentaje: 5, mensaje: "Leyendo" } } })
      .mockResolvedValueOnce({ data: { id: "a", estado: "analizando", informe: null, progreso: { etapa: "simulacion", porcentaje: 45, mensaje: "Simulando" } } })
      .mockResolvedValue({ data: { id: "a", estado: "pendiente", informe, progreso: { etapa: "listo", porcentaje: 100, mensaje: "Listo" } } });
    const etapas: string[] = [];
    const imp = await esperarInforme("a", (p) => etapas.push(p.etapa), 10);
    expect(etapas).toEqual(["lectura", "simulacion", "listo"]);
    expect(imp.informe.nombre_sugerido).toBe("Red");
  });

  it("un 502 pasajero no corta la espera", async () => {
    get
      .mockRejectedValueOnce(errorHttp(502))
      .mockResolvedValue({ data: { id: "a", estado: "pendiente", informe, progreso: null } });
    await expect(esperarInforme("a", () => {}, 10)).resolves.toMatchObject({ estado: "pendiente" });
  });

  it("un archivo ilegible termina con el motivo del servidor", async () => {
    get.mockResolvedValue({
      data: { id: "a", estado: "error", informe: null, error: "El archivo no tiene tuberías", error_detalle: { http_status: 422 } },
    });
    const err = await esperarInforme("a", () => {}, 10).catch((e) => e);
    expect(err).toBeInstanceOf(AnalisisFallido);
    expect(err.message).toMatch(/tuberías/);
    expect(err.detalle).toEqual({ http_status: 422 });
  });
});

describe("casilla de red de demostración (paso 0A de F27)", () => {
  it("se propone marcada si el título dice demostración; si no, desmarcada", () => {
    const base = { ...informe, coordenadas: { ...informe.coordenadas } } as unknown as InformePrevio;
    expect(decisionInicial({ ...base, sugerir_demostracion: true }).esDemostracion).toBe(true);
    expect(decisionInicial({ ...base, sugerir_demostracion: false }).esDemostracion).toBe(false);
    expect(decisionInicial(base).esDemostracion).toBe(false);
  });
});
