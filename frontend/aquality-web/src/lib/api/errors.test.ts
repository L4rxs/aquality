// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { describe, expect, it } from "vitest";
import { describeApiError } from "./errors";

const problema = (status: number, cuerpo: Record<string, unknown>) => ({
  response: { status, data: { type: "about:blank", title: "x", status, ...cuerpo } },
});

describe("describeApiError con errores RFC 9457 (F10a)", () => {
  it("usa el detail en español del problema", () => {
    expect(describeApiError(problema(404, { detail: "La red 9 no existe" }))).toBe("La red 9 no existe");
    expect(describeApiError(problema(409, { detail: "El plan está cerrado" }))).toBe("El plan está cerrado");
  });

  it("en un 422 muestra el resumen de campos no válidos", () => {
    const e = problema(422, {
      detail: "La solicitud tiene datos no válidos: nombre: Campo obligatorio.",
      errores: [{ campo: "nombre", mensaje: "Campo obligatorio", tipo: "missing" }],
    });
    expect(describeApiError(e)).toMatch(/nombre: Campo obligatorio/);
  });

  it("los 5xx dicen el código y el detalle", () => {
    expect(describeApiError(problema(503, { detail: "Cola no disponible" }))).toBe(
      "Error del servidor (503): Cola no disponible."
    );
  });

  it("sigue entendiendo el formato anterior (detail como lista o diccionario)", () => {
    expect(describeApiError({ response: { status: 400, data: { detail: { detail: "Viejo" } } } })).toBe("Viejo");
    expect(describeApiError({ response: { status: 422, data: { detail: [{ msg: "a" }, { msg: "b" }] } } })).toBe("a; b");
  });
});
