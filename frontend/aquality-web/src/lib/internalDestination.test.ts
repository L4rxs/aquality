// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { describe, expect, it } from "vitest";
import { destinoInterno } from "./internalDestination";

const ORIGEN = "https://aquality.prueba";

describe("destinoInterno (S0, P3-03)", () => {
  it.each(["/map", "/overview?red=9", "/reports#informe"])("conserva la ruta interna %s", (ruta) => {
    expect(destinoInterno(ruta, ORIGEN)).toBe(ruta);
  });

  it.each([null, "", "mapa", "https://otro.invalid", "//otro.invalid", "/\\otro.invalid", "/\t/otro.invalid", "javascript:alert(1)"])(
    "rechaza %j",
    (ruta) => {
      expect(destinoInterno(ruta, ORIGEN)).toBe("/overview");
    }
  );
});
