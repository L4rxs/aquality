// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F25: "Añadir red" en dos pasos. La red solo se crea al confirmar y solo se
// reemplaza una red elegida explícitamente, escribiendo su nombre.
import { describe, expect, it } from "vitest";
import {
  cuerpoConfirmacion,
  decisionInicial,
  faltantes,
  type EstadoCoordenadas,
  type InformePrevio,
  type RedExistente,
} from "./useImportacionRed";

function informe(estado: EstadoCoordenadas, apto = true): InformePrevio {
  return {
    archivo: {
      nombre: "red.inp",
      bytes: 1000,
      sha256: "x",
      codificacion: "Latin-1",
      codificacion_detalle: "",
      lineas: 10,
      normalizado_utf8: true,
    },
    nombre_sugerido: "Red Ciénaga",
    modelo: {
      unidades_caudal: "LPS",
      formula_perdidas: "H-W",
      formula_nombre: "Hazen-Williams",
      modelo_demanda: "DDA",
      tiempos: { duracion: "24:00", paso_hidraulico: "0:15" },
      calidad: { parametro: "NONE" },
    },
    elementos: { nudos: 3 },
    coordenadas: {
      estado,
      mensaje: "",
      nodos_con_coordenadas: 3,
      nodos_sin_coordenadas: 0,
      candidatos: [],
      crs_detectado: estado === "detectado" ? "EPSG:9377" : null,
      nodos_referencia: [],
    },
    diagnostico: { problemas: [], bloqueantes: apto ? 0 : 1, advertencias: 0, componentes: 1 },
    simulacion_prueba: { ok: apto, mensaje: "" },
    respetado: [],
    no_soportado: [],
    apto,
  };
}

const redes: RedExistente[] = [
  { id: 4, codigo: "cerete", nombre: "Cereté", activo: true, es_demostracion: true, nodos: 10, actualizado_en: null },
];

describe("faltantes", () => {
  it("pide la población (Art. 61) o confirmar que no se conoce", () => {
    const inf = informe("detectado");
    const d = decisionInicial(inf);
    expect(faltantes(inf, d, redes).join()).toMatch(/población/);
    expect(faltantes(inf, { ...d, poblacion: "98000" }, redes)).toEqual([]);
    expect(faltantes(inf, { ...d, poblacionDesconocida: true }, redes)).toEqual([]);
  });

  it("si el sistema es ambiguo, exige elegirlo (o importar sin mapa)", () => {
    const inf = informe("ambiguo");
    const d = { ...decisionInicial(inf), poblacion: "1000" };
    expect(faltantes(inf, d, redes).join()).toMatch(/sistema de coordenadas/);
    expect(faltantes(inf, { ...d, crs: "EPSG:3116" }, redes)).toEqual([]);
    expect(faltantes(inf, { ...d, sinMapa: true }, redes)).toEqual([]);
  });

  it("coordenadas locales: dos o más puntos de control", () => {
    const inf = informe("locales");
    const d = { ...decisionInicial(inf), poblacion: "1000" };
    const uno = [{ nodo: "1", lat: 8.8, lon: -75.8 }];
    expect(faltantes(inf, { ...d, puntosControl: uno }, redes).join()).toMatch(/puntos de control/);
    expect(
      faltantes(inf, { ...d, puntosControl: [...uno, { nodo: "2", lat: 8.81, lon: -75.79 }] }, redes)
    ).toEqual([]);
  });

  it("sin coordenadas: se importa sin mapa por defecto", () => {
    const inf = informe("sin_coordenadas");
    const d = decisionInicial(inf);
    expect(d.sinMapa).toBe(true);
    expect(faltantes(inf, { ...d, poblacion: "10" }, redes)).toEqual([]);
  });

  it("reemplazar exige escribir el nombre exacto de la red elegida", () => {
    const inf = informe("detectado");
    const d = { ...decisionInicial(inf), poblacion: "1000", reemplazarId: 4 };
    expect(faltantes(inf, { ...d, confirmacionTexto: "cerete" }, redes).join()).toMatch(/Cereté/);
    expect(faltantes(inf, { ...d, confirmacionTexto: "Cereté" }, redes)).toEqual([]);
  });

  it("un modelo con errores bloqueantes no se puede confirmar", () => {
    const inf = informe("detectado", false);
    expect(faltantes(inf, { ...decisionInicial(inf), poblacion: "5" }, redes).join()).toMatch(/bloqueantes/);
  });
});

describe("cuerpoConfirmacion", () => {
  it("no manda reemplazo si no se eligió red", () => {
    const inf = informe("detectado");
    const c = cuerpoConfirmacion(inf, { ...decisionInicial(inf), poblacion: "98000", confirmacionTexto: "x" });
    expect(c).toMatchObject({ poblacion: 98000, crs: "EPSG:9377", red_existente_id: null, confirmacion_texto: null });
  });

  it("solo manda puntos de control con coordenadas locales", () => {
    const inf = informe("locales");
    const pts = [
      { nodo: "1", lat: 8.8, lon: -75.8 },
      { nodo: "2", lat: 8.81, lon: -75.79 },
    ];
    const c = cuerpoConfirmacion(inf, { ...decisionInicial(inf), poblacionDesconocida: true, puntosControl: pts });
    expect(c).toMatchObject({ poblacion: null, poblacion_desconocida: true, puntos_control: pts, crs: null });
  });
});
