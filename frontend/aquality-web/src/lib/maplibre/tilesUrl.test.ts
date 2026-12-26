// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Step 0A of F27: the URL of the tiles carries the network and the version of its model, so Martin
// does not serve old tiles from its cache after an import.
import { describe, expect, it } from "vitest";
import { tilesUrl } from "./styles";

describe("tilesUrl", () => {
  it("con red elegida pide sus teselas con la versión", () => {
    expect(tilesUrl("https://x.co/tiles", "nodos", { id: 7, version: "abc123" })).toBe(
      "https://x.co/tiles/mvt_network_nodes/{z}/{x}/{y}?network=7&v=abc123"
    );
  });

  it("una versión nueva cambia la URL", () => {
    const a = tilesUrl("https://x.co/tiles", "tuberias", { id: 7, version: "a" });
    const b = tilesUrl("https://x.co/tiles", "tuberias", { id: 7, version: "b" });
    expect(a).not.toBe(b);
  });

  it("sin red elegida pide las redes de la organización del usuario", () => {
    // F13: without a network, all those of the user's organization (no longer the global views)
    expect(tilesUrl("https://x.co/tiles", "tuberias", { organizationId: 3, version: "a-b" })).toBe(
      "https://x.co/tiles/mvt_network_pipes/{z}/{x}/{y}?org=3&v=a-b"
    );
    expect(tilesUrl("https://x.co/tiles", "nodos", null)).toBe("https://x.co/tiles/mvt_network_nodes/{z}/{x}/{y}?org=0&v=0");
  });
});
