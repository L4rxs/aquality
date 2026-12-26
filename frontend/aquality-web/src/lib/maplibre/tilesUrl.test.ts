// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Paso 0A de F27: la URL de las teselas lleva la red y la versión de su modelo,
// para que Martin no sirva teselas viejas de su caché tras una importación.
import { describe, expect, it } from "vitest";
import { urlTeselas } from "./styles";

describe("urlTeselas", () => {
  it("con red elegida pide sus teselas con la versión", () => {
    expect(urlTeselas("https://x.co/tiles", "nodos", { id: 7, version: "abc123" })).toBe(
      "https://x.co/tiles/mvt_network_nodes/{z}/{x}/{y}?network=7&v=abc123"
    );
  });

  it("una versión nueva cambia la URL", () => {
    const a = urlTeselas("https://x.co/tiles", "tuberias", { id: 7, version: "a" });
    const b = urlTeselas("https://x.co/tiles", "tuberias", { id: 7, version: "b" });
    expect(a).not.toBe(b);
  });

  it("sin red elegida pide las redes de la organización del usuario", () => {
    // F13: sin red, todas las de la organización del usuario (ya no las vistas globales)
    expect(urlTeselas("https://x.co/tiles", "tuberias", { organizacionId: 3, version: "a-b" })).toBe(
      "https://x.co/tiles/mvt_network_pipes/{z}/{x}/{y}?org=3&v=a-b"
    );
    expect(urlTeselas("https://x.co/tiles", "nodos", null)).toBe("https://x.co/tiles/mvt_network_nodes/{z}/{x}/{y}?org=0&v=0");
  });
});
