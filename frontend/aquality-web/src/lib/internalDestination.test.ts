// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { describe, expect, it } from "vitest";
import { internalDestination } from "./internalDestination";

const ORIGIN = "https://aquality.prueba";

describe("internalDestination (S0, P3-03)", () => {
  it.each(["/map", "/overview?red=9", "/reports#informe"])("conserva la ruta interna %s", (path) => {
    expect(internalDestination(path, ORIGIN)).toBe(path);
  });

  it.each([null, "", "mapa", "https://otro.invalid", "//otro.invalid", "/\\otro.invalid", "/\t/otro.invalid", "javascript:alert(1)"])(
    "rechaza %j",
    (path) => {
      expect(internalDestination(path, ORIGIN)).toBe("/overview");
    }
  );
});
