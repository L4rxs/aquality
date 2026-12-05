// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Paso 0A de F27: la URL de las teselas lleva la red y la versión de su modelo,
// para que Martin no sirva teselas viejas de su caché tras una importación.
import { describe, expect, it } from "vitest";
import { urlTeselas } from "./styles";

describe("urlTeselas", () => {
  it("con red elegida pide sus teselas con la versión", () => {
    expect(urlTeselas("https://x.co/tiles", "nodos", { id: 7, version: "abc123" })).toBe(
      "https://x.co/tiles/mvt_red_nodos/{z}/{x}/{y}?red=7&v=abc123"
    );
  });

  it("una versión nueva cambia la URL", () => {
    const a = urlTeselas("https://x.co/tiles", "tuberias", { id: 7, version: "a" });
    const b = urlTeselas("https://x.co/tiles", "tuberias", { id: 7, version: "b" });
    expect(a).not.toBe(b);
  });

  it("sin red elegida usa las vistas de todas las redes", () => {
    expect(urlTeselas("https://x.co/tiles", "tuberias", null)).toBe("https://x.co/tiles/mvt_tuberias/{z}/{x}/{y}");
  });
});
