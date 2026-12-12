// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F10a (bloque 5): sesión de F2 — renovación única y compartida del acceso.
import { afterEach, describe, expect, it, vi } from "vitest";
import { renovarSesion } from "./client";

vi.mock("@/lib/config/runtime", () => ({ cargarConfigEjecucion: async () => ({ apiUrl: "http://api.prueba" }) }));

afterEach(() => vi.unstubAllGlobals());

describe("renovarSesion", () => {
  it("varias llamadas simultáneas comparten una sola petición de refresh", async () => {
    let resolver: (v: Response) => void = () => undefined;
    const fetchFalso = vi.fn(() => new Promise<Response>((r) => (resolver = r)));
    vi.stubGlobal("fetch", fetchFalso);
    const a = renovarSesion();
    const b = renovarSesion();
    await vi.waitFor(() => expect(fetchFalso).toHaveBeenCalledTimes(1));
    resolver(new Response(null, { status: 200 }));
    await expect(Promise.all([a, b])).resolves.toEqual([true, true]);
    expect(fetchFalso).toHaveBeenCalledTimes(1);
  });

  it("usa keepalive con credenciales: una navegación no aborta la rotación del refresh (F24b)", async () => {
    const fetchFalso = vi.fn<typeof fetch>(async () => new Response(null, { status: 200 }));
    vi.stubGlobal("fetch", fetchFalso);
    await expect(renovarSesion()).resolves.toBe(true);
    expect(fetchFalso).toHaveBeenCalledWith("http://api.prueba/api/v1/auth/refresh", {
      method: "POST",
      credentials: "include",
      keepalive: true,
    });
  });

  it("si el refresh responde 401 o falla la red devuelve false sin lanzar", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(null, { status: 401 })));
    await expect(renovarSesion()).resolves.toBe(false);
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("sin red"); }));
    await expect(renovarSesion()).resolves.toBe(false);
  });
});
